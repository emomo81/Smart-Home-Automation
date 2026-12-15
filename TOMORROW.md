# TOMORROW — 60-minute integration checklist (in this exact order)

Everything below is already WRITTEN and TESTED where it can be tested without
your hardware. Copy `pi/` to the Pi and go.

## 0. Copy the new files (2 min)
```
scp pi/demo_agent.py pi/rain_60s.wav pi/yt_play.py pi/oled_tv.py \
    pi/dht11_read.py pi/ds18b20_read.py pi/xiao_capture.py pi/asr_whisper.py \
    pi/calendar_store.py pi/web_control.py pi/telegram_bot.py nlp/nlu_server.py \
    orangepi@192.168.1.79:~/Downloads/
scp nlp/model/intent.joblib nlp/model/meta.json orangepi@192.168.1.79:~/Downloads/model/
```
(the retrained model knows calendar_add / query / delete / move - restart nlu_server.py)
(or use the file manager / shared folder you already use)

## 1. Player install (5 min, once)
```
sudo apt install -y mpv
pip3 install --break-system-packages yt-dlp
```
Test: `python3 yt_play.py "country music" --first`  -> "playing: ..."

## 2. Sound sensor = the clap wake (10 min, Pi OFF first)
Wiring (3 wires, kit has the module):
```
sound sensor VCC -> 3.3 V rail (orange rail is retired; use pin 1 column or 3.3 V pin)
sound sensor GND -> blue rail
sound sensor DO  -> Pi pin 16  (wPi 9, PL5 - freed by the retired status LED)
```
Turn its little pot DOWN (clockwise usually) until the onboard LED is off,
then it should flicker on clap. Test: `gpio mode 9 in; watch -n0.1 gpio read 9`
-> clap makes 0/1 flicker. Ctrl-C out.

## 3. The Momo demo run (10 min)
```
cd ~/Downloads && python3 nlu_server.py        # terminal 1 (leave running)
sudo python3 demo_agent.py --momo            # terminal 2
```
- CLAP -> "Welcome back, sir. Momo at your service. What would you like me to do?" (spoken, RGB blue)
- `turn on the room light` -> click + OLED + voice
- `play my favorite genre of music` -> YouTube, spoken confirmation
- `stop the music`
- `what's the temperature?` (or the DS18B20 line)
- `goodnight, I'm going to sleep` -> lights OFF + rain sounds + OLED GOODNIGHT
- clap again -> `good morning` -> lights on, rain stops
- `turn on the light and remind me to call Sarah tomorrow at 5 pm` -> 2 steps, light + calendar
- `what's on my calendar tomorrow` / `move the call to Friday at 4` / `cancel the call`
- `add gym in 2 minutes` -> wait -> Momo speaks "Reminder, sir: gym ..." + chime
- `export my calendar` -> pi/calendar.ics (import into Google Calendar)
Record THIS sequence as the video. It is the whole story in 90 seconds.

## 4. Multilingual flavor (10 min, optional but cheap)
```
pip3 install --break-system-packages piper-tts   # if not already
# french + arabic voices (small downloads):
echo "Bienvenue, monsieur" | piper --model fr_FR-tom-medium --output_file /tmp/fr.wav
echo "أهلا بك" | piper --model ar_JO-kathrina-medium --output_file /tmp/ar.wav
```
`MOMO_LANG=fr sudo -E python3 demo_agent.py --momo` switches the greeting.
Download the models once with `python3 -m piper.download_voices fr_FR-tom-medium ar_JO-kathrina-medium`
(older piper: `wget` from HuggingFace rhasspy/piper-voices).
Kinyarwanda has NO existing TTS voice anywhere - see ROADMAP_VISION_VOICE.md
(building one is a real, novel project - great for the report).

## 5. Whisper voice input (30 min, stretch - only if the XIAO sketch is flashed)
```
pip3 install --break-system-packages faster-whisper
python3 xiao_capture.py /tmp/command.wav      # XIAO on USB-C
python3 asr_whisper.py /tmp/command.wav       # your words in text
sudo python3 demo_agent.py --voice            # full loop
```
If Arduino/XIAO stalls > 30 min: use phone-recorded WAVs into asr_whisper.py
for the video, disclose the capture method, move on.

## 6. If anything new fails at 6 AM
The GRADED core is independent of every layer above:
```
sudo python3 demo_agent.py                    # typed, no jarvis flag
```
typed commands -> model -> devices -> piper -> OLED. That alone satisfies the
rubric line. Jarvis/clap/YouTube/rain are the uniqueness layer - demo them
AFTER the core passes, never instead of it.

## 3.5 Remote interfaces - BOTH built (45 min, do after the core demo)
WEB (zero risk, 10 min) - real hardware from any phone on the Wi-Fi:
```
sudo python3 web_control.py
```
then open http://192.168.1.79:8080 on your phone -> 14 quick buttons +
text box -> FULL pipeline (model -> devices -> voice -> OLED) on every tap.
The NLU server on :8000 is untouched; this is a second app on :8080.

TELEGRAM (works from ANYWHERE, 30 min) - and it solves voice input too:
```
1. Telegram -> @BotFather -> /newbot -> copy token
2. echo "TOKEN" > ~/Downloads/telegram_token.txt
3. pip3 install --break-system-packages requests
   sudo apt install -y ffmpeg
4. sudo python3 telegram_bot.py
```
- text command -> pipeline -> typed + SPOKEN reply (voice note back!)
- send a VOICE NOTE -> Whisper transcribes it -> pipeline runs it
  (phone = the microphone; demonstrates ASR without the XIAO!)
- reply keyboard has 9 quick commands; /status /help

Which to demo? BOTH, 60 seconds each. Web first (nothing can block it),
Telegram second (the "cloud milestone" of the guide, live). If school Wi-Fi
blocks Telegram, the web demo still stands - that is why web goes first.

Momo = the assistant's name (persona files: demo_agent --momo, web, telegram).

## Honesty lines for the write-up (use these, they are true)
- "Model-first NLU with rule fallback; refuses below-threshold inputs."
- "Wake-on-clap uses the kit's threshold sound sensor on a GPIO - zero audio
  pipeline needed for wake; Whisper handles the speech itself."
- "Sleep mode: GPIO routine + procedurally generated rain audio (brown-noise
  synthesis, rain_60s.wav generated by code in the repo)."
- "YouTube audio via yt-dlp+mpv." "TTS via piper; multilingual roadmap in doc."
