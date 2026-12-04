"""Context-aware TOTAL candidate decoder for LayoutLMv3/SROIE.

Input words are one record per original OCR word:
    {"index": int, "ocr_word": str, "bbox": [x0, y0, x1, y1],
     "p_total": float, "pred_tag": str}

Bounding boxes are expected in LayoutLM's 0..1000 coordinate space.
"""

from __future__ import annotations

import re
from typing import Any


# Require decimal money amounts. Bare grouped integers (for example 3,052)
# are intentionally excluded because the audit found these were quantities/counts.
_TAX_HEADER_RE = re.compile(
    r"GST\s+SUMMARY|TAX\s+SUMMARY|GST\s+RATE|"
    r"R[ÉE]CAP\w*\s+(?:DE\s+)?TVA|D[ÉE]TAIL\s+(?:DE\s+)?TVA|TAUX\s+(?:DE\s+)?TVA",
    re.I,
)
_FINAL_RE = re.compile(
    r"NET\s*TOTAL|NETT\s*TOTAL|GRAND\s*TOTAL|FINAL\s*TOTAL|"
    r"TOTAL\s+AFTER|TOTAL\s+AMOUNT\s+PAYABLE|TOTAL\s+PAYABLE|"
    r"AMOUNT\s+TO\s+BE\s+PAID|AMOUNT\s+DUE|TOTAL\s+ROUNDED|"
    r"NET\s+[ÀA]\s+PAYER|TOTAL\s+[ÀA]\s+PAYER|MONTANT\s+[ÀA]\s+PAYER|RESTE\s+[ÀA]\s+PAYER|"
    r"TOTAL\s+TTC|MONTANT\s+TTC|TOTAL\s+G[ÉE]N[ÉE]RAL|MONTANT\s+D[ÛU]|"
    r"^DUE\b|^BALANCE\b",
    re.I,
)
_SUBTOTAL_RE = re.compile(
    r"SUB[\s-]?TOTAL|SOUS[\s-]?TOTAL|TOTAL\s+H\.?T\b|MONTANT\s+H\.?T\b|\bHT\b|HORS\s+TAXES?",
    re.I,
)
_TENDER_RE = re.compile(
    r"\bCASH\b|\bCHANGE\b|\bPAID\b|\bTENDER\b|\bRECEIVED\b|\bPAYMENT\b|"
    r"\bMASTER(?:CARD)?\b|\bVISA\b|\bSAFEPAY\b|\bPAY\b|"
    r"\bESP[ÈE]CES\b|\bCB\b|\bCARTE\b|\bRENDU\b|\bMONNAIE\b|\bPAY[ÉE]\b|\bVERS[ÉE]\b|"
    r"\bR[ÈE]GLEMENT\b|\bCH[ÈE]QUE\b|\bPER[ÇC]U\b",
    re.I,
)
_ROUND_RE = re.compile(r"ROUND\w*\s*(?:ADJ|ADJUSTMENT)|\bROUNDING\b|\bARRONDI\b", re.I)
_DISCOUNT_RE = re.compile(
    r"\bDISC\w*|\bSAVINGS\b|\bREBATE\b|\bVOUCHER\b|\bREMISE\b|\bR[ÉE]DUCTION\b|\bRABAIS\b|\bPROMO\w*",
    re.I,
)
_GST_COMPONENT_RE = re.compile(
    r"\bADD\s+GST\b|^GST\b|^TVA\b|\bTOTAL\s+TVA\b|\bMONTANT\s+TVA\b|\bDONT\s+TVA\b",
    re.I,
)
_ITEM_RE = re.compile(
    r"\bQTY\b|\bQT[ÉE]\b|\b\d{8,}\b|\bPC\b|\bKG\b|\bML\b|@\s*\d|\d\s*[X*]\s*\d",
    re.I,
)
_TAX_TABLE_END_RE = re.compile(
    r"\bCASH\b|\bCHANGE\b|\bPAID\b|\bTENDER\b|\bRECEIVED\b|\bPAYMENT\b|"
    r"\bMASTER(?:CARD)?\b|\bVISA\b|\bNETT?\s*TOTAL\b|\bGRAND\s*TOTAL\b|"
    r"\bFINAL\s*TOTAL\b|\bTOTAL\s+AFTER\b|\bAMOUNT\s+DUE\b|\bPAYABLE\b|"
    r"\bESP[ÈE]CES\b|\bCB\b|\bCARTE\b|\bTOTAL\s+TTC\b|\bNET\s+[ÀA]\s+PAYER\b|"
    r"\bMONTANT\s+[ÀA]\s+PAYER\b|\bR[ÈE]GLEMENT\b",
    re.I,
)
_DATE_RE = re.compile(r"(?<!\d)\d{1,4}[./-]\d{1,2}[./-]\d{2,4}(?!\d)")
_TIME_RE = re.compile(r"(?<!\d)\d{1,2}:\d{2}(?!\d)")
_MONEY_RE = re.compile(
    r"(?<![\d.,])(?:\d{1,3}(?:,\d{3})+\.\d{2}|\d+\.\d{2}0{0,2}|\.\d{2})(?![\d.,])"
)
_UNIT_RE = re.compile(r"^\s*(?:KG|GM|G|ML|LTR|L|PCS|PC|CM|MM|M)\b", re.I)
_CURRENCY_RE = re.compile(r"^(?:RM|MYR|USD|US\$|\$|EUR|€)$", re.I)


_TOTAL_RE = re.compile(r"\bTOTAL\b", re.I)



def _text(word: dict[str, Any]) -> str:
    return str(word.get("ocr_word") or word.get("word") or "").strip()


def parse_amount(word: str):
    """Return (float_value, flags) for one money span, otherwise None.

    The matched numeric span is normalized, not the complete OCR token. This
    prevents unrelated digits in prefixes such as '@6%:$0.39' from being joined.
    """
    raw = str(word or "").strip()
    if not raw or _DATE_RE.search(raw) or _TIME_RE.search(raw):
        return None

    match = _MONEY_RE.search(raw)
    if not match:
        return None

    prefix = raw[: match.start()]
    suffix = raw[match.end() :]

    # Reject partial matches that continue into another decimal/grouped number.
    if re.match(r"\s*[.,]\s*\d", suffix):
        return None
    if suffix.lstrip().startswith("%") or _UNIT_RE.match(suffix):
        return None

    numeric = match.group(0).replace(",", "")
    if numeric.startswith("."):
        numeric = "0" + numeric

    try:
        value = float(numeric)
    except ValueError:
        return None

    prefix_sign = re.sub(r"RM|MYR|USD|US\$|\$|EUR|€|@|\s|:", "", prefix, flags=re.I)
    negative = (
        prefix_sign.endswith("-")
        or (prefix_sign.endswith("(") and suffix.lstrip().startswith(")"))
        or suffix.lstrip().startswith("-")
    )
    if negative:
        value = -value

    fraction = numeric.split(".", 1)[1] if "." in numeric else ""
    multiplier = bool(
        re.search(r"\d\s*[@xX*]\s*$", prefix)
        or re.match(r"\s*[*xX]\s*\d", suffix)
    )

    return round(value, 2), {
        "unit_price_like": len(fraction) > 2,
        "multiplier": multiplier,
    }


def make_candidates(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates = []
    for word in words:
        parsed = parse_amount(_text(word))
        if parsed is None:
            continue
        value, flags = parsed
        box = word.get("bbox")
        if not isinstance(box, (list, tuple)) or len(box) != 4:
            continue
        try:
            bbox = [float(v) for v in box]
        except (TypeError, ValueError):
            continue

        candidates.append({
            "idx": int(word["index"]),
            "word": _text(word),
            "bbox": bbox,
            "value": value,
            "p": float(word.get("p_total", 0.0)),
            "pred": str(word.get("pred_tag", "O")),
            "in_argmax": str(word.get("pred_tag", "O")).split("-")[-1] == "TOTAL",
            **flags,
        })
    return candidates


def _finish_line(line: dict[str, Any]) -> None:
    line["words"].sort(key=lambda w: (w["bbox"][0], w["index"]))
    line["text"] = " ".join(_text(w) for w in line["words"]).upper()
    line["ids"] = {w["index"] for w in line["words"]}
    line["x_right"] = max((w["bbox"][2] for w in line["words"]), default=0.0)
    line["n_money"] = sum(parse_amount(_text(w)) is not None for w in line["words"])
    heights = [max(1.0, w["bbox"][3] - w["bbox"][1]) for w in line["words"]]
    line["height"] = max(heights, default=8.0)


def build_lines(words: list[dict[str, Any]], overlap: float = 0.5, min_size: float = 3.0):
    """Group OCR words into visual rows using vertical bbox overlap."""
    good, bad = [], []
    for word in words:
        x0, y0, x1, y1 = word["bbox"]
        if (x1 - x0) >= min_size and (y1 - y0) >= min_size:
            good.append(word)
        else:
            bad.append(word)

    good.sort(key=lambda w: (w["bbox"][1], w["bbox"][0], w["index"]))
    lines: list[dict[str, Any]] = []

    for word in good:
        _, y0, _, y1 = word["bbox"]
        matches = []
        for line_index, line in enumerate(lines):
            intersection = min(y1, line["y1"]) - max(y0, line["y0"])
            smaller_height = min(y1 - y0, line["y1"] - line["y0"])
            ratio = intersection / smaller_height if smaller_height > 0 else 0.0
            if ratio >= overlap:
                matches.append((ratio, line_index))

        if matches:
            _, best_index = max(matches)
            line = lines[best_index]
            line["words"].append(word)
            line["y0"] = min(line["y0"], y0)
            line["y1"] = max(line["y1"], y1)
        else:
            lines.append({"y0": y0, "y1": y1, "words": [word]})

    for line in lines:
        _finish_line(line)
    lines.sort(key=lambda line: line["y0"])

    owner = {idx: line_index for line_index, line in enumerate(lines) for idx in line["ids"]}
    for word in bad:
        idx = word["index"]
        neighbour_line = next(
            (owner[j] for j in (idx - 1, idx + 1, idx - 2, idx + 2) if j in owner),
            None,
        )
        if neighbour_line is None:
            _, y0, _, y1 = word["bbox"]
            lines.append({"y0": y0, "y1": y1, "words": [word]})
            _finish_line(lines[-1])
            owner[idx] = len(lines) - 1
        else:
            lines[neighbour_line]["words"].append(word)
            _finish_line(lines[neighbour_line])
            owner[idx] = neighbour_line

    lines.sort(key=lambda line: line["y0"])
    return lines


def mark_tax_tables(lines: list[dict[str, Any]]):
    """Mark monetary rows within GST/tax summaries, stopping at payment/footer rows."""
    inside = False
    for line in lines:
        text = line["text"]
        line["tax_table"] = False
        if _TAX_HEADER_RE.search(text):
            inside = True
            continue
        if not inside:
            continue
        if _TAX_TABLE_END_RE.search(text) or _FINAL_RE.search(text):
            inside = False
            continue
        line["tax_table"] = line["n_money"] > 0
    return lines


def attach_context(candidates: list[dict[str, Any]], lines: list[dict[str, Any]]):
    owner = {idx: k for k, line in enumerate(lines) for idx in line["ids"]}

    for candidate in candidates:
        line_index = owner.get(candidate["idx"])
        candidate["line"] = line_index
        candidate["line_text"] = lines[line_index]["text"] if line_index is not None else ""
        candidate["tax_table"] = bool(lines[line_index]["tax_table"]) if line_index is not None else False
        label = ""

        if line_index is not None:
            left_words = [
                _text(word)
                for word in lines[line_index]["words"]
                if word["index"] != candidate["idx"]
                and word["bbox"][2] <= candidate["bbox"][0] + 2
                and parse_amount(_text(word)) is None
            ]
            label = " ".join(left_words).strip()

        # If the same row only supplied a currency marker or no label, look
        # immediately above for a vertically aligned label/currency marker.
        compact_label = re.sub(r"[\s:,$]+", "", label)
        has_label = bool(re.search(r"[A-Z]{2,}", compact_label, re.I)) and not _CURRENCY_RE.fullmatch(compact_label)
        if not has_label and line_index is not None:
            height = max(8.0, candidate["bbox"][3] - candidate["bbox"][1])
            for previous_index in range(line_index - 1, -1, -1):
                previous = lines[previous_index]
                if candidate["bbox"][1] - previous["y1"] > 2.5 * height:
                    break
                aligned_currency = any(
                    _CURRENCY_RE.fullmatch(_text(word))
                    and word["bbox"][0] <= candidate["bbox"][2]
                    and word["bbox"][2] >= candidate["bbox"][0]
                    for word in previous["words"]
                )
                label_is_left = previous["x_right"] < candidate["bbox"][0]
                if aligned_currency or label_is_left:
                    label = previous["text"]
                    break

        candidate["label"] = label.upper()
        candidate["line_y"] = lines[line_index]["y0"] if line_index is not None else candidate["bbox"][1]
        candidate["line_height"] = lines[line_index]["height"] if line_index is not None else max(8.0, candidate["bbox"][3] - candidate["bbox"][1])
    return candidates


def classify_candidates(candidates: list[dict[str, Any]], tau: float = 0.5):
    per_line: dict[Any, list[dict[str, Any]]] = {}
    for candidate in candidates:
        per_line.setdefault(candidate["line"], []).append(candidate)

    for candidate in candidates:
        label = candidate["label"]
        line_text = candidate["line_text"]
        final = bool(_FINAL_RE.search(label))
        role = "other"

        if final:
            role = "payable"
        elif candidate["tax_table"]:
            role = "tax_table"
        elif _ROUND_RE.search(label) and (
            "ADJ" in label or "ADJUSTMENT" in label or abs(candidate["value"]) <= 0.05
        ):
            role = "round_delta"
        elif _TENDER_RE.search(label):
            role = "tender"
        elif _GST_COMPONENT_RE.search(label):
            role = "gst_component"
        elif _DISCOUNT_RE.search(label):
            role = "discount"

        if final:
            tier = 3
        elif _TOTAL_RE.search(label) and not _SUBTOTAL_RE.search(label):
            tier = 2
        elif _SUBTOTAL_RE.search(label):
            tier = 1
        elif (
            _ITEM_RE.search(line_text)
            or candidate["unit_price_like"]
            or candidate["multiplier"]
            or len(per_line.get(candidate["line"], [])) >= 2
        ) and not _TOTAL_RE.search(label):
            tier = 0
        else:
            tier = 1

        veto = role in {"tender", "round_delta", "gst_component", "discount", "tax_table"}
        # Preserve the negative-payment annotation convention found in SROIE.
        if role == "tender" and candidate["value"] < 0 and candidate["p"] >= tau:
            veto = False
            tier = 2

        candidate.update(role=role, tier=tier, veto=veto)
    return candidates



def decode_total(
    words,
    tau=0.5,
    use_veto=True,
    use_tier=True,
    with_vetoed=False,
):
    candidates = make_candidates(words)

    if not candidates:
        return None, []

    lines = mark_tax_tables(build_lines(words))

    classify_candidates(
        attach_context(candidates, lines),
        tau=tau
    )

    # Apply veto only when enabled.
    if use_veto:
        allowed = [c for c in candidates if not c["veto"]]
    else:
        allowed = candidates

    # Fall back to all candidates if every candidate was vetoed.
    if not allowed:
        allowed = candidates

    # Rank candidates.
    def ranking_key(c):
        return (
            -c["tier"] if use_tier else 0,
            -int(c["in_argmax"]),
            -c["p"],
            -c["bbox"][1],
        )

    pool = sorted(allowed, key=ranking_key)
    if with_vetoed:
        allowed_ids = {id(c) for c in allowed}
        vetoed = sorted((c for c in candidates if id(c) not in allowed_ids), key=ranking_key)
        pool = pool + vetoed          # vetoed candidates go last, so pool[0] is unchanged
    return pool[0], pool

def build_decoder_words(
    raw_example: dict[str, Any],
    pred: list[str],
    p_total: list[float]
):
    """Align raw OCR text/boxes with word-level model predictions by original word index."""

    raw_words = raw_example["words"]
    boxes = raw_example["boxes"]

    n = min(len(raw_words), len(boxes), len(pred), len(p_total))

    records = []

    for i in range(n):
        records.append({
            "index": i,
            "ocr_word": str(raw_words[i]),
            "bbox": boxes[i],
            "pred_tag": pred[i],
            "p_total": float(p_total[i]),
        })

    return records