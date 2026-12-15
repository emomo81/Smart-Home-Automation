# NLP Workflow — from voice to action on the Orange Pi 4 Pro

*Companion to `breadboard-build-guide.html` (wiring) and `smart-home-sim.html` (web test bench). This file is the plan for the NLP side: how the model gets built, where data comes from, and how it keeps improving.*

---

## 0. The full pipeline, end to end

```
 you speak                device hears                 text                    meaning                     action                  answer
┌────────┐   ┌──────────────────────┐   ┌──────────┐   ┌─────────────────────┐   ┌──────────────┐   ┌───────────────────┐   ┌────────────────┐
│  🎤    │──▶│ 1 CAPTURE            │──▶│ 2 STT    │──▶│ 3 NORMALIZE         │──▶│ 4 NLU MODEL  │──▶│ 6 POLICY + 7 ACT  │──▶│ 8 TTS          │
│        │   │ XIAO mic / browser   │   │ STT      │   │ lowercase, strip    │   │ 5 SLOT       │   │ devices.json +    │   │ piper → PAM8403│
│        │   │ (web sim: browser)   │   │ (web:    │   │ filler, punctuation │   │ intent+slot  │   │ GPIO / GPIO sim   │   │ or browser     │
│        │   │                      │   │ Chrome)  │   │                     │   │ + confidence │   │                   │   │ speechSynthesis│
└────────┘   └──────────────────────┘   └──────────┘   └─────────────────────┘   └──────────────┘   └───────────────────┘   └────────────────┘
                                                     web now: all in JS  │        Python on the Pi:            │  web now: simulated
                                                                         │  nlu_server.py (FastAPI)            │  Pi later: real GPIO
                                                                         └──────────────────────────────────────┘
```

**The key architectural decision:** stages 1–3 and 6–8 are (mostly) identical between web and Pi. The NLU model lives behind one HTTP endpoint — `POST /api/v1/nlp-intent {"text": ...}` → `{"intent","slot","confidence"}` — so the browser sim, the Pi voice loop, and even a future cloud engine all speak the same JSON contract.

---

## 1. Build order (what you run, in sequence)

| # | Step | Command | What it produces |
|---|------|---------|------------------|
| 1 | Generate dataset | `python3 nlp/train_intent.py` (part 1) | `nlp/data/commands.csv` (~1,700 rows: templates × devices × noise + idioms) |
| 2 | Train + evaluate baseline | `python3 nlp/train_intent.py` (part 2) | `nlp/model/intent.joblib` + `meta.json` — **97.1% held-out accuracy** (measured in this workspace) |
| 3 | Serve it | `python3 nlp/nlu_server.py` | FastAPI on port 8000: `/api/v1/nlp-intent`, `/teach`, `/health`, and it hosts the web sim at `/` |
| 4 | Connect the sim | paste `http://<pi-ip>:8000` into the sim's *model server* box | every command now goes through the real model; rules stay as offline fallback |
| 5 | Teach the flywheel | 👎 button in the sim → `POST /teach` | `nlp/data/corrections.csv` grows with real utterances |
| 6 | Retrain periodically | `python3 nlp/train_intent.py` again | corrections are merged automatically; bump version in `meta.json` |
| 7 | (Later) upgrade to transformer | `python3 nlp/train_transformer.py` | DistilBERT → ONNX, same envelope, better generalization |

---

## 2. Where the data comes from

**Layer 1 — your own generated corpus (the backbone).** `train_intent.py` builds it deterministically: ~20 template frames per intent × every device name/alias × noise injections (filler words, contractions, casing, punctuation) + ~25 hand-written idiomatic rows ("kill the lights", "bedtime", "it's dark in here"). It matches *your* devices because you wrote the vocabulary.

**Layer 2 — idioms and indirect speech.** The most error-prone cases are people *not* using the imperative ("I'm melting in here" → fan on). Hand-write these as you discover them; each becomes a permanent row.

**Layer 3 — public corpora (optional diversity).**
- **CLINC150** (`huggingface.co/datasets/clinc_oos`) — its huge out-of-scope pool maps directly onto your `unknown` class: teaches the model to *refuse* junk instead of hallucinating an action. Script: `nlp/download_external.py`.
- **Amazon MASSIVE** (`AmazonScience/massive`) — 1M+ *real* assistant utterances across 60+ locales; mine the en-US smart-home-style rows (verify label ids on the dataset card before use).
- **Snips NLU benchmark** (`github.com/snipsco/nlu-benchmark`) — classic intent+slot corpus; GetWeather rows fit `weather_query`.

**Layer 4 — the flywheel (this is why it never goes stale).** Every command the sim sends is logged with its confidence. Low confidence or a 👎 correction → `POST /teach` appends `{text, intent, slot, when}` to `data/corrections.csv` → next `train_intent.py` run merges it (verified working in this workspace: "+1 taught corrections merged"). Collect real utterances from your family on the Pi the same way; retrain monthly. This converts daily use into training data.

**Rule of thumb for scale:** ~200–400 rows per intent is plenty for a 9-class TF-IDF model; you already exceed that for the main classes. The marginal win comes from *variety* (idioms, typos, real speech), not raw volume.

---

## 3. The confidence threshold — refusing instead of guessing

The model outputs probabilities. Anything below **0.45** is returned as `intent: "unknown"` (`source: "threshold"`). Measured behavior on junk the model never saw:

| input | predicted | confidence | result |
|-------|-----------|-----------|--------|
| `would you mind putting the bulb on` | turn_on | 0.74 | ✅ acts |
| `good night` | turn_off | 0.69 | ✅ acts (all off) |
| `zzz qwerty` | turn_off | 0.24 | 🛡️ refused |
| `teach me nothing` | turn_off | 0.40 | 🛡️ refused |

That refusal path is what makes the assistant feel smart instead of broken: it asks "say help to hear what I can do" rather than flicking a random relay.

---

## 4. Intent model vs slot filling — the split

- **Intent** (what kind of action?) → **the model** (TF-IDF+LogReg now, DistilBERT later).
- **Slot** (which device? which color?) → **gazetteer matching** against `devices.json` vocabulary, *global longest phrase wins* (so "mood light" beats "light" — this was a real bug we fixed; see git of `nlu_server.py:fill_slot`).

Why not an NER model for slots too? Your device vocabulary is 5 devices × ~5 aliases — a fixed list you control. Gazetteer matching is exact, debuggable, and never invents a device. Swap in a NER tagger only when devices become free-text ("the lamp near the window").

---

## 5. Serving on the Pi + the voice loop

```
# on the Pi, one time:
pip3 install fastapi uvicorn scikit-learn joblib piper-tts

# every boot (or a systemd unit):
python3 nlp/nlu_server.py &                 # model API + hosts the sim UI
arecord -D plughw:2,0 -f S16_LE -r16000 cmd.wav   # XIAO mic capture (check arecord -l)
# STT options on-device (pick one):
#   vosk small-en  (~40 MB, fastest, no cloud)     pip3 install vosk
#   whisper.cpp tiny/base (better accuracy, slower)
# then POST cmd-text to http://localhost:8000/api/v1/nlp-intent
# act on the response via devices.json → periphery.GPIO (stage 7 of the sim)
echo "Room light is on." | piper --model en_US-amy-medium --output_file out.wav && aplay out.wav
```

The sim's *model server* box accepts the Pi's LAN address, so your laptop's browser and the Pi share one model. When you reach the cloud milestone, the identical envelope is what you deploy on EC2/Vercel+Supabase at `/api/v1/nlp-intent` — local and remote engines are hot-swappable because the contract never changed.

---

## 6. Upgrade path — transformer fine-tune (when needed)

Symptoms you've outgrown TF-IDF: unseen slang misclassified, more intents added (timers, scenes, multi-device commands), or multilingual Kinyarwanda/English mixing. Then:

1. `python3 nlp/train_transformer.py` — fine-tunes `distilbert-base-uncased` on the same `commands.csv`, exports `model/intent.onnx`.
2. `nlu_server.py` swaps its `classify()` to the ONNX session (snippet at the bottom of `train_transformer.py`) — endpoint unchanged.
3. On the A733's 8 cores expect ~15–40 min training and ~80–150 ms inference; quantize the ONNX (`onnxruntime.quantization.quantize_dynamic`) to shrink it ~4×.

Do **not** start here. The baseline you have is a 2-second-train, 0-dependency model at 97%; upgrade only when real-world corrections show a pattern the linear model can't fit.

---

## 7. File map

```
nlp/
├── train_intent.py        STAGE 1+2 — dataset gen + TF-IDF/LogReg training + eval
├── nlu_server.py          STAGE 4   — FastAPI: /api/v1/nlp-intent · /teach · /health · hosts sim
├── train_transformer.py   STAGE 7   — optional DistilBERT → ONNX upgrade (same interface)
├── download_external.py   STAGE 1b  — CLINC150 download (verified direct GitHub route) + OOS→unknown csv
├── build_model.ipynb      MODEL-BUILDING notebook (executed): train/eval + the A/B dataset experiment
├── nlp_workflow.ipynb     end-to-end overview notebook (dataset → serve → flywheel)
├── NLP-WORKFLOW.md        this file
├── data/
│   ├── commands.csv       2,912 rows (generated + idioms + corrections + external)
│   ├── corrections.csv    your taught rows — grows forever, merged on retrain
│   ├── external_clinc_oos.csv        1,200 CLINC150 out-of-scope rows → unknown class
│   └── external/clinc150_full.json   2.38 MB full backup (22,500 in-scope + 1,200 OOS)
└── model/
    ├── intent.joblib      trained pipeline (vectorizer + classifier in one)
    └── meta.json          classes, devices, colors, threshold, version
```

## 8. The loop, in one picture

```
        ┌──────────── retrain (train_intent.py, merges corrections) ────────────┐
        ▼                                                                       │
   [dataset] ──train──▶ [model.joblib] ──load──▶ [nlu_server :8000] ──▶ sim/Pi voice loop
        ▲                                              │                          │
        └── data/commands.csv ◀── templates+idioms     └── low confidence / 👎 ──▶ data/corrections.csv
```

Use it daily, teach it when it's wrong, retrain monthly — the assistant that answers "is anyone in the room?" gets a little smarter every time it fails.
