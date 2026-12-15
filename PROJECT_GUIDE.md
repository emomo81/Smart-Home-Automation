# Momo: Voice-Enabled Smart Home and Workflow Assistant

The complete guide to the project: what it is, the hardware, the software, how every piece
works, how to set it up and run it, everything you can say to it, configuration,
measured performance, troubleshooting, and the honest limits.

> **The brief:** *"Combine Whisper (ASR), intent and entity extraction, and text-to-speech
> (TTS) to execute multi-step device commands and calendar updates through natural speech."*
>
> **How Momo meets it:**
> - Whisper turns speech into text.
> - A trained intent model plus entity extraction turns the text into meaning.
> - Momo carries out one or several steps: devices and/or calendar.
> - piper speaks the answer.
>
> Everything runs locally on the Orange Pi.

---

## Contents
1. [What Momo is](#1-what-momo-is)
2. [Hardware](#2-hardware)
3. [Software architecture](#3-software-architecture)
4. [The life of one command (step by step)](#4-the-life-of-one-command)
5. [Each stage in detail](#5-each-stage-in-detail)
6. [Every feature](#6-every-feature)
7. [The ways to talk to Momo](#7-the-ways-to-talk-to-momo)
8. [Every file in the project](#8-every-file-in-the-project)
9. [Installing from scratch](#9-installing-from-scratch)
10. [Running it day to day](#10-running-it-day-to-day)
11. [Configuration (environment variables)](#11-configuration)
12. [Why `sudo`, and how it's handled](#12-why-sudo-and-how-its-handled)
13. [Measured performance](#13-measured-performance)
14. [What has been tested](#14-what-has-been-tested)
15. [Troubleshooting](#15-troubleshooting)
16. [Honest limitations](#16-honest-limitations)
17. [Things you can say: cheat sheet](#17-things-you-can-say)

---

## 1. What Momo is

Momo is a personal room assistant. You talk to it by typing, by speaking, by Telegram
(from anywhere, including voice notes) or from a web page on your phone. It:

- **Controls real devices:** room light, fan, chime and RGB mood light.
- **Reads sensors:**
  - temperature and humidity from a DHT11;
  - room presence from an LD2410 radar.
- **Keeps a calendar:**
  - add, look up, cancel and move events, all in natural speech;
  - reminders are spoken aloud, sent to Telegram and rung on the chime;
  - the calendar exports to `.ics` for Google Calendar.
- **Runs multi-step commands**, for example "turn on the light **and** remind me to call
  Sarah tomorrow at 5".
- **Holds a conversation:**
  - asks follow-up questions ("the room is hot" → "Want the fan on?");
  - understands "yeah"/"nah";
  - remembers what "it" refers to;
  - has a personality;
  - chats about anything through a local LLM (no internet needed).
- **Runs routines:**
  - goodnight: lights off, fan on, blue night light, rain sounds, dimmed screen;
  - good morning: the reverse.
- **Plays music** from YouTube, with pause, resume, volume and stop.
- **Shows its face on an OLED:**
  - animated eyes, a clock and sensor readings;
  - animated cards when a device changes;
  - speech bubbles for its replies.

Its name is **Momo**. It calls you "sir" by default; change that with `MOMO_CALL_ME`.

---

## 2. Hardware

### 2.1 The board
**Orange Pi 4 Pro**, hostname `orangepi4pro`, user `orangepi`, LAN IP `192.168.1.79`.

| Part | Detail |
|---|---|
| CPU | 8 cores: **2 × Cortex-A76 @ 2.0 GHz** (fast) + **6 × Cortex-A55 @ 1.8 GHz** (efficient) |
| RAM | 11 GiB usable |
| OS | Linux 6.6 (sun60iw2), Python **3.14** |
| GPIO tool | **wiringOP** `gpio` command (wPi numbering) |

### 2.2 Everything wired to it

| Device | Physical pin(s) | wPi | Driven how | Notes |
|---|---|---|---|---|
| **Room light** (relay) | 11 | 5 | `gpio write 5 0/1` | **Active-low:** writing `0` turns it **ON** |
| **Room fan** (L9110 driver, IN+) | 29 | 19 | `gpio write 19 1/0` | Active-high |
| **Room chime** (buzzer via S8050 transistor) | 15 | 8 | `gpio write 8 1/0` | Also beeps for reminders |
| **RGB mood light** | 12 / 13 / 18 | 6 / 7 / 10 | R / G / B on/off | Digital only, no dimming. 7 colours are possible (see 6.2) |
| **DHT11** temperature + humidity | DATA → **7**, VCC → **1** (3.3 V), GND → GND | 2 (PL4, kernel gpio 356) | `dht11_read.py`, bit-banged | Needs a **10 kΩ pull-up** DATA↔VCC |
| **LD2410 radar** (presence) | radar TX → **10** (Pi RX), radar RX → **8** (Pi TX), VCC → 5 V | UART7 = `/dev/ttyS7` | `radar_presence.py` | OUT pin left unconnected |
| **OLED 0.96" SSD1306** 128×64 | VCC → **17**, GND → **9**, SDA → **3**, SCL → **5** | I2C bus **0**, address **0x3C** | `oled_tv.py`, raw I2C | No luma/smbus2 (both break on Python 3.14) |
| **Speaker** | Pi audio out (PulseAudio) | – | `paplay`/`aplay`/`mpv` | piper voice, rain, YouTube |
| **XIAO ESP32-S3 Sense** mic (optional) | USB-C or Wi-Fi `http://192.168.1.75` | – | `xiao_capture.py` | Currently **offline**; Telegram voice notes replace it |
| **DS18B20** (optional Plan B thermometer) | DATA → 16 | 9 | kernel 1-Wire | Used automatically if the DHT11 fails |
| Spare test pin | 33 | 22 | `dht_power_check.py` | A "poor man's multimeter" |

### 2.3 Wiring lessons learned (the hard way)
- **DHT11 "SENSOR SILENT"** means the sensor gave no response at all. It was a
  **loose GND/VCC jumper**; re-seating fixed it. Proven tools:
  - `sudo python3 dht11_read.py --probe` checks the Pi side (pin 7 plus the pull-up);
  - `python3 dht_power_check.py` checks the sensor's power without a multimeter.
- The DHT11 often needs **several attempts** (6 in the last good read) because Linux
  timing isn't precise. That's normal; the reader retries up to 10 times.
- Breadboard rails can be split in the middle. Make sure the blue (GND) rail really
  reaches a Pi GND pin.
- Pi GPIO pins accept **3.3 V only**. Never feed 5 V into a GPIO pin.

---

## 3. Software architecture

```
             ┌──────────────── INPUTS ────────────────┐
  keyboard   │ demo_agent.py (terminal)               │
  phone/web  │ web_control.py      (http://pi:8080)   │
  Telegram   │ telegram_bot.py (text + VOICE NOTES)   │
  XIAO mic   │ demo_agent.py --voice                  │
             └──────────────────┬─────────────────────┘
                                │ text (voice → faster-whisper → text)
                                ▼
                  demo_agent.handle(text, session)  ◄── the brain, shared by all inputs
        ┌───────────┬───────────┼────────────┬──────────────┬───────────────┐
        ▼           ▼           ▼            ▼              ▼               ▼
  conversation  NLU server   calendar     devices        routines        LLM chat
  memory, y/n   :8000        calendar_    GPIO via       goodnight,      llm_chat.py
  small talk,   TF-IDF+LR    store.py     `gpio`, DHT,   morning, rain,  Qwen2.5-1.5B
  comfort       13 intents   JSON + .ics  radar          YouTube         (local)
        └───────────┴───────────┴────────────┴──────────────┴───────────────┘
                                │ reply text
              ┌─────────────────┼──────────────────┬─────────────────┐
              ▼                 ▼                  ▼                 ▼
         piper TTS →       OLED (oled_tv)      Telegram text     personality.py
         Pi speaker        cards + bubble      + OGG voice note  makes it sound human
```

**Processes that run:**

| Process | Port | Started with | Job |
|---|---|---|---|
| `nlp/nlu_server.py` | **8000** | `python3 nlu_server.py` (in `nlp/`) | Serves the trained intent model over HTTP |
| `pi/telegram_bot.py` | – | `sudo python3 telegram_bot.py` (in `pi/`) | Telegram front end. It loads demo_agent, which runs the OLED, reminder and sensor threads |
| `pi/web_control.py` (optional) | **8080** | `sudo python3 web_control.py` | Phone web page front end |
| `pi/demo_agent.py` (optional) | – | `sudo python3 demo_agent.py [--voice / --momo]` | Terminal front end |

Background threads inside whichever front end is running:
- **reminders:** checks every 5 s;
- **sensor sampler:** reads the DHT11 every 60 s;
- **OLED renderer:** about 12 fps, polling device status every 3 s;
- **warm-up:** loads Whisper, piper and the LLM at startup.

---

## 4. The life of one command

Example: you send **"turn on the fan and remind me to call mum tomorrow at 5pm"** on Telegram.

1. **Receive:** `telegram_bot.py` long-polls Telegram and gets the message. It shows
   "typing…" in the chat right away.
2. **Split into steps:** `split_steps()` cuts the sentence at "and", but only when a
   command verb follows. "rock and roll" stays one step. Result:
   `["turn on the fan", "remind me to call mum tomorrow at 5pm"]`.
3. **For each step, `handle(step, session=chat_id)`:**
   1. Prints `[you] "…"` in the terminal.
   2. Takes an OLED "before" snapshot of every device.
   3. Runs `_handle()`, the decision ladder (section 5.4):
      - **Step 1:** the NLU server returns `turn_on`, slot `room fan`, confidence 0.9x. `act()`
        writes `gpio write 19 1` and replies "Switching on the fan. You'll feel it in a moment."
        (a phrase picked at random from `personality.py`, never the same one twice in a row).
      - **Step 2:** the NLU says `calendar_add`, and the rules agree. `calendar_store` extracts:
        - title "call mum";
        - date tomorrow;
        - time 17:00.

        It saves the event to `calendar.json` and replies "Added: call mum, tomorrow at
        5 PM."
   4. Compares devices after the step. The fan changed, so the OLED shows a **ROOM FAN ON**
      card with a spinning fan icon.
   5. `personalize()` swaps "sir" for your `MOMO_CALL_ME` name, and the reply is logged
      if Momo didn't understand.
4. **Answer, four ways at once:**
   - the reply text goes back to Telegram;
   - `say_async()` speaks it on the Pi speaker (piper, voice already in memory);
   - `reply_voice_async()` sends a Telegram **voice note** (piper → ffmpeg → OGG/Opus);
   - `tv()` shows it on the OLED as a speech bubble, after the device card.
5. **Later:** the reminder thread sees "call mum" coming up:
   - **10 minutes before:** it says "Reminder, sir: call mum in 10 minutes…", rings the chime,
     pulses the RGB blue, shows the message on the OLED and sends it to every Telegram chat
     that has talked to the bot;
   - **at 17:00:** it does the same with "It's time, sir: call mum."

---

## 5. Each stage in detail

### 5.1 Speech to text (ASR): `asr_whisper.py`
- **Engine:** **faster-whisper**, model **`base`**, `int8` quantised, on the CPU.
- **Settings:**
  - `language="en"` (skips language detection, so it's faster and doesn't misdetect short
    commands);
  - `vad_filter=True` (cuts silence).
- **Loaded once** and kept in memory (`load_model()`). The first load takes about 7–8 s;
  later transcriptions are fast.
- **Multilingual:** `WHISPER_LANG=auto` detects French and Arabic. `WHISPER_MODEL=small`
  gives better accuracy but is slower.
- **Fallback:** the `openai-whisper` command line, if faster-whisper isn't installed.
- **Input sources:** Telegram voice notes (OGG → ffmpeg → 16 kHz WAV), the XIAO mic
  (`xiao_capture.py`, 4 s at 16 kHz), or any WAV file.

### 5.2 Intent recognition (NLU): `nlp/`
- **Model:** **TF-IDF + Logistic Regression** (scikit-learn), saved as
  `nlp/model/intent.joblib`.
- **13 intents:** `turn_on`, `turn_off`, `mood_color`, `device_status`, `status_query`,
  `presence_query`, `weather_query`, `help_query`, `calendar_add`, `calendar_query`,
  `calendar_delete`, `calendar_move`, `unknown`.
- **Training data** (`nlp/train_intent.py` → `nlp/data/commands.csv`, 3,930 rows):
  - templates × every device alias × noise (filler words, contractions, casing, typos);
  - hand-written idioms ("kill the lights", "I'm melting");
  - calendar templates;
  - **CLINC150** out-of-scope sentences, which teach the model to say "unknown" instead of
    guessing. Calendar-like CLINC rows are filtered out so they don't clash.
- **Accuracy:** **96.6 %** on held-out test data.
- **Confidence threshold 0.45:** anything below it becomes `unknown`. Momo refuses rather
  than guesses.
- **Served** by `nlp/nlu_server.py` (FastAPI, port 8000):
  - `POST /api/v1/nlp-intent {"text": …}` returns intent, slot, colour, entities,
    confidence and source (`model`/`rule`/`threshold`);
  - `POST /teach` appends corrections to `data/corrections.csv` (the learning flywheel);
  - `GET /health` reports the model version and classes;
  - `GET /` serves `smart-home-sim.html`, the browser simulator.
- **Rule arbitration on top of the model:**
  - colour words + "light" → `mood_color`;
  - for calendar or unknown intents, `calendar_store.rule_intent()` decides between
    add, query, delete and move.
- **Slot filling** (which device), from a gazetteer:
  - light: light, lamp, bulb…
  - fan: fan, ceiling fan…
  - chime: chime, buzzer, bell…
  - mood light: mood, rgb, ambient…

  The longest match wins, so "mood light" beats "light".

### 5.3 Entity extraction for the calendar: `calendar_store.py`
Standard library only, no ML. `parse_when()` understands:
- **relative times:** "in 30 seconds", "in 30sec", "in 5 min", "in 2 hours", "in 3 days",
  "in a week";
- **days:** "today", "tomorrow", "tonight", "Friday", "next Monday", "this weekend";
- **dates:** "December 20", "the 3rd", "20th of December";
- **times:** "5pm", "5:30", "17:00", "noon", "midnight", "morning/afternoon/evening".

`extract_title()` strips the command words and the time words, so "remind me to call mum
tomorrow at 5" becomes **"call mum"**. `entities(intent, text)` gives title, date and time
appropriate to each intent.

### 5.4 The decision ladder: `demo_agent._handle()`
Each sentence goes down this ladder, and **the first rung that claims it wins**:

1. **Pending question.** If Momo asked something (fan? which device? what colour? when?),
   your answer goes there. "yeah/yh/sure/ok" means yes; "nah/no/not now" means no. Questions
   expire after 120 s.
2. **Small talk:** hi, thanks, ok, how are you, what time is it, what's the date, who are you,
   bye.
3. **A stray "yes/no"** of 3 words or fewer with nothing pending gets a friendly "nothing
   pending" reply.
4. **Comfort talk:**
   - "it's hot in here" → reads the temperature, then **asks** whether to turn the fan on;
   - "it's cold" → offers to turn the fan off;
   - "it's dark" → offers the light;
   - "too bright" → offers to turn it off;
   - "I'm tired" → offers sleep mode;
   - "I'm bored" → offers music.
5. **NLU model** call (section 5.2).
6. **Calendar:** add, query, delete or move. If an add has no date, Momo asks "When is it?"
7. **Routines** (only when no device is named):
   - goodnight / bedtime → sleep routine;
   - rain on / rain off;
   - good morning → wake routine, then offers to read today's calendar.
8. **Music:** play YouTube, your favourite genre, pause, resume, volume up/down, stop.
9. **Missing device:**
   - a bare "stop" stops the rain or music;
   - "turn it off" uses the last device you mentioned;
   - an unknown device → "I can't control X";
   - otherwise Momo asks "Which one: light, fan, chime or mood light?"
10. **Colour handling:** a missing colour → Momo asks which; an impossible colour (brown,
    grey…) → Momo lists the 7 it can do.
11. **`act()`:**
    - switches the GPIO;
    - notices "already on/off";
    - comments on readings ("A little warm in here");
    - answers presence, status and help.
12. **Weather follow-up:** after reading a warm temperature, Momo offers the fan.
13. **Nothing matched** → the **LLM** answers (section 6.9). If the LLM is off, a polite
    "I didn't catch that" is given and the sentence goes into `missed_commands.csv` for
    retraining.

### 5.5 Text to speech: piper
- **piper-tts 1.9**, voice **`en_US-amy-medium`** (`pi/en_US-amy-medium.onnx`, 63 MB). A
  French voice, `fr_FR-tom-medium`, is also present.
- **Loaded once in-process** (`PiperVoice.load`), shared between the Pi speaker and
  Telegram, and guarded by a lock. A reply takes about 1.6 s instead of about 4 s.
- **Playback:** `paplay` to the logged-in user's PulseAudio, falling back to `aplay`.
  `_SAY_LOCK` stops Momo talking over itself.
- **Telegram:** the WAV goes through ffmpeg to **OGG/Opus**, sent as a real voice note in a
  background thread, so the text reply isn't delayed.

### 5.6 The OLED screen: `oled_tv.py`
A small animation engine that draws 128×64 1-bit frames with Pillow and sends them over raw
I2C (`os.write` + `ioctl`). Only the 8-pixel rows that changed are sent, which keeps the bus
quiet.

| Screen | When | What you see |
|---|---|---|
| **Boot** | Start | Eyes open, then "M O M O" types itself out |
| **Home** | Idle | **Momo's eyes** blink and glance around; big clock with a blinking colon and a seconds bar; date; device icons (filled = on); the bottom line switches every 5 s between **temperature/humidity** and your **next event** |
| **Device card** | A device changed | Slides in: big animated icon (**fan spins**, bulb glows, bell swings, mood light pulses), device name, **ON/OFF** or colour, plus a countdown bar. Also for temperature, calendar actions, "ALL ON/OFF" and sleep mode |
| **Speech bubble** | Every reply | Reply text in a bubble with a tail pointing at a tiny Momo face; long replies scroll |
| **Listening** | Voice capture | Wide eyes and moving sound bars |
| **Thinking** | LLM working | Eyes look up, with bouncing dots |
| **Sleep** | Goodnight | Closed eyes, floating Z's, moon and stars, **panel dimmed**. Ends with good morning or when the light turns on |

**Burn-in protection:** the whole picture shifts by 1 pixel every 2 minutes, and the sleep
scene drifts. A new command always interrupts an old speech bubble.

### 5.7 Personality: `personality.py`
- **Phrase banks:** about 40 situations, each with several wordings. A no-repeat memory means
  you never hear the same line twice in a row.
- **Context-aware:**
  - time of day ("Good evening");
  - "Welcome back" after 2 hours away;
  - late-night remarks;
  - temperature comments (cool, comfortable, warm, hot);
  - "already on" notices.
- **Your name:** `MOMO_CALL_ME="Emmanuel"` replaces every "sir".

---

## 6. Every feature

### 6.1 Devices
- **"turn on/off the light / fan / chime / mood light"**, with many synonyms (lamp, bulb,
  ceiling fan, buzzer, rgb…).
- **"turn it off"** uses the last device you talked about.
- **"is the fan on?" / "is the mood light on?"** answers yes/no, or names the colour.
- **"turn everything off"**, status reports, and "is the fan on?".
- Momo notices "it's already on".

### 6.2 Mood light colours
- **Red, green, blue, white, yellow** (also "warm"/"orange"), **purple** (also
  magenta/violet/pink) and **cyan** (also teal/aqua/turquoise). These are every combination
  of three on/off LEDs.
- "make the mood light" with no colour → Momo asks which.
- "make it brown" → explains which 7 colours it can make.

### 6.3 Sensors
- **"what's the temperature?"** reads the DHT11 (temperature and humidity):
  - a background sampler refreshes it every 60 s, so answers are instant;
  - the last good value is kept if a read fails;
  - the DS18B20 is the fallback.
- **"is anyone in the room?"** reads the LD2410 radar: moving or still person, or empty.

### 6.4 Calendar
- **Add:**
  - "remind me to call mum tomorrow at 5";
  - "add dentist on Friday at 3pm";
  - "meeting in 30 seconds".
- **Look up:**
  - "what's on my calendar today / tomorrow / this week / next week";
  - "what's next".
- **Cancel:** "cancel the dentist", "cancel it" (the next upcoming event).
- **Move:** "move the dentist to Monday at 10" (keeps the date if you only change the time).
- **Reminders:**
  - a heads-up 10 minutes before (`MOMO_REMIND_MIN`), only if the event was added more than
    10 minutes ahead;
  - "It's time" at the start;
  - each one is spoken, sent to Telegram, rung on the chime, pulsed blue on the RGB and shown
    on the OLED;
  - a 5-second check means "in 30 seconds" fires on time.
- **Export:** "export my calendar" writes `pi/calendar.ics` for Google or Apple Calendar.
- **Storage:** `pi/calendar.json` (set with `MOMO_CALENDAR`).

### 6.5 Routines
- **Goodnight** ("goodnight", "bedtime", "I'm going to sleep"):
  - light and chime **off**;
  - **fan on**;
  - **RGB blue**;
  - **rain sounds** looping;
  - OLED goes to sleep mode (dimmed).
- **Good morning** ("good morning", "I'm awake"):
  - rain off, RGB off, fan off;
  - light **on**;
  - the OLED wakes;
  - Momo offers to read today's calendar.

### 6.6 Rain sounds
- `pi/rain_60s.wav` is **procedurally generated** brown-noise rain, made by code in the repo.
- Played on a loop by `mpv` (PulseAudio, then ALSA), falling back to a `paplay` loop.
- A 2-second liveness check confirms it really started.
- Stopped cleanly, including its process group, by "stop the rain" or a bare "stop".

### 6.7 Music: `yt_play.py`
- **"play <anything> on YouTube"** and **"play my favourite genre"** (`FAVORITE_GENRE`,
  default country music).
- Uses `yt-dlp` search, with audio by `mpv`.
- **"pause / resume / volume up / volume down / stop the music"**.

### 6.8 Conversation
- **Follow-up questions:** fan when hot, which device, what colour, when for an event,
  reading the calendar after good morning.
- **Yes/no understanding:** yes, yeah, yh, yep, sure, ok, go ahead, do it… and no, nah, not
  now, never mind…
- **Pronouns:** "turn it off".
- **Small talk** with time and date answers.

### 6.9 Free chat with a local LLM: `llm_chat.py`
- **Model:** **Qwen2.5-1.5B-Instruct**, 4-bit GGUF (1.1 GB, `pi/models/`), run by
  **llama.cpp** (llama-cpp-python, compiled on the Pi). **Fully offline.**
- **Only used when the sentence isn't a command,** so commands stay instant. Examples:
  - "tell me a joke";
  - "what's the capital of Rwanda";
  - "I feel stressed".
- **What it's given:**
  - the Momo persona;
  - **live room facts** (time, devices, temperature, today's calendar);
  - the **last 6 exchanges** of your chat.
- **How it's tuned:**
  - pinned to the 2 fast A76 cores;
  - the persona prefix is cached;
  - warmed up at startup;
  - replies capped at about 45 words for speech.
- **Guards:**
  - it can't claim to switch devices; if it tries, the reply becomes "just say *turn on the
    fan*";
  - it never invents room states;
  - markdown and emojis are stripped.
- **The 0.5B model** is also downloaded. It's twice as fast but noticeably worse, so 1.5B is
  the default.

### 6.10 Learning from mistakes
- Every sentence Momo didn't understand goes into `pi/missed_commands.csv` (time, text,
  intent).
- Use that file, plus `/teach` corrections, to retrain: `python3 nlp/train_intent.py`.

---

## 7. The ways to talk to Momo

| Interface | Start | Use |
|---|---|---|
| **Telegram** (main) | `cd ~/Downloads/project/pi && sudo python3 telegram_bot.py` | Type, or **send a voice note**: the phone is the microphone. You get the text reply plus a voice note back. The quick-reply keyboard has 12 common commands; `/start`, `/status` and `/help` also work |
| **Web page** | `sudo python3 web_control.py`, then open `http://192.168.1.79:8080` on a phone on the same Wi-Fi | 14 quick buttons plus a text box. Full pipeline on every tap |
| **Terminal** | `sudo python3 demo_agent.py` | Type commands. Also works scripted: `echo "turn on the light" \| python3 demo_agent.py` |
| **Momo mode** | `sudo python3 demo_agent.py --momo` | Press Enter to "wake" Momo, which greets you; then type a command |
| **Voice mode** | `sudo python3 demo_agent.py --voice` | Press Enter, speak for 4 s into the XIAO mic, and Whisper does the rest |
| **Browser simulator** | Open `http://<pi>:8000/` | `smart-home-sim.html` with simulated devices, using the real model |

The Telegram token lives in `pi/telegram_token.txt` (or `~/Downloads/telegram_token.txt`, or
the `TELEGRAM_BOT_TOKEN` variable). Don't share it.

---

## 8. Every file in the project

### `pi/`: runs on the Pi
| File | What it does |
|---|---|
| `demo_agent.py` | **The brain.** Decision ladder, devices, routines, rain, music, conversation, sensors, reminders, OLED wiring, terminal/voice/Momo modes |
| `telegram_bot.py` | Telegram front end: long polling, voice notes in and out, notifications, warm-up |
| `web_control.py` | Phone web page on port 8080 |
| `calendar_store.py` | Calendar: date/time parsing, add/query/delete/move, reminders, `.ics` export, rules |
| `personality.py` | Momo's phrase banks and human touches |
| `llm_chat.py` | Local LLM chat (llama.cpp + Qwen2.5) |
| `oled_tv.py` | OLED driver and animation engine (all screens, `--preview` mode) |
| `asr_whisper.py` | Whisper speech-to-text |
| `dht11_read.py` | DHT11 bit-bang reader (two capture strategies, 10 retries, `--probe`, `--debug`, `--loop`) |
| `dht_power_check.py` | Checks the DHT11's power and ground using pin 33, no multimeter |
| `ds18b20_read.py` | Plan B thermometer (kernel 1-Wire) |
| `radar_presence.py` | LD2410 radar reader (`--once`, `--scan`, auto-baud) |
| `yt_play.py` | YouTube search and play, pause, resume, volume, stop |
| `xiao_capture.py` | Records 4 s from the XIAO mic (USB serial or Wi-Fi) |
| `xiao_mic_server.ino` | Arduino sketch: XIAO as a Wi-Fi microphone |
| `en_US-amy-medium.onnx` + `.json` | English piper voice |
| `fr_FR-tom-medium.onnx` + `.json` | French piper voice |
| `models/qwen2.5-1.5b-instruct-q4_k_m.gguf` | The LLM (1.1 GB) |
| `models/qwen2.5-0.5b-instruct-q4_k_m.gguf` | The smaller LLM (491 MB, optional, can be deleted) |
| `rain_60s.wav` | Generated rain sound |
| `calendar.json` | Your events |
| `missed_commands.csv` | Sentences Momo didn't understand |
| `mic_url.txt` | XIAO Wi-Fi mic address |
| `telegram_token.txt` | Telegram bot token (**secret**) |
| `previews/` | PNGs of every OLED screen (`python3 oled_tv.py --preview previews/`) |

### `nlp/`: the language model
| File | What it does |
|---|---|
| `train_intent.py` | Builds the dataset and trains and evaluates the model, writing `model/` |
| `nlu_server.py` | FastAPI server for the model (port 8000) |
| `model/intent.joblib`, `model/meta.json` | The trained model, plus classes, devices, colours and threshold |
| `data/commands.csv` | Generated training data |
| `data/corrections.csv` | Corrections taught through `/teach` |
| `data/external/…`, `download_external.py` | CLINC150 public dataset |
| `train_transformer.py` | Optional upgrade path (DistilBERT → ONNX) |
| `build_model.ipynb`, `nlp_workflow.ipynb`, `NLP-WORKFLOW.md` | Notebooks and write-up of the NLP process |

### Project root: documentation and design
| File | What it is |
|---|---|
| `PROJECT_GUIDE.md` | **This guide** |
| `breadboard-build-guide.html` | Full wiring guide (generated by `gen_guide_html.py`) |
| `project7_breadboard.svg`, `project7b_extras.svg`, `project7_dht_fix.svg`, `project7_fixes.svg`, `project4_breadboard.svg`, `breadboard_anatomy.svg` | Wiring diagrams (generated by `gen_diagrams.py`) |
| `smart-home-sim.html` | Browser simulator of the room |
| `bench_check.sh`, `bench_check_7b.sh` | Hardware bench test scripts |
| `TOMORROW.md` | The original integration and demo checklist |
| `ROADMAP_VISION_VOICE.md` | Future ideas and an honest feasibility table |
| `xiao_mic/xiao_mic.ino` | Simpler XIAO USB mic sketch |
| `uploads/` | Photos and screenshots |

---

## 9. Installing from scratch

```bash
# system packages
sudo apt install -y mpv ffmpeg python3-serial
# wiringOP (gpio command) - already built in ~/Downloads/wiringOP

# Python packages (user install; Momo makes them visible under sudo, see section 12)
pip3 install --user --break-system-packages \
    fastapi uvicorn scikit-learn joblib requests \
    faster-whisper piper-tts yt-dlp python-periphery numpy pillow
# local LLM runtime (compiles llama.cpp, ~15-30 min on this board)
CMAKE_ARGS="-DGGML_NATIVE=ON" pip3 install --user --break-system-packages llama-cpp-python

# LLM model (1.1 GB)
cd ~/Downloads/project/pi && mkdir -p models && python3 -c "
from huggingface_hub import hf_hub_download
hf_hub_download('Qwen/Qwen2.5-1.5B-Instruct-GGUF','qwen2.5-1.5b-instruct-q4_k_m.gguf',local_dir='models')"

# train the intent model (once, or after adding data)
cd ~/Downloads/project/nlp && python3 train_intent.py

# Telegram: talk to @BotFather -> /newbot -> paste the token
echo "123456:ABC..." > ~/Downloads/project/pi/telegram_token.txt
```

The Whisper `base` model downloads itself on first use (about 75 MB, internet needed once).

---

## 10. Running it day to day

**Two terminals:**

```bash
# terminal 1 - the language model server (leave running)
cd ~/Downloads/project/nlp && python3 nlu_server.py
```
```bash
# terminal 2 - Momo on Telegram (also drives speaker, OLED, reminders, sensors)
cd ~/Downloads/project/pi && sudo python3 telegram_bot.py
```

Wait about 15–20 s after `telegram bot polling...` for Whisper, piper and the LLM to warm up.
Stop with **Ctrl-C**.

**After changing any `.py` file**, restart the bot. After retraining the model, restart
`nlu_server.py`.

> Always `cd` into the right folder first (`pi/` or `nlp/`), or use full paths. Running
> `python3 oled_tv.py` from `~/Downloads/project` fails with "No such file".
>
> Old copies of some scripts also sit directly in `~/Downloads/`. They're **stale**, so use
> the ones in `~/Downloads/project/`.

**Handy one-off tools** (from `pi/`):
```bash
sudo python3 dht11_read.py            # one temperature/humidity reading
sudo python3 dht11_read.py --probe    # prove pin 7 + pull-up work
python3 dht_power_check.py            # check DHT11 power/ground without a meter
sudo python3 oled_tv.py               # 45 s tour of every OLED screen
python3 oled_tv.py --preview previews/   # PNGs of every screen, no hardware
python3 radar_presence.py --once      # one presence reading
python3 llm_chat.py "tell me a joke"  # test the LLM alone
python3 asr_whisper.py some.wav       # test Whisper alone
python3 yt_play.py "lofi" --first     # test music alone
```

---

## 11. Configuration

Set these before the command, e.g. `sudo MOMO_CALL_ME=Emmanuel python3 telegram_bot.py`.

| Variable | Default | Effect |
|---|---|---|
| `MOMO_CALL_ME` | `sir` | What Momo calls you |
| `MOMO_REMIND_MIN` | `10` | Minutes of heads-up before an event |
| `MOMO_CALENDAR` | `pi/calendar.json` | Calendar file |
| `MOMO_LLM` | `1` | `0` turns free chat off |
| `MOMO_LLM_MODEL` | `pi/models/qwen2.5-1.5b…gguf` | Use another GGUF (e.g. the 0.5B) |
| `MOMO_LLM_THREADS` | `2` | CPU threads for the LLM (2 is fastest here) |
| `MOMO_LLM_TOKENS` | `60` | Maximum reply length |
| `MOMO_LANG` | `en` | Momo-mode greeting language (`en`/`fr`/`ar`) |
| `MOMO_MIC_URL` | – | XIAO Wi-Fi mic address |
| `MOMO_OLED_BUS` | `0` | I2C bus of the OLED |
| `WHISPER_MODEL` | `base` | `tiny`, `base`, `small`… |
| `WHISPER_LANG` | `en` | `auto` to detect fr/ar |
| `FAVORITE_GENRE` | `country music` | What "play my favourite genre" plays |
| `TELEGRAM_BOT_TOKEN` | – | Alternative to `telegram_token.txt` |

---

## 12. Why `sudo`, and how it's handled

**Why root is needed:**
- `/dev/gpiochip*` (DHT11) and `/dev/i2c-*` (OLED) belong to root;
- the radar UART and some GPIO modes need privileges.

So the front ends run with `sudo`. That causes three problems, all solved in code:

| Problem under sudo | Fix |
|---|---|
| Root's Python can't see packages pip installed in `~/.local` (faster-whisper, piper, periphery, llama-cpp) | `_sudo_user_packages()` in demo_agent adds the real user's site-packages, `PYTHONPATH`, `PATH` and `HF_HOME` (so Whisper isn't downloaded again). `dht11_read.py` does the same itself |
| Root can't reach the user's **PulseAudio**, so there's no sound | `audio_env()` points every player at `/run/user/1000/pulse/native` plus the user's cookie |
| `sudo -n` inside the bot wiped the environment, so the DHT11 reader couldn't load periphery | When already root, the reader runs directly with the right `PYTHONPATH` |

---

## 13. Measured performance
(On this Orange Pi, measured during development.)

| Step | Time |
|---|---|
| Device command (typed) | **~0.0–0.1 s** to switch, plus speech |
| piper speech synthesis (voice cached) | **~1.6 s** per reply (was ~3.9 s when reloaded each time) |
| Whisper `base` first load / later | ~7–8 s once / fast afterwards |
| LLM 1.5B load + warm-up | ~15 s at startup |
| LLM 1.5B reply | **~7–10 s** typical, up to ~27 s for long explanations |
| LLM 0.5B reply (alternative) | ~3–5 s typical, lower quality |
| NLU model | 96.6 % held-out accuracy, about milliseconds per sentence |
| OLED status snapshot | 0.03 s |
| Reminder precision | "in 30 seconds" fired at exactly 30.0 s |
| DHT11 read | a few seconds, sometimes several attempts |

**Heat:** the CPU reached **86 °C** during LLM benchmarks and throttles. A heatsink or fan
makes LLM replies faster and steadier.

---

## 14. What has been tested
Tested on the real hardware as the `orangepi` user, with device states restored after every
test:
- **Calendar:** add, query, delete and move; reminders at 30 s.
- **Devices:** all of them, plus the RGB colours.
- **Routines:** goodnight and morning, including rain playback under sudo.
- **Dialogue:** hot → fan question → "yh", pronouns, and colour questions.
- **Personality:** phrasing and no-repeat.
- **Missed-command log.**
- **LLM:** quality and speed of both model sizes.
- **Voice loop:** with piper-generated WAVs, because the XIAO mic is offline.
- **OLED:** run through Momo with a recording fake panel (every card, bubble and sleep mode
  checked frame by frame), and the **real panel tour** finished with "oled OK".
- **DHT11:** pin path proven with `--probe`, and after re-seating the wiring it read
  **25.2 °C, 68.2 % RH**.
- **By you:** Telegram replies, voice notes, spoken replies and reminders.

---

## 15. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `can't open file …/project/xyz.py` | Wrong folder: `cd ~/Downloads/project/pi` first |
| "I didn't catch that" for everything | `nlu_server.py` isn't running: start it in `nlp/` |
| No sound under sudo | Make sure you're logged into the desktop session (PulseAudio runs as `orangepi`); test with `paplay pi/rain_60s.wav` |
| `ModuleNotFoundError` under sudo | Package not installed for the user: `pip3 install --user --break-system-packages <pkg>` |
| Temperature "sensor down" / OLED shows `-- °C` | Run `sudo python3 dht11_read.py`. **SENSOR SILENT** → re-seat GND/VCC (`dht_power_check.py`); `--probe` fails → check pin 7 / pull-up |
| OLED blank | `sudo python3 oled_tv.py`; check pins 17/9/3/5 and that `i2cdetect -y 0` shows `3c` |
| Radar says nothing | `python3 radar_presence.py --scan`; check TX↔RX are crossed (pins 10/8) and 5 V |
| Rain or YouTube silent | Install `mpv`/`yt-dlp`; check the network for YouTube |
| LLM replies slow | Normal: 7–10 s. Cool the CPU; or use the 0.5B; or `MOMO_LLM=0` |
| Telegram slow first reply | The warm-up is still loading (~20 s after start) |
| Reminder didn't fire | The bot must be running at that time; the event must have a time (not all-day) |
| Old behaviour after an update | Restart the bot (Ctrl-C, then start it again) |

---

## 16. Honest limitations
- **Clap wake isn't wired yet.** `--momo` mode says "clap or press Enter", but only **Enter**
  wakes it today. The sound sensor on pin 16 is planned in `TOMORROW.md`.
- **The XIAO microphone is offline,** so live voice uses **Telegram voice notes**, a real
  Whisper pipeline with the phone as the mic.
- **The RGB has no dimming:** 7 colours, on/off only.
- **The DHT11 is fussy** (retries, loose wires) and its accuracy is ±2 °C / ±5 % RH.
- **The LLM is small:**
  - it's sometimes wrong (it once thought midday was late at night);
  - it takes 7–10 s;
  - while it's answering, the next command waits.
- **Languages:** English is primary; French voice and Whisper `auto` exist. **Kinyarwanda has
  no TTS voice anywhere.** Building one is a roadmap research project
  (`ROADMAP_VISION_VOICE.md`).
- **Not a service yet:** the bot and NLU server run in terminals and don't auto-start at boot.
  A systemd service would be the next step.
- **Secrets:** `telegram_token.txt` is plain text; keep the folder private.

---

## 17. Things you can say

```
DEVICES        turn on the light · switch off the fan · turn on the chime · turn it off
               turn everything off · is the fan on? · is the mood light on? · status
MOOD LIGHT     make the mood light purple · set the rgb to cyan · turn off the mood light
SENSORS        what's the temperature? (gives humidity too) · is anyone in the room?
CALENDAR       remind me to call mum tomorrow at 5pm · add gym in 2 minutes
               dentist on Friday at 3 · what's on my calendar today / this week · what's next
               move the dentist to Monday at 10 · cancel the dentist · cancel it
               export my calendar
MULTI-STEP     turn on the light and remind me to call Sarah tomorrow at 5
               turn off the fan, then make the mood light blue
ROUTINES       goodnight · bedtime · I'm going to sleep · good morning · I'm awake
RAIN           play rain sounds · stop the rain · stop
MUSIC          play my favorite genre of music · play Burna Boy on YouTube
               pause the music · resume the music · volume up · volume down · stop the music
CONVERSATION   it's hot in here (→ "want the fan?" → yeah) · it's dark · I'm tired · I'm bored
               hi · thanks · how are you · what time is it · what's the date · who are you
FREE CHAT      tell me a joke · what's the capital of Rwanda · I feel stressed today
               why is the sky blue · give me a dinner idea
```
