import os

from PIL import Image
import pytesseract
from pytesseract import Output

DEFAULT_LANG = os.environ.get("OCR_LANG", "eng+fra")

def extract_words(image_path: str, psm: int = 6, scale: float = 2.0,
                  lang: str | None = None) -> list[dict]:

    """
    Extract words and normalized bounding boxes from an invoice.

    Bounding boxes use LayoutLMv3's 0-1000 coordinate system.
    `lang` defaults to DEFAULT_LANG (env var OCR_LANG, "eng" if unset).
    """

    lang = lang or DEFAULT_LANG
    image = Image.open(image_path).convert("RGB")
    #Scaling the image for better detection of words
    if scale != 1.0:
        new_size = (
            int(image.width * scale),
            int(image.height * scale)
        )

        image = image.resize(
            new_size,
            Image.Resampling.BICUBIC #Bicubic interpolation is a method for calculating new pixel values using nearby pixels from the original image.
        )

    width, height = image.size

    data = pytesseract.image_to_data(
        image,
        lang=lang,
        config=f"--oem 3 --psm {psm}",
        output_type=Output.DICT
    )

    words = []

    for i, text in enumerate(data["text"]):
        text = text.strip()

        # Ignore empty OCR results.
        if not text:
            continue

        confidence = float(data["conf"][i])

        # -1 indicates that Tesseract did not provide a word-level confidence.
        if confidence < 0:
            continue

        #Retrieving the boxes of the word
        x = data["left"][i]
        y = data["top"][i]
        w = data["width"][i]
        h = data["height"][i]

        # Convert pixel coordinates to LayoutLMv3 coordinates.
        bbox = [
            int(1000 * x / width),
            int(1000 * y / height),
            int(1000 * (x + w) / width),
            int(1000 * (y + h) / height),
        ]

        # Keep coordinates within the valid range.
        bbox = [max(0, min(1000, v)) for v in bbox]

        words.append({
            "index": len(words),
            "text": text,
            "bbox": bbox,
            "confidence": confidence,
        })

    return words 