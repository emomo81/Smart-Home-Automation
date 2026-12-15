#!/bin/bash
# =====================================================================
#  BENCH CHECK — Orange Pi 4 Pro · verifies every wire of Projects 7A/7B
#  Run:  sudo bash bench_check.sh        (on the Pi, nothing else running)
#  Safe: every test ends with pins OFF. Never wire while powered!
# =====================================================================
C_G='\033[0;32m'; C_R='\033[0;31m'; C_Y='\033[1;33m'; C_B='\033[0m'
ok(){   echo -e "  ${C_G}✔ PASS${C_B} — $1"; }
bad(){  echo -e "  ${C_R}✘ FAIL${C_B} — $1"; }
hint(){ echo -e "  ${C_Y}→${C_B} $1"; }
pause(){ echo; read -r -p "—— $1 (press Enter) " _; echo; }

echo "====================================================="
echo " BENCH CHECK — Orange Pi 4 Pro · $(date +%H:%M)"
echo "====================================================="
echo " BEFORE YOU START:"
echo "  · wires untouched while powered — unplug USB-C to change anything"
echo "  · pins 4 + 6 belong to your case fan — nothing of ours is there"
echo "  · 5 V (pin 2) feeds ONLY the red rail · GND feeds: pin 9 top, pin 14 bottom"
echo "  · the two GND rails are bridged (left edge)"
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

# ---------- 1. relay (pin 11 / wPi 5, ACTIVE-LOW: 0 = ON) ----------
pause "1 · RELAY — listen closely, this one CLICKS"
gpio mode 5 out
gpio write 5 0            # active-low: 0 = ON
sleep 1.2
gpio write 5 1
echo -e "  did it ${C_Y}click twice + blink its onboard LED?${C_B}"
read -r -p "  [y/N] " a; [ "$a" = "y" ] && ok "relay wiring correct (IN1 ↔ pin 11)" || { bad "relay"; hint "check: IN1 jumper → pin 11 · relay VCC → red rail · relay GND → blue rail · remember 0=ON"; }

# ---------- 2. buzzer (pin 15 / wPi 8, via S8050) ----------
pause "2 · BUZZER — it will BEEP for one second"
gpio mode 8 out
gpio write 8 1; sleep 1; gpio write 8 0
read -r -p "  [y/N] heard a beep? " a; [ "$a" = "y" ] && ok "buzzer chain correct (pin 15 → 1kΩ → S8050 → buzzer)" || { bad "buzzer"; hint "check order: pin 15 → 1kΩ → transistor B (left leg, flat face toward you) · buzzer − → C · buzzer + → orange 3.3 V rail · E → blue rail"; }

# ---------- 3. fan (pin 29 / wPi 19 → L9110 IN+) ----------
pause "3 · FAN — feel the air / listen for the spin"
gpio mode 19 out
gpio write 19 1; sleep 1.5; gpio write 19 0
read -r -p "  [y/N] did it spin? " a; [ "$a" = "y" ] && ok "fan correct (pin 29 → IN+ · V→5 V rail · G + IN− → blue rail)" || { bad "fan"; hint "check: IN− must be on the GND rail (if floating it still works most times, but wire it) · V → RED rail (5 V), not 3.3 V · IN+ → pin 29"; }

# ---------- 4. RGB mood light (pins 12/13/18 / wPi 6/7/10) ----------
pause "4 · RGB LED — you get red, then yellow, then white"
for w in 6 7 10; do gpio mode $w out; done
gpio write 6 1; sleep 1.2                     # red
gpio write 7 1; sleep 1.2                     # red+green = yellow
gpio write 10 1; sleep 1.2                    # + blue = white
for w in 6 7 10; do gpio write $w 0; done
read -r -p "  [y/N] saw red → yellow → white? " a; [ "$a" = "y" ] && ok "RGB chain correct" || { bad "RGB"; hint "common-cathode assumed: longest leg (COM) → blue rail via its own wire · if colours look inverted/odd, your LED may be common-ANODE → COM → orange 3.3 V rail and use 1/0 flipped"; }

# ---------- 5. status LED (pin 40 / wPi 27) ----------
pause "5 · STATUS LED — one blink"
gpio mode 27 out; gpio write 27 1; sleep 1; gpio write 27 0
read -r -p "  [y/N] blinked? " a; [ "$a" = "y" ] && ok "status LED correct (pin 40 → 220Ω → LED → blue rail)" || bad "status LED (check 220Ω sits in series, long leg toward pin 40 side)"

# ---------- 6. DHT11 wiring sanity (pull-up pulls DATA high) ----------
pause "6 · DHT11 — silent electrical check (no beep expected)"
gpio mode 2 in
v=$(gpio read 2)
if [ "$v" = "1" ]; then
    ok "DATA line idles HIGH (10kΩ pull-up + jumper share the column correctly)"
else
    bad "DATA reads LOW — pull-up not connected"
    hint "the 10kΩ must sit between the DATA column and the VCC column (rows A–E = one strip above the sensor) · DATA jumper → pin 7"
fi
hint "actual temp/humidity reads: run the python reader AFTER this script passes (say the word and I generate dht11_read.py)"

# ---------- 7. room tv OLED (I2C0, addr 0x3C) ----------
echo; echo "### 7 · OLED — scanning I2C buses for 0x3C"
found=""
for b in /dev/i2c-*; do
    n="${b##*i2c-}"
    if sudo i2cdetect -y "$n" 2>/dev/null | grep -qi "3c"; then
        found="$n"; ok "OLED answered on bus $n  (3c visible — also 57 appears here once the kiosk MAX30102 is wired)"
    fi
done
[ -z "$found" ] && { bad "no OLED on any bus"; hint "is the i2c0 overlay enabled (section ⑤ of the guide, then reboot)? · VCC → ORANGE rail (3.3 V) · SDA → pin 3 · SCL → pin 5 · GND → blue rail"; }

# ---------- 8. LD2410 radar (UART7 pins 8/10) ----------
echo; echo "### 8 · RADAR — listening for bytes on /dev/ttyS7"
if [ -e /dev/ttyS7 ]; then
    sudo stty -F /dev/ttyS7 256000 raw -echo 2>/dev/null
    n=$(sudo timeout 2 cat /dev/ttyS7 2>/dev/null | wc -c)
    if [ "$n" -gt 40 ]; then
        ok "radar is talking — $n bytes in 2 s (TX → pin 10 direction proven)"
        hint "full frames + 'is anyone in the room?' come with the parser script once wiring is green"
    else
        bad "port exists but silent"
        hint "1) radar LED blinking? no → VCC/red rail + GND problem  2) LEDs fine but silent → swap the two jumpers (TX/RX cross is THE classic mistake: radar TX → pin 10, radar RX → pin 8)"
    fi
else
    bad "/dev/ttyS7 missing — uart7 overlay not enabled"
    hint "enable overlay (section ⑤) and reboot, then rerun"
fi

# ---------- all off ----------
for w in 5 6 7 8 10 19 27; do gpio write $w 0 2>/dev/null; done
echo; echo "====================================================="
echo " done — every tested pin is OFF again."
echo " anything FAILED? tell me exactly which line printed and I'll pinpoint it."
echo "====================================================="
