#!/bin/bash
# =====================================================================
#  BENCH CHECK 7B — Senses + extras board ONLY (radar·DHT11·RGB·LED·fan·OLED)
#  Run:  sudo bash bench_check.sh        (on the Pi, nothing else running)
#  Safe: every test ends with pins OFF. Never wire while powered!
# =====================================================================
C_G='\033[0;32m'; C_R='\033[0;31m'; C_Y='\033[1;33m'; C_B='\033[0m'
ok(){   echo -e "  ${C_G}✔ PASS${C_B} — $1"; }
bad(){  echo -e "  ${C_R}✘ FAIL${C_B} — $1"; }
hint(){ echo -e "  ${C_Y}→${C_B} $1"; }
pause(){ echo; read -r -p "—— $1 (press Enter) " _; echo; }

echo "====================================================="
echo " BENCH CHECK 7B v3 · $(date +%H:%M) · 4-beep audit · status retired"
echo "====================================================="
echo " BEFORE YOU START:"
echo "  · wires untouched while powered — unplug USB-C to change anything"
echo "  · pins 4 + 6 belong to your case fan — nothing of ours is there"
echo "  · 5 V (pin 2) feeds ONLY the red rail · GND feeds: pin 20 top, pin 14 bottom"
echo "  · 3.3 V: pin 1 = DHT VCC DIRECT · pin 17 = OLED VCC — no rails in between"
echo "  · the two GND rails are bridged (left edge)
  · the [y/N] steps need YOUR eyes/hands: look, feel, THEN type y — empty answer = FAIL"
echo "====================================================="
pause "Step 0 done? Board powered, hands off the wires"

# ---------- 0. wiringOP ----------
echo; echo "### 0 · wiringOP present?"
if command -v gpio >/dev/null 2>&1; then
    ok "gpio tool found"
else
    bad "wiringOP not installed"
    hint "git clone https://github.com/orangepi-xunlong/wiringOP && cd wiringOP && sudo ./build && cd .. && sudo bash bench_check.sh"
    exit 1
fi
gpio readall 2>/dev/null | head -14
echo "  (keep this table — the wPi column is what every command below uses)"

pause "0.5 · RAIL AUDIT — multimeter beep mode, Pi OFF for this (plug back after)"
echo "  beep pin 2  ↔ red rail FAR end       (top 5 V: fan + radar)"
echo "  beep pin 20 ↔ top blue rail FAR end  (top GND)"
echo "  beep pin 14 ↔ bottom blue FAR end    (bottom GND)"
echo "  beep top blue rail ↔ bottom blue rail (bridge, left edge)"
echo "  ALSO check: 830 boards often SPLIT each rail mid-way — red+blue rails need a"
echo "  LEFT-half ↔ RIGHT-half bridge jumper, or a feed on one half leaves the other dead"
echo "  NO multimeter? skip the beeps: Pi OFF, pull EACH of the 4 wires and push it back"
echo "  firmly at BOTH ends (header + rail) — a plug can look seated and not be biting"
read -r -p "  all four beeped? [y/N] " a
[ "$a" = "y" ] && ok "rails healthy" || { bad "audit not confirmed (or a feed is out)"; hint "ONE lost feed kills every device on that rail AT ONCE (bench-proven: fan+radar+DHT died together) — re-seat those 5 rail wires before any other debugging, then rerun"; }

# ---------- 1. fan (pin 29 / wPi 19 → L9110 IN+) ----------
pause "1 · FAN — feel the air / listen for the spin"
gpio mode 19 out
gpio write 19 1; sleep 1.5; gpio write 19 0
read -r -p "  [y/N] did it spin? " a; [ "$a" = "y" ] && ok "fan correct (pin 29 → IN+ · V→5 V rail · G + IN− → blue rail)" || { bad "fan"; hint "FIRST re-run the rail audit (0.5) — fan shares the top red rail with the radar · then: IN− → GND rail · V → RED rail (5 V) · IN+ → pin 29"; }

# ---------- 2. RGB mood light (pins 12/13/18 / wPi 6/7/10) ----------
pause "2 · RGB LED — you get red, then yellow, then white"
for w in 6 7 10; do gpio mode $w out; done
gpio write 6 1; sleep 1.2                     # red
gpio write 7 1; sleep 1.2                     # red+green = yellow
gpio write 10 1; sleep 1.2                    # + blue = white
for w in 6 7 10; do gpio write $w 0; done
read -r -p "  [y/N] saw red → yellow → white? " a; [ "$a" = "y" ] && ok "RGB chain correct" || { bad "RGB"; hint "common-cathode assumed: longest leg (COM) → blue rail via its own wire · if colours look inverted/odd, your LED may be common-ANODE → COM → orange 3.3 V rail and use 1/0 flipped"; }

# ---------- 3. status LED (pin 40 / wPi 27) ----------
echo "  — 3 · STATUS LED: RETIRED (the RGB covers status in software) — nothing to test"

# ---------- 4. DHT11 wiring sanity (pull-up pulls DATA high) ----------
pause "4 · DHT11 — silent electrical check (no beep expected)"
gpio mode 2 in
v=$(gpio read 2)
if [ "$v" = "1" ]; then
    ok "DATA line idles HIGH (10kΩ pull-up + jumper share the column correctly)"
else
    bad "DATA reads LOW — pull-up not connected"
    hint "DHT VCC must go DIRECT to pin 1 (M-M jumper, orange rail retired) · then: 10kΩ between DATA and VCC columns (rows A–E), DATA jumper → pin 7"
fi
hint "real readings now: python3 dht11_read.py (already in ~/Downloads with the other scripts)"

# ---------- 5. room tv OLED (I2C0, addr 0x3C) ----------
echo; echo "### 5 · OLED — scanning I2C buses for 0x3C"
found=""
for b in /dev/i2c-*; do
    n="${b##*i2c-}"
    if sudo i2cdetect -y "$n" 2>/dev/null | grep -qi "3c"; then
        found="$n"; ok "OLED answered on bus $n  (3c visible — also 57 appears here once the kiosk MAX30102 is wired)"
    fi
done
[ -z "$found" ] && { bad "no OLED on any bus"; hint "is the i2c0 overlay enabled (section 5 of the guide, then reboot)? · VCC → pin 17 direct (3.3 V — do NOT stack it on pin 1) · SDA → pin 3 · SCL → pin 5 · GND → pin 9 direct"; }

# ---------- 6. LD2410 radar (UART7 pins 8/10) ----------
echo; echo "### 6 · RADAR — listening for bytes on /dev/ttyS7"
if [ -e /dev/ttyS7 ]; then
    sudo stty -F /dev/ttyS7 115200 raw -echo 2>/dev/null
    n=$(sudo timeout 2 cat /dev/ttyS7 2>/dev/null | wc -c)
    if [ "$n" -gt 40 ]; then
        ok "radar is talking — $n bytes in 2 s (TX → pin 10 direction proven)"
        hint "garbled bytes at 115200 = wiring PROVEN (factory baud is 256000) — real frames: python3 radar_presence.py (pyserial handles 256000)"
    else
        bad "port exists but silent"
        hint "radar DARK while fan spins = dead rail half → bench-proven fix 2026-11-30: VCC beside the fan, KEEP it there (or bridge red+blue rail halves) · LEDs blink but silent → swap TX/RX (TX → pin 10, RX → pin 8)"
    fi
else
    bad "/dev/ttyS7 missing — uart7 overlay not enabled"
    hint "enable overlay (section 5) and reboot, then rerun"
fi

# ---------- all off ----------
for w in 5 6 7 8 10 19 27; do gpio write $w 0 2>/dev/null; done
echo; echo "====================================================="
echo " done — every tested pin is OFF again."
echo " anything FAILED? tell me exactly which line printed and I'll pinpoint it."
echo "====================================================="
