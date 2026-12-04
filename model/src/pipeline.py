from PIL import Image

from src.ocr import extract_words
from src.preprocess import load_processor, build_inputs
from src.model import load_model, predict_word_probs
from src.extraction import build_entities
from src.normalize import canonical_entities
from src.region_ocr import refine_entities

EMPTY = {"company": None, "date": None, "address": None, "total": None}


class InvoiceExtractor:
    def __init__(self, model_path="models/best-512",
                 processor_path="models/best-512", device="cpu",
                 refine_regions=False):
        self.processor = load_processor(processor_path)
        self.model = load_model(model_path, device)
        # guarded second OCR pass on the tagged company/address lines (src/region_ocr.py);
        # off by default until the val comparison shows it helps
        self.refine_regions = refine_regions

    def analyze(self, image_path: str):
        """First pass only: OCR + model + entity building.
        Returns (entities, spans); spans are the OCR words behind company/address."""
        #Extracting the words using OCR
        words = extract_words(image_path)
        if not words:
            return dict(EMPTY), {}
        enc, word_ids = build_inputs(image_path, words, self.processor)
        probs = predict_word_probs(self.model, enc, word_ids, len(words))
        return build_entities(words, probs, return_spans=True)

    def refine(self, image_path: str, entities: dict, spans: dict, config=None):
        """Second pass on company/address. config: optional {field: RegionConfig}.
        Returns (entities, details)."""
        with Image.open(image_path) as img:
            return refine_entities(img.convert("RGB"), entities, spans, config)

    def __call__(self, image_path: str, return_details: bool = False, canonical: bool = False):
        """Return the four fields (canonical=True: date as DD/MM/YYYY, total as 2-decimal number).
        With return_details=True return (fields, details) where details describes the second pass."""
        result, spans = self.analyze(image_path)
        details = {}
        if self.refine_regions:
            result, details = self.refine(image_path, result, spans)
        if canonical:
            result = canonical_entities(result)
        return (result, details) if return_details else result