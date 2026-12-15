#!/usr/bin/env python3
"""TELEGRAM = Momo in your pocket. Works from ANYWHERE (internet), not just
the school Wi-Fi. Two superpowers the local web does not have:

  1. TEXT commands  -> full pipeline (model -> devices -> voice -> OLED)
  2. VOICE NOTES    -> the phone IS the microphone: your voice message is
     downloaded, Whisper transcribes it, the pipeline runs it. No XIAO needed
     to demonstrate voice input - Telegram + Whisper satisfies the ASR rubric.

Setup (once):
    1. Telegram app -> talk to @BotFather -> /newbot -> copy the TOKEN
    2. On the Pi:  echo "123456:AA..." > ~/Downloads/telegram_token.txt
    3. pip3 install --break-system-packages requests
       sudo apt install -y ffmpeg          (voice notes: ogg -> wav)
Run:
    sudo python3 telegram_bot.py           # sudo because GPIO

Reply keyboard gives quick buttons. /status /help work. Text is routed
through demo_agent.handle() - model first, rules as fallback.
"""
import json
import os
import subprocess
import sys
import threading
import time
import wave
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import demo_agent                                    # noqa: E402

API = "https://api.telegram.org/bot{token}/{method}"


def token():
    for cand in (os.path.join(HERE, "telegram_token.txt"),
                 os.path.expanduser("~/Downloads/telegram_token.txt")):
        if os.path.exists(cand):
            return open(cand).read().strip()
    return os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()


def call(tok, method, payload=None):
    url = API.format(token=tok, method=method)
    data = json.dumps(payload or {}).encode()
    req = urllib.request.Request(url, data, {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=70).read())


def reply_text(tok, chat, text):
    call(tok, "sendMessage", {"chat_id": chat, "text": text[:4000]})


def chat_action(tok, chat, action="typing"):
    """'Momo is typing...' shows instantly while the work happens."""
    try:
        call(tok, "sendChatAction", {"chat_id": chat, "action": action})
    except Exception:
        pass


# piper voice kept in memory - shared with demo_agent so the Pi speaker and the
# Telegram voice note use ONE loaded voice (~1.6 s per reply instead of ~4 s)
load_voice = demo_agent.load_voice
tts_wav = demo_agent.tts_wav


def reply_voice(tok, chat, text):
    """TTS the reply with piper and send it as a Telegram voice note (OGG/Opus:
    ~10x smaller than WAV, and the format Telegram plays as a real voice note)."""
    import tempfile
    tmp = tempfile.mkdtemp(prefix="tg_reply_")
    wav, ogg = os.path.join(tmp, "reply.wav"), os.path.join(tmp, "reply.ogg")
    try:
        chat_action(tok, chat, "record_voice")
        tts_wav(text, wav)
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav,
                            "-c:a", "libopus", "-b:a", "32k", ogg],
                           capture_output=True, timeout=30)
        path, name, ctype = (ogg, "reply.ogg", "audio/ogg") if r.returncode == 0 \
            else (wav, "reply.wav", "audio/wav")
        with open(path, "rb") as f:
            boundary = "----roomassistant"
            body = (f"--{boundary}\r\nContent-Disposition: form-data; "
                    f'name="chat_id"\r\n\r\n{chat}\r\n'
                    f"--{boundary}\r\nContent-Disposition: form-data; "
                    f'name="voice"; filename="{name}"\r\n'
                    f"Content-Type: {ctype}\r\n\r\n").encode() + f.read() + \
                   f"\r\n--{boundary}--\r\n".encode()
        m = urllib.request.Request(
            API.format(token=tok, method="sendVoice"), data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        urllib.request.urlopen(m, timeout=60).read()
    except Exception as e:
        print("voice reply failed:", e, file=sys.stderr)
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def reply_voice_async(tok, chat, text):
    """Voice note in the background: the next command doesn't wait for TTS + upload."""
    threading.Thread(target=reply_voice, args=(tok, chat, text), daemon=True).start()


def asr_voice_note(tok, file_id):
    """voice note -> oga file -> ffmpeg -> wav -> Whisper -> text"""
    import tempfile                                  # unique files: a root-owned leftover
    tmp = tempfile.mkdtemp(prefix="tg_voice_")       # from a sudo run can't block us
    oga = os.path.join(tmp, "in.ogg")
    wav = os.path.join(tmp, "in.wav")
    try:
        fi = call(tok, "getFile", {"file_id": file_id})["result"]
        url = f"https://api.telegram.org/file/bot{tok}/{fi['file_path']}"
        urllib.request.urlretrieve(url, oga)
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", oga, "-ar", "16000", "-ac", "1", wav],
                           capture_output=True, timeout=60)
        if r.returncode != 0:
            return None
        import asr_whisper
        return asr_whisper.transcribe(wav)
    except Exception as e:
        print("asr failed:", e, file=sys.stderr)
        return None
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


QUICK_KEYS = ["turn on the room light", "turn off the room light", "is anyone in the room?",
              "what's the temperature?", "play my favorite genre of music", "play rain sounds",
              "pause the music", "resume the music", "stop the music",
              "goodnight I am going to sleep", "good morning", "status"]


def main():
    tok = token()
    if not tok:
        sys.exit("no token: create a bot with @BotFather, then\n"
                 '  echo "TOKEN" > ~/Downloads/telegram_token.txt')
    chats = set()                                   # chats that have talked to Momo
    def notify(msg):                                # reminders reach your phone too
        for c in list(chats):
            reply_text(tok, c, "⏰ " + msg)
            reply_voice_async(tok, c, msg)
    demo_agent.start_reminders(notify=notify)       # + spoken on the Pi
    import asr_whisper                              # warm up Whisper + piper once, in the
    threading.Thread(target=lambda: (asr_whisper.load_model(), load_voice(),  # background
                                     demo_agent.llm_chat.load()),
                     daemon=True).start()
    print(" telegram bot polling... (Ctrl-C to stop)")
    demo_agent.tv("Telegram control online")
    kb = {"keyboard": [[k] for k in QUICK_KEYS], "resize_keyboard": True}
    seen = 0
    while True:
        try:
            r = call(tok, "getUpdates", {"offset": seen, "timeout": 50})
            for u in r.get("result", []):
                seen = u["update_id"] + 1
                msg = u.get("message") or {}
                chat = (msg.get("chat") or {}).get("id")
                if chat is None:
                    continue
                chats.add(chat)
                chat_action(tok, chat)                  # instant "typing..." feedback
                if "voice" in msg or "audio" in msg:
                    fid = (msg.get("voice") or msg.get("audio"))["file_id"]
                    text = asr_voice_note(tok, fid)
                    if text is None:
                        reply_text(tok, chat, "I could not hear that, sir - type it instead.")
                        continue
                    reply_text(tok, chat, f'[asr] "{text}"')
                elif "text" in msg:
                    text = msg["text"].strip()
                    if text == "/start":
                        call(tok, "sendMessage", {"chat_id": chat,
                             "text": "Sir. Momo at your service - type, or send a voice note.",
                             "reply_markup": json.dumps(kb)})
                        continue
                    if text in ("/status", "/help"):
                        text = "status" if text == "/status" else "help"
                else:
                    continue
                if text.lower() in ("quit", "exit"):
                    reply_text(tok, chat, "I stay on duty, sir.")
                    continue
                try:
                    parts = []
                    for step in demo_agent.split_steps(text):   # multi-step commands
                        intent, r = demo_agent.handle(step, session=chat)
                        parts.append(r if r is not None else demo_agent.unknown_reply())
                    res = " ".join(parts)
                except (OSError, RuntimeError) as e:
                    print(f"command failed: {e}", file=sys.stderr)
                    reply_text(tok, chat, f"I could not control the device: {e}")
                    continue
                demo_agent.tv(res)
                reply_text(tok, chat, res)              # text first: arrives in < 1 s
                demo_agent.say_async(res)               # spoken out loud on the Pi speaker too
                reply_voice_async(tok, chat, res)       # voice note follows ~2 s later
        except KeyboardInterrupt:
            return
        except Exception as e:
            print("poll error:", e, file=sys.stderr)
            time.sleep(3)


if __name__ == "__main__":
    main()
