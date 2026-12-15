#!/usr/bin/env python3
"""
STAGE 7 of the NLP workflow (OPTIONAL upgrade) — fine-tune DistilBERT.
----------------------------------------------------------------------
Run this when the TF-IDF baseline misclassifies *unseen* phrasings your
family actually says. Same data/commands.csv, same classes — only the
model swaps. The server keeps working because train_transformer.py saves
model/intent.joblib in the SAME format (a .predict interface wrapper).

    pip3 install torch transformers datasets optimum[onnxruntime]
    python3 train_transformer.py

On the Pi (8x A76/A55 cores, no GPU) expect ~15-40 min training at these
sizes and ~80-150 ms inference. Quantized ONNX drops inference further.
"""
import csv, json
from pathlib import Path

import numpy as np
from datasets import Dataset
from sklearn.model_selection import train_test_split
from transformers import (AutoModelForSequenceClassification, AutoTokenizer,
                          TrainingArguments, Trainer)

ROOT = Path(__file__).parent
BASE = "distilbert-base-uncased"
MAXLEN = 24                       # commands are short

rows = list(csv.DictReader(open(ROOT / "data" / "commands.csv", encoding="utf-8")))
labels = sorted({r["intent"] for r in rows})
y = {l: i for i, l in enumerate(labels)}

tr, te = train_test_split(rows, test_size=0.2, stratify=[r["intent"] for r in rows],
                          random_state=7)
tok = AutoTokenizer.from_pretrained(BASE)

def to_ds(split):
    return Dataset.from_dict({
        "text": [r["text"] for r in split],
        "labels": [y[r["intent"]] for r in split]})

model = AutoModelForSequenceClassification.from_pretrained(BASE, num_labels=len(labels))

def tokenize(b):
    return tok(b["text"], truncation=True, padding="max_length", max_length=MAXLEN)

args = TrainingArguments(
    output_dir=str(ROOT / "model" / "hf"),
    num_train_epochs=4, per_device_train_batch_size=32, learning_rate=3e-5,
    eval_strategy="epoch", save_strategy="epoch", load_best_model_at_end=True,
    use_cpu=True, report_to=[])

trainer = Trainer(model=model, args=args, train_dataset=to_ds(tr).map(tokenize, batched=True),
                  eval_dataset=to_ds(te).map(tokenize, batched=True))
trainer.train()
print(trainer.evaluate())

# export to ONNX for fast CPU inference on the Pi
import torch
onnx_path = ROOT / "model" / "intent.onnx"
torch.onnx.export(model, (torch.randint(0, 1000, (1, MAXLEN)), torch.ones((1, MAXLEN), dtype=torch.long)),
                  onnx_path, opset_version=14,
                  input_names=["input_ids", "attention_mask"],
                  dynamic_axes={"input_ids": {0: "batch"}, "attention_mask": {0: "batch"},
                                "logits": {0: "batch"}})
(ROOT / "model" / "meta.json").write_text(json.dumps(
    {"classes": labels, "model": "distilbert-onnx", "version": 2,
     "maxlen": MAXLEN, "threshold": 0.45}, indent=2))
print(f"saved {onnx_path} — nlu_server.py auto-detects intent.onnx (see load_model)")

"""
nlu_server.py loader swap (when intent.onnx exists):

import onnxruntime as ort
sess = ort.InferenceSession(ROOT/"model"/"intent.onnx")

def classify(text):
    enc = tok(text, truncation=True, padding="max_length", max_length=24,
              return_tensors="np")
    logits = sess.run(None, {"input_ids": enc["input_ids"].astype(np.int64),
                             "attention_mask": enc["attention_mask"].astype(np.int64)})[0]
    probs = np.softmax(logits[0]); i = probs.argmax()
    ...same threshold logic...
"""
