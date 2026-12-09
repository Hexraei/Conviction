"""Static export: one self-contained HTML file with the run inlined.

Useful when there is no server to host: the same page, with the data baked in,
works on GitHub Pages or any static host. The live form is hidden in that mode
because a static page cannot re-run the pipeline.
"""
from __future__ import annotations

import json
import os
from typing import Dict

from . import report

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "web", "index.html")


def _collect(out_dir: str, outputs: Dict) -> Dict:
    """Rebuild the same payload the live API returns, from the written files."""
    data = dict(outputs)
    for name, key in (("forecast.json", None), ("portfolio.json", "portfolio"),
                      ("manipulation_report.json", "screening"),
                      ("citations.json", "citations")):
        path = os.path.join(out_dir, name)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
        if name == "forecast.json":
            data.setdefault("forecasts", payload.get("forecasts", []))
            data.setdefault("calibration", payload.get("calibration", {}))
        else:
            data[key] = payload
    return data


def export(outputs: Dict, out_dir: str, site_dir: str) -> str:
    os.makedirs(site_dir, exist_ok=True)
    data = _collect(out_dir, outputs)
    with open(TEMPLATE, encoding="utf-8") as fh:
        html = fh.read()
    # Angle brackets in inlined JSON must not appear literally or they break the HTML script.
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    inject = f"<script>window.__DATA__={blob};window.__STATIC__=true;</script>\n<script>\n"
    html = html.replace("<script>\n", inject, 1)
    path = os.path.join(site_dir, "index.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    for name in ("manipulation_report.json", "citations.json", "forecast.json"):
        source = os.path.join(out_dir, name)
        if os.path.exists(source):
            with open(source, encoding="utf-8") as fh:
                payload = fh.read()
            with open(os.path.join(site_dir, name), "w", encoding="utf-8") as fh:
                fh.write(payload)
    with open(os.path.join(site_dir, ".nojekyll"), "w", encoding="utf-8") as fh:
        fh.write("")
    return path
