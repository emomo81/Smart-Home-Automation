#!/usr/bin/env python3
"""Record 4 s of speech from the XIAO ESP32-S3 SENSE (PDM mic over USB serial)
into a WAV file the Whisper script can read.

Usage:
    python3 xiao_capture.py                            # serial mode -> /tmp/command.wav
    python3 xiao_capture.py /tmp/try1.wav              # custom output
    python3 xiao_capture.py --port /dev/ttyACM1
    python3 xiao_capture.py --wifi http://192.168.1.55 # Momo mic server (Wi-Fi)
    MOMO_MIC_URL=http://192.168.1.55 python3 xiao_capture.py
"""
import glob
import os
import sys
import time
import urllib.request
import wave

try:
    import serial
except ImportError:
    serial = None            # wifi mode works without pyserial

N_BYTES = 128000                      # 16000 Hz * 4 s * 2 bytes


def find_port():
    for pat in ("/dev/ttyACM*", "/dev/ttyUSB*"):
        c = sorted(glob.glob(pat))
        if c:
            return c[0]
    return None


def record_wifi(base_url, out="/tmp/command.wav"):
    """Momo mic server mode: the XIAO serves WAVs over Wi-Fi.
    GET /record (blocks RECORD_TIME s) then GET /rec.wav."""
    base = base_url.rstrip("/")
    if not base.startswith("http"):
        base = "http://" + base
    try:
        r = urllib.request.urlopen(base + "/record", timeout=45)
        body = r.read().decode(errors="replace")
        print(f"record: {body}", file=sys.stderr)
        data = urllib.request.urlopen(base + "/rec.wav", timeout=60).read()
        if not data.startswith(b"RIFF"):
            raise SystemExit("did not receive a WAV (got %d bytes)" % len(data))
        if len(data) < 1000:
            raise SystemExit("wav suspiciously small - just run again")
        with open(out, "wb") as f:
            f.write(data)
        print(out)
    except SystemExit:
        raise
    except Exception as e:
        raise SystemExit(f"wifi capture failed: {e} - is MOMO_MIC_URL right and "
                         f"is the Pi on the same network as the XIAO?")


def record(out="/tmp/command.wav", port=None):
    if serial is None:
        raise SystemExit("no pyserial and no --wifi given - use --wifi MOMO_MIC_URL")
    port = port or find_port()
    if not port:
        raise SystemExit("no serial port found - plug the XIAO in via USB-C")
    s = serial.Serial(port, 115200, timeout=5)
    s.reset_input_buffer()
    s.write(b"r")                     # tell the XIAO to record
    deadline = time.time() + 15
    buf = b""
    got_start = False
    pcm = bytearray()
    while time.time() < deadline:
        buf += s.read(256)
        if not got_start and b"START" in buf:
            got_start = True
            pcm = bytearray(buf[buf.index(b"START") + 6:].lstrip(b" \n"))
            buf = b""
        elif got_start:
            pcm += buf
            buf = b""
            if len(pcm) >= N_BYTES:
                break
    if not got_start:
        raise SystemExit("XIAO did not answer - is the sketch flashed on it?")
    if len(pcm) < N_BYTES:
        raise SystemExit(f"short capture: {len(pcm)}/{N_BYTES} bytes - just run it again")
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(bytes(pcm[:N_BYTES]))
    print(out)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:]]
    out = "/tmp/command.wav"
    port = None
    wifi_url = None
    if "--port" in args:
        i = args.index("--port")
        port = args[i + 1]
        del args[i:i + 2]
    if "--wifi" in args:
        i = args.index("--wifi")
        if i + 1 >= len(args) or args[i + 1].startswith("-"):
            raise SystemExit("--wifi needs the XIAO's URL, e.g.:\n"
                             "  python3 xiao_capture.py --wifi http://192.168.1.75 /tmp/command.wav")
        wifi_url = args[i + 1]
        del args[i:i + 2]
    if args:
        out = args[0]
    if wifi_url or os.environ.get("MOMO_MIC_URL", "").strip():
        record_wifi(wifi_url or os.environ["MOMO_MIC_URL"].strip(), out)
    else:
        record(out, port)
