#!/usr/bin/env python3
"""
STAGE 1 + 2 of the NLP workflow — dataset generation and baseline model.
------------------------------------------------------------------------
Builds a starter dataset of smart-home commands (templates x vocabulary x
noise), trains a TF-IDF + LogisticRegression intent classifier, evaluates it,
and saves model + metadata for the FastAPI server (nlu_server.py).

Run:      python3 train_intent.py
Outputs:  data/commands.csv  ·  model/intent.joblib  ·  model/meta.json

This is the BASELINE. The upgrade path (DistilBERT fine-tune -> ONNX) lives in
train_transformer.py and uses the SAME csv — swap it in when you outgrow this.
"""
import csv, json, random, re, sys
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score, confusion_matrix
import joblib

ROOT = Path(__file__).parent
random.seed(7)

# ---------------------------------------------------------------- vocabulary
# Must stay in sync with DEVICES in smart-home-sim.html and devices.json (guide 6d)
DEVICES = {
    "room light":  ["room light", "light", "lights", "lamp", "bulb", "ceiling light"],
    "room fan":    ["room fan", "fan", "ceiling fan", "cooling fan"],
    "room tv":     ["room tv", "tv", "screen", "display", "oled"],
    "room chime":  ["room chime", "chime", "buzzer", "bell", "doorbell"],
    "mood light":  ["mood light", "moodlight", "mood", "rgb", "ambient light", "ambient"],
}
COLORS = ["red", "green", "blue", "warm", "white", "orange", "pink"]
ALL_ALIAS = ["everything", "all the lights", "all devices", "the whole house", "everything in the house"]

# ---------------------------------------------------------------- templates
# {d} = device phrase, {c} = color. Each intent also gets hand-written
# "idiomatic" rows — the way people actually talk (contractions, indirect).
T_ON = ["turn on {d}", "turn the {d} on", "switch on {d}", "switch the {d} on",
        "please turn on {d}", "can you turn on {d}", "open {d}", "start {d}",
        "put the {d} on", "light up {d}", "activate {d}", "give me some light {d}",
        "{d} on please", "i want {d} on", "hey turn on {d}", "power on {d}"]
T_OFF = ["turn off {d}", "turn the {d} off", "switch off {d}", "shut off {d}",
         "please turn off {d}", "can you turn off {d}", "stop {d}", "kill {d}",
         "put the {d} off", "close {d}", "deactivate {d}", "{d} off please",
         "i want {d} off", "hey turn off {d}", "power down {d}", "shut down {d}"]
T_STATUS_DEV = ["is {d} on", "is the {d} on", "is {d} off", "is {d} still on",
                "did i leave {d} on", "is {d} running", "state of {d}",
                "check {d}", "how is {d} set", "what about {d}"]
T_PRESENCE = ["is anyone in the room", "is anyone in here", "anybody in the room",
              "is someone there", "anyone home", "is the room occupied",
              "is there a person in the room", "is someone in the living room",
              "do you detect anyone", "anybody home", "is anyone present",
              "check for people", "how many people are in the room",
              "is the room empty", "someone here?"]
T_WEATHER = ["what is the temperature", "how hot is it in here", "how cold is it",
             "what is the weather", "temperature please", "what is the humidity",
             "how humid is it", "is it hot in here", "is it cold in here",
             "tell me the room temperature", "room weather", "how many degrees is it",
             "what does the thermostat say", "temperature and humidity"]
T_STATUS_ALL = ["status", "status report", "give me a status", "what is on right now",
                "what is running", "everything status", "system status",
                "what state is the house in", "overview please", "report",
                "summary of devices", "what did i leave on"]
T_MOOD = ["make {d} {c}", "make the {d} {c}", "set {d} to {c}", "set the {d} to {c}",
          "paint {d} {c}", "change {d} to {c}", "i want {d} {c}",
          "can {d} be {c}", "give me {c} {d}", "{c} please on {d}"]
T_MOOD_OFF = ["turn off {d}", "kill the {d}", "no more {d}", "stop the {d}"]
T_HELP = ["help", "what can you do", "what do you know", "who are you",
          "what devices do you control", "list your skills", "what are you able to do",
          "commands", "how do i use you", "options"]
T_UNKNOWN = ["what is the capital of france", "tell me a joke", "what time is it",
             "how do i cook rice", "play some music", "what is my name",
             "order me a pizza", "translate good morning to french",
             "who won the match yesterday", "define entropy", "sing a song",
             "what year is it", "calculate 23 times 4", "write me a poem",
             "where is my phone", "what is a prime number", "weather in london tomorrow",
             "book a table for two", "how much is a dollar in rwf",
             "tell me about dinosaurs", "what is the speed of light"]

# idiomatic / indirect phrasings — these are what make the model generalize
IDIOMATIC = [
    ("it is dark in here", "turn_on", "room light"),
    ("i can not see anything", "turn_on", "room light"),
    ("lights please", "turn_on", "room light"),
    ("i am melting in here", "turn_on", "room fan"),
    ("it is getting stuffy", "turn_on", "room fan"),
    ("some air please", "turn_on", "room fan"),
    ("entertain me with colors", "mood_color", "mood light"),
    ("time to relax", "mood_color", "mood light"),
    ("that screen is useless", "turn_off", "room tv"),
    ("no more noise", "turn_off", "room chime"),
    ("that bell is annoying", "turn_off", "room chime"),
    ("stop ringing", "turn_off", "room chime"),
    ("kill the lights", "turn_off", "room light"),
    ("lights out", "turn_off", "room light"),
    ("bedtime", "turn_off", "__ALL__"),
    ("good night", "turn_off", "__ALL__"),
    ("i am leaving", "turn_off", "__ALL__"),
    ("movie time", "turn_off", "__ALL__"),
    ("anyone sneaking around", "presence_query", ""),
    ("do we have visitors", "presence_query", ""),
    ("am i alone", "presence_query", ""),
    ("is it sauna in here", "weather_query", ""),
    ("freezing in here", "weather_query", ""),
    ("am i being watched", "unknown", ""),
    ("do i look fat", "unknown", ""),
    ("set an alarm for 7", "unknown", ""),
    ("don't let me forget the meeting", "calendar_add", ""),
    ("i have a dentist appointment tomorrow", "calendar_add", ""),
    ("am i free tomorrow", "calendar_query", ""),
    ("am i busy today", "calendar_query", ""),
    ("what's coming up", "calendar_query", ""),
    ("undo that event", "calendar_delete", ""),
    ("i can't make it to the meeting, cancel it", "calendar_delete", ""),
]

# ---------------------------------------------------------------- calendar
# {e} = event title, {w} = when. Titles/when are ENTITIES extracted later by
# pi/calendar_store.py; the model only learns the intent frame around them.
CAL_EVENTS = ["dentist appointment", "meeting with sarah", "team standup", "call mum",
              "football practice", "doctor visit", "project deadline", "lunch with john",
              "take my medicine", "pay the electricity bill", "study session", "haircut",
              "dinner with dad", "physics exam", "church service", "gym", "pick up the kids"]
CAL_WHEN = ["tomorrow at 3 pm", "today at 6", "on friday", "next monday at 9 30",
            "on december 20th", "tonight", "in 30 minutes", "this weekend",
            "on the 15th at 4", "tomorrow morning", ""]
T_CAL_ADD = ["add {e} {w}", "add {e} to my calendar {w}", "put {e} on my calendar {w}",
             "schedule {e} {w}", "schedule a {e} {w}", "book {e} {w}",
             "remind me to {e} {w}", "remind me about {e} {w}", "create an event {e} {w}",
             "new event {e} {w}", "add a reminder {e} {w}", "set up {e} {w}",
             "please add {e} {w} to the calendar", "plan {e} {w}", "note down {e} {w}",
             "can you schedule {e} {w}", "make an appointment for {e} {w}"]
T_CAL_QUERY = ["what's on my calendar", "what is on my calendar {w}", "what do i have {w}",
               "read my calendar", "read me my schedule", "what's my schedule {w}",
               "what's on the agenda {w}", "do i have any meetings {w}",
               "any appointments {w}", "what's next on my calendar", "what is next",
               "when is my {e}", "show my events {w}", "what's planned {w}",
               "do i have anything {w}", "check my calendar {w}", "my agenda for {w}"]
T_CAL_DELETE = ["cancel {e}", "cancel my {e} {w}", "delete {e} from my calendar",
                "remove {e} from the calendar", "drop the {e}", "erase {e}",
                "clear my calendar {w}", "clear my schedule", "delete the event {e}",
                "cancel the appointment {w}", "remove my {e} {w}", "delete everything {w}"]
T_CAL_MOVE = ["move {e} to {w}", "reschedule {e} to {w}", "push {e} to {w}",
              "postpone {e} to {w}", "move my {e} to {w}", "change {e} to {w}",
              "shift the {e} to {w}", "can you reschedule {e} to {w}",
              "bring forward {e} to {w}", "move the {e} {w}"]

CAL_CLASH = re.compile(r"\b(calendar|remind|schedul|appointment|agenda|meeting)", re.I)

FILLERS = ["please", "can you", "could you", "would you", "hey assistant",
           "hi assistant", "okay assistant", "now", "right now", "for me"]
DEVICE_PHRASES = {}
for name, al in DEVICES.items():
    DEVICE_PHRASES[name] = al + ([name] if name not in al else [])

def noise(s: str, rng) -> str:
    """Randomly inject realism: filler words, case, punctuation, contractions."""
    r = rng.random()
    if r < 0.30:
        f = rng.choice(FILLERS)
        s = f + " " + s if rng.random() < 0.6 else s + " " + f
    if r > 0.75:
        s = s.replace("what is", "what's").replace("is it", "isn't it" if rng.random() < .3 else "is it")
    if r > 0.55:
        s = s.capitalize()
    if rng.random() < 0.25:
        s += rng.choice([".", "!", "?", ""])
    return s

def build_rows():
    rng = random.Random(7)
    rows = []                                    # (text, intent, slot)

    def emit(templates, intent, slot_vocab, rep=1):
        for t in templates:
            if "{d}" in t and "{c}" in t:        # mood_color: device x color
                for name, phrases in slot_vocab.items():
                    for c in COLORS:
                        for p in phrases[:3]:
                            for _ in range(rep):
                                rows.append((noise(t.format(d=p, c=c), rng), intent, name))
            elif "{d}" in t:
                for name, phrases in slot_vocab.items():
                    for p in phrases:
                        for _ in range(rep):
                            rows.append((noise(t.format(d=p), rng), intent, name))
            else:
                for _ in range(rep):
                    rows.append((noise(t, rng), intent, ""))

    emit(T_ON,         "turn_on",      DEVICE_PHRASES)
    emit(T_OFF,        "turn_off",     DEVICE_PHRASES)
    emit(T_STATUS_DEV, "device_status", DEVICE_PHRASES)
    emit(["turn off {d}"], "mood_color", {"mood light": DEVICE_PHRASES["mood light"]}, rep=1)  # via T_MOOD_OFF below
    emit(T_PRESENCE,   "presence_query", {})
    emit(T_WEATHER,    "weather_query", {})
    emit(T_STATUS_ALL, "status_query", {})
    emit(T_HELP,       "help_query", {})
    emit(T_UNKNOWN,    "unknown", {})
    # mood color: on-templates with colors + off phrasings
    for t in T_MOOD:
        for c in COLORS:
            for p in DEVICE_PHRASES["mood light"]:
                rows.append((noise(t.format(d=p, c=c), rng), "mood_color", "mood light"))
    for t in T_MOOD_OFF:
        for p in DEVICE_PHRASES["mood light"]:
            rows.append((noise(t.format(d=p), rng), "mood_color", "mood light"))
    # "everything" on/off
    for t in ["turn on {d}", "switch on {d}", "activate {d}"]:
        for a in ALL_ALIAS:
            rows.append((noise(t.format(d=a), rng), "turn_on", "__ALL__"))
    for t in ["turn off {d}", "switch off {d}", "shut down {d}", "kill {d}"]:
        for a in ALL_ALIAS:
            rows.append((noise(t.format(d=a), rng), "turn_off", "__ALL__"))
    # calendar intents: event x when frames (a sample, to keep classes balanced)
    for templates, intent, cap in ((T_CAL_ADD, "calendar_add", 26), (T_CAL_QUERY, "calendar_query", 16),
                                   (T_CAL_DELETE, "calendar_delete", 18), (T_CAL_MOVE, "calendar_move", 24)):
        for t in templates:
            combos = [(e, w) for e in CAL_EVENTS for w in CAL_WHEN
                      if "{w}" in t or w == ""] if "{e}" in t else [("", w) for w in CAL_WHEN]
            if intent == "calendar_move":
                combos = [(e, w) for e, w in combos if w]          # a move needs a target
            for e, w in rng.sample(combos, min(cap, len(combos))):
                rows.append((noise(re.sub(r"\s+", " ", t.format(e=e, w=w)).strip(), rng), intent, ""))
    # idiomatic rows
    for text, intent, slot in IDIOMATIC:
        for _ in range(3):
            rows.append((noise(text, rng), intent, slot))
    # THE FLYWHEEL: merge corrections you taught the server (POST /teach)
    for extra in sorted((ROOT / "data").glob("external_*.csv")):
        with open(extra, encoding="utf-8") as fh:
            ext = [r for r in csv.reader(fh)][1:]
        # CLINC labels calendar requests "out of scope" - for Momo they are in scope now
        ext = [r for r in ext if len(r) >= 3 and not CAL_CLASH.search(r[0])]
        rows.extend((r[0], r[1], r[2]) for r in ext)
        print(f"      + {len(ext)} external rows merged from {extra.name}")
    corr = ROOT / "data" / "corrections.csv"
    if corr.exists():
        import csv as _csv
        with open(corr, encoding="utf-8") as fh:
            taught = [r for r in _csv.reader(fh)][1:]
        rows.extend((r[0], r[1], r[2]) for r in taught if len(r) >= 3)
        print(f"      + {len(taught)} taught corrections merged from data/corrections.csv")
    # dedupe
    seen, out = set(), []
    for text, intent, slot in rows:
        key = (text.lower().strip(), intent)
        if key not in seen:
            seen.add(key); out.append((text.strip(), intent, slot))
    return out

# ---------------------------------------------------------------- pipeline
def main():
    rows = build_rows()
    (ROOT / "data").mkdir(exist_ok=True)
    with open(ROOT / "data" / "commands.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["text", "intent", "slot"])
        for r in sorted(rows): w.writerow(r)
    print(f"[1/4] dataset: {len(rows)} rows -> data/commands.csv")

    texts  = [r[0] for r in rows]
    labels = [r[1] for r in rows]
    Xtr, Xte, ytr, yte = train_test_split(texts, labels, test_size=0.2,
                                          stratify=labels, random_state=7)
    model = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1),
        LogisticRegression(max_iter=2000, C=8.0, class_weight="balanced"))
    model.fit(Xtr, ytr)
    print(f"[2/4] trained: {len(Xtr)} train / {len(Xte)} test")

    pred = model.predict(Xte)
    acc = accuracy_score(yte, pred)
    print(f"[3/4] accuracy on held-out test: {acc:.3f}")
    print(classification_report(yte, pred, digits=3, zero_division=0))

    # confidence behaviour on unseen *ungrammatical* probes
    probes = ["lite on", "mak teh fan spin", "anyone??", "temp now", "zzz qwerty",
              "would you mind putting the bulb on", "chime me", "hows the room",
              "add dentist tomorrow at 3", "whats on my calendar", "cancel the haircut",
              "move gym to friday", "remind me to call mum at 6"]
    print("spot-checks (text -> intent / confidence):")
    for p in probes:
        probs = model.predict_proba([p])[0]
        i = probs.argmax()
        print(f"   {p!r:45s} -> {model.classes_[i]:15s} {probs[i]:.2f}")

    (ROOT / "model").mkdir(exist_ok=True)
    joblib.dump(model, ROOT / "model" / "intent.joblib")
    meta = {"classes": list(model.classes_), "devices": DEVICES,
            "colors": COLORS, "trained_on": len(rows),
            "version": 1, "threshold": 0.45}
    (ROOT / "model" / "meta.json").write_text(json.dumps(meta, indent=2))
    print(f"[4/4] saved model/intent.joblib + model/meta.json  (accuracy {acc:.3f})")

if __name__ == "__main__":
    main()
