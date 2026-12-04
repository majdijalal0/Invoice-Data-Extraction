from PIL import Image
from transformers import AutoProcessor
import numpy as np
import torch

MAX_LENGTH = 512  #Number of tokens
STRIDE = 128       

def load_processor(path: str):
    #loads the processor we have previously downloaded
    return AutoProcessor.from_pretrained(path, apply_ocr=False)


def build_inputs(image_path: str, words: list[dict], processor):
    image = Image.open(image_path).convert("RGB")
    texts = [w["text"] for w in words]
    boxes = [w["bbox"] for w in words]

    enc = processor(
        image,
        texts,
        boxes=boxes,
        truncation=True,
        padding="max_length",
        max_length=MAX_LENGTH,
        stride=STRIDE,
        return_overflowing_tokens=True,
        return_offsets_mapping=True,
        return_tensors="pt",
    )

    #mapping between the generated tokens and the original words
    word_ids = [enc.word_ids(batch_index=i) for i in range(len(enc["input_ids"]))]
    pv = enc["pixel_values"]
    if isinstance(pv, list):
        enc["pixel_values"] = torch.stack(
            [torch.as_tensor(np.asarray(x)) for x in pv]
        )
    
    #Deleting uneeded keys
    enc.pop("offset_mapping")
    enc.pop("overflow_to_sample_mapping", None)

    return enc, word_ids