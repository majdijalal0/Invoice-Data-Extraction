from src.data import to_tag,get_datasets,get_id2label,load_invoice_dataset
import torch
from pathlib import Path
import json
from seqeval.metrics import classification_report
from transformers import LayoutLMv3ForTokenClassification
from src.total_decoder import (
    build_decoder_words,
    decode_total,
    parse_amount,
)

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "models" / "best-512"
OUT_DIR = ROOT / "results" / "layoutlmv3-512"



def is_total_tag(tag):
    """Checks if a tag ends with exacly TOTAL, so eliminates SUBTOTAL"""
    return tag.split("-")[-1] == "TOTAL"

def word_level_predictions(model, row, id2label, device):
    inputs = {
        k: row[k].unsqueeze(0).to(device)
        for k in ("input_ids", "attention_mask", "bbox", "pixel_values")
    }
    with torch.no_grad():
        logits = model(**inputs).logits[0]

    probs = torch.softmax(logits.float(), dim=-1)
    pred_ids = probs.argmax(-1).cpu().numpy()
    confs = probs.max(-1).values.cpu().numpy()
    labels = row["labels"].cpu().numpy()
    keep = labels != -100

    #probability of TOTAL, summed over every label id that maps to TOTAL
    total_ids = [int(i) for i, l in id2label.items() if is_total_tag(to_tag(l))]
    p_total = probs[:, total_ids].sum(-1).cpu().numpy()

    gold = [to_tag(id2label[int(l)]) for l in labels[keep]]
    pred = [to_tag(id2label[int(p)]) for p in pred_ids[keep]]
    conf = [float(c) for c in confs[keep]]
    ptot = [float(x) for x in p_total[keep]]
    return gold, pred, conf, ptot


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    device = "cuda" if torch.cuda.is_available() else "cpu"

    model = LayoutLMv3ForTokenClassification.from_pretrained(
        MODEL_DIR
    ).to(device).eval()

    _, _, test_ds = get_datasets()
    raw_test = load_invoice_dataset()["test"]

    assert len(raw_test) == len(test_ds), "Test dataset size mismatch"

    id2label = get_id2label()

    all_gold, all_pred, all_conf = [], [], []
    decoder_results = []

    for doc_idx, (ex, raw_ex) in enumerate(zip(test_ds, raw_test)):

        g, p, c, pt = word_level_predictions(
            model, ex, id2label, device
        )

        all_gold.append(g)
        all_pred.append(p)
        all_conf.append(c)

        # Build candidates using original OCR words and model predictions.
        decoder_words = build_decoder_words(raw_ex, p, pt)
        if len(decoder_words) != len(raw_ex["words"]):
            print(
                f"Truncated: {raw_ex.get('file_name', doc_idx)} "
                f"({len(decoder_words)}/{len(raw_ex['words'])} words)"
            )
            
        best, pool = decode_total(decoder_words)

        # Collect ground-truth TOTAL values.
        gold_values = set()

        for word, label in zip(raw_ex["words"], raw_ex["labels"]):
            if id2label[int(label)] != "TOTAL":
                continue

            parsed = parse_amount(str(word))

            if parsed is not None:
                gold_values.add(round(parsed[0], 2))

        if not gold_values:
            continue

        decoder_results.append({
    "document_index": doc_idx,
    "document_id": str(raw_ex.get("file_name", doc_idx)),
    "gold_values": sorted(gold_values),

    "prediction": best["value"] if best else None,

    "top2": [c["value"] for c in pool[:2]],

    "pool_contains_gold": any(
        abs(c["value"] - gold) <= 0.005
        for c in pool
        for gold in gold_values
    ),

    "correct": best is not None and any(
        abs(best["value"] - gold) <= 0.005
        for gold in gold_values
    ),

    # Save the complete candidate pool for error analysis.
    "candidates": [
        {
            "value": c["value"],
            "word": c["word"],
            "probability": c["p"],
            "pred_tag": c["pred"],
            "in_argmax": c["in_argmax"],
            "tier": c["tier"],
            "role": c["role"],
            "label": c["label"],
            "line_text": c["line_text"],
            "bbox": c["bbox"],
        }
        for c in pool
    ],
})
    # Classification report
    report_txt = classification_report(
        all_gold, all_pred, digits=4
    )
    print(report_txt)

    (OUT_DIR / "test_report.txt").write_text(
        report_txt, encoding="utf-8"
    )

    # Confidence metrics
    report_dict = classification_report(
        all_gold, all_pred, output_dict=True
    )

    ent = [
        conf for gs, cs in zip(all_gold, all_conf)
        for g, conf in zip(gs, cs) if g != "O"
    ]

    err = [
        conf for gs, ps, cs in zip(all_gold, all_pred, all_conf)
        for g, p, conf in zip(gs, ps, cs) if g != p
    ]

    summary = {
        "report": report_dict,
        "mean_conf_entity_words": sum(ent) / max(len(ent), 1),
        "mean_conf_on_errors": sum(err) / max(len(err), 1),
        "n_docs": len(all_gold),
    }

    (OUT_DIR / "test_metrics.json").write_text(
        json.dumps(summary, indent=2, default=float),
        encoding="utf-8"
    )

    # TOTAL decoder evaluation
    n = len(decoder_results)

    correct = sum(r["correct"] for r in decoder_results)
    pool_correct = sum(r["pool_contains_gold"] for r in decoder_results)

    print("\nTOTAL DECODER RESULTS")
    print(f"Top-1 accuracy: {correct}/{n} = {correct / max(n, 1):.4f}")
    print(f"Candidate-pool recall: {pool_correct}/{n} = {pool_correct / max(n, 1):.4f}")
    print(f"Skipped documents: {len(test_ds) - n}")

    # Save per-invoice decoder results
    with open(OUT_DIR / "total_decoder_test.jsonl", "w", encoding="utf-8") as f:
        for result in decoder_results:
            f.write(json.dumps(result, default=float) + "\n")






if __name__ == "__main__":
    main()