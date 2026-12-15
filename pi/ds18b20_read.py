#!/usr/bin/env python3
"""DS18B20 temperature reader - the kit's Plan B weather sensor (DHT11 died).
Kernel 1-Wire: NO bit-banging, NO periphery, kernel-own timing = rock solid.

One-time setup on the Pi (w1-gpio kernel module on a free GPIO):
    1. Free GPIO: pin 16 (wPi 9, PL5, kernel gpio 357) - freed when the status
       LED was retired. Wire DS18B20: VCC -> pin 1 direct, DATA -> pin 16,
       GND -> blue rail, 10 kOhm pull-up DATA <-> VCC (same breadboard dance).
    2. Check an overlay exists:
       ls /boot/dtb/*/overlay/*w1* /boot/dtb/overlay/*w1* 2>/dev/null
       If something prints, edit /boot/orangepiEnv.txt (or armbianEnv.txt):
           overlays=i2c0 uart7 w1-gpio
           param_w1_gpiopin=357
       (keep i2c0 uart7 that are already there!) then reboot.
    3. After reboot: ls /sys/bus/w1/devices/  -> a 28-xxxx folder must appear
    4. Then simply:  sudo python3 ds18b20_read.py

Output format matches dht11_read.py so demo_agent.py treats them alike.
"""
import glob
import sys
import time


def read_once():
    hits = glob.glob("/sys/bus/w1/devices/28-*")
    if not hits:
        return None, ("no 28-* device on the 1-Wire bus. Is the overlay enabled + "
                      "rebooted? ls /sys/bus/w1/devices/ and paste the output.")
    temp = None
    for dev in hits:
        try:
            with open(dev + "/temperature") as f:
                milli_c = int(f.read().strip())
            if milli_c == 85000 or milli_c == 0:      # 85.000 = failed conversion
                continue
            temp = milli_c / 1000.0
        except (OSError, ValueError):
            continue
    if temp is None:
        return None, "CRC/convert fail on all probes - run again (normal occasionally)."
    return temp, "ok"


def main():
    tries = 0
    while True:
        t, note = read_once()
        if t is not None:
            print(f"{t:.1f} C   0.0 % RH")            # DS18B20 = temp only
            return
        print(f"attempt {tries + 1}: {note}", file=sys.stderr)
        tries += 1
        if tries >= 5:
            sys.exit("5 failed attempts - paste the attempt lines above.")
        time.sleep(1.5)


if __name__ == "__main__":
    main()
