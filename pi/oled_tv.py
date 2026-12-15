#!/usr/bin/env python3
"""ROOM TV - Momo's face on the 0.96" SSD1306 OLED (128x64, I2C bus 0, 0x3C).
---------------------------------------------------------------------------
NO luma, NO smbus2 - both die on Python 3.14 + Sunxi (smbus2's I2C_FUNCS ioctl
raises 'buffer overflow'). This talks to the glass with os.write + one ioctl.

Wiring (bench-proven): VCC -> pin 17, GND -> pin 9, SDA -> pin 3, SCL -> pin 5.

What's on the glass
    HOME      Momo's eyes (they blink and glance around), a big clock, the date,
              device icons (filled = on), temperature + humidity, next event.
    TOAST     a device changed: big animated icon (the fan really spins) + ON/OFF.
    MESSAGE   Momo's reply in a speech bubble, scrolling if it's long.
    LISTENING wide eyes + live sound bars.   THINKING  eyes look up + dots.
    SLEEP     closed eyes, floating z's, a moon - and the panel dimmed.
Every scene shifts by a pixel now and then so nothing burns into the OLED.

API (demo_agent.py uses these; none of them ever raises):
    oled_tv.start(status_fn)      background renderer; status_fn() -> dict (see HOME)
    oled_tv.message(text)         speech bubble          oled_tv.mode("listening")
    oled_tv.toast(kind, label, on=True, value="")      oled_tv.set_sleep(True)
    oled_tv.show(title, lines)    old API, still works

Try it (no Momo needed):
    sudo python3 oled_tv.py              # tour of every screen on the glass
    python3 oled_tv.py --preview out/    # no hardware: writes PNGs of every screen
"""
import argparse
import fcntl
import math
import os
import queue
import random
import sys
import threading
import time
from collections import deque

from PIL import Image, ImageDraw, ImageFont

BUS = int(os.environ.get("MOMO_OLED_BUS", "0"))
ADDR = 0x3C
I2C_SLAVE = 0x0703
W, H = 128, 64

# ------------------------------------------------------------------ fonts
_FD = "/usr/share/fonts/truetype/dejavu/"


def _font(name, size):
    try:
        return ImageFont.truetype(_FD + name, size)
    except OSError:
        return ImageFont.load_default()


F_CLOCK = _font("DejaVuSans-Bold.ttf", 22)
F_BIG = _font("DejaVuSans-Bold.ttf", 20)
F_MED = _font("DejaVuSans-Bold.ttf", 11)
F_SM = _font("DejaVuSans.ttf", 10)
F_SMB = _font("DejaVuSans-Bold.ttf", 9)
F_TINY = _font("DejaVuSans.ttf", 8)


# --------------------------------------------------------------- transport
class RawI2C:
    """One write() = one I2C message: [control byte, payload...]. Chunks of
    32 on-the-wire bytes (1 control + 31 payload) - safe on Sunxi hosts."""

    def __init__(self, port, address):
        self._fd = os.open(f"/dev/i2c-{port}", os.O_RDWR)
        fcntl.ioctl(self._fd, I2C_SLAVE, address)

    def write(self, ctrl, payload):
        buf = bytes(payload)
        for i in range(0, len(buf), 31):
            os.write(self._fd, bytes([ctrl]) + buf[i:i + 31])

    def close(self):
        try:
            os.close(self._fd)
        except Exception:
            pass


class SSD1306:
    INIT = [0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14,
            0x20, 0x00, 0xA1, 0xC8, 0xDA, 0x12, 0x81, 0xCF, 0xD9, 0xF1,
            0xDB, 0x40, 0xA4, 0xA6, 0xAF]

    def __init__(self, w=W, h=H):
        self.w, self.h, self.pages = w, h, h // 8
        self.i2c = RawI2C(BUS, ADDR)
        init = list(self.INIT)
        init[init.index(0xA8) + 1] = h - 1
        if h <= 32:
            init[init.index(0xDA) + 1] = 0x02
        self.i2c.write(0x00, init)
        self._last = [None] * self.pages          # per-page cache: only send what changed
        self._contrast = None

    def contrast(self, level):
        if level != self._contrast:
            self.i2c.write(0x00, [0x81, level & 0xFF])
            self._contrast = level

    def present(self, img):
        fb = to_pages(img, self.w, self.h)
        for p in range(self.pages):
            row = fb[p * self.w:(p + 1) * self.w]
            if row == self._last[p]:
                continue
            self.i2c.write(0x00, [0x21, 0, self.w - 1, 0x22, p, p])
            self.i2c.write(0x40, row)
            self._last[p] = row

    def off(self):
        self.i2c.write(0x00, [0xAE])

    def close(self):
        self.i2c.close()


def to_pages(img, w=W, h=H):
    """PIL '1' image -> SSD1306 page bytes (8 vertical pixels per byte)."""
    try:
        import numpy as np
        a = (np.asarray(img.convert("L"), dtype=np.uint8) > 0).astype(np.uint8)
        a = a.reshape(h // 8, 8, w)
        weights = (1 << np.arange(8, dtype=np.uint8)).reshape(1, 8, 1)
        return bytes((a * weights).sum(axis=1, dtype=np.uint8).ravel())
    except ImportError:
        px = img.load()
        fb = bytearray(w * (h // 8))
        for page in range(h // 8):
            for col in range(w):
                b = 0
                for r in range(8):
                    if px[col, page * 8 + r]:
                        b |= 1 << r
                fb[page * w + col] = b
        return bytes(fb)


# ------------------------------------------------------------------ helpers
def ease(t):                       # 0..1 -> 0..1, smooth out
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def text_w(d, s, font):
    b = d.textbbox((0, 0), s, font=font)
    return b[2] - b[0]


def ctext(d, cx, y, s, font, fill=1):
    d.text((cx - text_w(d, s, font) // 2, y), s, font=font, fill=fill)


def wrap(d, text, font, width):
    words, lines, cur = str(text).split(), [], ""
    for w_ in words:
        trial = (cur + " " + w_).strip()
        if text_w(d, trial, font) <= width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            while text_w(d, w_, font) > width and len(w_) > 1:   # hard-break long words
                cut = len(w_)
                while cut > 1 and text_w(d, w_[:cut], font) > width:
                    cut -= 1
                lines.append(w_[:cut])
                w_ = w_[cut:]
            cur = w_
    if cur:
        lines.append(cur)
    return lines or [""]


def dither(d, box, density=2):
    """Checkerboard fill - reads as 'grey' on a 1-bit panel."""
    x0, y0, x1, y1 = box
    for y in range(y0, y1 + 1):
        for x in range(x0 + (y % density), x1 + 1, density):
            d.point((x, y), fill=1)


# ------------------------------------------------------------------- icons
# Every icon: (d, cx, cy, s, on, t) - centre, size (box ~2s), state, time for animation.
def ic_bulb(d, cx, cy, s, on, t):
    r = s * 0.62
    d.ellipse((cx - r, cy - s, cx + r, cy - s + 2 * r), outline=1, fill=1 if on else 0)
    bw = r * 0.55
    d.rectangle((cx - bw, cy + s * 0.32, cx + bw, cy + s * 0.62), outline=1, fill=1)
    d.line((cx - bw + 1, cy + s * 0.8, cx + bw - 1, cy + s * 0.8), fill=1)
    if on and s >= 8:                                     # rays breathe
        k = 1 + 0.18 * math.sin(t * 5)
        for a in range(-150, -20, 32):
            ra = math.radians(a)
            r1, r2 = r + 3, (r + 3 + s * 0.35) * k
            ccy = cy - s + r
            d.line((cx + r1 * math.cos(ra), ccy + r1 * math.sin(ra),
                    cx + r2 * math.cos(ra), ccy + r2 * math.sin(ra)), fill=1, width=1)


def ic_fan(d, cx, cy, s, on, t):
    spin = math.degrees(t * 9) % 360 if on else 20
    r = s * 0.88
    for k in range(3):                                    # three blades, really spinning
        a0 = spin + k * 120
        d.pieslice((cx - r, cy - r, cx + r, cy + r), a0, a0 + 52, fill=1 if on else 0, outline=1)
    d.ellipse((cx - s * 0.22, cy - s * 0.22, cx + s * 0.22, cy + s * 0.22), fill=1, outline=1)
    if s >= 8:
        d.ellipse((cx - s, cy - s, cx + s, cy + s), outline=1)


def ic_bell(d, cx, cy, s, on, t):
    sw = math.sin(t * 14) * 0.25 if on else 0                    # swing when ringing
    def rot(x, y):
        x, y = x - cx, y - (cy - s)
        return (cx + x * math.cos(sw) - y * math.sin(sw), cy - s + x * math.sin(sw) + y * math.cos(sw))
    body = [rot(cx - s * 0.18, cy - s * 0.8), rot(cx - s * 0.55, cy - s * 0.3),
            rot(cx - s * 0.62, cy + s * 0.45), rot(cx - s * 0.85, cy + s * 0.62),
            rot(cx + s * 0.85, cy + s * 0.62), rot(cx + s * 0.62, cy + s * 0.45),
            rot(cx + s * 0.55, cy - s * 0.3), rot(cx + s * 0.18, cy - s * 0.8)]
    d.polygon(body, outline=1, fill=1 if on else 0)
    kx, ky = rot(cx, cy + s * 0.82)
    d.ellipse((kx - s * 0.16, ky - s * 0.16, kx + s * 0.16, ky + s * 0.16), fill=1)
    tx, ty = rot(cx, cy - s * 0.92)
    d.ellipse((tx - 1, ty - 1, tx + 1, ty + 1), fill=1)
    if on and s >= 8:
        for side in (-1, 1):
            for k in (0, 1):
                r = s * (1.05 + 0.3 * k)
                a0 = -40 if side > 0 else 180 + 40 - 50
                d.arc((cx - r, cy - r * 0.9, cx + r, cy + r * 0.9), a0, a0 + 50, fill=1)


def ic_mood(d, cx, cy, s, on, t, color=""):
    d.ellipse((cx - s, cy - s, cx + s, cy + s), outline=1)
    if on:
        r = s * (0.55 + 0.12 * math.sin(t * 3))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=1)
        if s >= 8:                                         # soft dithered glow around the core
            rr = (s - 2) ** 2
            for y in range(int(cy - s + 2), int(cy + s - 1)):
                for x in range(int(cx - s + 2) + (y % 2), int(cx + s - 1), 2):
                    if (x - cx) ** 2 + (y - cy) ** 2 <= rr:
                        d.point((x, y), fill=1)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=1)
    else:
        r = s * 0.35
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=1)


def ic_thermo(d, cx, cy, s, on, t, level=0.5):
    w = max(2, s * 0.32)
    d.rounded_rectangle((cx - w, cy - s, cx + w, cy + s * 0.45), radius=w, outline=1)
    br = s * 0.48
    d.ellipse((cx - br, cy + s * 0.35, cx + br, cy + s * 0.35 + 2 * br), fill=1)
    top = cy + s * 0.45 - (s * 1.35) * max(0.08, min(1, level))
    d.rectangle((cx - w + 2, top, cx + w - 2, cy + s * 0.5), fill=1)


def ic_drop(d, cx, cy, s, on, t):
    d.polygon([(cx, cy - s), (cx - s * 0.62, cy + s * 0.1), (cx + s * 0.62, cy + s * 0.1)], fill=1)
    d.ellipse((cx - s * 0.65, cy - s * 0.3, cx + s * 0.65, cy + s), fill=1)


def ic_cloud_rain(d, cx, cy, s, on, t):
    d.ellipse((cx - s, cy - s * 0.3, cx - s * 0.1, cy + s * 0.45), fill=1)
    d.ellipse((cx - s * 0.55, cy - s * 0.85, cx + s * 0.45, cy + s * 0.25), fill=1)
    d.ellipse((cx, cy - s * 0.5, cx + s, cy + s * 0.45), fill=1)
    d.rectangle((cx - s * 0.6, cy, cx + s * 0.6, cy + s * 0.45), fill=1)
    for k in range(4):                                     # falling drops
        x = cx - s * 0.6 + k * s * 0.4
        ph = (t * 1.6 + k * 0.37) % 1
        y = cy + s * 0.6 + ph * s * 0.8
        d.line((x, y, x - 1, y + 3), fill=1)


def ic_moon(d, cx, cy, s, on, t):
    d.ellipse((cx - s, cy - s, cx + s, cy + s), fill=1)
    d.ellipse((cx - s * 0.35, cy - s * 1.15, cx + s * 1.3, cy + s * 0.6), fill=0)


def ic_note(d, cx, cy, s, on, t):
    b = math.sin(t * 6) * 2 if on else 0
    d.ellipse((cx - s * 0.9, cy + s * 0.35 + b, cx - s * 0.2, cy + s * 0.95 + b), fill=1)
    d.ellipse((cx + s * 0.25, cy + s * 0.15 + b, cx + s * 0.95, cy + s * 0.75 + b), fill=1)
    d.line((cx - s * 0.22, cy + s * 0.65 + b, cx - s * 0.22, cy - s * 0.85 + b), fill=1, width=2)
    d.line((cx + s * 0.93, cy + s * 0.45 + b, cx + s * 0.93, cy - s + b), fill=1, width=2)
    d.polygon([(cx - s * 0.22, cy - s * 0.85 + b), (cx + s * 0.93, cy - s + b),
               (cx + s * 0.93, cy - s * 0.6 + b), (cx - s * 0.22, cy - s * 0.45 + b)], fill=1)


def ic_calendar(d, cx, cy, s, on, t, day=""):
    d.rounded_rectangle((cx - s, cy - s * 0.75, cx + s, cy + s), radius=3, outline=1)
    d.rectangle((cx - s, cy - s * 0.75, cx + s, cy - s * 0.3), fill=1)
    for x in (cx - s * 0.5, cx + s * 0.5):
        d.line((x, cy - s, x, cy - s * 0.55), fill=1, width=2)
    if day:
        ctext(d, cx, cy - s * 0.25, str(day), F_MED if s >= 12 else F_TINY)


def ic_person(d, cx, cy, s, on, t):
    d.ellipse((cx - s * 0.38, cy - s, cx + s * 0.38, cy - s * 0.24), fill=1 if on else 0, outline=1)
    d.chord((cx - s * 0.8, cy - s * 0.1, cx + s * 0.8, cy + s * 1.5), 180, 360, fill=1 if on else 0, outline=1)
    if on and s >= 8:
        for k in range(2):
            r = s * (1.15 + 0.3 * k + 0.15 * math.sin(t * 4))
            d.arc((cx - r, cy - r, cx + r, cy + r), 200, 340, fill=1)


def ic_check(d, cx, cy, s, on, t):
    d.ellipse((cx - s, cy - s, cx + s, cy + s), outline=1, width=2)
    d.line((cx - s * 0.45, cy, cx - s * 0.1, cy + s * 0.4, cx + s * 0.5, cy - s * 0.35), fill=1, width=3)


def ic_alert(d, cx, cy, s, on, t):
    d.polygon([(cx, cy - s), (cx - s, cy + s * 0.8), (cx + s, cy + s * 0.8)], outline=1)
    d.line((cx, cy - s * 0.35, cx, cy + s * 0.25), fill=1, width=2)
    d.point((cx, cy + s * 0.5), fill=1)


ICONS = {"light": ic_bulb, "fan": ic_fan, "chime": ic_bell, "mood": ic_mood,
         "temp": ic_thermo, "rain": ic_cloud_rain, "sleep": ic_moon, "music": ic_note,
         "calendar": ic_calendar, "presence": ic_person, "ok": ic_check, "error": ic_alert}


# --------------------------------------------------------------------- face
class Face:
    """Momo's eyes: blink every few seconds, glance around now and then."""

    def __init__(self):
        self.next_blink = time.time() + 2
        self.blink_at = 0
        self.look = (0.0, 0.0)
        self.target = (0.0, 0.0)
        self.next_look = time.time() + 3

    def update(self, now):
        if now >= self.next_blink:
            self.blink_at = now
            self.next_blink = now + random.uniform(2.5, 6) if random.random() > 0.2 else now + 0.35
        if now >= self.next_look:
            self.target = random.choice([(0, 0), (0, 0), (-1, 0), (1, 0), (0.7, -0.6), (-0.7, -0.4)])
            self.next_look = now + random.uniform(1.5, 4)
        lx, ly = self.look
        tx, ty = self.target
        self.look = (lx + (tx - lx) * 0.35, ly + (ty - ly) * 0.35)

    def openness(self, now):
        dt = now - self.blink_at
        if dt < 0.07:
            return 1 - dt / 0.07
        if dt < 0.16:
            return (dt - 0.07) / 0.09
        return 1.0

    def draw(self, d, cx, cy, ew, eh, gap, now, mood="normal", look=None):
        lx, ly = look if look is not None else self.look
        open_ = self.openness(now) if mood not in ("sleep", "happy") else 1
        for side in (-1, 1):
            ex = cx + side * (gap / 2 + ew / 2) + lx * 4
            ey = cy + ly * 3
            if mood == "sleep":                                       # closed: little smiles
                d.arc((ex - ew / 2, ey - eh * 0.35, ex + ew / 2, ey + eh * 0.3), 20, 160, fill=1, width=2)
                continue
            if mood == "happy":                                       # ^ ^
                d.arc((ex - ew / 2, ey - eh * 0.1, ex + ew / 2, ey + eh * 0.7), 200, 340, fill=1, width=3)
                continue
            h = max(2, eh * open_ * (1.15 if mood == "wide" else 1))
            w = ew * (1.05 if mood == "wide" else 1)
            d.rounded_rectangle((ex - w / 2, ey - h / 2, ex + w / 2, ey + h / 2),
                                radius=min(w, h) * 0.32, fill=1)
            if mood == "wide" and h > 8:                              # catch-light
                d.ellipse((ex + w * 0.08, ey - h * 0.32, ex + w * 0.08 + 3, ey - h * 0.32 + 3), fill=0)


# ------------------------------------------------------------------ scenes
DEFAULT_STATUS = {"devices": {}, "mood_color": "", "temp": None, "hum": None,
                  "next_event": None, "sleep": False, "music": False}


class Screen:
    def __init__(self):
        self.face = Face()
        self.status = dict(DEFAULT_STATUS)
        self.queue = deque()             # transient scenes: toast / message
        self.current = None              # (kind, data, started, duration)
        self.overlay = None              # ("listening"|"thinking", since)
        self.sleep = False
        self.boot = time.time()
        self.happy_until = 0

    # --- public -------------------------------------------------------------
    def push(self, kind, data, duration):
        with _lock:
            # something new always beats an old speech bubble still on screen
            self.queue = deque(q for q in self.queue if q[0] != "message")
            if self.current and self.current[0] == "message":
                self.current = None
            self.queue.append((kind, data, duration))

    # --- frame ---------------------------------------------------------------
    def frame(self, now):
        img = Image.new("1", (W, H), 0)
        d = ImageDraw.Draw(img)
        self.face.update(now)
        if self.current and now - self.current[2] > self.current[3]:
            self.current = None
        if self.current is None and self.queue:
            kind, data, dur = self.queue.popleft()
            self.current = (kind, data, now, dur)
            self.overlay = None if kind == "message" else self.overlay
        if now - self.boot < 2.2:
            self.draw_boot(d, now - self.boot, now)
        elif self.current:
            kind, data, t0, dur = self.current
            getattr(self, "draw_" + kind)(d, data, now - t0, dur, now)
        elif self.overlay and now - self.overlay[1] < (25 if self.overlay[0] == "listening" else 60):
            getattr(self, "draw_" + self.overlay[0])(d, now - self.overlay[1], now)
        elif self.sleep or self.status.get("sleep"):
            self.draw_sleep(d, now)
        else:
            self.overlay = None
            self.draw_home(d, now)
        # burn-in guard: nudge the whole picture a pixel every couple of minutes
        k = int(now // 120) % 4
        if k:
            shifted = Image.new("1", (W, H), 0)
            shifted.paste(img, ((0, 1, 1, 0)[k], (0, 0, 1, 1)[k]))
            img = shifted
        return img

    def dim(self, now):
        if self.current or self.overlay:
            return 0xCF
        return 0x01 if (self.sleep or self.status.get("sleep")) else 0x7F

    # --- BOOT ----------------------------------------------------------------
    def draw_boot(self, d, t, now):
        o = ease((t - 0.2) / 0.6)
        for side in (-1, 1):
            ex, h = 64 + side * 16, max(2, 22 * o)
            d.rounded_rectangle((ex - 9, 26 - h / 2, ex + 9, 26 + h / 2), radius=min(6, h / 2), fill=1)
        if t > 0.9:
            s = "M O M O"
            shown = s[:int((t - 0.9) / 0.08) + 1]
            ctext(d, 64, 46, shown, F_MED)

    # --- HOME ----------------------------------------------------------------
    def draw_home(self, d, now):
        st = self.status
        lt = time.localtime(now)
        # top bar: date (left), device icons (right)
        d.text((1, 0), time.strftime("%a %d %b", lt).upper(), font=F_SMB, fill=1)
        devs = st.get("devices", {})
        x = 121
        for key in ("mood", "chime", "fan", "light"):
            on = bool(devs.get(key))
            fn = ICONS[key]
            fn(d, x, 5, 4, on, now) if key != "mood" else ic_mood(d, x, 5, 4, on, now)
            x -= 12
        if st.get("music"):
            ic_note(d, x, 5, 4, True, now)
        d.line((0, 13, 127, 13), fill=1)
        for xx in range(0, 128, 4):                               # dotted underline
            d.point((xx, 14), fill=0)
        # left: the face
        mood = "happy" if now < self.happy_until else "normal"
        self.face.draw(d, 22, 37, 13, 17, 6, now, mood)
        # right: clock with blinking colon
        hh, mm = time.strftime("%H", lt), time.strftime("%M", lt)
        colon = ":" if int(now * 2) % 2 == 0 else " "
        x0 = 47
        d.text((x0, 15), hh, font=F_CLOCK, fill=1)
        cw = text_w(d, hh, F_CLOCK)
        d.text((x0 + cw, 14), colon, font=F_CLOCK, fill=1)
        d.text((x0 + cw + text_w(d, ":", F_CLOCK), 15), mm, font=F_CLOCK, fill=1)
        # seconds as a thin progress line under the clock
        sec = lt.tm_sec + (now % 1)
        d.line((x0, 41, x0 + int(78 * sec / 60), 41), fill=1)
        # bottom-right: rotate between climate and next event every 5 s
        page = int(now // 5) % 2
        ev = st.get("next_event")
        if page == 1 and ev:
            d.text((x0, 46), ev[0], font=F_SMB, fill=1)
            tx = x0 + text_w(d, ev[0], F_SMB) + 4
            self.marquee(d, ev[1], tx, 46, 127, F_SM, now)
        else:
            t, h = st.get("temp"), st.get("hum")
            if t is None:
                ic_thermo(d, x0 + 3, 52, 5, True, now, 0.4)
                d.text((x0 + 10, 46), "-- °C", font=F_SM, fill=1)
            else:
                ic_thermo(d, x0 + 3, 52, 5, True, now, (t - 10) / 25)
                d.text((x0 + 10, 46), f"{t:.0f}°C", font=F_SM, fill=1)
                if h:
                    hx = x0 + 47
                    ic_drop(d, hx, 52, 4, True, now)
                    d.text((hx + 6, 46), f"{h:.0f}%", font=F_SM, fill=1)

    def marquee(self, d, text, x0, y, x1, font, now):
        w = text_w(d, text, font)
        room = x1 - x0
        if w <= room:
            d.text((x0, y), text, font=font, fill=1)
            return
        tmp = Image.new("1", (room, 14), 0)
        td = ImageDraw.Draw(tmp)
        hold = 0.8                                          # each 5 s page: read the start, then glide
        off = int(min(w - room + 2, max(0.0, (now % 5) - hold) * 20))
        td.text((-off, 0), text, font=font, fill=1)
        d._image.paste(tmp, (x0, y))

    # --- TOAST ---------------------------------------------------------------
    def draw_toast(self, d, data, t, dur, now):
        kind, label, on, value = data
        slide = int(128 * (1 - ease(t / 0.28)))
        out = ease((t - (dur - 0.25)) / 0.25)
        slide -= int(128 * out)
        fn = ICONS.get(kind, ic_check)
        cx = 26 + slide
        if kind == "mood":
            ic_mood(d, cx, 32, 17, on, now)
        elif kind == "temp":
            try:
                lvl = (float(value.split("°")[0]) - 10) / 25
            except ValueError:
                lvl = 0.5
            ic_thermo(d, cx, 30, 17, True, now, lvl * ease(t / 0.8))
        elif kind == "calendar":
            ic_calendar(d, cx, 32, 17, True, now, time.strftime("%d").lstrip("0"))
        else:
            fn(d, cx, 32, 17, on, now)
        tx = 54 + slide
        d.text((tx, 9), label.upper()[:12], font=F_SMB, fill=1)
        big = value or ("ON" if on else "OFF")
        f = F_BIG if text_w(d, big, F_BIG) <= 72 else F_MED
        d.text((tx, 22), big, font=f, fill=1)
        if not on and not value:                                       # strike-through look for OFF
            pass
        left = max(0.0, 1 - t / dur)
        d.line((tx, 54, tx + int(70 * left), 54), fill=1, width=2)

    # --- MESSAGE (speech bubble) ---------------------------------------------
    def draw_message(self, d, data, t, dur, now):
        title, text = data
        lines = wrap(d, text, F_SM, 118)
        line_h = 11
        top, bottom = 2, 47
        visible = (bottom - top - (11 if title else 0)) // line_h
        # bubble with a tail pointing at the little face
        d.rounded_rectangle((0, 0, 127, 50), radius=6, outline=1)
        d.polygon([(14, 50), (24, 50), (12, 57)], fill=0, outline=1)
        d.line((15, 50, 23, 50), fill=0)
        y = top
        if title:
            d.text((5, y), title.upper()[:20], font=F_SMB, fill=1)
            y += 11
        # auto-scroll long replies: hold 1.6 s, then scroll smoothly
        extra = max(0, len(lines) - visible) * line_h
        scroll = 0
        if extra:
            scroll = int(min(extra, max(0, (t - 1.6) * 7)))
        clip = Image.new("1", (120, bottom - y), 0)
        cd = ImageDraw.Draw(clip)
        for i, ln in enumerate(lines):
            cd.text((0, i * line_h - scroll), ln, font=F_SM, fill=1)
        d._image.paste(clip, (4, y))
        # tiny face bottom-left + "momo" tag
        self.face.draw(d, 9, 58, 5, 7, 3, now, "normal", look=(0, 0))
        d.text((22, 54), "momo", font=F_TINY, fill=1)
        # time-left dots
        left = max(0.0, 1 - t / dur)
        d.line((100 - int(28 * left), 60, 100, 60), fill=1)

    # --- LISTENING / THINKING --------------------------------------------------
    def draw_listening(self, d, t, now):
        self.face.draw(d, 64, 22, 18, 22, 12, now, "wide", look=(0, 0))
        n, x0 = 21, 12
        for i in range(n):
            amp = abs(math.sin(now * 7 + i * 0.7)) * 0.6 + abs(math.sin(now * 3.1 + i * 1.3)) * 0.4
            hgt = 2 + int(amp * 12 * (1 - abs(i - n / 2) / (n / 2)) + random.random() * 2)
            x = x0 + i * 5
            d.rectangle((x, 52 - hgt // 2, x + 2, 52 + hgt // 2), fill=1)

    def draw_thinking(self, d, t, now):
        self.face.draw(d, 52, 30, 16, 20, 10, now, "normal", look=(0.9, -0.8))
        for k in range(3):
            y = 30 - max(0, math.sin(now * 6 - k * 0.8)) * 6
            d.ellipse((92 + k * 9, y, 97 + k * 9, y + 5), fill=1)
        ctext(d, 64, 52, "thinking", F_SM)

    # --- SLEEP -------------------------------------------------------------------
    def draw_sleep(self, d, now):
        drift = int(now // 30) % 5 - 2                             # wander to spare the pixels
        cx = 50 + drift * 3
        self.face.draw(d, cx, 38, 14, 16, 8, now, "sleep")
        for k in range(3):                                           # Z z z float up and grow
            ph = (now * 0.3 + k / 3) % 1
            if ph > 0.9:
                continue
            z = 3 + int(ph * 6)
            x = cx + 22 + ph * 16 + math.sin(ph * 7) * 2
            y = 32 - ph * 26
            d.line((x, y, x + z, y, x, y + z, x + z, y + z), fill=1)
        ic_moon(d, 112 - drift, 12, 7, True, now)
        rnd = random.Random(int(now // 3))
        for _ in range(5):
            if rnd.random() > 0.35:
                d.point((rnd.randint(70, 126), rnd.randint(2, 28)), fill=1)
        d.text((2 + drift, 52), time.strftime("%H:%M", time.localtime(now)), font=F_SMB, fill=1)


# ---------------------------------------------------------------- renderer
_screen = Screen()
_dev = None
_dead = 0
_thread = None
_status_fn = None
_lock = threading.Lock()


def _open():
    global _dev, _dead
    if _dev is None and _dead < 3:
        try:
            _dev = SSD1306(W, H)
        except PermissionError:
            print("oled: permission denied on /dev/i2c - run with sudo", file=sys.stderr)
            _dead = 3
        except Exception as e:
            print(f"oled: {e}", file=sys.stderr)
            _dead += 1
    return _dev


def _poll_status():
    while True:
        if _status_fn:
            try:
                s = dict(DEFAULT_STATUS)
                s.update(_status_fn() or {})
                _screen.status = s
            except Exception as e:
                print(f"oled status: {e}", file=sys.stderr)
        time.sleep(3)


def _render_loop():
    global _dev, _dead
    while True:
        now = time.time()
        dev = _open()
        if dev is None:
            if _dead >= 3:
                return                                   # no panel: stop quietly
            time.sleep(5)
            continue
        try:
            with _lock:
                img = _screen.frame(now)
                dev.contrast(_screen.dim(now))
                dev.present(img)
        except Exception as e:
            print(f"oled: {e}", file=sys.stderr)
            try:
                dev.close()
            except Exception:
                pass
            _dev = None
            _dead += 1
        asleep = _screen.sleep or _screen.status.get("sleep")
        fps = 3 if (asleep and not _screen.current and not _screen.overlay) else 12
        time.sleep(max(0.01, 1 / fps - (time.time() - now)))


def start(status_fn=None):
    """Start the background renderer once. status_fn() -> dict with any of:
    devices{light,fan,chime,mood: bool}, mood_color, temp, hum,
    next_event (time_str, title), sleep, music."""
    global _thread, _status_fn
    if status_fn:
        _status_fn = status_fn
    if _thread is None:
        _thread = threading.Thread(target=_render_loop, daemon=True)
        _thread.start()
        threading.Thread(target=_poll_status, daemon=True).start()
    return True


def running():
    return _thread is not None and _thread.is_alive()


def message(text, title=""):
    words = len(str(text).split())
    _screen.overlay = None
    _screen.push("message", (title, str(text)), max(4.0, min(16.0, 2.2 + words * 0.38)))


def toast(kind, label, on=True, value="", duration=3.0):
    _screen.overlay = None
    _screen.happy_until = time.time() + duration + 2.5
    _screen.push("toast", (kind, label, on, value), duration)


def mode(name):
    """'listening' / 'thinking' / None (back to home)."""
    _screen.overlay = (name, time.time()) if name else None


def set_sleep(on):
    _screen.sleep = bool(on)


def show(title, lines, w=W, h=H):
    """Old API. With the renderer running: a speech bubble. Without it: draw once."""
    text = " ".join(str(x) for x in lines)
    if running():
        message(text, "" if title in ("ROOM TV", "MOMO") else title)
        return True
    dev = _open()
    if dev is None:
        return False
    try:
        scr = Screen()
        scr.boot = 0
        scr.push("message", ("" if title in ("ROOM TV", "MOMO") else title, text), 5)
        now = time.time()
        dev.contrast(0xCF)
        dev.present(scr.frame(now + 1.0))
        return True
    except Exception as e:
        print(f"oled: {e}", file=sys.stderr)
        return False


# ------------------------------------------------------------------ demo/CLI
def _demo_status():
    return {"devices": {"light": True, "fan": True, "chime": False, "mood": True},
            "mood_color": "blue", "temp": 26.0, "hum": 58.0,
            "next_event": ("15:00", "Dentist with Dr Ama"), "sleep": False}


def preview(outdir):
    """Write PNGs of every screen (4x, OLED-blue on black) - no hardware needed."""
    os.makedirs(outdir, exist_ok=True)
    scr = Screen()
    scr.boot = 0
    scr.status = dict(DEFAULT_STATUS, **_demo_status())
    base = time.mktime((2026, 12, 14, 10, 42, 30, 0, 0, -1))
    scr.face.blink_at = 0
    scr.face.next_blink = base + 99
    scr.face.next_look = base + 99
    shots = []

    def snap(name, t):
        if scr.queue:
            scr.frame(t - 0.9)                       # start the scene, then shoot it mid-way
        shots.append((name, scr.frame(t)))

    snap("home", base + 2)
    snap("home_event", base + 5)
    scr.push("toast", ("fan", "room fan", True, ""), 3)
    snap("toast_fan_on", base + 6); scr.current = None
    scr.push("toast", ("light", "room light", False, ""), 3)
    snap("toast_light_off", base + 6.4); scr.current = None
    scr.push("toast", ("mood", "mood light", True, "BLUE"), 3)
    snap("toast_mood", base + 7); scr.current = None
    scr.push("toast", ("temp", "room", True, "26°C"), 3)
    snap("toast_temp", base + 8); scr.current = None
    scr.push("message", ("", "Here comes some fresh air, sir. It's 26 degrees in here, so the fan should help."), 8)
    snap("message", base + 9); scr.current = None
    scr.overlay = ("listening", base + 10)
    snap("listening", base + 10.3)
    scr.overlay = ("thinking", base + 11)
    snap("thinking", base + 11.2); scr.overlay = None
    scr.sleep = True
    snap("sleep", base + 13)
    scr.sleep = False
    scr.boot = base + 20
    snap("boot", base + 21.6)
    sheet = Image.new("RGB", (2 * (W * 3 + 16) + 16, ((len(shots) + 1) // 2) * (H * 3 + 30) + 10), (24, 24, 28))
    sd = ImageDraw.Draw(sheet)
    for i, (name, img) in enumerate(shots):
        big = img.resize((W * 3, H * 3), Image.NEAREST).convert("RGB")
        px = big.load()
        for y in range(H * 3):
            for x in range(W * 3):
                if px[x, y] != (0, 0, 0):
                    px[x, y] = (120, 200, 255)
        x = 16 + (i % 2) * (W * 3 + 16)
        y = 10 + (i // 2) * (H * 3 + 30)
        sheet.paste(big, (x, y + 16))
        sd.text((x, y), name, fill=(200, 200, 200), font=_font("DejaVuSans.ttf", 12))
        big.save(os.path.join(outdir, name + ".png"))
    sheet.save(os.path.join(outdir, "all_screens.png"))
    return os.path.join(outdir, "all_screens.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", help="show one message and exit")
    ap.add_argument("--preview", metavar="DIR", help="write PNGs of every screen, no hardware")
    args = ap.parse_args()
    if args.preview:
        print(preview(args.preview))
        return
    if args.text:
        sys.exit(0 if show("ROOM TV", args.text.split("|")) else 1)
    start(_demo_status)
    tour = [(4, lambda: None),
            (3.5, lambda: toast("fan", "room fan", True)),
            (3.5, lambda: toast("light", "room light", False)),
            (3.5, lambda: toast("mood", "mood light", True, "BLUE")),
            (3.5, lambda: toast("temp", "room", True, "26°C")),
            (7, lambda: message("Here comes some fresh air, sir. It's 26 degrees in here, "
                                "so the fan should help you cool down nicely.")),
            (4, lambda: mode("listening")),
            (4, lambda: mode("thinking")),
            (6, lambda: (mode(None), set_sleep(True))),
            (5, lambda: set_sleep(False))]
    for secs, step in tour:
        step()
        time.sleep(secs)
        if _dead >= 3:
            sys.exit("oled: panel not reachable")
    print("oled OK - tour finished")


if __name__ == "__main__":
    main()
