#!/usr/bin/env python3
"""
DEMO AGENT — the whole project in one terminal session (submission day!)
------------------------------------------------------------------------
Type a command → the trained NLU model classifies it → the real devices act
→ the room tv line prints (OLED too, if it's alive) → spoken answer via piper.

Prereqs on the Pi (one terminal each):
    python3 nlu_server.py &            # the trained model (nlp/ folder)
Run:
    python3 demo_agent.py              # interactive loop
    echo "turn on the room light" | python3 demo_agent.py   # scripted demo

What it drives (wiring = guide 6/6b, wPi numbers via wiringOP `gpio`):
    room light → relay pin 11 (wPi 5, ACTIVE-LOW: 0 = ON)
    room fan   → L9110 IN+ pin 29 (wPi 19)
    room chime → buzzer pin 15 (wPi 8, via S8050)
    mood light → RGB pins 12/13/18 (wPi 6/7/10)
    status     → the SAME RGB in software (blue listening / yellow thinking / green OK / red error)
    presence   → radar_presence.py --once (UART7, pins 10/8)
    weather    → dht11_read.py (pin 7)
    calendar   → calendar_store.py (calendar.json; spoken reminders; .ics export)
    room tv    → printed on the terminal; mirrored to OLED when i2c address is up
"""
import json, os, pwd, random, re, shutil, signal, subprocess, sys, tempfile, threading, time, urllib.request, wave


def _sudo_user_packages():
    """Under `sudo`, Python runs as root and can't see packages pip installed for
    the real user (faster-whisper, piper in ~/.local). Add them back - for this
    process and for the subprocesses it starts (piper CLI, asr_whisper.py)."""
    user = os.environ.get("SUDO_USER")
    if os.geteuid() != 0 or not user or user == "root":
        return
    local = os.path.join("/home", user, ".local")
    site = os.path.join(local, "lib", f"python{sys.version_info.major}.{sys.version_info.minor}",
                        "site-packages")
    if os.path.isdir(site) and site not in sys.path:
        sys.path.append(site)
        os.environ["PYTHONPATH"] = os.pathsep.join(
            p for p in (os.environ.get("PYTHONPATH"), site) if p)
    hf = os.path.join("/home", user, ".cache", "huggingface")   # reuse the downloaded
    if os.path.isdir(hf):                                          # Whisper model, don't
        os.environ.setdefault("HF_HOME", hf)                       # fetch it again as root
    bin_dir = os.path.join(local, "bin")
    if os.path.isdir(bin_dir) and bin_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + bin_dir


_sudo_user_packages()

NLU = "http://127.0.0.1:8000/api/v1/nlp-intent"
WPI = {"room light": 5, "room fan": 19, "room chime": 8}
ACTIVE_LOW = {"room light": True, "room fan": False, "room chime": False}
RGB = {"red": (1, 0, 0), "green": (0, 1, 0), "blue": (0, 0, 1),
       "warm": (1, 1, 0), "white": (1, 1, 1), "orange": (1, 1, 0), "pink": (1, 0, 1),
       "yellow": (1, 1, 0), "purple": (1, 0, 1), "magenta": (1, 0, 1), "violet": (1, 0, 1),
       "cyan": (0, 1, 1), "teal": (0, 1, 1), "aqua": (0, 1, 1), "turquoise": (0, 1, 1),
       "off": (0, 0, 0)}
# colours people ask for that 3 on/off pins can't make (no PWM on this LED)
NO_COLOR = ("brown", "grey", "gray", "black", "gold", "silver", "beige", "navy", "maroon",
            "indigo", "lavender", "lime", "olive", "peach", "rainbow")
COLOR_CHOICES = "red, green, blue, yellow, purple, cyan or white"

def find_color(text):
    t = text.lower()
    hit = next((c for c in RGB if c != "off" and re.search(rf"\b{c}\b", t)), None)
    miss = next((c for c in NO_COLOR if re.search(rf"\b{c}\b", t)), None)
    return hit, miss

UNKNOWN_REPLIES = ("I didn't catch that. Try another command, or say help.",
                   "I'm not sure what you mean yet. Say help for examples.",
                   "That command isn't clear to me. Try rephrasing it.")


def unknown_reply():
    return P.line("unknown")

def gpio(wpi, val):
    for command in (["gpio", "mode", str(wpi), "out"],
                    ["gpio", "write", str(wpi), str(val)]):
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            detail = (result.stderr or result.stdout).strip()
            raise RuntimeError(f"{' '.join(command)} failed: {detail or result.returncode}")

def rgb_set(color):
    a, b, c = RGB.get(color, RGB["warm"])
    for w, v in ((6, a), (7, b), (10, c)):
        gpio(w, v)

def status_pulse(kind):
    """The RGB doubles as the status indicator (single-LED is an optional spare)."""
    colors = {"listen": "blue", "think": "warm", "ok": "green", "error": "red", "idle": "warm"}
    if kind == "idle":
        rgb_set("warm"); gpio(6, 0); gpio(7, 0); gpio(10, 0)   # all off
        return
    rgb_set(colors.get(kind, "warm"))

SLEEP_MODE = False

def oled():
    """The OLED engine (oled_tv.py), started once with Momo's live status; None if absent."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        import oled_tv
        if not oled_tv.running():
            oled_tv.start(oled_status)
        return oled_tv
    except Exception as e:
        print(f"oled: {e}", file=sys.stderr)
        return None

def rgb_color():
    """Which colour the mood light shows right now (read back from the pins)."""
    bits = tuple(int(subprocess.run(["gpio", "read", str(w)], capture_output=True,
                                    text=True).stdout.strip() or 0) for w in (6, 7, 10))
    if bits == (0, 0, 0):
        return ""
    names = {(1, 0, 0): "red", (0, 1, 0): "green", (0, 0, 1): "blue", (1, 1, 0): "warm",
             (1, 1, 1): "white", (1, 0, 1): "purple", (0, 1, 1): "cyan"}
    return names.get(bits, "on")

def oled_status():
    """Everything the home screen shows. Called every 3 s by the OLED thread - so
    nothing slow in here (the temperature comes from the background sampler)."""
    devs = {short: device_on(name) for short, name in
            (("light", "room light"), ("fan", "room fan"), ("chime", "room chime"))}
    color = rgb_color()
    devs["mood"] = bool(color)
    t, h = _READING["value"] if time.time() - _READING["at"] < 900 else (None, None)
    nxt = None
    try:
        now_ = calendar_store.now()
        for e in calendar_store._sorted(calendar_store.load()):
            st = calendar_store._start(e)
            if st >= now_ or (e.get("all_day") and st.date() == now_.date()):
                when = ("today" if e.get("all_day") else st.strftime("%H:%M")) \
                    if st.date() == now_.date() else st.strftime("%a %H:%M" if not e.get("all_day") else "%a")
                nxt = (when, e["title"])
                break
    except Exception:
        pass
    return {"devices": devs, "mood_color": color, "temp": t, "hum": h, "next_event": nxt,
            "sleep": SLEEP_MODE and not devs["light"],
            "music": bool(YT_PROC and YT_PROC.poll() is None)}

def tv(line):
    """The room tv: terminal always; the OLED shows it as a speech bubble (or the
    listening animation). Never crashes if the panel is missing."""
    print(f"  ┌─ ROOM TV ──────────────────\n  │ {line}\n  └────────────────────────────")
    o = oled()
    if o is None:
        return
    try:
        low = str(line).lower()
        if low.startswith("listening"):
            o.mode("listening")
        else:
            o.message(line)
    except Exception as e:
        print(f"oled: {e}", file=sys.stderr)

def oled_after(before, intent, text):
    """After a command: a big animated card for whatever actually changed."""
    o = oled()
    if o is None:
        return
    try:
        after = oled_status()
        b, a = before["devices"], after["devices"]
        labels = {"light": "room light", "fan": "room fan", "chime": "chime", "mood": "mood light"}
        changed = [k for k in ("light", "fan", "chime") if b.get(k) != a.get(k)]
        if before["mood_color"] != after["mood_color"]:
            changed.append("mood")
        if after["sleep"] and not before["sleep"]:
            o.toast("sleep", "sleep mode", True, "NIGHT")
            return
        if len(changed) >= 3:
            on = sum(bool(a.get(k)) for k in changed) * 2 >= len(changed)
            o.toast("light" if on else "sleep", "everything", on, "ALL ON" if on else "ALL OFF")
            return
        for k in changed[:2]:
            if k == "mood":
                c = after["mood_color"]
                o.toast("mood", "mood light", bool(c), c.upper() if c else "")
            else:
                o.toast(k, labels[k], bool(a.get(k)))
        if changed:
            return
        if intent == "weather_query" and after["temp"] is not None:
            o.toast("temp", "room", True, f"{after['temp']:.0f}°C")
        elif intent and intent.startswith("calendar"):
            o.toast("calendar", "calendar", True, {"calendar_add": "ADDED", "calendar_delete": "CANCELLED",
                                                    "calendar_move": "MOVED"}.get(intent, "AGENDA"))
    except Exception as e:
        print(f"oled: {e}", file=sys.stderr)

# ---- audio: every sound goes to the logged-in user's PulseAudio --------------------
# Under `sudo` this process is root, and root can't reach the desktop user's
# PulseAudio (it owns the speaker), so rain/voice were silent. Point players at the
# user's pulse socket + cookie - same trick yt_play.py uses for YouTube.
def audio_env():
    env = os.environ.copy()
    uid = env.get("SUDO_UID") if os.geteuid() == 0 else str(os.getuid())
    try:
        runtime = f"/run/user/{int(uid)}"
        home = pwd.getpwuid(int(uid)).pw_dir
    except (TypeError, ValueError, KeyError):
        return env
    sock = os.path.join(runtime, "pulse", "native")
    if os.path.exists(sock):
        env["XDG_RUNTIME_DIR"] = runtime
        env["PULSE_SERVER"] = f"unix:{sock}"
        cookie = os.path.join(home, ".config", "pulse", "cookie")
        if os.path.isfile(cookie):
            env["PULSE_COOKIE"] = cookie
    return env

def play_wav(path, timeout=30):
    """Blocking playback through PulseAudio; aplay as the fallback."""
    env = audio_env()
    for cmd in (["paplay", path], ["aplay", "-q", path]):
        try:
            if subprocess.run(cmd, env=env, capture_output=True, timeout=timeout).returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            continue
    return False

_VOICE = None
_VOICE_LOCK = threading.Lock()          # one synthesis at a time (piper isn't thread-safe)
_SAY_LOCK = threading.Lock()            # one spoken reply at a time (no talking over itself)

def load_voice():
    """piper voice kept in memory: ~1.6 s per reply instead of ~4 s for the CLI."""
    global _VOICE
    if _VOICE is None:
        try:
            try:
                from piper_tts import PiperVoice
            except ImportError:
                from piper import PiperVoice
            _VOICE = PiperVoice.load(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                  "en_US-amy-medium.onnx"))
        except Exception as e:
            print("piper in-process unavailable, using the CLI:", e, file=sys.stderr)
            _VOICE = False
    return _VOICE

def tts_wav(text, wav):
    with _VOICE_LOCK:
        voice = load_voice()
        if voice:
            with wave.open(wav, "wb") as w:
                voice.synthesize_wav(text, w)
            return
    subprocess.run(["piper", "--model", "en_US-amy-medium", "--output_file", wav],
                   input=text, text=True, capture_output=True, timeout=20)

def say(text):
    """Speak on the Pi's speaker (piper). The printed line is the always-works fallback."""
    print(f'  🔊 assistant: "{text}"')
    tmp = tempfile.mkdtemp(prefix="momo_say_")
    wav = os.path.join(tmp, "say.wav")
    try:
        with _SAY_LOCK:
            tts_wav(text, wav)
            if os.path.exists(wav):
                play_wav(wav)
    except Exception as e:
        print(f"say: {e}", file=sys.stderr)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def say_async(text):
    """Speak in the background so the caller (Telegram/web) can reply at once."""
    threading.Thread(target=say, args=(text,), daemon=True).start()

def nlu(text):
    req = urllib.request.Request(NLU, json.dumps({"text": text}).encode(),
                                 {"Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=5).read())
    except Exception:
        return {"intent": "unknown", "slot": "", "color": None, "confidence": 0,
                "source": "offline"}                       # demo must NEVER crash

# ---- multi-step commands ("turn on the light and then the fan") ----
STEP_SPLIT = re.compile(r"\b(?:and then|then|after that|and also)\b|,? and (?=(?:please |also )?"
                        r"(?:turn|switch|make|set|play|stop|pause|resume|add|schedule|remind|"
                        r"book|put|cancel|delete|remove|move|reschedule|what|is|are|do|how|"
                        r"tell|read|start|open|close|kill|give|show|check)\b)", re.I)

def split_steps(text):
    """'turn on the light and remind me to call Sarah and John at 5' ->
    ['turn on the light', 'remind me to call Sarah and John at 5']"""
    steps = [p.strip(" ,.?") for p in STEP_SPLIT.split(text) if p and p.strip(" ,.?")]
    return steps or [text]

# ---- calendar: natural-speech add / query / cancel / move + spoken reminders ----
# calendar_store.py does the entity extraction (title, date, time) and the JSON store.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calendar_store                                      # noqa: E402
import personality as P                                    # noqa: E402  (how Momo talks)
import llm_chat                                            # noqa: E402  (free chat, local LLM)
CAL_INTENTS = ("calendar_add", "calendar_query", "calendar_delete", "calendar_move")

_REMINDERS_STARTED = False

def start_reminders(lead_minutes=int(os.environ.get("MOMO_REMIND_MIN", "10")), notify=None):
    """Background thread: speaks 'Reminder, sir: ...' (heads-up) and "It's time, sir"
    (at the start). `notify(msg)` also sends it elsewhere - Telegram uses that."""
    global _REMINDERS_STARTED
    if _REMINDERS_STARTED:
        return
    _REMINDERS_STARTED = True
    start_sensor_poll()
    oled()
    def loop():
        while True:
            try:
                for msg in map(personalize, calendar_store.due_reminders(lead_minutes)):
                    if notify:
                        try:
                            notify(msg)
                        except Exception as e:
                            print(f"reminder notify: {e}", file=sys.stderr)
                    status_pulse("listen"); tv(msg); say(msg)
                    try:
                        gpio(WPI["room chime"], 1); time.sleep(0.3); gpio(WPI["room chime"], 0)
                    except Exception:
                        pass
            except Exception as e:
                print(f"reminders: {e}", file=sys.stderr)
            time.sleep(5)                                  # 5 s: "in 30 seconds" lands on time
    threading.Thread(target=loop, daemon=True).start()

# ---- Jarvis layer: rain / goodnight / wake / YouTube ----
RAIN_PROC = None
YT_PROC = None

def rain_start():
    """Loop rain_60s.wav until stopped: mpv on the user's PulseAudio, else a paplay loop."""
    global RAIN_PROC
    rain_stop()
    here = os.path.dirname(os.path.abspath(__file__))
    wav = os.path.join(here, "rain_60s.wav")
    if not os.path.exists(wav):
        return "Rain sound file is missing, sir."
    env = audio_env()
    players = []
    if shutil.which("mpv", path=env.get("PATH")):
        players.append(["mpv", "--no-video", "--loop-file=inf", "--really-quiet",
                        "--ao=pulse,alsa", wav])
    players.append(["bash", "-c", f"while true; do paplay '{wav}' || aplay -q '{wav}' || exit 1; done"])
    for cmd in players:
        try:
            proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            continue
        try:
            proc.wait(timeout=2)                    # died at once = no audio; try the next
            continue
        except subprocess.TimeoutExpired:
            RAIN_PROC = proc                        # still running = it's playing
            return P.line("rain_on")
    return "I could not start the rain sounds - no audio player could reach the speaker."

def rain_stop():
    global RAIN_PROC
    if RAIN_PROC:
        try:
            os.killpg(RAIN_PROC.pid, signal.SIGTERM)   # the whole group: bash loop + paplay
            RAIN_PROC.wait(timeout=3)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                os.killpg(RAIN_PROC.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        RAIN_PROC = None

def goodnight_routine():
    for name in ("room light", "room chime"):
        gpio(WPI[name], 1 if ACTIVE_LOW[name] else 0)          # light + chime OFF
    gpio(WPI["room fan"], 0 if ACTIVE_LOW["room fan"] else 1)  # fan ON for a cool night
    rgb_set("blue")                                            # soft blue night light
    rain = rain_start()
    playing = rain.startswith("Rain sounds on")
    global SLEEP_MODE
    SLEEP_MODE = True                                          # OLED: closed eyes, moon, dimmed
    return P.line("goodnight", rain=P.line("rain_suffix") if playing else "") + \
        ("" if playing else " " + rain)

def morning_routine():
    global SLEEP_MODE
    SLEEP_MODE = False
    rain_stop()
    rgb_set("off")                                             # night light off
    gpio(WPI["room fan"], 1 if ACTIVE_LOW["room fan"] else 0)  # night fan off
    gpio(WPI["room light"], 0 if ACTIVE_LOW["room light"] else 1)
    return P.line("morning")

def yt_search_play(query):
    global YT_PROC
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        result = subprocess.run(["python3", os.path.join(here, "yt_play.py"),
                                 query, "--first"],
                                capture_output=True, text=True, timeout=75)
        out = result.stdout.strip()
        if "playing:" in out:
            return out.split("playing:")[1].split("(")[0].strip()[:60] + " is playing, sir."
        detail = (result.stderr or out).strip()
        return "YouTube did not start: " + (detail[-500:] or "the player returned no details.")
    except subprocess.TimeoutExpired:
        return "YouTube search timed out. Check the network and try again."
    except Exception as e:
        return f"YouTube trouble: {e}"

YT_RE = re.compile(r"\b(play|put on)\b.*\b(on youtube|youtube|music|song|songs)\b|"
                   r"\bplay (my |some )?(favorite |favourite )?(genre of )?music\b|"
                   r"\bplay.*\b(country|jazz|lofi|lo-fi|pop|rock|gospel|afro|amapiano)\b", re.I)
NIGHT_RE = re.compile(r"\b(goodnight|good night|going to sleep|i'?m (about )?to sleep|"
                      r"bed ?time|sleep mode)\b", re.I)
RAIN_ON_RE = re.compile(r"\b(play( some| the)? )?rain sounds?\b", re.I)
RAIN_OFF_RE = re.compile(r"\b((stop|end|kill|turn off)( the)? rain|rain (sounds? )?off|no more rain)\b", re.I)
WAKE_RE = re.compile(r"\b(good morning|i'?m awake|wake up)\b", re.I)
STOP_RE = re.compile(r"\b(?:stop|end) (?:the )?(?:music|song|track|playback)\b", re.I)
PAUSE_RE = re.compile(r"\b(?:pause|hold)\b.*\b(?:music|song|track|playback|youtube)\b", re.I)
RESUME_RE = re.compile(r"\b(?:resume|continue|unpause)\b.*\b(?:music|song|track|playback|youtube)\b", re.I)
VOLUME_UP_RE = re.compile(r"\b(?:volume up|turn (?:the )?music up|turn up (?:the )?music|"
                          r"turn (?:the )?volume up|turn up (?:the )?volume|"
                          r"make it louder|louder)\b", re.I)
VOLUME_DOWN_RE = re.compile(r"\b(?:volume down|turn (?:the )?music down|turn down (?:the )?music|"
                            r"turn (?:the )?volume down|turn down (?:the )?volume|"
                            r"make it quieter|quieter)\b", re.I)
GENRE_RE = re.compile(r"(favorite|favourite|my) (genre of )?(music|genre)", re.I)
FAVORITE_GENRE = os.environ.get("FAVORITE_GENRE", "country music")

# ---- conversation: Momo asks follow-up questions and understands yes / no ----
# One pending question per conversation (Telegram chat id, "web", or "local").
# It expires after ASK_TTL seconds or as soon as you give a new command instead.
PENDING = {}
ASK_TTL = 120
YES_WORDS = {"yes", "yeah", "yea", "yh", "ye", "yep", "yup", "ya", "sure", "ok", "okay", "k",
             "please", "alright", "absolutely", "definitely", "correct", "affirmative", "go"}
YES_PHRASES = ("go ahead", "do it", "of course", "why not", "sounds good", "please do",
               "yes please", "i would", "i do", "that would be great", "let's do it")
NO_WORDS = {"no", "nope", "nah", "naw", "never", "negative", "nevermind"}
NO_PHRASES = ("not now", "no thanks", "no thank you", "don't", "do not", "never mind",
              "leave it", "i'm fine", "i am fine", "it's fine", "not really", "maybe later")

def yes_no(text):
    """True / False for a short yes/no answer, None if it's something else."""
    t = re.sub(r"[^a-z' ]", " ", text.lower())
    t = re.sub(r"\b(?:sir|momo|thanks|thank you|mate|bro)\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if not t or len(t.split()) > 5:
        return None
    first = t.split()[0]
    if t.startswith(NO_PHRASES) or first in NO_WORDS:
        return False
    if t.startswith(YES_PHRASES) or first in YES_WORDS:
        return True
    return None

def ask(session, question, do, kind="confirm", **extra):
    """Remember a question; `do` (a command string or a function) runs on 'yes'."""
    PENDING[session] = {"do": do, "kind": kind, "until": time.time() + ASK_TTL, **extra}
    return question

def device_on(name):
    v = subprocess.run(["gpio", "read", str(WPI[name])], capture_output=True, text=True).stdout.strip()
    return (v == "0") if ACTIVE_LOW[name] else (v == "1")

_READING = {"at": 0.0, "value": (None, None)}

def room_reading(max_age=120):
    """(temperature, humidity) from the DHT11, cached 30 s so one reply reads it once."""
    if time.time() - _READING["at"] < max_age:
        return _READING["value"]
    r = read_dht() or ""
    t = re.search(r"(-?\d+(?:\.\d)?) ?C", r)
    h = re.search(r"(\d+(?:\.\d)?) ?% ?RH", r)
    value = (float(t.group(1)) if t else None,
             float(h.group(1)) if h and float(h.group(1)) > 0 else None)
    if value[0] is None and _READING["value"][0] is not None and time.time() - _READING["at"] < 900:
        return _READING["value"]                     # one failed read: keep the last good one
    _READING.update(at=time.time(), value=value)
    return value

def room_temp():
    return room_reading()[0]

_PICKED = {}

def _pick(*options):
    """random choice that avoids repeating the last one picked from the same set"""
    last = _PICKED.get(options)
    choice = random.choice([o for o in options if o != last] or options)
    _PICKED[options] = choice
    return choice

def personalize(text):
    """'sir' -> whatever MOMO_CALL_ME says (lines written before the personality layer)."""
    return re.sub(r"\bsir\b", P.NAME, text) if text and P.NAME != "sir" else text

LAST_DEVICE = {}                         # session -> last device switched ("turn it off")
DEVICE_WORDS = {"mood light": r"\b(?:mood|rgb|ambient|colou?r)", "room light": r"\b(?:light|lamp|bulb)",
                "room fan": r"\bfan\b", "room chime": r"\b(?:chime|bell|buzzer)"}

def small_talk(text):
    """Greetings, thanks, time/date, 'how are you' -> a friendly reply (None otherwise)."""
    t = re.sub(r"[^a-z' ]", " ", text.lower())
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return None
    hour = time.localtime().tm_hour
    part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
    if re.fullmatch(r"(?:hi|hello|hey|hiya|yo|sup|howdy|greetings|hola|salut|bonjour|muraho|"
                    r"good (?:afternoon|evening|day))(?: there)?(?: momo)?(?: sir)?|momo|hey momo|"
                    r"are you there|you there", t):
        return P.line("greet")
    if re.fullmatch(r"(?:thanks?|thank you|thx|ty|cheers|merci|murakoze|appreciate it|"
                    r"thank you so much|thanks a lot)(?: momo)?(?: sir)?|(?:great|nice|cool|awesome|"
                    r"perfect|good job|well done|nice one)(?: momo)?(?: thanks?)?", t):
        return P.line("thanks")
    if re.fullmatch(r"(?:ok|okay|k|alright|got it|fine|cool cool|noted)", t):
        return P.line("ack")
    if re.search(r"\bhow are you\b|\bhow(?:'s| is) it going\b|\bhow do you do\b|\bwhat'?s up\b", t):
        return P.line("how_are_you")
    if re.search(r"\bwhat time is it\b|\bwhat'?s the time\b|\bcurrent time\b|\btell me the time\b", t):
        return time.strftime("It's %-I:%M %p, ") + P.NAME + "." + P.maybe("aside_late", 0.5) * P.is_late()
    if re.search(r"\bwhat(?:'s| is) (?:the )?date\b|\bwhat day is (?:it|today)\b|\btoday'?s date\b", t):
        return time.strftime("Today is %A, %B %-d, ") + P.NAME + "."
    if re.search(r"\bwho (?:are you|made you|built you|created you)\b|\bwhat(?:'s| is) your name\b", t):
        return ("I'm Momo, your smart home assistant - built on this Orange Pi with Whisper for "
                "listening, my own trained model for understanding, and piper for my voice.")
    if re.fullmatch(r"(?:bye|goodbye|see you|see ya|later|good bye)(?: momo)?(?: sir)?", t):
        return P.line("bye")
    return None

HOT_RE = re.compile(r"\b(?:hot|warm|melting|sweating|sweaty|stuffy|boiling|roasting|baking|"
                    r"humid|no air|need (?:some )?air)\b", re.I)
COLD_RE = re.compile(r"\b(?:cold|freezing|chilly|frozen|shivering)\b", re.I)
DARK_RE = re.compile(r"\b(?:dark|can'?t see|cannot see|too dim)\b", re.I)
BRIGHT_RE = re.compile(r"\b(?:too bright|so bright|very bright|blinding)\b", re.I)
TIRED_RE = re.compile(r"\b(?:tired|sleepy|exhausted|knackered|worn out)\b", re.I)
BORED_RE = re.compile(r"\b(?:bored|boring|nothing to do)\b", re.I)
COMMAND_RE = re.compile(r"\b(?:turn|switch|make|set|play|stop|start|open|close|kill|put)\b", re.I)

def comfort(text, session):
    """'the room is hot' -> 'It's 29 degrees. Shall I turn on the fan?' (None if not a feeling)."""
    if COMMAND_RE.search(text):                      # an explicit command, not a feeling
        return None
    if HOT_RE.search(text):
        if device_on("room fan"):
            return ask(session, _pick("The fan is already running, sir. Shall I make the mood light a cool blue?",
                                      "Your fan is already on. Want a cool blue mood light as well?"),
                       "make the mood light blue")
        t = room_temp()
        lead = (f"It's {t:g} degrees in here. " if t is not None else
                _pick("Sorry to hear that, sir. ", "Let's cool you down. ", "I hear you. "))
        return ask(session, lead + _pick("Shall I turn on the fan?", "Want me to switch on the fan?",
                                         "Should I start the fan for you?"), "turn on the room fan")
    if COLD_RE.search(text):
        if device_on("room fan"):
            return ask(session, _pick("The fan is still on. Shall I turn it off?",
                                      "That might be the fan, sir. Switch it off?"),
                       "turn off the room fan")
        return ask(session, "The fan is already off, sir. Shall I set a warm mood light?",
                   "make the mood light warm")
    if DARK_RE.search(text):
        if device_on("room light"):
            return ask(session, "The room light is already on. Shall I add a white mood light?",
                       "make the mood light white")
        return ask(session, _pick("Shall I turn on the room light?", "Want me to switch the light on?"),
                   "turn on the room light")
    if BRIGHT_RE.search(text):
        return ask(session, "Shall I turn off the room light and keep a soft mood light?",
                   lambda: handle("turn off the room light")[1] + " " + handle("make the mood light warm")[1])
    if TIRED_RE.search(text):
        return ask(session, _pick("You've earned some rest, sir. Shall I switch on sleep mode?",
                                  "Long day? Shall I start sleep mode with rain sounds?"),
                   goodnight_routine)
    if BORED_RE.search(text):
        return ask(session, f"Shall I play some {FAVORITE_GENRE}?", "play my favorite genre of music")
    return None

MISSED_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "missed_commands.csv")

def handle(text, session="local"):
    """Every front end calls this: prints what you said, and records anything Momo
    didn't understand in missed_commands.csv (so it can be taught later)."""
    print(f'  [you] "{text}"')
    hello = P.greeting_prefix(session)
    try:
        before = oled_status()
    except Exception:
        before = None
    intent, res = _handle(text, session)
    if before is not None:
        oled_after(before, intent, text)
    if res is None:                                   # not a command -> free chat with the LLM
        o = oled()
        if o is not None and llm_chat.available():
            o.mode("thinking")
        try:
            chat = llm_chat.chat(text, session, room_context(), P.NAME)
        except Exception as e:
            print(f"llm: {e}", file=sys.stderr)
            chat = None
        if chat:
            print("  [llm] free chat reply")
            return "chat", personalize((hello + chat) if hello else chat)
    if res and hello and intent != "small_talk":
        res = hello + res
    res = personalize(res)
    if res is None or intent in ("unknown",):
        try:
            new = not os.path.exists(MISSED_LOG)
            with open(MISSED_LOG, "a", encoding="utf-8") as fh:
                if new:
                    fh.write("when,text,intent\n")
                fh.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")},"{text.replace(chr(34), chr(39))}",{intent}\n')
        except OSError:
            pass
    return intent, res

def room_context():
    """What's true in the room right now - handed to the LLM so its chat is grounded."""
    bits = [time.strftime("It is %A, %B %-d, %-I:%M %p") + f" ({P.part_of_day()})."]
    try:
        states = [f"{P.device_name(n)} {'on' if device_on(n) else 'off'}" for n in WPI]
        bits.append("Devices: " + ", ".join(states) + ".")
    except Exception:
        pass
    if _READING["at"] and time.time() - _READING["at"] < 600:   # only a recent reading - no delay
        t, h = _READING["value"]
        if t is not None:
            bits.append(f"Room temperature {t:g} C" + (f", humidity {h:g}%" if h else "") + ".")
    if RAIN_PROC:
        bits.append("Rain sounds are playing (sleep mode).")
    try:
        bits.append("Calendar today: " + calendar_store.query("what's on my calendar today"))
    except Exception:
        pass
    return "\n".join(bits)

def _handle(text, session="local"):
    """classify one utterance -> (intent, result string or None for unknown).
    `session` keys the follow-up question memory (Telegram passes the chat id)."""
    p = PENDING.get(session)
    if p and time.time() > p["until"]:
        PENDING.pop(session, None)
        p = None
    answer = yes_no(text)
    if p:
        if p["kind"] == "when" and answer is None and any(calendar_store.parse_when(text)[:2]):
            PENDING.pop(session, None)                 # "Friday at 3" after "When is it?"
            return "calendar_move", calendar_store.move(f"move {p['title']} to {text}")
        if p["kind"] == "color":
            hit, _ = find_color(text)
            if hit:
                PENDING.pop(session, None)
                return "mood_color", handle(f"make the mood light {hit}", session)[1]
        if p["kind"] == "which":
            dev = next((name for name, words in DEVICE_WORDS.items()
                        if re.search(words, text, re.I)), None)
            if dev:
                PENDING.pop(session, None)
                return "turn_" + p["verb"], handle(f"turn {p['verb']} the {dev}", session)[1]
        if answer is True and p["do"] is not None:
            PENDING.pop(session, None)
            do = p["do"]
            res = do() if callable(do) else handle(do, session)[1]
            return "confirm_yes", res
        if answer is False:
            PENDING.pop(session, None)
            return "confirm_no", P.line("confirm_no")
        PENDING.pop(session, None)                     # a new command: drop the old question
    chat = small_talk(text)
    if chat:
        return "small_talk", chat
    if answer is not None and len(text.split()) <= 3:       # a stray "yes"/"no", not a command
        return "confirm_none", P.line("stray_answer")
    feeling = comfort(text, session)
    if feeling:
        return "suggest", feeling
    r = nlu(text)
    print(f'  [model] intent={r["intent"]} slot={r["slot"] or "-"} '
          f'conf={r["confidence"]} src={r["source"]}')
    intent = r["intent"]
    if intent in ("unknown",) + CAL_INTENTS:               # model-first, rules arbitrate/back up
        intent = calendar_store.rule_intent(text) or intent
    if intent in CAL_INTENTS:
        if re.search(r"\bexport\b", text, re.I):
            return "calendar_export", calendar_store.export_ics()
        res = calendar_store.handle(intent, text)
        if intent == "calendar_add" and res.startswith("Added"):
            res = P.line("cal_add_prefix") + res
        if intent == "calendar_add" and res.endswith("When is it, sir?"):
            res = res.replace("sir", P.NAME)
            ask(session, res, None, kind="when", title=calendar_store.parse_event(text)["title"])
        return intent, res
    if intent == "unknown" and re.search(r"\bexport (?:my |the )?calendar\b", text, re.I):
        return "calendar_export", calendar_store.export_ics()
    no_device = intent == "unknown" or (intent in ("turn_on", "turn_off")
                                        and r["slot"] in ("", "__ALL__"))
    if no_device and NIGHT_RE.search(text):
        return "goodnight", goodnight_routine()
    if no_device and RAIN_OFF_RE.search(text):                # before ON: "stop the rain sounds"
        return "rain_stop", rain_stop() or P.line("rain_off")
    if no_device and RAIN_ON_RE.search(text):
        return "rain", rain_start()
    if no_device and WAKE_RE.search(text):
        return "wake", ask(session, morning_routine(),
                           lambda: calendar_store.query("what's on my calendar today"))
    if PAUSE_RE.search(text):
        return "music_pause", yt_control("pause")
    if RESUME_RE.search(text):
        return "music_resume", yt_control("resume")
    if STOP_RE.search(text) or re.search(r"\bstop playing\b", text, re.I):
        return "music_stop", yt_control("stop")
    if VOLUME_UP_RE.search(text):
        return "music_volume", yt_control("volume-up")
    if VOLUME_DOWN_RE.search(text):
        return "music_volume", yt_control("volume-down")
    if intent == "unknown" and YT_RE.search(text):
        genre = FAVORITE_GENRE if GENRE_RE.search(text) else text
        return "youtube", yt_search_play(re.sub(r"\b(play|put on|on youtube|youtube|music|song|songs|please)\b", "", genre, flags=re.I).strip() or FAVORITE_GENRE)
    if intent in ("turn_on", "turn_off") and not r["slot"]:
        verb = "on" if intent == "turn_on" else "off"
        rest = re.sub(r"\b(?:please|can you|could you|turn|switch|power|shut|put|it|that|this|them|"
                      r"the|on|off|down|up|now|again|back|momo|sir)\b", " ", text.lower())
        rest = re.sub(r"[^a-z ]", " ", rest).strip()
        if re.search(r"^\s*stop\s*$", text, re.I):           # bare "stop": rain, else music
            if RAIN_PROC:
                return "rain_stop", rain_stop() or P.line("rain_off")
            return "music_stop", yt_control("stop")
        if rest:                                              # "turn on the ac"
            return intent, (f"I can't control the {rest} yet, sir. I can switch the room light, "
                            f"room fan, chime and mood light.")
        last = LAST_DEVICE.get(session)
        if last:                                              # "turn it off" -> the last device
            r["slot"] = last
        else:
            return "which_device", ask(session, f"Which one should I turn {verb}: the light, the fan "
                                                f"or the mood light?", None, kind="which", verb=verb)
    hit, miss = find_color(text)
    if intent in ("turn_on", "mood_color") and (r["slot"] == "mood light" or hit or miss):
        if miss and not hit:
            return "mood_color", ask(session, P.line("color_unknown", color=miss, colors=COLOR_CHOICES),
                                     None, kind="color")
        if hit:
            intent, r["slot"], r["color"] = "mood_color", "mood light", hit
        elif intent == "mood_color" and not re.search(r"\b(?:off|kill|no more|stop)\b", text, re.I):
            r["color"] = "warm"                                # "time to relax" -> warm glow
    res = act(intent, r["slot"], r["color"])
    if res and r["slot"] in list(WPI) + ["mood light"]:
        LAST_DEVICE[session] = r["slot"]
    if intent == "weather_query" and res:
        t = room_temp()
        if t is not None and t >= 27 and not device_on("room fan"):
            res = ask(session, res + " It's warm, sir. Shall I turn on the fan?", "turn on the room fan")
        elif t is not None and t <= 18 and device_on("room fan"):
            res = ask(session, res + " It's chilly. Shall I turn off the fan?", "turn off the room fan")
    return intent, res

def yt_stop():
    return yt_control("stop")


def yt_control(action):
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        result = subprocess.run(["python3", os.path.join(here, "yt_play.py"),
                                 "--" + action],
                                capture_output=True, text=True, timeout=5)
        if result.returncode:
            return (result.stderr or result.stdout).strip() or "No music is playing, sir."
        replies = {
            "pause": ("Music paused.", "Paused the track for you."),
            "resume": ("Music resumed.", "The music is playing again."),
            "stop": ("Music stopped.", "Stopped the music."),
            "volume-up": ("Turned the music up.", "Raised the music volume."),
            "volume-down": ("Turned the music down.", "Lowered the music volume."),
        }
        return random.choice(replies[action])
    except (OSError, subprocess.SubprocessError) as e:
        return f"Music control failed: {e}"

def read_radar():
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        out = subprocess.run(["python3", os.path.join(here, "radar_presence.py"), "--once"],
                             capture_output=True, text=True, timeout=12).stdout.strip()
        for line in out.splitlines():
            if line.startswith("{"):
                return json.loads(line)
    except Exception:
        pass
    return {"present": None}

DHT_LAST_ERROR = ""

def read_dht(timeout=60):
    """One reading from the DHT11 (DS18B20 as fallback) -> '24.0 C   61.0 % RH' or None.
    The reader needs root (/dev/gpiochip is root-only) AND python-periphery, which pip
    put in the user's ~/.local. Under `sudo` we're already root: run the reader with
    this same Python + environment (PYTHONPATH from _sudo_user_packages). As a normal
    user: go through `sudo -n`, passing PYTHONPATH explicitly (sudo wipes the env)."""
    global DHT_LAST_ERROR
    here = os.path.dirname(os.path.abspath(__file__))
    env = os.environ.copy()
    site = os.path.join(os.path.expanduser(f"~{os.environ.get('SUDO_USER') or pwd.getpwuid(os.getuid()).pw_name}"),
                        ".local", "lib", f"python{sys.version_info.major}.{sys.version_info.minor}",
                        "site-packages")
    if os.path.isdir(site) and site not in env.get("PYTHONPATH", ""):
        env["PYTHONPATH"] = os.pathsep.join(p for p in (env.get("PYTHONPATH"), site) if p)
    prefix = [sys.executable] if os.geteuid() == 0 else \
        ["sudo", "-n", "env", f"PYTHONPATH={env.get('PYTHONPATH', '')}", sys.executable]
    for reader in ("dht11_read.py", "ds18b20_read.py"):
        try:
            r = subprocess.run(prefix + [os.path.join(here, reader)], capture_output=True,
                               text=True, timeout=timeout, env=env)
            out = r.stdout.strip()
            if re.search(r"\d+\.\d C", out):
                DHT_LAST_ERROR = ""
                return out.splitlines()[-1]
            err = (r.stderr or out).strip().splitlines()
            DHT_LAST_ERROR = f"{reader}: {err[-1] if err else 'no output'}"
        except subprocess.TimeoutExpired:
            DHT_LAST_ERROR = f"{reader}: timed out after {timeout}s"
        except Exception as e:
            DHT_LAST_ERROR = f"{reader}: {e}"
        print(f"sensor: {DHT_LAST_ERROR}", file=sys.stderr)
    return None

_SENSOR_STARTED = False

def start_sensor_poll(every=60):
    """Background sampler: keeps room_reading() fresh so asking 'what's the
    temperature?' answers instantly instead of waiting on the 1-wire dance."""
    global _SENSOR_STARTED
    if _SENSOR_STARTED:
        return
    _SENSOR_STARTED = True
    def loop():
        while True:
            try:
                room_reading(max_age=0)
            except Exception as e:
                print(f"sensor poll: {e}", file=sys.stderr)
            time.sleep(every)
    threading.Thread(target=loop, daemon=True).start()

def act(intent, slot, color):
    """Do it, then say it like a person: notices 'already on', comments on the reading."""
    if intent in ("turn_on", "turn_off") and slot in WPI:
        on = intent == "turn_on"
        if device_on(slot) == on and slot != "room chime":
            return P.line("already_on" if on else "already_off", dev=P.device_name(slot))
        gpio(WPI[slot], (0 if on else 1) if ACTIVE_LOW[slot] else (1 if on else 0))
        return P.switched(slot, on) + (P.maybe("aside_late", 0.25) if on and P.is_late() else "")
    if intent == "turn_on" and slot == "mood light":
        chosen = color or "warm"
        rgb_set(chosen)
        return P.line("mood", color=chosen)
    if intent in ("turn_on", "turn_off") and slot == "__ALL__":
        on = intent == "turn_on"
        for name, wpi in WPI.items():
            gpio(wpi, (0 if on else 1) if ACTIVE_LOW[name] else (1 if on else 0))
        if not on:
            rgb_set("off")
        return P.line("all_on" if on else "all_off")
    if intent == "turn_off" and slot == "mood light":
        rgb_set("off")
        return P.line("mood_off")
    if intent == "mood_color" and slot == "mood light":
        if color:
            rgb_set(color)
            return P.line("mood", color=color)
        rgb_set("off")
        return P.line("mood_off")
    if intent == "presence_query":
        r = read_radar()
        if r.get("present") is True:
            d = r.get("distance_cm")
            return P.line("presence_yes", d=d) if d else P.line("presence_yes_nodist")
        if r.get("present") is False:
            return P.line("presence_no")
        return P.line("presence_down")
    if intent == "weather_query":
        t, hum = room_reading()
        return P.temperature(t, hum) if t is not None else P.line("sensor_down")
    if intent == "device_status":                      # "is the fan on?"
        if slot in WPI:
            on = device_on(slot)
            return f"{'Yes' if on else 'No'}, {P.NAME} - the {P.device_name(slot)} is {'on' if on else 'off'}."
        if slot == "mood light":
            c = rgb_color()
            return f"The mood light is {c}, {P.NAME}." if c else f"The mood light is off, {P.NAME}."
        intent = "status_query"                           # no device named: full report
    if intent == "status_query":
        parts = []
        for name in WPI:
            parts.append(f"the {P.device_name(name)} is {'on' if device_on(name) else 'off'}")
        r = read_radar()
        who = ("someone's in the room" if r.get("present") else
               "the room's empty" if r.get("present") is False else "the radar's quiet")
        t, _ = room_reading()
        temp = f", it's {t:g} degrees" if t is not None else ""
        return f"Here's the picture, {P.NAME}: " + ", ".join(parts) + temp + f", and {who}."
    if intent == "help_query":
        return P.line("help")
    return None                                             # unknown

def main():
    start_reminders()
    interactive = sys.stdin.isatty()
    lines = None if interactive else [line.strip() for line in sys.stdin if line.strip()]
    print("=" * 58)
    print(" MOMO - SMART HOME ASSISTANT (type 'quit' to exit)")
    print(" try: turn on the room light / is anyone in the room? /")
    print("      what's the temperature / make the mood light blue / status")
    print("=" * 58)
    stream = lines if lines else None
    def next_cmd():
        if lines is not None:
            return lines.pop(0) if lines else None
        return input("\nvoice> ").strip()
    while True:
        try:
            text = next_cmd()
        except (EOFError, IndexError):
            return
        if not text:
            continue
        if text.lower() in ("quit", "exit"):
            say("Goodbye!"); return
        status_pulse("listen"); tv("listening…")
        status_pulse("think")
        for step in split_steps(text):                     # multi-step commands
            intent, res = handle(step)
            if res is None:
                status_pulse("error")
                res = unknown_reply()
            else:
                status_pulse("ok")
            tv(res)
            say(res)
        if lines is not None and not lines:
            return


def voice_loop():
    """--voice: XIAO mic -> Whisper ASR -> NLU -> devices -> piper TTS."""
    here = os.path.dirname(os.path.abspath(__file__))
    start_reminders()
    print(" VOICE MODE: XIAO mic -> Whisper -> NLU -> devices -> piper")
    while True:
        try:
            input("\n[press Enter, then speak for 4 seconds] ")
        except EOFError:
            return
        status_pulse("listen"); tv("listening…")
        try:
            cap = subprocess.run(["python3", os.path.join(here, "xiao_capture.py"),
                                  "/tmp/command.wav"],
                                 capture_output=True, text=True, timeout=25)
            if cap.returncode != 0:
                status_pulse("error")
                tv("mic failed: " + ((cap.stderr or "no audio").strip()[-90:]))
                continue
            status_pulse("think")
            text = subprocess.run(["python3", os.path.join(here, "asr_whisper.py"),
                                   "/tmp/command.wav"],
                                  capture_output=True, text=True, timeout=300).stdout.strip()
        except Exception as e:
            status_pulse("error"); tv(f"voice stack error: {e}"); continue
        print(f'  [asr] "{text}"')
        if not text:
            status_pulse("error"); tv("I didn't catch that - try again.")
            continue
        for step in split_steps(text):
            intent, res = handle(step)
            if res is None:
                status_pulse("error")
                res = unknown_reply()
            else:
                status_pulse("ok")
            tv(res)
            say(res)

def jarvis_loop():
    """Clap (sound sensor on pin 16 / wPi 9) wakes Momo: 'Welcome back, sir.
    Momo at your service.' Then the typed command loop takes over.
    LANGS: MOMO_LANG=en/fr/ar picks the greeting; piper fr_FR / ar_JO voices
    exist - Kinyarwanda is roadmap (see ROADMAP_VISION_VOICE.md)."""
    lang = os.environ.get("MOMO_LANG", "en")
    greetings = {"en": "Welcome back, sir. Momo at your service. What would you like me to do?",
                 "fr": "Bienvenue, monsieur. Momo a votre service. Que puis-je faire pour vous?",
                 "ar": "Ahlan bik, sayidi. Momo fi khidmatik. Ma turiidu an af'al?"}
    start_reminders()
    print(f" MOMO MODE - clap (sound sensor, pin 16) or press Enter to wake")
    while True:
        try:
            if sys.stdin.isatty():
                input("\n[clap or press Enter] ")
            else:
                line = sys.stdin.readline()
                if not line:
                    return
        except (EOFError, KeyboardInterrupt):
            return
        status_pulse("listen")
        say(greetings.get(lang, greetings["en"]))
        tv(greetings.get(lang, greetings["en"]))
        print(" command> ", end="", flush=True)
        text = sys.stdin.readline().strip() if sys.stdin.isatty() else sys.stdin.readline().strip()
        if not text or text.lower() in ("quit", "exit"):
            say("Goodbye, sir.")
            return
        for step in split_steps(text):
            intent, res = handle(step)
            if res is None:
                status_pulse("error")
                res = unknown_reply()
            else:
                status_pulse("ok")
            tv(res)
            say(res)


if __name__ == "__main__":
    if "--voice" in sys.argv:
        voice_loop()
    elif "--jarvis" in sys.argv or "--momo" in sys.argv:
        jarvis_loop()                                   # Momo mode (--jarvis kept as alias)
    else:
        main()
