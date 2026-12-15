# Momo: a voice-controlled smart home on an Orange Pi

[![Model on Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20Model-momo--smart--home--intent-yellow)](https://huggingface.co/emocodex/momo-smart-home-intent)
![Python](https://img.shields.io/badge/python-3.14-blue)
![Runs offline](https://img.shields.io/badge/runs-100%25%20local-green)

**Momo** is a personal room assistant. You talk to it, and it switches real devices, reads
sensors, keeps your calendar and chats back. It does all of this **locally on an Orange Pi 4
Pro**, with no cloud.

> Speech → **Whisper** (ASR) → **intent model + entity extraction** → devices and calendar →
> **piper** (TTS) → spoken reply

<p align="center">
  <img src="pi/previews/all_screens.png" alt="Momo's OLED screens: eyes, clock, cards and speech bubbles" width="640">
</p>

## What it can do

- **Control devices:** room light (relay), fan, chime and RGB mood light, through GPIO.
- **Read sensors:** temperature and humidity from a DHT11; room presence from an LD2410 radar.
- **Manage a calendar in natural speech:** add, look up, cancel and move events. Reminders
  are spoken, sent to Telegram and rung on the chime. Exports to `.ics`.
- **Run multi-step commands:** *"turn on the fan and remind me to call mum tomorrow at 5pm"*.
- **Hold a conversation:** follow-up questions, yes/no, "it" references, a personality, and
  free chat through a local LLM (Qwen2.5-1.5B, llama.cpp).
- **Run routines:** goodnight (lights off, fan on, blue night light, rain sounds) and good morning.
- **Play music** from YouTube, with pause, resume, volume and stop.
- **Show a face on a 0.96" OLED:** animated eyes, clock, sensor readings, device cards.

You can reach it from the **terminal**, a **phone web page**, **Telegram** (text and voice
notes, from anywhere) or a **microphone**.

## How it works

```
 Telegram / web / terminal / mic
              │  text  (voice → faster-whisper → text)
              ▼
     demo_agent.handle()  ── the brain, shared by every input
   ┌──────────┬──────────────┬─────────────┬────────────┬──────────┐
   ▼          ▼              ▼             ▼            ▼          ▼
 dialogue   NLU server     calendar      GPIO devices  routines   local LLM
 memory     :8000 (intent  calendar_     + DHT11 +     rain,      Qwen2.5
            model)         store.py      radar         YouTube    1.5B
              │
              ▼ reply → piper TTS (speaker) · OLED · Telegram
```

### The intent model

The language understanding is a **custom-trained TF-IDF + Logistic Regression classifier**
(scikit-learn, ~1 MB, millisecond inference). It recognises **13 intents**, including
`unknown` for refusing instead of guessing, and scores **96.6 %** on held-out data.

- 🤗 **Model card and download:** [emocodex/momo-smart-home-intent](https://huggingface.co/emocodex/momo-smart-home-intent)
- Training: [`nlp/train_intent.py`](nlp/train_intent.py) · Server: [`nlp/nlu_server.py`](nlp/nlu_server.py) · Write-up: [`nlp/NLP-WORKFLOW.md`](nlp/NLP-WORKFLOW.md)

```python
import joblib
from huggingface_hub import hf_hub_download
model = joblib.load(hf_hub_download("emocodex/momo-smart-home-intent", "intent.joblib"))
model.predict(["it is dark in here"])   # ['turn_on']
```

## Hardware

| Part | Role |
|---|---|
| Orange Pi 4 Pro (8-core A76/A55, 11 GB RAM) | Runs everything |
| Relay module | Room light |
| L9110 motor driver + fan | Room fan |
| Buzzer + S8050 transistor | Chime and reminders |
| RGB LED | Mood light (7 colours) |
| DHT11 (+10 kΩ pull-up) | Temperature and humidity |
| LD2410 mmWave radar | Room presence |
| SSD1306 0.96" OLED (I2C) | Momo's face |
| Speaker | piper voice, rain, music |
| XIAO ESP32-S3 Sense (optional) | Wi-Fi microphone |

Pin-by-pin wiring is in [`PROJECT_GUIDE.md` §2](PROJECT_GUIDE.md#2-hardware), and the
illustrated wiring guide is [`breadboard-build-guide.html`](breadboard-build-guide.html).

## Quick start

```bash
# 1. dependencies
sudo apt install -y mpv ffmpeg python3-serial
pip3 install --user --break-system-packages \
    fastapi uvicorn scikit-learn joblib requests \
    faster-whisper piper-tts yt-dlp python-periphery numpy pillow llama-cpp-python

# 2. train the intent model (or download it from Hugging Face)
cd nlp && python3 train_intent.py

# 3. terminal 1: the language model server
python3 nlu_server.py

# 4. terminal 2: Momo on Telegram (also drives speaker, OLED, reminders and sensors)
echo "<your BotFather token>" > ../pi/telegram_token.txt
cd ../pi && sudo python3 telegram_bot.py
```

No hardware? Open [`smart-home-sim.html`](smart-home-sim.html) in a browser to try the
pipeline on a simulated room, or visit `http://<pi-ip>:8000/` once the NLU server is running.

## Project layout

```
.
├── pi/                    runs on the Pi: the brain, front ends, drivers, voices
│   ├── demo_agent.py        decision ladder, devices, routines, dialogue
│   ├── telegram_bot.py      Telegram front end (text + voice notes)
│   ├── web_control.py       phone web page (:8080)
│   ├── calendar_store.py    date/time parsing, events, reminders, .ics
│   ├── asr_whisper.py       speech to text
│   ├── llm_chat.py          local LLM chat
│   ├── oled_tv.py           OLED animation engine
│   └── dht11_read.py, radar_presence.py, yt_play.py, …
├── nlp/                   the intent model
│   ├── train_intent.py      dataset generation + training + evaluation
│   ├── nlu_server.py        FastAPI: /api/v1/nlp-intent · /teach · /health
│   ├── upload_to_hf.sh      publish the model to Hugging Face
│   ├── hf/                  model card + example for the Hub
│   ├── model/               intent.joblib + meta.json
│   └── data/                commands.csv, corrections.csv, CLINC150
├── PROJECT_GUIDE.md       the full guide
├── smart-home-sim.html    browser simulator
└── breadboard-build-guide.html + *.svg   wiring diagrams
```

## Documentation

| Document | Contents |
|---|---|
| [`PROJECT_GUIDE.md`](PROJECT_GUIDE.md) | Everything: architecture, each stage, every feature, setup, configuration, performance, troubleshooting, limitations, phrase cheat sheet |
| [`nlp/NLP-WORKFLOW.md`](nlp/NLP-WORKFLOW.md) | How the intent model is built, served and improved |
| [`ROADMAP_VISION_VOICE.md`](ROADMAP_VISION_VOICE.md) | Future ideas and feasibility |
| [`breadboard-build-guide.html`](breadboard-build-guide.html) | Illustrated wiring guide |

## Performance (measured on the Pi)

| Step | Time |
|---|---|
| Device command | ~0.1 s |
| Intent model | a few ms, 96.6 % accuracy |
| piper speech | ~1.6 s per reply |
| Local LLM reply (1.5B) | ~7–10 s |

## Limitations

English first; the RGB light has no dimming; the DHT11 is fussy; the LLM is small and slow;
the services don't auto-start at boot yet. See
[`PROJECT_GUIDE.md` §16](PROJECT_GUIDE.md#16-honest-limitations).

## Credits

[faster-whisper](https://github.com/SYSTRAN/faster-whisper) ·
[piper](https://github.com/rhasspy/piper) ·
[Qwen2.5](https://huggingface.co/Qwen) via [llama.cpp](https://github.com/ggerganov/llama.cpp) ·
[scikit-learn](https://scikit-learn.org) ·
[CLINC150](https://huggingface.co/datasets/clinc_oos)
