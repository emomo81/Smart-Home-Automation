---
language:
  - en
license: mit
library_name: sklearn
pipeline_tag: text-classification
tags:
  - intent-classification
  - smart-home
  - voice-assistant
  - tfidf
  - logistic-regression
  - edge
  - orange-pi
datasets:
  - clinc_oos
metrics:
  - accuracy
  - f1
model-index:
  - name: momo-smart-home-intent
    results:
      - task:
          type: text-classification
          name: Intent classification
        metrics:
          - type: accuracy
            value: 0.966
            name: Held-out accuracy (20% stratified split)
          - type: f1
            value: 0.964
            name: Weighted F1
---

# Momo Smart-Home Intent Classifier

A small, fast **intent classifier** for **Momo**, a voice-controlled smart-home and calendar
assistant that runs entirely on an **Orange Pi 4 Pro** single-board computer.

It turns one sentence, typed or transcribed by Whisper, into one of **13 intents**:
switching devices, setting an RGB mood light, asking about sensors and room presence, and
managing a calendar. It also has an `unknown` class, so the assistant refuses to act when it
isn't sure.

- **Architecture:** TF-IDF (word 1–2 grams, sublinear TF) → Logistic Regression (`C=8`, balanced class weights), one scikit-learn `Pipeline`.
- **Size:** ~1 MB. Inference takes milliseconds on a CPU. No GPU, no PyTorch.
- **Held-out accuracy:** **96.6 %** (786 test sentences).
- **Project code:** [github.com/emomo81/Smart-Home-Automation](https://github.com/emomo81/Smart-Home-Automation)

## Intents

| Intent | Example |
|---|---|
| `turn_on` | "turn on the lamp", "it is dark in here" |
| `turn_off` | "kill the lights", "good night" |
| `mood_color` | "make the mood light blue" |
| `device_status` | "is the fan still on?" |
| `status_query` | "status report" |
| `presence_query` | "is anyone in the room?" |
| `weather_query` | "how hot is it in here?" |
| `help_query` | "what can you do?" |
| `calendar_add` | "remind me to call mum tomorrow at 5" |
| `calendar_query` | "what's on my calendar today?" |
| `calendar_delete` | "cancel the haircut" |
| `calendar_move` | "move gym to friday" |
| `unknown` | "tell me a joke", "zzz qwerty" |

The model predicts the **intent** only. The **device slot** (light / fan / tv / chime / mood
light), colour and calendar entities (title, date, time) come from rules and a gazetteer in
the project code, using the vocabulary stored in `meta.json`.

## Files

| File | What it is |
|---|---|
| `intent.joblib` | The trained scikit-learn pipeline (vectorizer + classifier) |
| `meta.json` | Class list, device aliases, colours, confidence threshold (`0.45`), version |
| `example.py` | Minimal download-and-predict script |
| `train_intent.py` | The script that generates the dataset and trains this model |
| `commands.csv` | The full training dataset (3,930 rows: `text,intent,slot`) |

## How to use

```bash
pip install "scikit-learn>=1.9,<1.10" joblib huggingface_hub
```

```python
import json, joblib
from huggingface_hub import hf_hub_download

repo = "emocodex/momo-smart-home-intent"
model = joblib.load(hf_hub_download(repo, "intent.joblib"))
meta = json.load(open(hf_hub_download(repo, "meta.json")))

def classify(text: str):
    probs = model.predict_proba([text])[0]
    i = probs.argmax()
    intent, conf = model.classes_[i], float(probs[i])
    if conf < meta["threshold"]:          # refuse instead of guessing
        return "unknown", conf
    return intent, conf

print(classify("turn on the lamp"))           # ('turn_on', 0.93)
print(classify("add dentist tomorrow at 3"))  # ('calendar_add', 0.95)
print(classify("tell me a joke"))             # ('unknown', 0.93)
```

> ⚠️ `joblib` files are Python pickles: loading one can run code. Only load files from a source
> you trust. The model was saved with **scikit-learn 1.9.1**. Use the same minor version to
> avoid version warnings or load errors.

## Training data

3,930 English sentences, built by `train_intent.py`:

1. **Templates × vocabulary:** about 10–17 phrasings per intent × every device alias × colours ×
   calendar events and times.
2. **Noise injection:** filler words ("hey assistant", "please"), contractions, casing and
   punctuation.
3. **Idioms:** hand-written indirect speech such as "I am melting in here" → fan on, or
   "bedtime" → everything off.
4. **[CLINC150](https://huggingface.co/datasets/clinc_oos) out-of-scope sentences**
   (~1,200), labelled `unknown`. They teach the model to refuse unrelated requests.
   Calendar-like CLINC rows are removed so they don't clash with the calendar intents.
5. **User corrections** collected at runtime through the server's `/teach` endpoint.

Class balance: `unknown` 1,224 · `turn_off` 455 · `mood_color` 453 · `calendar_add` 446 ·
`turn_on` 442 · `device_status` 260 · `calendar_move` 240 · `calendar_delete` 182 ·
`calendar_query` 169 · `presence_query` 19 · `weather_query` 18 · `status_query` 12 ·
`help_query` 10.

## Evaluation

80/20 stratified split (`random_state=7`), 786 test sentences.

| Intent | Precision | Recall | F1 | Test n |
|---|---|---|---|---|
| calendar_add | 0.967 | 0.989 | 0.978 | 89 |
| calendar_delete | 0.972 | 0.972 | 0.972 | 36 |
| calendar_move | 1.000 | 1.000 | 1.000 | 48 |
| calendar_query | 0.971 | 1.000 | 0.986 | 34 |
| device_status | 0.912 | 1.000 | 0.954 | 52 |
| mood_color | 0.978 | 0.989 | 0.984 | 91 |
| turn_off | 0.967 | 0.967 | 0.967 | 91 |
| turn_on | 0.967 | 0.989 | 0.978 | 88 |
| unknown | 0.975 | 0.939 | 0.956 | 245 |
| presence_query | 0.750 | 0.750 | 0.750 | 4 |
| weather_query | 0.800 | 1.000 | 0.889 | 4 |
| help_query | 0.000 | 0.000 | 0.000 | 2 |
| status_query | 0.000 | 0.000 | 0.000 | 2 |
| **accuracy** | | | **0.966** | 786 |
| macro avg | 0.789 | 0.815 | 0.801 | |
| weighted avg | 0.963 | 0.966 | 0.964 | |

The four small classes (`presence`, `weather`, `help`, `status`) have only 2–4 test sentences
each, so their scores are noisy. The two zero rows are 4 misclassified sentences in total.
The macro average is pulled down by these classes. They need more training phrasings.

## Limitations

- **English only.** It was trained on short commands for one room with five devices. It won't
  know new devices without retraining (the slot gazetteer in `meta.json` must be updated too).
- **Bag-of-words.** It doesn't understand word order or negation ("don't turn on the light"
  can look like `turn_on`).
- **Mostly synthetic data.** Real speech, especially Whisper transcription errors, can differ
  from the templates. The `/teach` flywheel exists to close that gap.
- The scores above come from a split of the same generated distribution. They are likely
  higher than accuracy on real users.

## Retraining

```bash
git clone https://github.com/emomo81/Smart-Home-Automation
cd Smart-Home-Automation/nlp
python3 train_intent.py      # writes data/commands.csv, model/intent.joblib, model/meta.json
```

## Citation

```bibtex
@misc{momo_intent_2026,
  title  = {Momo Smart-Home Intent Classifier},
  author = {emomo81},
  year   = {2026},
  url    = {https://huggingface.co/emocodex/momo-smart-home-intent}
}
```

CLINC150: Larson et al., *An Evaluation Dataset for Intent Classification and Out-of-Scope
Prediction*, EMNLP 2019 (CC BY 3.0).
