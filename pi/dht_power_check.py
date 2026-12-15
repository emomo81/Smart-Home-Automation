#!/usr/bin/env python3
"""DHT11 power check without a multimeter - uses spare pin 33 (wPi 22) as a tester.

Run:  python3 dht_power_check.py      (no sudo needed)
Follow the prompts: you touch ONE jumper from pin 33 to the sensor's legs.
  VCC test: pin 33 pulled DOWN internally -> reads 1 only if the leg really has 3.3 V
  GND test: pin 33 pulled UP internally   -> reads 0 only if the leg really is ground
Never touch pin 33 to a 5 V point (pins 2/4) - this board's GPIO is 3.3 V only.
"""
import subprocess
import time

PIN = "22"          # wPi 22 = physical pin 33, unused by Momo


def gpio(*a):
    return subprocess.run(["gpio", *a], capture_output=True, text=True).stdout.strip()


def read_with(pull):
    gpio("mode", PIN, "in")
    gpio("mode", PIN, pull)
    time.sleep(0.2)
    vals = {gpio("read", PIN) for _ in range(5)}
    return vals.pop() if len(vals) == 1 else "flicker"


def test(name, pull, good, bad_msg):
    input(f"\n{name}: put a jumper from Pi pin 33 to the DHT11's {name} LEG (the sensor's own leg, "
          f"not the rail), then press Enter...")
    v = read_with(pull)
    if v == good:
        print(f"  OK - the {name} leg is connected.")
        return True
    print(f"  PROBLEM - read {v!r}. {bad_msg}")
    return False


def main():
    print(__doc__.split("Run:")[0].strip())
    if read_with("down") != "0" or read_with("up") != "1":
        print("Pin 33 itself isn't free/working - unplug anything on it and retry.")
        return
    vcc = test("VCC", "down", "1",
               "No 3.3 V reaches the sensor: re-seat the jumper from Pi pin 1 to the sensor's VCC.")
    gnd = test("GND", "up", "0",
               "The sensor isn't grounded: run a jumper straight from its GND leg to Pi pin 6.")
    gpio("mode", PIN, "tri")
    print()
    if vcc and gnd:
        print("Power and ground both reach the sensor, and pin 7 is proven OK -> the DHT11 itself is dead. "
              "Replace it (same wiring, no code changes).")
    else:
        print("Fix the wiring above, then run:  sudo python3 dht11_read.py")
    print("Remove the test jumper from pin 33 now.")


if __name__ == "__main__":
    main()
