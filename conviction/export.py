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


def read_certificate(out_dir: str) -> Dict:
    """outputs/certificate.json if `python3 -m conviction.certify` has been run, else {}."""
    path = os.path.join(out_dir, "certificate.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def run_shock(dataset: str, preset: str, company: str = "") -> Dict:
    """One handbook shock against a bundle, for the page. Raises ShockError on bad input."""
    from . import shock
    return shock.apply_shock(dataset, [shock.preset(preset, company or None)])


def _shocks(outputs: Dict) -> Dict:
    """The three handbook shocks, precomputed, because a static page cannot run them."""
    from . import shock
    root = (outputs.get("dataset") or {}).get("root") or ""
    if not root or root.startswith("live"):
        return {"unavailable": "shocks re-run the desk, so they need the stub bundle or the live server"}
    try:
        return {name: run_shock(root, name) for name in sorted(shock.PRESETS)}
    except Exception as exc:    # a snapshot must still export; the page says why shocks are missing
        return {"unavailable": f"shocks could not be computed: {type(exc).__name__}: {exc}"}


def export(outputs: Dict, out_dir: str, site_dir: str) -> str:
    os.makedirs(site_dir, exist_ok=True)
    data = _collect(out_dir, outputs)
    data["certificate"] = read_certificate(out_dir)
    data["shocks"] = _shocks(outputs)
    with open(TEMPLATE, encoding="utf-8") as fh:
        html = fh.read()
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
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
