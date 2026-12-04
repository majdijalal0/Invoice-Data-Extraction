import torch
from transformers import AutoConfig, AutoModelForTokenClassification
import yaml

with open("configs/fields.yaml") as f:
    _id2label = yaml.safe_load(f)["id2label"]

LABELS = [_id2label[i] for i in sorted(_id2label)]



def load_model(path: str = "models/best-512", device: str = "cpu"):
    config = AutoConfig.from_pretrained(
        path,
        num_labels=len(LABELS),
        id2label=dict(enumerate(LABELS)),
        label2id={l: i for i, l in enumerate(LABELS)},
    )
    # Config comes from the base model; weights come from model.safetensors
    model = AutoModelForTokenClassification.from_pretrained(path, config=config)
    return model.to(device).eval()


@torch.no_grad() #Don't calucate gradient, the model is already trained
def predict_word_probs(model, enc, word_ids, n_words: int):
    """Return a (n_words, num_labels) tensor: class probabilities per OCR word (first sub-token)."""
    device = next(model.parameters()).device #cpu or cuda
    inputs = {k: v.to(device) for k, v in enc.items()}
    probs = model(**inputs).logits.softmax(-1).cpu()   # (windows, 512, num_labels)

    best = [None] * n_words
    for w_idx, ids in enumerate(word_ids): #word_ids = [None, 0, 1, 1, 2, None] , w_idx -> the current window
        seen = set() #Only keep the first occurence in the sequence
        for t, wid in enumerate(ids): #loop on the tokens of this window
            if wid is None or wid in seen: #if the token is None we ignore it, if its already seen we ignore it, we only keep the first of the sequence
                continue
            seen.add(wid)
            p = probs[w_idx, t] #retrieve the probabilities calculate by our model for the window w_idx for the token at the position t in that window
            # a word in two overlapping windows keeps the more confident prediction
            if best[wid] is None or p.max().item() > best[wid].max().item(): #a word can appear in more than a window, we should then keep the prediction with highest probability
                best[wid] = p

    o_vec = torch.zeros(len(LABELS)) 
    o_vec[LABELS.index("O")] = 1.0                      #words lost to truncation default to O, we assign them this vector of probability [0,0,0,0,1]
    return torch.stack([b if b is not None else o_vec for b in best]) #we return the vector of probability in best if its note none otherwise [0,0,0,0,1]


def predict_words(model, enc, word_ids, n_words: int):
    probs = predict_word_probs(model, enc, word_ids, n_words)
    scores, ids = probs.max(-1) #retrive the best score and the id representing the label for each vector of probabilities
    return [(LABELS[i], s) for i, s in zip(ids.tolist(), scores.tolist())] 