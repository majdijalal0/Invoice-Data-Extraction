"""Error tally for company / date / address / total on the end-to-end pipeline.

Reads images + entity labels from the cached HF dataset 'jsdnrs/icdar2019-sroie'
(offline), runs OCR -> LayoutLMv3 -> build_entities, tags every failure, and checks whether
the GT string can be found in the raw OCR text (OCR problem vs extraction problem).

Pick the documents to diagnose with --keys-file (one `key` per line, e.g. your val docs)
or --start/--end (row range). The test split is refused unless --allow-test is passed.
"""
import argparse
import csv
import re
import tempfile
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from datasets import load_dataset

from src.ocr import extract_words
from src.preprocess import load_processor, build_inputs
from src.model import load_model, predict_word_probs
from src.extraction import build_entities
from src.normalize import normalize_text, normalize_date

FIELDS = ["company", "date", "address", "total"]


def norm(s):
    s = re.sub(r"[^A-Z0-9 ]", " ", (s or "").upper())
    return re.sub(r"\s+", " ", s).strip()


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def to_amount(s):
    m = re.findall(r"\d+(?:[.,]\d+)?", str(s or "").replace(",", "."))
    try:
        return round(float(m[-1]), 2) if m else None
    except ValueError:
        return None


def gt_in_ocr(gt, words, thresh=0.9):
    """True if the GT text appears (fuzzily) as a window of OCR words."""
    g = norm(gt)
    toks = [t for t in (norm(w["text"]) for w in words) if t]
    n = max(1, len(g.split()))
    best = 0.0
    for size in range(max(1, n - 1), n + 2):
        for i in range(0, max(1, len(toks) - size + 1)):
            best = max(best, SequenceMatcher(None, g, " ".join(toks[i:i + size])).ratio())
            if best >= thresh:
                return True
    return best >= thresh


def classify(gt, pred):
    if pred is None:
        return "no_prediction"
    if gt == pred:
        return "exact"
    g, p = norm(gt), norm(pred)
    if g == p:
        return "case_punct_only"
    if g.replace(" ", "") == p.replace(" ", ""):
        return "split_or_merged_words"
    if len(g) == len(p) and lev(g, p) <= 2:
        return "char_confusion"
    if lev(g, p) <= 2:
        return "small_edit"
    gt_t, p_t = g.split(), p.split()
    if p_t and set(p_t) < set(gt_t):
        return "missing_words"
    if gt_t and set(gt_t) < set(p_t):
        return "extra_words"
    return "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="jsdnrs/icdar2019-sroie")
    ap.add_argument("--split", default="train", choices=["train", "test"])
    ap.add_argument("--keys-file", default=None, help="text file, one document key per line")
    ap.add_argument("--val-ids", default=None,
                    help="val_ids.txt: image numbers (e.g. 002, 031), resolved with --mapping")
    ap.add_argument("--mapping", default="image_mapping.csv",
                    help="CSV with image_number and invoice_id columns")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=None)
    ap.add_argument("--limit", type=int, default=120)
    ap.add_argument("--allow-test", action="store_true")
    ap.add_argument("--model", default="models/best-512")
    ap.add_argument("--psm", type=int, default=6)
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--out", default="results/experiments/error_tally.csv")
    ap.add_argument("--examples", type=int, default=5, help="examples printed per category")
    args = ap.parse_args()

    if args.split == "test" and not args.allow_test:
        raise SystemExit("Refusing to run on the test split. Pass --allow-test for the final run only.")

    ds = load_dataset(args.dataset, split=args.split)
    if args.val_ids:
        nums = {str(int(t)) for t in Path(args.val_ids).read_text().split() if t.isdigit()}
        keys = set(nums)
        with open(args.mapping, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                num = str(row.get("image_number", "")).strip()
                if num.isdigit() and str(int(num)) in nums:
                    keys.add(str(row.get("invoice_id", "")).strip())
        idx = [i for i, k in enumerate(ds["key"])
               if k in keys or (k.isdigit() and str(int(k)) in nums)]
        if not idx:
            print("No val documents matched. Sample dataset keys:", ds["key"][:5])
    elif args.keys_file:
        keys = set(Path(args.keys_file).read_text().split())
        idx = [i for i, k in enumerate(ds["key"]) if k in keys]
    else:
        idx = list(range(args.start, min(args.end or len(ds), len(ds))))
    idx = idx[: args.limit]
    print(f"{args.split}: {len(idx)} documents selected out of {len(ds)}", flush=True)

    processor = load_processor(args.model)
    model = load_model(args.model, "cpu")
    tmp = Path(tempfile.mkdtemp())

    rows = []
    for n, i in enumerate(idx, 1):
        ex = ds[i]
        img_path = tmp / f"{ex['key']}.png"
        ex["image"].convert("RGB").save(img_path)
        gold = ex["entities"]

        words = extract_words(str(img_path), psm=args.psm, scale=args.scale)
        if not words:
            continue
        enc, word_ids = build_inputs(str(img_path), words, processor)
        probs = predict_word_probs(model, enc, word_ids, len(words))
        ent = build_entities(words, probs)

        for f in FIELDS:
            gt, pred = gold.get(f), ent.get(f)
            if f == "total":
                ok = to_amount(gt) is not None and to_amount(gt) == to_amount(pred)
                cat = "exact" if ok else "wrong_total"
            elif f == "date":
                gd, pd = normalize_date(gt), normalize_date(pred)
                ok = gd is not None and gd == pd
                cat = classify(gt, pred)
            else:                                    # company, address
                ok = pred is not None and normalize_text(gt or "") == normalize_text(pred)
                cat = classify(gt, pred)
            in_ocr = gt_in_ocr(gt, words) if (not ok and gt) else ""
            rows.append({"doc": ex["key"], "field": f, "ok": ok, "category": cat,
                         "gt_in_ocr": in_ocr, "gt": gt, "pred": pred})
        print(f"[{n}/{len(idx)}] {ex['key']}", flush=True)

    if not rows:
        print("No documents processed (no OCR words or empty selection).")
        return

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    docs = len({r["doc"] for r in rows})
    print(f"\n=== TALLY over {docs} documents (psm={args.psm}, scale={args.scale}) ===")
    for f in FIELDS:
        fr = [r for r in rows if r["field"] == f]
        fails = [r for r in fr if not r["ok"]]
        in_ocr = sum(1 for r in fails if r["gt_in_ocr"] is True)
        print(f"\n--- {f.upper()}: exact {len(fr) - len(fails)}/{len(fr)} | "
            f"failures with GT findable in OCR: {in_ocr}/{len(fails)}")
        cnt = Counter(r["category"] for r in fails)
        for cat, c in cnt.most_common():
            print(f"   {cat:24s} {c}")
        shown = defaultdict(int)
        for r in fails:
            if shown[r["category"]] < args.examples:
                shown[r["category"]] += 1
                print(f"     [{r['category']}] GT: {r['gt']!r} | PRED: {r['pred']!r} "
                      f"| in_ocr={r['gt_in_ocr']}")
    print(f"\nFull table: {args.out}")


if __name__ == "__main__":
    main()