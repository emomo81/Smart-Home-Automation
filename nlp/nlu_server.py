#!/usr/bin/env python3
"""
STAGE 4 of the NLP workflow — serve the model over HTTP on the Pi.
-----------------------------------------------------------------
POST /api/v1/nlp-intent   {"text": "turn on the lamp"}
                          -> {"intent":"turn_on","slot":"room light","confidence":0.97,"source":"model"}
POST /teach               {"text": "...", "intent": "turn_on", "slot": "room light"}
                          -> appends to data/corrections.csv (the flywheel: retrain later)
GET  /health              -> model version + classes
GET  /                    -> serves smart-home-sim.html (same origin, no CORS pain)

Run on the Pi:      pip3 install fastapi uvicorn scikit-learn joblib
                    python3 nlu_server.py            # http://<pi-ip>:8000
Retrain after teaching:  python3 train_intent.py && restart the server
"""
import csv, json
import re
from pathlib import Path
from datetime import datetime

import joblib
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel

ROOT = Path(__file__).parent
import sys
for _p in (ROOT, ROOT.parent / "pi"):                 # calendar_store.py: in ../pi on the laptop,
    if (_p / "calendar_store.py").exists():           # next to this file on the Pi (~/Downloads)
        sys.path.insert(0, str(_p)); break
try:
    import calendar_store                             # entity extraction for calendar intents
except ImportError:
    calendar_store = None
CAL_INTENTS = ("calendar_add", "calendar_query", "calendar_delete", "calendar_move")
model = joblib.load(ROOT / "model" / "intent.joblib")
meta  = json.loads((ROOT / "model" / "meta.json").read_text())
THRESHOLD = meta.get("threshold", 0.45)

# slot filling stays rule/gazetteer-based by design: the MODEL classifies the
# intent; the device vocabulary (longest-match) fills the slot. Upgrading to a
# real NER tagger later only touches this function.
DEVICES  = {k: sorted(v + [k], key=len, reverse=True) for k, v in meta["devices"].items()}
COLORS   = meta["colors"]
RGB_REF_RE = re.compile(r"\b(?:rgb|led|mood\s*light|ambient)\b", re.I)
RESPONSES = {   # stage 8 lives with the server so sim + Pi share the same words
    "turn_on":        "{slot} is on.",
    "turn_off":       "{slot} is off.",
    "device_status":  "The {slot} is currently {state}.",
    "presence_query": "{presence}",
    "weather_query":  "It is {temp} degrees with {hum} percent humidity.",
    "status_query":   "{status}",
    "mood_color":     "Mood light set to {color}.",
    "calendar_add":   "Added {title} to your calendar.",
    "calendar_query": "{calendar}",
    "calendar_delete": "Cancelled {title}.",
    "calendar_move":  "Moved {title}.",
    "help_query":     "I can switch the room light, room fan, room tv, room chime and mood light; I can answer 'is anyone in the room?' and 'what is the temperature?'.",
    "unknown":        "I did not understand that. Say 'help' to hear what I can do.",
}

app = FastAPI(title="smart-home-nlu", version=str(meta.get("version", 1)))
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class Cmd(BaseModel):
    text: str

class Teach(BaseModel):
    text: str
    intent: str
    slot: str = ""

def classify(text: str):
    probs = model.predict_proba([text])[0]
    i = probs.argmax()
    intent, conf = model.classes_[i], float(probs[i])
    if conf < THRESHOLD:
        return "unknown", conf, "threshold"          # refuse instead of guessing
    return intent, conf, "model"

def fill_slot(text: str) -> str:
    t = text.lower()
    if any(a in t for a in ("everything", "all the lights", "whole house", "all devices")):
        return "__ALL__"
    best = ("", "")                       # (device, matched phrase)
    for name, phrases in DEVICES.items():
        for p in phrases:
            if p in t and len(p) > len(best[1]):   # longest phrase wins: "mood light" beats "light"
                best = (name, p)
    return best[0]

def pick_color(text: str):
    t = text.lower()
    return next((c for c in COLORS if c in t), None)

@app.post("/api/v1/nlp-intent")
def nlp_intent(cmd: Cmd):
    text = cmd.text.strip()
    intent, conf, source = classify(text)
    color = pick_color(text)
    colored_light = color and re.search(r"\blight\b", text, re.I)
    if intent == "turn_on" and colored_light:
        intent = "mood_color"
        source = "rule"
    if calendar_store and intent in ("unknown",) + CAL_INTENTS:
        rule = calendar_store.rule_intent(text)       # rules arbitrate add/query/delete/move
        if rule and rule != intent:
            intent, source = rule, "rule"
    entities = {}
    if calendar_store and intent in CAL_INTENTS:
        entities = calendar_store.entities(intent, text)
    slot = fill_slot(text) if intent not in ("unknown", "help_query", "status_query",
                                             "presence_query", "weather_query") + CAL_INTENTS else ""
    if intent in ("turn_on", "turn_off") and (
            RGB_REF_RE.search(text) or (intent == "turn_off" and colored_light)):
        slot = "mood light"
        source = "rule"
    if intent == "mood_color":
        slot = "mood light"
    return JSONResponse({"text": text, "intent": intent, "slot": slot,
                         "color": color, "entities": entities, "confidence": round(conf, 3),
                         "source": source, "version": meta.get("version", 1)})

@app.post("/teach")
def teach(row: Teach):
    """The flywheel: every correction becomes a future training row."""
    f = ROOT / "data" / "corrections.csv"
    new = not f.exists()
    with open(f, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new: w.writerow(["text", "intent", "slot", "when"])
        w.writerow([row.text, row.intent, row.slot, datetime.now().isoformat(timespec="seconds")])
    return {"ok": True, "rows_in_corrections": sum(1 for _ in open(f)) - 1}

@app.get("/health")
def health():
    return {"status": "ok", "version": meta.get("version", 1),
            "classes": meta["classes"], "threshold": THRESHOLD}

@app.get("/")
def index():
    p = ROOT.parent / "smart-home-sim.html"
    return FileResponse(p) if p.exists() else JSONResponse({"hint": "put smart-home-sim.html next to ../nlp/"})

# ---- run:  uvicorn nlu_server:app --host 0.0.0.0 --port 8000 ---------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
