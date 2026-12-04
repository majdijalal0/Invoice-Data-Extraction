import argparse
import csv
import json
import random
import re
import time
from difflib import SequenceMatcher
from pathlib import Path

from src.pipeline import InvoiceExtractor

FIELDS = ["company", "date", "address", "total"]


def norm_text(s):
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return " ".join(s.split())


def norm_total(s):
    s = (s or "").lower().replace("rm", "").replace(",", "")
    s = re.sub(r"[^0-9.\-]", "", s)
    try:
        return f"{float(s):.2f}"
    except ValueError:
        return s


def norm_date(s):
    toks = re.findall(r"[a-z]+|\d+", (s or "").lower())
    return " ".join((t.lstrip("0") or "0") if t.isdigit() else t for t in toks)


def normalize(field, value):
    if field == "total":
        return norm_total(value)
    if field == "date":
        return norm_date(value)
    return norm_text(value)


def similarity(a, b):
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def resolve_image(path_str, root):
    # image_mapping.csv holds Windows paths; rebuild them relative to the mounted project root
    parts = path_str.replace("\\", "/").split("/")
    i = parts.index("ICDAR-2019-SROIE")
    return Path(root, *parts[i:])


def load_gt(gt_dir, inv, row=None):
    names = [inv]
    if row:
        names.insert(0, Path(row["image_path"].replace("\\", "/")).stem)
    for name in names:
        for ext in (".json", ".txt"):
            p = Path(gt_dir) / f"{name}{ext}"
            if p.exists():
                return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"no ground truth for {inv} (tried {names})")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mapping", default="image_mapping.csv")
    ap.add_argument("--gt-dir", required=True)
    ap.add_argument("--ids-file", help="one test invoice_id per line (recommended)")
    ap.add_argument("--count", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="results/experiments/pipeline_eval.csv")
    args = ap.parse_args()

    with open(args.mapping, newline="", encoding="utf-8") as f:
        rows = {r["invoice_id"]: r for r in csv.DictReader(f)}

    if args.ids_file:
        ids = [l.strip() for l in open(args.ids_file) if l.strip()]
    else:
        print("WARNING: no --ids-file, sampling at random: some invoices may have been in training")
        ids = random.Random(args.seed).sample(sorted(rows), args.count)

    extractor = InvoiceExtractor()
    results = []

    for n, inv in enumerate(ids, 1):
        t0 = time.time()
        try:
            img = resolve_image(rows[inv]["image_path"], args.root)
            gt = load_gt(args.gt_dir, inv, rows.get(inv))
            pred = extractor(str(img))
            rec = {"invoice_id": inv, "error": ""}
            for f in FIELDS:
                g, p = normalize(f, gt.get(f)), normalize(f, pred.get(f))
                rec[f"{f}_gt"] = gt.get(f)
                rec[f"{f}_pred"] = pred.get(f)
                rec[f"{f}_exact"] = int(g == p)
                rec[f"{f}_sim"] = round(similarity(g, p), 3)
        except Exception as e:
            rec = {"invoice_id": inv, "error": repr(e)}
        results.append(rec)
        print(f"[{n}/{len(ids)}] {inv} {time.time() - t0:.1f}s {rec['error']}")

    ok = [r for r in results if not r["error"]]
    print(f"\nEvaluated {len(ok)}/{len(results)} invoices")
    print(f"{'field':10} {'exact':>7} {'mean sim':>9} {'sim>=0.9':>9}")
    for f in FIELDS:
        ex = sum(r[f"{f}_exact"] for r in ok) / max(len(ok), 1)
        sim = sum(r[f"{f}_sim"] for r in ok) / max(len(ok), 1)
        hi = sum(r[f"{f}_sim"] >= 0.9 for r in ok) / max(len(ok), 1)
        print(f"{f:10} {ex:7.1%} {sim:9.3f} {hi:9.1%}")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    keys = sorted({k for r in results for k in r})
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(results)
    print("Per-invoice results:", args.out)


if __name__ == "__main__":
    main()