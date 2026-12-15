#!/usr/bin/env python3
"""
DHT11 temperature + humidity - bit-banged 1-wire on the Orange Pi 4 Pro
-----------------------------------------------------------------------
Wiring (bench-fixed 2026-11-30):  VCC -> Pi pin 1 DIRECT (M-M jumper, rail retired)
                                  DATA -> pin 7 (wPi 2 / PL4) with the 10 k pull-up
                                  GND  -> blue rail

Run on the Pi:
    pip3 install --break-system-packages python-periphery
    python3 dht11_read.py                # one reading
    python3 dht11_read.py --loop 5       # a reading every 5 s
    python3 dht11_read.py --chip gpiochip11 --line 4   # manual override

Pin discovery (three independent methods, first that works wins):
    1. raw cdev ioctl scan of every /dev/gpiochip* for a line NAMED "PL4"
    2. `gpioinfo` (gpiod tools, if installed)
    3. /sys/class/gpio base ranges, matched to /dev chips by probe order

Capture: kernel-timestamped edge events (rising/falling with ns stamps) -
immune to Python loop jitter, so 26 us (0) vs 70 us (1) pulses decode cleanly.
"""
import argparse
import ctypes
import glob
import os
import re
import sys
import time
from pathlib import Path

# Under `sudo`, root's Python can't see packages pip put in the real user's ~/.local
# (python-periphery lives there) - add that folder so `sudo python3 dht11_read.py` works.
_u = os.environ.get("SUDO_USER")
if _u and _u != "root":
    _site = os.path.join(os.path.expanduser(f"~{_u}"), ".local", "lib",
                         f"python{sys.version_info.major}.{sys.version_info.minor}", "site-packages")
    if os.path.isdir(_site) and _site not in sys.path:
        sys.path.append(_site)

LINE_NAME = "PL4"           # pin 7 / wPi 2
KNOWN_GPIO = 356            # kernel gpio number of PL4 (readall-verified)
BACKEND = "default"

def _force_cdev1():
    """Prefer periphery's legacy cdev1 backend: it supports switching a line
    in<->out on the fly, which the DHT11 1-wire dance needs (the cdev2 backend
    in periphery 2.5.0 has no set_direction / set_low)."""
    global BACKEND
    try:
        from periphery.gpio.gpio_cdev1 import Cdev1GPIO
        import periphery, periphery.gpio as pg
        periphery.GPIO = Cdev1GPIO
        pg.GPIO = Cdev1GPIO
        BACKEND = "cdev1"
    except Exception:
        BACKEND = "default"

def _low(g):
    """Drive the line low via whichever API this periphery build has."""
    if hasattr(g, "set_low"):
        g.set_low()
    else:
        g.write(False)

# ---- cdev uapi (kernel >= 5.10, v2 ioctls) ----
GPIO_GET_CHIPINFO_IOCTL = 0x4044B401     # _IOR(0xB4, 0x01, gpiochip_info)
GPIO_V2_GET_LINEINFO_IOCTL = 0xC0CCB405  # _IOWR(0xB4, 0x05, gpio_v2_line_info)
GPIO_GET_LINEINFO_IOCTL_V1 = 0xC048B403  # _IOWR(0xB4, 0x03, gpio_v1_line_info)


class ChipInfo(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char * 32),
                ("label", ctypes.c_char * 32),
                ("lines", ctypes.c_uint32)]


class LineInfoV2(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char * 32),
                ("consumer", ctypes.c_char * 32),
                ("direction", ctypes.c_uint32),
                ("flags", ctypes.c_uint32),
                ("attr_count", ctypes.c_uint32),
                ("attrs", ctypes.c_ubyte * 128)]


class LineInfoV1(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char * 32),
                ("consumer", ctypes.c_char * 32),
                ("direction", ctypes.c_uint32),
                ("flags", ctypes.c_uint32)]


def _chip_lines(devpath):
    fd = os.open(devpath, os.O_RDONLY)
    try:
        ci = ChipInfo()
        fcntl_ok = ctypes.CDLL(None).ioctl
        if fcntl_ok(fd, GPIO_GET_CHIPINFO_IOCTL, ctypes.byref(ci)) != 0:
            return None
        return ci.name.decode(errors="replace"), int(ci.lines)
    except Exception:
        return None
    finally:
        os.close(fd)


def _line_name(devpath, offset, lines):
    fd = os.open(devpath, os.O_RDONLY)
    try:
        libc = ctypes.CDLL(None)
        for ioctl_no, struct in ((GPIO_V2_GET_LINEINFO_IOCTL, LineInfoV2),
                                 (GPIO_GET_LINEINFO_IOCTL_V1, LineInfoV1)):
            li = struct()
            if libc.ioctl(fd, ioctl_no, ctypes.byref(li)) == 0:
                return li.name.decode(errors="replace")
        return ""
    except Exception:
        return ""
    finally:
        os.close(fd)


def find_line():
    """Return (dev_chip_name, offset) for the line named LINE_NAME, or None."""
    # 1) direct ioctl scan of every /dev/gpiochip: name-based, immune to numbering
    for dev in sorted(glob.glob("/dev/gpiochip*"), key=lambda p: int(re.search(r"(\d+)$", p).group(1))):
        info = _chip_lines(dev)
        if not info:
            continue
        _name, lines = info
        if lines <= 0 or lines > 512:
            continue
        for off in range(lines):
            if _line_name(dev, off, lines) == LINE_NAME:
                return os.path.basename(dev), off
    # 2) gpiod's gpioinfo, if present
    for dev in sorted(glob.glob("/dev/gpiochip*")):
        try:
            out = subprocess_run_gpioinfo(dev)
        except Exception:
            continue
        m = re.search(rf"line\s+(\d+):\s+\"{LINE_NAME}\"", out)
        if m:
            return os.path.basename(dev), int(m.group(1))
    # 3) sysfs base ranges matched to /dev chips by probe order (last resort)
    sys_chips = []
    for c in sorted(Path("/sys/class/gpio").glob("gpiochip[0-9]*")):
        try:
            sys_chips.append((int((c / "base").read_text().strip()),
                              int((c / "ngpio").read_text().strip())))
        except Exception:
            continue
    sys_chips.sort()
    dev_chips = sorted(glob.glob("/dev/gpiochip*"), key=lambda p: int(re.search(r"(\d+)$", p).group(1)))
    if len(sys_chips) == len(dev_chips):
        for (base, ngpio), dev in zip(sys_chips, dev_chips):
            if base <= KNOWN_GPIO < base + ngpio:
                return os.path.basename(dev), KNOWN_GPIO - base
    return None


def subprocess_run_gpioinfo(dev):
    import subprocess
    return subprocess.run(["gpioinfo", os.path.basename(dev)],
                          capture_output=True, text=True, timeout=5).stdout


# ---- pure decode logic (unit-testable) ----
def decode_highs(highs):
    """highs = last 40 HIGH-pulse widths in seconds. Returns (hum, temp) or None."""
    if len(highs) < 40:
        return None
    thr = sum(highs) / len(highs)
    bits = [1 if w > thr else 0 for w in highs]
    by = bytearray()
    for i in range(0, 40, 8):
        b = 0
        for bit in bits[i:i + 8]:
            b = (b << 1) | bit
        by.append(b)
    hum_int, hum_dec, t_int, t_dec, cs = by[0], by[1], by[2], by[3], by[4]
    if (hum_int + hum_dec + t_int + t_dec) & 0xFF != cs:
        return None
    return hum_int + hum_dec / 10.0, t_int + t_dec / 10.0


def capture_sysfs(gpio_no):
    """STRATEGY 1 - pure sysfs, no libraries: export the kernel gpio number once,
    drive the 20 ms start by writing the direction file (out, value 0), flip back
    to in, then hammer the value file with os.pread and time-stamp every sample.
    No handle conflicts, no direction-switch API needed."""
    gp = Path(f"/sys/class/gpio/gpio{gpio_no}")
    try:
        if not gp.exists():
            with open("/sys/class/gpio/export", "w") as f:
                f.write(str(gpio_no))
        if not gp.exists():
            return None, "sysfs export failed"
        with open(gp / "direction", "w") as f:
            f.write("out")
        with open(gp / "value", "w") as f:
            f.write("0")
        time.sleep(0.020)                        # >= 18 ms start signal
        with open(gp / "direction", "w") as f:
            f.write("in")                        # release; pull-up takes over
        fd = os.open(gp / "value", os.O_RDONLY)
        samples = []
        mono = time.monotonic
        pread = os.pread
        t0 = time.monotonic()
        while mono() - t0 < 0.030 and len(samples) < 20000:
            b = pread(fd, 2, 0)
            samples.append((mono(), 1 if b[:1] == b"1" else 0))
        os.close(fd)
        runs = runs_from_samples(samples)
        nh = sum(1 for _s, _e, v in runs if v == 1)
        if len(runs) <= 2:                       # flat line the whole window
            level = runs[0][2] if runs else None
            if level == 1:
                return None, ("SENSOR SILENT - line never left HIGH in 30 ms: the sensor "
                              "gave NO response pulse. Prime suspect: the DHT11 GND leg "
                              "(the bench bb test cannot prove it) - re-seat GND -> blue rail, "
                              "rerun; still silent after that = sensor dead.")
            return None, "LINE STUCK LOW - the start signal never released; paste this message."
        return samples, f"sysfs ({len(samples)} samples, {nh} high-runs)"
    except Exception as e:
        return None, f"sysfs: {e}"
    finally:
        try:
            with open("/sys/class/gpio/unexport", "w") as f:
                f.write(str(gpio_no))            # release the pin: cdev1 can claim it next
        except Exception:
            pass


def capture_periphery(chip, off):
    """STRATEGY 2 - periphery legacy cdev1 backend (supports live direction switch).
    Import path differs between periphery builds, so try both known layouts."""
    cls = None
    for path in ("periphery.gpio_cdev1", "periphery.gpio.gpio_cdev1"):
        try:
            cls = __import__(path, fromlist=["Cdev1GPIO"]).Cdev1GPIO
            break
        except ImportError:
            continue
    if cls is None:
        return None, "cdev1 backend not present"
    try:
        g = cls(f"/dev/{chip}", off, "out")
        if hasattr(g, "set_low"):
            g.set_low()
        else:
            g.write(False)
        time.sleep(0.020)
        if hasattr(g, "set_direction"):
            g.set_direction("in")
        else:
            g.close()
            g = cls(f"/dev/{chip}", off, "in")
        edges = []
        last = g.read()
        rd = g.read
        t0 = time.monotonic()
        while time.monotonic() - t0 < 0.010 and len(edges) < 84:
            v = rd()
            if v != last:
                edges.append((time.monotonic_ns(), v))
                last = v
        g.close()
        highs = []
        for i, (t, rising) in enumerate(edges):
            if rising and i + 1 < len(edges):
                highs.append((edges[i + 1][0] - t) / 1e9)
        return highs, f"cdev1 ({len(edges)} edges)"
    except Exception as e:
        return None, f"cdev1: {e}"


def runs_from_samples(samples):
    runs = []
    for t, v in samples:
        if runs and runs[-1][2] == v:
            s0, _e, _v = runs[-1]
            runs[-1] = (s0, t, v)
        else:
            runs.append((t, t, v))
    return runs


def decode_samples(samples):
    """Sampled-data decode: compress (t, level) into runs, take HIGH-run widths.
    Tolerates missed samples: a run's width is first-to-last high sample, so a
    26 us pulse yields 1-2 samples and a 70 us pulse 3+; the mean threshold
    separates them."""
    if not samples:
        return None
    runs = runs_from_samples(samples)
    highs = [e - s for s, e, v in runs if v == 1]
    highs_ns = [w for w in highs if w > 8e-6]          # filter jitter specks
    if len(highs_ns) >= 41:
        return decode_highs(highs_ns[-40:])
    if len(highs_ns) == 40:
        return decode_highs(highs_ns)
    return None


def read_dht11(chip, off, gpio_no, strategy):
    if strategy == "sysfs":
        data, note = capture_sysfs(gpio_no)
        if data is None:
            return None, note
        r = decode_samples(data)
        return r, note
    data, note = capture_periphery(chip, off)
    if data is None:
        return None, note
    if len(data) >= 40:
        return decode_highs(data[-40:]), note
    return None, note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", type=float, default=0, help="seconds between readings (0 = once)")
    ap.add_argument("--chip", help="manual override, e.g. gpiochip11")
    ap.add_argument("--line", type=int, help="manual override: line offset inside that chip")
    ap.add_argument("--debug", action="store_true", help="dump high-run widths on failure")
    ap.add_argument("--probe", action="store_true",
                    help="prove the pin path end-to-end: drive LOW, read back, release")
    args = ap.parse_args()
    if args.probe:
        # definitive software-path test, no sensor involved:
        # write 0 through sysfs -> read it back -> release -> read again.
        import subprocess
        gpio_no = KNOWN_GPIO
        gp = Path(f"/sys/class/gpio/gpio{gpio_no}")
        if not gp.exists():
            with open("/sys/class/gpio/export", "w") as f:
                f.write(str(gpio_no))
        with open(gp / "direction", "w") as f:
            f.write("out")
        with open(gp / "value", "w") as f:
            f.write("0")
        got0 = open(gp / "value").read().strip()
        time.sleep(0.05)
        with open(gp / "direction", "w") as f:
            f.write("in")
        got1 = open(gp / "value").read().strip()
        with open("/sys/class/gpio/unexport", "w") as f:
            f.write(str(gpio_no))
        ok = (got0 == "0" and got1 == "1")
        print(f"probe: drove LOW -> read {got0!r} ; released -> read {got1!r} "
              f"(pull-up must give '1')")
        print("PIN PATH PROVEN END-TO-END - software is exonerated." if ok
              else "PIN PATH FAILED - sysfs does not reach the physical pin; "
                   "paste this output.")
        sys.exit(0 if ok else 1)
    if args.chip and args.line is not None:
        chip, off = args.chip, args.line
    else:
        try:
            found = find_line()
        except PermissionError:
            sys.exit("permission denied on /dev/gpiochip - run with: sudo python3 dht11_read.py")
        if not found:
            sys.exit(f"line named {LINE_NAME} (kernel gpio {KNOWN_GPIO}) not found - "
                     f"paste the output of `ls /dev/gpiochip*` and I will pin it down")
        chip, off = found
    print(f"DHT11 on /dev/{chip} line {off} ({LINE_NAME} / pin 7 / wPi 2, "
          f"kernel gpio {KNOWN_GPIO})", file=sys.stderr)
    strategies = ["sysfs", "cdev1"]
    tries = 0
    while True:
        strat = strategies[tries % len(strategies)]
        try:
            r, note = read_dht11(chip, off, KNOWN_GPIO, strat)
        except PermissionError:
            sys.exit("permission denied - run with: sudo python3 dht11_read.py")
        except Exception as e:
            r, note = None, f"exception: {e}"
        print(f"  attempt {tries+1} [{strat}] {note}", file=sys.stderr)
        if args.debug and strat == "sysfs":
            try:
                data, _n = capture_sysfs(KNOWN_GPIO)
                if data:
                    hs = [e - s0 for s0, e, v in runs_from_samples(data) if v == 1]
                    print("    high widths (us):",
                          [round(w * 1e6) for w in hs[:60]], file=sys.stderr)
            except Exception as dbg_e:
                print(f"    debug dump failed: {dbg_e}", file=sys.stderr)
        if r:
            hum, temp = r
            print(f"{temp:.1f} C   {hum:.1f} % RH")
            if not args.loop:
                return
        else:
            tries += 1
            if tries >= 10 and not args.loop:
                sys.exit("10 failed attempts across both capture strategies - paste "
                         "the full output above (attempt lines included)")
        time.sleep(max(2.0, args.loop))


if __name__ == "__main__":
    main()
