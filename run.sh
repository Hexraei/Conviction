#!/usr/bin/env bash
# One command for the whole desk: tests, pipeline, outputs, UI.
set -euo pipefail
cd "$(dirname "$0")"
python3 -m unittest discover -s tests
python3 scripts/make_stub_dataset.py
python3 -m research_desk run --dataset data/stub --out outputs
echo
echo "outputs written to ./outputs"
echo "UI: python3 -m research_desk serve --dataset data/stub --out outputs"
