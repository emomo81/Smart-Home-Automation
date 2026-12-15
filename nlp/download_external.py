#!/usr/bin/env python3
"""
STAGE 1b (OPTIONAL) — download a public dataset as backup / augmentation.
--------------------------------------------------------------------------
Verified route (2026): CLINC150 raw JSON from the official clinc/oos-eval
GitHub repo. The HF `datasets` loader for clinc_oos breaks on datasets>=3
(legacy scripts), so we download the file directly — also better as a
*"just in case"* backup: one JSON file, works offline forever.

    python3 download_external.py

Produces:
  data/external/clinc150_full.json   the FULL backup (22,500 in-scope rows
                                     across 150 intents + 1,200 out-of-scope)
  data/external_clinc_oos.csv        merge-ready: OOS rows -> your "unknown"
                                     class (train_intent.py merges any csv
                                     referenced in build_rows)
"""
import csv, json, random, urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
URL = "https://raw.githubusercontent.com/clinc/oos-eval/master/data/data_full.json"
RAW = ROOT / "data" / "external" / "clinc150_full.json"
OUT = ROOT / "data" / "external_clinc_oos.csv"

def main():
    RAW.parent.mkdir(parents=True, exist_ok=True)
    if not RAW.exists():
        print("downloading", URL)
        urllib.request.urlretrieve(URL, RAW)
    d = json.loads(RAW.read_text())
    rows = [(t, "unknown", "") for k in ("oos_train", "oos_val", "oos_test") for t, _ in d[k]]
    random.Random(7).shuffle(rows)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["text", "intent", "slot"]); w.writerows(rows)
    print(f"backup: {RAW} ({RAW.stat().st_size/1e6:.1f} MB)")
    print(f"merge-ready: {OUT} ({len(rows)} unknown rows)")

if __name__ == "__main__":
    main()
