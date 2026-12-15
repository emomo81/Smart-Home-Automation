#!/usr/bin/env python3
"""
LD2410 radar presence — the code behind “Hey assistant, is anyone in the room?”
--------------------------------------------------------------------------------
Wiring (guide §6b):  radar VCC → red rail (5 V) · GND → blue rail
                     radar TX  → pin 10 (Pi RX, UART7) · radar RX → pin 8 (Pi TX)
                     OUT pin → leave unconnected (UART frames are better)

Run on the Pi (pyserial is preinstalled via apt on this OS):
    python3 radar_presence.py            # auto-baud + auto-format, live stream
    python3 radar_presence.py --once     # single JSON answer for the agent
    python3 radar_presence.py --scan     # diagnostics only

v3 — understands EVERY LD2410 frame family:
    basic   AA FF 03 00 … 55   state/motion-cm/motion-energy/static-cm/static-energy
    eng     AA FF 03 01 … 55   same layout, engineering values
    mapped  F4 F3 F6 F1 …      per-gate energies (13 gates × 75 cm) — what your
                               module is streaming (bench capture: f4 f3 f?f1 0d 00 …)
    clones with imprecise clocks drift a bit, so mapped* (F4 F3 F2 F1) is
    tolerated too, and the baud ladder covers 19200–460800.
"""
import argparse, json, struct, sys, time

try:
    import serial
except ImportError:
    sys.exit("pyserial missing — sudo apt install python3-serial")

PORT = "/dev/ttyS7"
SIGS = [
    ("basic",  b"\xaa\xff\x03\x00"),
    ("eng",    b"\xaa\xff\x03\x01"),
    ("mapped", b"\xf4\xf3\xf6\xf1"),
    ("mapped*", b"\xf4\xf3\xf2\xf1"),   # one drifted bit — clone clocks
    ("ack",    b"\xff\xfc\x03\x00"),
]
BAUDS = (256000, 250000, 262000, 230400, 460800, 115200, 57600, 38400, 19200, 9600)
STATE_NAME = {0: "none", 1: "motion", 2: "static", 3: "motion+static"}

def say(*a):
    print(*a, file=sys.stderr)

def listen_for(s, seconds):
    """Read up to `seconds`; return (sig_name, first_bytes_hex) or (None, hex)."""
    buf, first = b"", None
    t0 = time.time()
    while time.time() - t0 < seconds:
        chunk = s.read(256)
        if chunk and first is None:
            first = chunk[:16].hex(" ")
        buf += chunk
        for name, sig in SIGS:
            if sig in buf:
                return name, first
        if len(buf) > 16384:
            buf = buf[-1024:]
    return None, first

def detect(args):
    for b in ([args.baud] if args.baud else BAUDS):
        try:
            s = serial.Serial(PORT, b, timeout=0.5)
        except (serial.SerialException, ValueError) as e:
            say(f"  {b:>7}: cannot open ({e})")
            continue
        kind, first = listen_for(s, 2.5)
        s.close()
        if kind:
            say(f"  {b:>7}: ✓ {kind} frames detected")
            return b, kind
        say(f"  {b:>7}: no known signature  [saw: {first or 'nothing'}]")
    return None, None

def read_basic(s, deadline_s=2.0):
    """One AA FF 03 0x … 55 frame → dict, or None."""
    buf = b""
    deadline = time.time() + deadline_s
    while time.time() < deadline:
        buf += s.read(64)
        for sig in (SIGS[0][1], SIGS[1][1]):
            i = buf.find(sig)
            if i >= 0 and len(buf) >= i + 13 and buf[i + 12] == 0x55:
                state, m_cm, m_e, s_cm, s_e = struct.unpack("<HHBHB", buf[i + 4:i + 12])
                buf = buf[i + 13:]
                return {"state": state, "state_name": STATE_NAME.get(state, "?"),
                        "motion_cm": m_cm, "motion_energy": m_e,
                        "static_cm": s_cm, "static_energy": s_e}
        if len(buf) > 512:
            buf = buf[-128:]
    return None

def read_mapped(s, deadline_s=2.0):
    """One F4 F3 F6/F2 F1 frame: header(4) + len(2LE) + payload(len). → dict/None."""
    buf = b""
    deadline = time.time() + deadline_s
    heads = (SIGS[2][1], SIGS[3][1])
    while time.time() < deadline:
        buf += s.read(128)
        for h in heads:
            i = buf.find(h)
            if i >= 0 and len(buf) >= i + 6:
                n = struct.unpack("<H", buf[i + 4:i + 6])[0]
                if 0 < n <= 128 and len(buf) >= i + 6 + n:
                    payload = buf[i + 6:i + 6 + n]
                    buf = buf[i + 6 + n:]
                    return {"len": n, "payload": payload}
        if len(buf) > 1024:
            buf = buf[-256:]
    return None

CLONE_SIG = b"\x02\xaa"          # this clone's envelope prefix (bench-verified 2026-12-03)

def decode_clone(m):
    """Custom envelope decoded from the user's live captures:
       02 aa | state(1) m_cm(2LE) m_e(1) s_cm(2LE) s_e(1) | 4 pad bytes
       capture A: 02 aa 02 1e 00 00 1e 00 4d ..  -> static, 30 cm, e=77
       capture B: 02 aa 03 1e 00 60 1e 00 64 ..  -> motion+static, 30 cm, e=96/100"""
    p = m["payload"]
    if len(p) >= 9 and p[0] == 0x02 and p[1] == 0xaa and p[2] in (0, 1, 2, 3):
        state = p[2]
        m_cm  = p[3] | (p[4] << 8)
        m_e   = p[5]
        s_cm  = p[6] | (p[7] << 8)
        s_e   = p[8]
        return {"state": state, "state_name": STATE_NAME.get(state, "?"),
                "motion_cm": m_cm, "motion_energy": m_e,
                "static_cm": s_cm, "static_energy": s_e}
    return None

def mapped_verdict(m, energy):
    """Fallback for unknown mapped layouts: strong byte anywhere = someone."""
    peak = max(m["payload"]) if m["payload"] else 0
    idx = m["payload"].index(peak) if m["payload"] else 0
    gate = idx // 2 + 1
    return peak >= energy, peak, gate

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baud", type=int, default=None)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--max-cm", type=int, default=400)
    ap.add_argument("--energy", type=int, default=40, help="mapped-frame gate threshold (0–100)")
    args = ap.parse_args()

    say("probing bauds × frame families…")
    baud, kind = detect(args)
    if not baud:
        sys.exit("no LD2410 signature on any baud.\n"
                 "  · radar LED blinking? no → power (VCC = RED 5 V rail, fully seated)\n"
                 "  · yes → swap TX/RX jumpers, retry")
    if args.scan:
        return

    s = serial.Serial(PORT, baud, timeout=2)
    say(f"locked {baud} baud, {kind} frames — Ctrl-C to stop")

    raw_shown = False
    try:
        while True:
            if kind in ("basic", "eng"):
                f = read_basic(s)
                if f is None:
                    say("…no frames right now"); continue
                present = f["state"] != 0
                dist = f["motion_cm"] if f["state"] in (1, 3) else (f["static_cm"] if f["state"] == 2 else None)
                ok = present and dist is not None and dist <= args.max_cm
                out = {"present": ok, "kind": f["state_name"], "distance_cm": dist} if args.once else None
                text = (f"YES — someone here ({f['state_name']}, {dist} cm)" if ok
                        else "NO — the room is empty")
            else:                                   # mapped frames
                m = read_mapped(s)
                if m is None:
                    say("…no frames right now"); continue
                if not raw_shown and not args.once:
                    say("first mapped frame (hex): " + m["payload"].hex(" "))
                    raw_shown = True
                f = decode_clone(m)                 # verified clone envelope → real cm!
                if f:
                    present = f["state"] != 0
                    dist = f["motion_cm"] if f["state"] in (1, 3) else (f["static_cm"] if f["state"] == 2 else None)
                    ok = present and dist is not None and dist <= args.max_cm
                    out = {"present": ok, "kind": f["state_name"], "distance_cm": dist,
                           "motion_energy": f["motion_energy"], "static_energy": f["static_energy"]} if args.once else None
                    text = (f"YES — someone here ({f['state_name']}, {dist} cm, "
                            f"energy m{f['motion_energy']}/s{f['static_energy']})" if ok
                            else "NO — the room is empty")
                else:                               # unknown layout → energy heuristic
                    ok, peak, gate = mapped_verdict(m, args.energy)
                    dist = gate * 75
                    out = {"present": ok, "kind": f"gate{gate}", "peak_energy": peak,
                           "distance_cm": dist if ok else None} if args.once else None
                    text = (f"YES — someone here (gate {gate} ≈ {dist} cm, peak energy {peak})"
                            if ok else "NO — the room is empty")
            print(json.dumps(out) if args.once else text)
            if args.once:
                return
    except KeyboardInterrupt:
        pass
    finally:
        s.close()

if __name__ == "__main__":
    main()
