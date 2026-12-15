#!/usr/bin/env bash
# Upload the trained intent model + model card to the Hugging Face Hub.
# One-time:  hf auth login      (paste a token with "write" access)
# Then, after every retrain:   bash nlp/upload_to_hf.sh
set -euo pipefail
cd "$(dirname "$0")"

REPO="${HF_REPO:-emocodex/momo-smart-home-intent}"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

cp hf/README.md hf/example.py "$STAGE/"
cp model/intent.joblib model/meta.json "$STAGE/"
cp train_intent.py data/commands.csv "$STAGE/"

hf repos create "$REPO" --repo-type model --public --exist-ok
hf upload "$REPO" "$STAGE" . --repo-type model \
   --commit-message "Upload intent model v$(python3 -c 'import json;print(json.load(open("model/meta.json"))["version"])')"
echo "Done: https://huggingface.co/$REPO"
