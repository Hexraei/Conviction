"""Add the price-record claims to the bear side of a committed forecast.json, in place.

The committed live run predates the price-record bear. Re-running the pipeline would
move the probabilities (the macro tone is not reproduced offline), so this applies the
same function the pipeline now uses to the committed run and touches only each name's
bear side. Nothing else in the file changes.

    python3 scripts/add_price_bear.py outputs/live/forecast.json
"""

from __future__ import annotations

import json
import sys

from conviction.price_bear import add_to_bear


def main(path: str) -> int:
    with open(path, encoding="utf-8") as fh:
        raw = fh.read()
    data = json.loads(raw)
    changed = 0
    for f in data["forecasts"]:
        bear = f["reasoning"]["bear"]
        if any(c.get("source_kind") == "price_record" for c in bear.get("claims", [])):
            continue
        new = add_to_bear(bear, f["company"], f["price_context"], data["as_of"])
        if new is not bear:
            f["reasoning"]["bear"] = new
            changed += 1
    indent = 2 if raw.startswith('{\n  "') else None
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=indent, ensure_ascii=False)
        fh.write("\n" if raw.endswith("\n") else "")
    print(f"{changed} names gained price-record claims")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
