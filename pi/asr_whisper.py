#!/usr/bin/env python3
"""Whisper ASR on the Pi - the speech-to-text stage of the assistant.

Primary engine: faster-whisper (tiny.en, int8) - fast on CPU, this IS Whisper.
Fallback:       the openai-whisper package if faster-whisper is not installed.

Usage:
    python3 asr_whisper.py                   # transcribe /tmp/command.wav
    python3 asr_whisper.py /tmp/other.wav    # any wav

First run downloads the model (~75 MB) - needs internet ONCE.
Install on the Pi:
    pip3 install --break-system-packages faster-whisper
"""
import glob
import os
import subprocess
import sys

MODEL = os.environ.get("WHISPER_MODEL", "base").strip() or "base"
# "en" skips language detection (faster, and short commands get mis-detected);
# WHISPER_LANG=auto brings back auto-detect for fr/ar.
LANG = os.environ.get("WHISPER_LANG", "en").strip() or "en"
_MODEL = None


def load_model():
    """Load Whisper once per process (it costs ~1-5 s); later calls reuse it."""
    global _MODEL
    if _MODEL is None:
        from faster_whisper import WhisperModel
        _MODEL = WhisperModel(MODEL, device="cpu", compute_type="int8")
    return _MODEL


def transcribe_faster(path):
    model = load_model()
    segments, _ = model.transcribe(path, language=None if LANG == "auto" else LANG,
                                   beam_size=1, vad_filter=True)
    return " ".join(s.text for s in segments).strip()


def transcribe_openai(path):
    base = os.path.splitext(os.path.basename(path))[0]
    subprocess.run(["whisper", path, "--model", MODEL,
                    "--output_format", "txt", "--output_dir", "/tmp"],
                   capture_output=True, text=True, timeout=300)
    for cand in (f"/tmp/{base}.txt", f"/tmp/{base}.wav.txt"):
        if os.path.exists(cand):
            return open(cand).read().strip()
    return ""


def transcribe(path):
    try:
        return transcribe_faster(path)
    except ImportError:
        return transcribe_openai(path)


if __name__ == "__main__":
    wav = sys.argv[1] if len(sys.argv) > 1 else "/tmp/command.wav"
    if not os.path.exists(wav):
        raise SystemExit(f"{wav} not found - run xiao_capture.py first")
    print(transcribe(wav))
