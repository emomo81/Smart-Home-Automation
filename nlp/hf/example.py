#!/usr/bin/env python3
"""Download the Momo intent model from Hugging Face and classify a few sentences.

pip install "scikit-learn>=1.9,<1.10" joblib huggingface_hub
python3 example.py "turn on the lamp" "what's on my calendar"
"""
import json
import sys

import joblib
from huggingface_hub import hf_hub_download

REPO = "emocodex/momo-smart-home-intent"

model = joblib.load(hf_hub_download(REPO, "intent.joblib"))
meta = json.load(open(hf_hub_download(REPO, "meta.json")))


def classify(text: str):
    probs = model.predict_proba([text])[0]
    i = probs.argmax()
    intent, conf = model.classes_[i], float(probs[i])
    if conf < meta["threshold"]:
        return "unknown", conf
    return intent, conf


if __name__ == "__main__":
    sentences = sys.argv[1:] or [
        "turn on the lamp",
        "it is dark in here",
        "make the mood light blue",
        "is anyone in the room",
        "remind me to call mum tomorrow at 5",
        "tell me a joke",
    ]
    for s in sentences:
        intent, conf = classify(s)
        print(f"{s!r:45} -> {intent:15} {conf:.2f}")
