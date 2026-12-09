"""Writes the files the handbook asks for, plus the audit trail behind them."""
from __future__ import annotations

import json
import os
from typing import Dict

FILES = {
    "forecast.json": lambda o: {"as_of": o["as_of"], "horizon_days": o["horizon_days"],
                                "event_template": o["forecasts"][0]["event"] if o["forecasts"] else "",
                                "calibration": o["calibration"],
                                "forecasts": o["forecasts"]},
    "portfolio.json": lambda o: o["portfolio"],
    "citations.json": lambda o: o["citations"],
    "manipulation_report.json": lambda o: o["screening"],
    "run_meta.json": lambda o: {k: o[k] for k in ("generated_at", "as_of", "horizon_days",
                                                  "dataset", "providers", "model", "calibration",
                                                  "diff_vs_previous", "feed_items_used",
                                                  "budget", "policy")}
                                    | {"forecasts": [{"company": f["company"],
                                                      "probability": f["probability"]}
                                                     for f in o["forecasts"]],
                                       "portfolio": {"holdings": o["portfolio"]["holdings"]}},
}


def write(outputs: Dict, out_dir: str) -> Dict[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    written = {}
    for name, fn in FILES.items():
        path = os.path.join(out_dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(fn(outputs), fh, indent=2, ensure_ascii=False)
        written[name] = path
    for key, name in (("thesis_md", "thesis.md"), ("explain_md", "explain.md")):
        path = os.path.join(out_dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(outputs[key])
        written[name] = path
    return written
