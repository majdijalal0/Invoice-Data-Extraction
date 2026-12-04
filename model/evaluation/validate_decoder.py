"""Run decoder ablations on the validation split only.

"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import torch
from transformers import LayoutLMv3ForTokenClassification

from src.data import get_datasets, get_id2label, load_invoice_dataset, tokenizer
from evaluation.evaluate import is_total_tag, word_level_predictions
from src.total_decoder import (
    build_decoder_words,
    decode_total,
    parse_amount,
)

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "models" / "best-512"
OUT_DIR = ROOT / "results" / "layoutlmv3-512"

# Reproduce the previous pick-one candidate rule for a fair baseline.
_LEGACY_AMOUNT_RE = re.compile(
    r"\d{1,3}(?:[,.]\d{3})+(?:[.,]\d{2})?|\d+[.,]\d{2}"
)


def legacy_norm(value: str) -> str:
    value = re.sub(r"[^\d.\-]", "", str(value))
    if not any(ch.isdigit() for ch in value):
        return ""
    try:
        return f"{float(value):.2f}"
    except ValueError:
        return value


def words_from_example(example) -> list[str]:
    ids = example["input_ids"].tolist()
    labels = example["labels"].tolist()
    starts = [i for i, label in enumerate(labels) if label != -100]
    ends = starts[1:] + [len(ids)]
    return [
        tokenizer.decode(ids[start:end], skip_special_tokens=True).strip()
        for start, end in zip(starts, ends)
    ]


def gold_values(words: list[str], tags: list[str]) -> set[str]:
    return {
        legacy_norm(word)
        for word, tag in zip(words, tags)
        if is_total_tag(tag) and legacy_norm(word)
    }


def argmax_values(words: list[str], tags: list[str]) -> set[str]:
    return {
        legacy_norm(word)
        for word, tag in zip(words, tags)
        if is_total_tag(tag) and legacy_norm(word)
    }


def legacy_pick_one(words: list[str], p_total: list[float]):
    candidates = [
        i for i, word in enumerate(words)
        if _LEGACY_AMOUNT_RE.search(word)
    ]
    if not candidates:
        return None
    index = max(candidates, key=lambda i: p_total[i])
    value = legacy_norm(words[index])
    return value or None


def main():
    if not MODEL_DIR.exists():
        raise FileNotFoundError(f"Model directory not found: {MODEL_DIR}")

    _, val_ds, _ = get_datasets()
    raw_val = load_invoice_dataset()["val"]
    if len(val_ds) != len(raw_val):
        raise ValueError(
            f"Validation dataset mismatch: processed={len(val_ds)}, raw={len(raw_val)}"
        )

    id2label = get_id2label()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = LayoutLMv3ForTokenClassification.from_pretrained(MODEL_DIR)
    model.to(device).eval()

    docs = []
    for doc_index, (example, raw_example) in enumerate(zip(val_ds, raw_val)):
        gold, pred, conf, p_total = word_level_predictions(
            model, example, id2label, device
        )
        model_words = words_from_example(example)
        if not (len(model_words) == len(gold) == len(pred) == len(p_total)):
            raise ValueError(f"Model word alignment mismatch at validation index {doc_index}")

        gold_set = gold_values(model_words, gold)
        if not gold_set:
            continue

        # Baselines use the same reconstructed text as the previous evaluate.py.
        argmax_set = argmax_values(model_words, pred)
        old_pick = legacy_pick_one(model_words, p_total)

        # Context decoder uses original OCR text and original 0..1000 boxes.
        decoder_words = build_decoder_words(raw_example, pred, p_total)
        file_name = raw_example.get("file_name")

        doc_id = (
            Path(file_name).stem
            if isinstance(file_name, str) and file_name.strip()
            else f"val_{doc_index:03d}"
        )

        docs.append({
            "id": doc_id,
            "gold": gold_set,
            "argmax_set": argmax_set,
            "legacy_pick": old_pick,
            "decoder_words": decoder_words,
        })

    if not docs:
        raise RuntimeError("No validation documents with a TOTAL label were found.")

    baseline_argmax = sum(bool(d["argmax_set"] & d["gold"]) for d in docs) / len(docs)
    baseline_pick = sum(d["legacy_pick"] in d["gold"] for d in docs) / len(docs)
    print(f"Validation invoices with gold TOTAL: {len(docs)}")
    print(f"Argmax set accuracy: {baseline_argmax:.4f}")
    print(f"Legacy pick-one top-1 accuracy: {baseline_pick:.4f}")
    print("Argmax is scored by set membership; compare it with decoder top-k, not its full candidate pool.")

    configs = {
        "hybrid_full": {"use_veto": True, "use_arith": True, "use_tier": True},
        "no_arith": {"use_veto": True, "use_arith": False, "use_tier": True},
        "no_veto": {"use_veto": False, "use_arith": True, "use_tier": True},
        "no_tier": {"use_veto": True, "use_arith": True, "use_tier": False},
        "probability_only": {"use_veto": False, "use_arith": False, "use_tier": False},
    }

    output_rows = []
    for name, options in configs.items():
        top1_correct = 0
        top2_correct = 0
        pool_recall = 0
        regressions = []
        rescues = []

        for doc in docs:
            best, pool = decode_total(doc["decoder_words"], **options)
            best_value = best["value"] if best is not None else None
            gold_numeric = {float(value) for value in doc["gold"]}
            ranked_values = [candidate["value"] for candidate in pool]

            def matches_gold(values):
                return any(
                    abs(candidate - value) <= 0.005
                    for candidate in values
                    for value in gold_numeric
                )

            top1_ok = best_value is not None and matches_gold([best_value])
            top2_ok = matches_gold(ranked_values[:2])
            pool_ok = matches_gold(ranked_values)
            argmax_ok = bool(doc["argmax_set"] & doc["gold"])

            top1_correct += int(top1_ok)
            top2_correct += int(top2_ok)
            pool_recall += int(pool_ok)

            baseline_ok = doc["legacy_pick"] in doc["gold"]
            if baseline_ok and not top1_ok:
                regressions.append(doc["id"])
            elif not baseline_ok and top1_ok:
                rescues.append(doc["id"])

            output_rows.append({
                "config": name,
                "document_id": doc["id"],
                "gold_values": json.dumps(sorted(doc["gold"])),
                "legacy_pick_one": doc["legacy_pick"] or "",
                "decoder_top1": best_value if best_value is not None else "",
                "document_index": doc_index,
                "argmax_set_correct": argmax_ok,
                "top1_correct": top1_ok,
                "top2_correct": top2_ok,
                "pool_contains_gold": pool_ok,
                "candidate_pool": json.dumps(
                    [
                        {"word": c["word"], "value": c["value"], "p": c["p"], "label": c["label"], "role": c["role"]}
                        for c in pool
                    ],
                    ensure_ascii=False,
                ),
            })

        n = len(docs)
        print(
            f"{name:18s} top1={top1_correct / n:.4f} "
            f"top2={top2_correct / n:.4f} "
            f"pool_recall={pool_recall / n:.4f} "
            f"regressions={len(regressions)} rescues={len(rescues)}"
        )
        if regressions:
            print("  Regressions:", regressions)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUT_DIR / "decoder_validation_ablation.csv"
    with open(output_path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=output_rows[0].keys())
        writer.writeheader()
        writer.writerows(output_rows)

    print("Saved:", output_path)
    print("Selection must be based on validation results; do not tune on test.")


if __name__ == "__main__":
    main()
