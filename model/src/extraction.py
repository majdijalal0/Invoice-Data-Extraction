import re
from itertools import groupby

from src.model import LABELS
from src.normalize import fold, iter_dates
from src.total_decoder import build_lines, decode_total

TOTAL_ID = LABELS.index("TOTAL")
DATE_ID = LABELS.index("DATE")

# ---- tuning knobs (all box values are in the 0-1000 LayoutLM coordinate system) ----------
# "5 518,00": the "5" joins the next token if the gap is at most THOUSANDS_GAP x text height
THOUSANDS_GAP = 1.0
# Drop COMPANY/ADDRESS runs that sit in the customer block ("Bill to", "Facturé à", ...).
# False = never drop every run of a field, so a found value is never turned into None.
BILL_TO_ALLOW_EMPTY = False
BILL_TO_X_TOL = 20
BILL_TO_Y_TOL = 5


# Line view of the OCR words 
def _line_views(words):
    """One entry per visual line: folded upper-case text, plus (start, end, word) per word."""
    recs = [{"index": w["index"], "ocr_word": w["text"], "bbox": w["bbox"]} for w in words]
    views = [] 
    for line in build_lines(recs): #loop on the grouped lines from the invoice
        parts, segs, pos = [], [], 0
        for w in line["words"]: #loop on the words of that line
            t = fold(w["ocr_word"]).upper()
            segs.append((pos, pos + len(t), w)) #we record the starting char position, the ending char and the word itself
            parts.append(t) #add the normalized word 
            pos += len(t) + 1 #update the position for the next word
        views.append({"text": " ".join(parts), "segs": segs})
    return views


# DATE
_DUE = re.compile(r"\b(?:ECHEANCE|DUE|PAYABLE|REGLEMENT|PAIEMENT|PAYMENT)\b")
_ISSUE = re.compile(r"\b(?:DATE|LE|DU|ISSUED?|EMIS|EMISE|EMISSION|FACTURE)\b")


def _pick_date(words, probs, run_text):
    """Complete date from the OCR text, not only from what the model tagged.

    Every complete date found in the text of a line is a candidate (numeric, French or
    English month names, over several OCR tokens). Candidates after a due-date label
    ("Échéance", "Due") are dropped when any other date exists. A candidate is eligible if
    the model gave one of its words DATE >= 0.05, or if an issue-date label ("Date", "Le",
    "Facture du", "Issued") sits right before it. Best score = max DATE probability, plus
    0.3 for an issue label. With no eligible candidate the model's tagged run is returned.
    """
    date_p = {w["index"]: probs[k, DATE_ID].item() for k, w in enumerate(words)} #Each word and its probability of date
    cands = []
    for view in _line_views(words):
        for s, e, _canon in iter_dates(view["text"]):
            covered = [w for a, b, w in view["segs"] if a < e and b > s]
            if not covered:
                continue
            before = view["text"][max(0, s - 30):s] #Retrieve the 30 chars before the start of the actual date
            due = bool(_DUE.search(before)) #We check with regex if before has any matching expressions
            cands.append({
                "text": " ".join(w["ocr_word"] for w in covered).strip(" ,.:"),
                "prob": max(date_p[w["index"]] for w in covered),
                "keyword": (not due) and bool(_ISSUE.search(before)),
                "due": due,
            })
    if cands and not all(c["due"] for c in cands): #If not all candidates are due dates, we will delete those dates
        cands = [c for c in cands if not c["due"]] #keep the non due
    eligible = [c for c in cands if c["prob"] >= 0.05 or c["keyword"]] #our candidates are determined with two possible conditions
    if eligible:
        return max(eligible, key=lambda c: c["prob"] + (0.3 if c["keyword"] else 0.0))["text"] #we pick the one with highest date probability
    return run_text #No eligible date found , return the original identified date


# Bill-to / customer block
_BILL_STRONG = re.compile(
    r"\b(?:BILL(?:ED)? TO|INVOICE(?:D)? TO|SOLD TO|SHIP(?:PED)? TO|DELIVER(?:ED)? TO|"
    r"BILLING ADDRESS|SHIPPING ADDRESS|FACTUREE? A|FACTURER A|DESTINATAIRE|LIVREE? A|"
    r"ADRESSE DE (?:FACTURATION|LIVRAISON))\b") #keywords that might indicate the customer
_BILL_WEAK = re.compile(r"^(?:CLIENT|CUSTOMER)\s*(?::|$)")   # only as a label at the line start


def _customer_region(views):
    """
    distinguish the supplier's information from the customer's information on an invoice
    (x, y) of the first customer-block label, or None. The customer block is everything
    at or below that y and not further left than that x."""
    best = None
    for view in views:
        m = _BILL_STRONG.search(view["text"]) or _BILL_WEAK.match(view["text"])
        if not m:
            continue
        first = next((w for a, b, w in view["segs"] if b > m.start()), None) #Retrieve the first actual word indicating customer, by comparing indexes or else None
        if first is None:
            continue
        x0, y0 = first["bbox"][0], first["bbox"][1]
        if best is None or y0 < best[1]:
            best = (x0, y0)
    return best


def _drop_customer_runs(runs, region, labels=("COMPANY", "ADDRESS")):
    """Remove the words lying in the customer block from COMPANY/ADDRESS runs (the vendor is
    the issuer). Works on words, not whole runs: with "From | Bill to" side by side, the
    model's tagged words of both blocks can form one run."""
    if region is None:
        return runs
    rx, ry = region

    def inside(w):
        return w["bbox"][1] >= ry - BILL_TO_Y_TOL and w["bbox"][0] >= rx - BILL_TO_X_TOL

    kept = {i: [w for w in r["words"] if not inside(w)]
            for i, r in enumerate(runs) if r["label"] in labels}
    out = []
    for i, r in enumerate(runs):
        if r["label"] not in labels:
            out.append(r)
            continue
        same_label = [j for j in kept if runs[j]["label"] == r["label"]]
        if not BILL_TO_ALLOW_EMPTY and not any(kept[j] for j in same_label):
            out.append(r)          # every run of this field is in the block: keep them as is
        elif kept[i]:
            out.append({**r, "words": kept[i], "text": " ".join(w["text"] for w in kept[i])})
    return out


# ---------------------------------------------------------------------------------------
# Runs and TOTAL helpers
# ---------------------------------------------------------------------------------------
def _runs(words, preds):
    """Group consecutive words that share the same non-O label."""
    items = [
        {"text": w["text"], "label": lab, "score": sc, "word": w}
        for w, (lab, sc) in zip(words, preds)
    ]
    runs = []
    for label, grp in groupby(items, key=lambda x: x["label"]): #Group the words with the same label
        if label == "O":
            continue
        grp = list(grp)
        runs.append({
            "label": label,
            "text": " ".join(g["text"] for g in grp),
            "score": sum(g["score"] for g in grp) / len(grp), #We average the score of all the words with the same label
            "words": [g["word"] for g in grp], #the original OCR word dicts (index, text, bbox, ...) behind this run
        })
    return runs


def _decimal_comma(t: str) -> str:
    # "33,90" / "RM33,90" -> "33.90"; "1.234,50" -> "1234.50"; the decoder only accepts
    # decimal points. Grouped integers like "3,052" are left alone (the decoder rejects
    # those on purpose).
    t = re.sub(r"^([^\d.,]*\d{1,3}(?:\.\d{3})+),(\d{2})$",
               lambda m: m.group(1).replace(".", "") + "." + m.group(2), t)
    return re.sub(r"^(\D*\d+),(\d{2})$", r"\1.\2", t)


_TH_HEAD = re.compile(r"^\d{1,3}$")
_TH_MID = re.compile(r"^\d{3}$")
_TH_TAIL = re.compile(r"^\d{3}[.,]\d{2}\D{0,3}$")


def _tight(a, b):
    """Box b follows box a on the same line, separated by about one space."""
    ha, hb = a[3] - a[1], b[3] - b[1] #Calculate the height of both boxes
    overlap = min(a[3], b[3]) - max(a[1], b[1])
    gap = b[0] - a[2] #on the x axis, the gap between the end of the first box and the start of the second
    return (overlap >= 0.5 * min(ha, hb)
            and -2 <= gap <= THOUSANDS_GAP * max(ha, hb, 1))


def _merge_thousands(records):
    """Join a space-grouped amount that Tesseract split: "5" + "518.00" -> "5518.00",
    "143" + "074.00" -> "143074.00". The merged record keeps the highest TOTAL probability
    of its parts and the index of the last part."""
    out, k = [], 0
    while k < len(records):
        r = records[k]
        merged, chain, j = False, [r], k + 1
        if _TH_HEAD.match(r["ocr_word"]):
            while j < len(records) and _tight(chain[-1]["bbox"], records[j]["bbox"]):
                w = records[j]["ocr_word"]
                if _TH_MID.match(w):
                    chain.append(records[j])
                    j += 1
                    continue
                if _TH_TAIL.match(w):
                    chain.append(records[j])
                    j += 1
                    merged = True
                break
        if merged:
            boxes = [c["bbox"] for c in chain]
            top = max(chain, key=lambda c: c["p_total"])
            out.append({
                "index": chain[-1]["index"],
                "ocr_word": "".join(c["ocr_word"] for c in chain),
                "bbox": [min(b[0] for b in boxes), min(b[1] for b in boxes),
                         max(b[2] for b in boxes), max(b[3] for b in boxes)],
                "pred_tag": top["pred_tag"],
                "p_total": top["p_total"],
            })
            k = j
        else:
            out.append(r)
            k += 1
    return out


# ---------------------------------------------------------------------------------------
def build_entities(words, probs, return_spans=False):
    """Turn word-level probabilities into the four invoice fields.

    With return_spans=True, returns (entities, spans) where spans maps
    "company" / "address" to the OCR word dicts that produced the text.
    The default output is unchanged.
    """
    ids = probs.argmax(-1).tolist()
    scores = probs.max(-1).values.tolist()
    preds = [(LABELS[i], s) for i, s in zip(ids, scores)]

    runs = _runs(words, preds)
    runs = _drop_customer_runs(runs, _customer_region(_line_views(words)))
    out = {}
    comp = [r for r in runs if r["label"] == "COMPANY"]
    best_comp = max(comp, key=lambda r: r["score"]) if comp else None
    out["company"] = best_comp["text"] if best_comp else None
    dates = [r for r in runs if r["label"] == "DATE"]
    run_date = max(dates, key=lambda r: r["score"])["text"] if dates else None
    out["date"] = _pick_date(words, probs, run_date)
    addr_runs = [r for r in runs if r["label"] == "ADDRESS"]
    addr = [r["text"] for r in addr_runs]
    out["address"] = " ".join(addr) if addr else None

    # TOTAL: pick-one decoder over the word-level probabilities
    records = [
        {
            "index": w["index"],
            "ocr_word": _decimal_comma(w["text"]),
            "bbox": w["bbox"],
            "pred_tag": LABELS[ids[k]],
            "p_total": probs[k, TOTAL_ID].item(),
        }
        for k, w in enumerate(words)
    ]
    best, pool = decode_total(_merge_thousands(records))
    if best and best["p"] < 0.1:
        confident = [c for c in pool if c["p"] >= 0.7]
        if confident:
            best = max(confident, key=lambda c: c["p"])
    out["total"] = f"{best['value']:.2f}" if best else None

    if return_spans:
        spans = {
            "company": best_comp["words"] if best_comp else [],
            "address": [w for r in addr_runs for w in r["words"]],
        }
        return out, spans
    return out