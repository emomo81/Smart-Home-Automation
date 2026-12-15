# ROADMAP — the unique-assistant vision, honest feasibility matrix

You asked for: Qwen3-TTS humanlike multilingual voice (en/fr/Kinyarwanda/ar),
Jarvis persona, vision (mood + outfit compliments), clap wake, calendar,
YouTube, genre music, rain-for-sleep, agent behavior.

## What is DONE tonight (demo-grade, tested)
| Feature | Status | Where |
|---|---|---|
| Clap wake "Welcome back, sir" | code ready | demo_agent.py --jarvis, sound sensor pin 16 |
| Sleep mode + rain sounds | code + 60s rain WAV ready | goodnight routine, rain_60s.wav (procedurally generated!) |
| Good morning routine | ready | wake intent |
| YouTube + genre music | ready (needs mpv+yt-dlp install) | yt_play.py |
| Calendar add/query | done earlier | calendar.json |
| Multi-step commands | done earlier | split_steps |
| Whisper ASR en/fr/ar | ready (install + XIAO flash) | asr_whisper.py |
| OLED room tv mirror | done | oled_tv.py |

## The honest feasibility matrix for the rest
| Wish | Verdict | Real path | Effort |
|---|---|---|---|
| Qwen3 TTS humanlike | NOT on the Pi. It is a big model; your board will not run it at usable speed | (a) keep piper on-device, (b) Qwen3/XTTS/ElevenLabs on a PC or cloud API for "premium voice" mode - the agent already speaks JSON, same trick as the NLU server | weekend |
| Voice CLONING | legal+ethical minefield; also GPU territory | skip for the project; demo "voice design" only if a cloud trial is clean | skip |
| Kinyarwanda TTS | NO existing voice anywhere (piper/Google/Eleven have none usable) | THIS IS YOUR GOLD: collect 2-5 h recorded Kinya speech, fine-tune a piper VITS voice. Nobody has done it publicly - a genuinely novel, publishable project for Rwanda | 3-6 weeks, best done with a school dataset |
| Kinyarwanda ASR | Whisper has weak Kinya; fine-tuning Whisper-small on Kinya audio is the real answer | same dataset, Whisper fine-tune | 2-4 weeks |
| Whisper multilingual (en/fr/ar) | WORKS NOW - tiny.en is English-only; switch model to "small" or "base" (multilingual) and pass language="auto" | one-line change in asr_whisper.py (MODEL="small") - slower, still OK | 30 min |
| Vision: mood detection | real but a sub-project; needs camera feed | XIAO SENSE camera (OV2640) -> JPEG over USB -> Pi-side small emotion ONNX model (fer2013-lite) -> compliment. 1-2 fps is enough for a demo | 1-2 weekends |
| Vision: outfit compliments | "good outfit" is subjective - no model is honest about it | CLIP-style image-text scoring with fun canned compliments ("sharp jacket today, sir") - it is entertainment, label it as such | 1 weekend, low marks risk |
| Jarvis AI-agent (LLM brain) | on-device: qwen2.5-0.5/1.5B via llama.cpp on your 16 GB board, ~3-8 s replies | or cloud API key (OpenRouter/Groq free tier) - agent already has the JSON structure for it | 1 weekend |
| True multi-step agent with memory | you HAVE multi-step + calendar now; "agent" = LLM planning loop on top | llm_agent.py that calls tools (act(), calendar, yt) | the natural v2 |

## Priority order I would actually do (post-submission)
1. Multilingual Whisper switch (30 min, huge demo win)
2. LLM brain via llama.cpp qwen2.5-1.5B (the "agent" feeling)
3. Kinyarwanda dataset + piper fine-tune (novel, Rwanda-relevant, report gold)
4. XIAO camera -> emotion -> compliment (the wow moment)
5. Cloud Qwen3/ElevenLabs voice mode (humanlike tier)

## What NOT to do
- Do not chase voice cloning for the project.
- Do not promise real-time Qwen3 TTS on the Pi - it will humiliate you in the demo.
- Do not let any of this touch the graded core: typed/model-first/devices works.
