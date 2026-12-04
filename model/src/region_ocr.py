"""Second-pass OCR on the words the model tagged as COMPANY / ADDRESS.

For each text line of a tagged field we re-read a crop of the ORIGINAL image at higher
zoom, then decide per line whether to trust the re-read. Evaluation on SROIE val showed
that accepting every re-read fixes some real errors (digits, |->I) but also deletes lines
and hallucinates characters, so a re-read line replaces the first-pass line only if:
  - its length is within [min_len_ratio, max_len_ratio] of the first-pass line,
  - it is similar enough to the first pass (a correction, not a rewrite),
  - Tesseract is at least as confident in it as in the first pass (conf_margin).

Reuses total_decoder.build_lines for grouping words into rows and the 0-1000 box
convention from ocr.py. Pillow + pytesseract only.
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

import pytesseract
from PIL import Image, ImageOps
from pytesseract import Output

from src.total_decoder import build_lines


@dataclass(frozen=True)
class RegionConfig:
    scale: float = 2.0            # enlargement of each line crop
    psm: int = 7                  # 7 = one text line
    padding: int = 6              # pixels around the line, original image
    border: int = 10              # white margin added after scaling
    # per-line acceptance rule
    min_len_ratio: float = 0.85   # refined chars / first-pass chars (blocks deleted text)
    max_len_ratio: float = 1.25   # blocks extra words picked up from neighbouring lines
    min_similarity: float = 0.6   # blocks rewrites (SequenceMatcher on upper-cased text)
    conf_margin: float | None = 0.0  # refined conf must be >= first conf + margin; None = ignore


# the old behaviour: take every non-empty re-read
ACCEPT_ALL = dict(min_len_ratio=0.0, max_len_ratio=float("inf"), min_similarity=0.0, conf_margin=None)

REGION_CONFIG: dict[str, RegionConfig] = {
    "company": RegionConfig(),
    "address": RegionConfig(),
}


@dataclass
class LineRead:
    first_text: str
    first_conf: float | None
    refined_text: str
    refined_conf: float | None
    box: list[int]


def _crop_line(image: Image.Image, box: list[int], cfg: RegionConfig) -> Image.Image:
    """box is in 0-1000 coordinates; crop from the original pixels."""
    w, h = image.size
    x0 = max(0, int(box[0] * w / 1000) - cfg.padding)
    y0 = max(0, int(box[1] * h / 1000) - cfg.padding)
    x1 = min(w, int(box[2] * w / 1000) + cfg.padding)
    y1 = min(h, int(box[3] * h / 1000) + cfg.padding)
    return image.crop((x0, y0, x1, y1))


def _prepare(crop: Image.Image, cfg: RegionConfig) -> Image.Image:
    gray = crop.convert("L")
    if cfg.scale != 1.0:
        gray = gray.resize(
            (max(1, int(gray.width * cfg.scale)), max(1, int(gray.height * cfg.scale))),
            Image.Resampling.BICUBIC,
        )
    gray = ImageOps.autocontrast(gray)
    return ImageOps.expand(gray, border=cfg.border, fill=255)


def read_lines(image: Image.Image, words: list[dict], cfg: RegionConfig) -> list[LineRead]:
    """Re-read the given OCR words (dicts with index/text/bbox[/confidence]) line by line.
    The acceptance rule is NOT applied here, so one read can be scored under several rules."""
    if not words:
        return []
    records = [{"index": w["index"], "ocr_word": w["text"], "bbox": w["bbox"],
                "confidence": w.get("confidence")} for w in words]
    out = []
    for line in build_lines(records):  # rows top to bottom, words left to right
        ws = line["words"]
        boxes = [w["bbox"] for w in ws]
        box = [min(b[0] for b in boxes), min(b[1] for b in boxes),
               max(b[2] for b in boxes), max(b[3] for b in boxes)]
        first_text = " ".join(w["ocr_word"] for w in ws)
        confs = [w["confidence"] for w in ws if w.get("confidence") is not None]
        first_conf = sum(confs) / len(confs) if confs else None

        refined_text, refined_conf = "", None
        crop = _crop_line(image, box, cfg)
        if crop.width >= 2 and crop.height >= 2:
            data = pytesseract.image_to_data(
                _prepare(crop, cfg), lang="eng",
                config=f"--oem 3 --psm {cfg.psm}", output_type=Output.DICT)
            toks, cs = [], []
            for t, c in zip(data["text"], data["conf"]):
                t = t.strip()
                try:
                    c = float(c)
                except (TypeError, ValueError):
                    continue
                if t and c >= 0:
                    toks.append(t)
                    cs.append(c)
            refined_text = " ".join(toks)
            refined_conf = sum(cs) / len(cs) if cs else None
        out.append(LineRead(first_text, first_conf, refined_text, refined_conf, box))
    return out


def accept_line(line: LineRead, cfg: RegionConfig) -> bool:
    refined, first = line.refined_text.strip(), line.first_text.strip()
    if not refined:
        return False
    if not first:
        return True
    n_first, n_ref = len(first.replace(" ", "")), len(refined.replace(" ", ""))
    if n_ref < cfg.min_len_ratio * n_first or n_ref > cfg.max_len_ratio * n_first:
        return False
    if SequenceMatcher(None, first.upper(), refined.upper()).ratio() < cfg.min_similarity:
        return False
    if (cfg.conf_margin is not None and line.first_conf is not None
            and line.refined_conf is not None
            and line.refined_conf < line.first_conf + cfg.conf_margin):
        return False
    return True


def assemble(lines: list[LineRead], cfg: RegionConfig, fallback: str) -> tuple[str, int]:
    """Field text with each line replaced by its re-read if accepted.
    Returns (text, number of lines changed); with no change the original `fallback` is returned."""
    parts, changed = [], 0
    for ln in lines:
        if accept_line(ln, cfg) and ln.refined_text != ln.first_text:
            parts.append(ln.refined_text)
            changed += 1
        else:
            parts.append(ln.first_text)
    if changed == 0:
        return fallback, 0
    return " ".join(p for p in parts if p), changed


def refine_field(image: Image.Image, words: list[dict], first_pass: str, cfg: RegionConfig) -> dict:
    lines = read_lines(image, words, cfg)
    text, changed = assemble(lines, cfg, first_pass)
    return {
        "text": text,
        "source": "refined" if changed else "first_pass",
        "first_pass": first_pass,
        "lines_changed": changed,
        "lines_total": len(lines),
    }


def refine_entities(image: Image.Image, entities: dict, spans: dict,
                    config: dict[str, RegionConfig] | None = None):
    """
    entities: output of build_entities; spans: its return_spans=True companion.
    Returns (entities_with_refined_text, details); details has the first-pass text, the final
    text and how many lines were changed, per field.
    """
    out, details = dict(entities), {}
    for field, cfg in (config or REGION_CONFIG).items():
        words = spans.get(field)
        if not words or entities.get(field) is None:
            continue
        res = refine_field(image, words, entities[field], cfg)
        out[field] = res["text"]
        details[field] = res
    return out, details