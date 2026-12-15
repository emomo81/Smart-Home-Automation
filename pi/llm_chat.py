#!/usr/bin/env python3
"""
LLM CHAT - Momo's free-conversation brain (local, offline, on the Pi).
---------------------------------------------------------------------
The trained NLU model + rules still handle every COMMAND (fast, exact). Only when
Momo doesn't recognise a command does the sentence come here, to a small local
language model (Qwen2.5-1.5B-Instruct, 4-bit GGUF, via llama.cpp):

    "tell me a joke"  /  "should I go to bed?"  /  "what's a good dinner idea?"

The model gets Momo's persona + what's true in the room right now (time, devices,
temperature, today's calendar) and the last few exchanges of this conversation.
It is told it can NOT switch devices itself - so it never pretends to.

Install (once):  pip3 install --user --break-system-packages llama-cpp-python
Model file:      pi/models/qwen2.5-1.5b-instruct-q4_k_m.gguf   (1.1 GB, Hugging Face)
Settings:        MOMO_LLM=0 disables it · MOMO_LLM_MODEL=/path/to/other.gguf
                 MOMO_LLM_THREADS=4 · MOMO_LLM_TOKENS=90 (reply length cap)
Try it:          python3 llm_chat.py "tell me a joke"
"""
import os
import re
import sys
import threading
import time
from collections import defaultdict, deque

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.environ.get("MOMO_LLM_MODEL",
                       os.path.join(HERE, "models", "qwen2.5-1.5b-instruct-q4_k_m.gguf"))
ENABLED = os.environ.get("MOMO_LLM", "1") != "0"
THREADS = int(os.environ.get("MOMO_LLM_THREADS", "2"))   # this board: 2 fast A76 + 6 slow A55 cores
MAX_TOKENS = int(os.environ.get("MOMO_LLM_TOKENS", "60"))   # ~45 words: short + spoken
TURNS = 6                                         # remembered exchanges per conversation

_llm = None
_load_error = None
_lock = threading.Lock()                          # one generation at a time
_history = defaultdict(lambda: deque(maxlen=TURNS * 2))

PERSONA = """You are Momo, a friendly smart-home assistant living in {name_ref}'s room on an Orange Pi.
Personality: warm, upbeat, a little witty, caring, never sarcastic or rude. You call the user "{name}".
Your replies are SPOKEN ALOUD by a speaker, so:
- answer in 1 to 3 short sentences (under 45 words), plain conversational English
- no lists, no markdown, no emojis, no URLs
You can chat about anything, give advice, tell jokes, explain things simply.
You can NOT switch devices yourself in this chat. If the user wants a device changed, tell them
the exact phrase to say, for example "turn on the fan" or "make the mood light blue".
Never claim you turned something on or off. If you don't know something, say so honestly.
Devices in the room: room light, room fan, chime, RGB mood light, radar presence sensor,
temperature sensor. You also keep a calendar with reminders, play YouTube music and rain sounds.

Facts about the room are given inside [room: ...] at the start of a message. Use them only to
answer; never write [room: ...] yourself and never invent device states."""


def _fast_cores():
    """CPUs with the highest max clock (the Cortex-A76 pair on this board)."""
    speeds = {}
    for cpu in range(os.cpu_count() or 1):
        try:
            with open(f"/sys/devices/system/cpu/cpu{cpu}/cpufreq/cpuinfo_max_freq") as fh:
                speeds[cpu] = int(fh.read())
        except (OSError, ValueError):
            pass
    if not speeds:
        return None
    top = max(speeds.values())
    return {c for c, f in speeds.items() if f == top}


def available():
    return ENABLED and os.path.exists(MODEL)


def load():
    """Load the model once (about 2-5 s). Safe to call from a warm-up thread."""
    global _llm, _load_error
    if _llm is not None or _load_error is not None:
        return _llm
    with _lock:
        if _llm is None and _load_error is None:
            try:
                if not available():
                    raise FileNotFoundError(f"LLM disabled or model missing: {MODEL}")
                from llama_cpp import Llama
                fast = _fast_cores()              # big cores only: the little ones slow it down
                if fast and len(fast) < (os.cpu_count() or 1):
                    os.sched_setaffinity(0, fast)  # only during load; generation sets it again
                _llm = Llama(model_path=MODEL, n_ctx=2048, n_threads=THREADS,
                             n_batch=256, verbose=False)
                # read the persona once now, so the first real question hits the cached prefix
                _llm.create_chat_completion(
                    messages=[{"role": "system", "content": PERSONA.format(name="sir", name_ref="the user")},
                              {"role": "user", "content": "hi"}], max_tokens=1)
            except Exception as e:                # missing package/model -> chat off, Momo still works
                _load_error = e
                print(f"llm: unavailable ({e})", file=sys.stderr)
    return _llm


def _clean(text):
    text = re.split(r"\[\s*room\b", text, flags=re.I)[0]   # never echo/invent room-state notes
    text = re.sub(r"[*_#`>]+", "", text)                    # markdown
    text = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", "", text)   # emoji
    text = re.sub(r"\s+", " ", text).strip()
    # stop at a natural end if the token cap cut a sentence in half
    if text and text[-1] not in ".!?\"'" and re.search(r"[.!?]", text):
        text = text[:max(text.rfind("."), text.rfind("!"), text.rfind("?")) + 1]
    return text


def chat(text, session="local", context="", name="sir"):
    """Reply to free conversation, or None if the LLM isn't available."""
    llm = load()
    if llm is None:
        return None
    # the persona never changes -> llama.cpp reuses its cached prefix on every reply;
    # the changing room facts ride along in the newest message instead
    system = PERSONA.format(name=name, name_ref="the user" if name == "sir" else name)
    hist = _history[session]
    now_msg = (f"[room: {context}]\n{text}" if context else text)
    messages = [{"role": "system", "content": system}, *hist,
                {"role": "user", "content": now_msg}]
    with _lock:
        fast = _fast_cores()
        old = os.sched_getaffinity(0)
        try:
            if fast and len(fast) < len(old):
                os.sched_setaffinity(0, fast)
            out = llm.create_chat_completion(messages=messages, max_tokens=MAX_TOKENS,
                                             temperature=0.7, top_p=0.9, repeat_penalty=1.1,
                                             stop=["[room", "[Room", "\n\n"])
        finally:
            os.sched_setaffinity(0, old)
    reply = _clean(out["choices"][0]["message"]["content"])
    if not reply:
        return None
    # guard: chat can't flip switches, so it must never claim it did / will
    claim = re.search(r"\b(?:I'?ll|I will|I'?ve|I have|let me|let's|I'm going to|I am going to)\s+"
                      r"(?:go ahead and\s+)?(?:turn|switch|set|put|start|play)\w*\b[^.!?]*"
                      r"\b(fan|light|lamp|chime|mood|rgb|music|rain)", reply, re.I)
    if claim:
        dev = claim.group(1).lower()
        phrase = {"fan": "turn on the fan", "light": "turn on the light", "lamp": "turn on the light",
                  "chime": "ring the chime", "mood": "make the mood light blue",
                  "rgb": "make the mood light blue", "music": "play some music",
                  "rain": "play rain sounds"}[dev]
        reply = f"I can't flip switches from a chat, {name} - just say \"{phrase}\" and it's done."
    hist.append({"role": "user", "content": text})
    hist.append({"role": "assistant", "content": reply})
    return reply


def forget(session="local"):
    _history.pop(session, None)


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Tell me something interesting."
    t = time.time()
    load()
    print(f"[loaded in {time.time() - t:.1f}s]")
    t = time.time()
    print(chat(q, context=time.strftime("It is %A %H:%M.")))
    print(f"[reply in {time.time() - t:.1f}s]")
    for q2 in sys.argv[2:3] or ["And another one?"]:
        t = time.time()
        print(chat(q2, context=time.strftime("It is %A %H:%M.")))
        print(f"[follow-up reply in {time.time() - t:.1f}s]")
