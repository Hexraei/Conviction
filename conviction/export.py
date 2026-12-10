"""Static export: one self-contained HTML file with the run inlined.

Useful when there is no server to host: the same page, with the data baked in,
works on GitHub Pages or any static host. The live form is hidden in that mode
because a static page cannot re-run the pipeline.
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Sequence

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "web", "index.html")
SCRIPT = os.path.join(HERE, "web", "app.js")
MODULE_TAG = '<script type="module" src="app.js"></script>'


def collect(out_dir: str, outputs: dict) -> dict:
    """Rebuild the same payload the live API returns, from the written files."""
    data = dict(outputs)
    for name, key in (
        ("forecast.json", None),
        ("portfolio.json", "portfolio"),
        ("manipulation_report.json", "screening"),
        ("citations.json", "citations"),
    ):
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


def read_certificate(out_dir: str) -> dict:
    """outputs/certificate.json if `python3 -m conviction.certify` has been run, else {}."""
    path = os.path.join(out_dir, "certificate.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def run_shock(
    dataset: str, preset: str, company: str = "", certificate: dict | None = None
) -> dict:
    """One handbook shock against a bundle, for the page. Raises ShockError on bad input.

    `certificate` is `certify`'s committed record: the shock reads its worst-case bound out of
    it rather than re-running certification, which would not fit the page's budget. Without
    one the shock still runs and says it has no bound.
    """
    from . import shock

    target = company or shock.default_company(dataset, preset, certificate)
    return shock.apply_shock(
        dataset, [shock.preset(preset, target or None)], certificate=certificate
    )


def run_item(
    dataset: str,
    item: dict,
    base_feed: Sequence[dict] = (),
    certificate: dict | None = None,
    answer: dict | None = None,
) -> dict:
    """One judge-typed feed item through the shock machinery.

    The page's add-a-document form and the shock tab answer with the same report, because
    they are the same question: what did this item do to the desk. `apply_shock` runs the
    desk clean and again with the item in the feed, so the answer carries the screening
    verdict on the item, every company's probability before and after, the claims that
    entered or left, and the bound. It runs rules-only by design, which is what makes the
    answer identical on every host. It is not quick: a full pass over a few thousand
    documents takes minutes on a small instance, so the page starts it as a background job
    and polls it, rather than holding a request open for a judge to wait on.
    """
    from . import shock

    return shock.apply_shock(
        dataset,
        [item],
        base_feed=base_feed,
        certificate=certificate,
        answer=answer,
    )


def hosted_extras(out_dir: str) -> dict:
    """Committed certificate, precomputed shocks and the case list, for a host that
    cannot run any of them itself."""
    extras = {"certificate": read_certificate(out_dir), "shocks": _read(out_dir, "shocks.json")}
    drills = _read(out_dir, "drills.json")
    if drills:
        extras["drills"] = drills
    points = _read(out_dir, "calibration_points.json")  # the walk-forward calls behind the dot plot
    if points:
        extras["calibration_points"] = points
    walk = _read(out_dir, "book_walk.json")  # the paper book walked forward on committed data
    if walk:
        extras["book_walk"] = walk
    suites = _read(out_dir, "screen_suites.json")  # every attack suite, side by side
    if suites:
        extras["screen_suites"] = suites
    return extras


def _read(out_dir: str, name: str) -> dict:
    path = os.path.join(out_dir, name)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _shocks(outputs: dict, certificate: dict | None = None) -> dict:
    """The three handbook shocks, precomputed, because a static page cannot run them."""
    from . import shock

    root = (outputs.get("dataset") or {}).get("root") or ""
    if not root or root.startswith("live"):
        return {
            "unavailable": "shocks re-run the desk, so they need the stub bundle or the live server"
        }
    try:
        return {
            name: run_shock(root, name, certificate=certificate) for name in sorted(shock.PRESETS)
        }
    except Exception as exc:  # a snapshot must still export; the page says why shocks are missing
        return {"unavailable": f"shocks could not be computed: {type(exc).__name__}: {exc}"}


def static_summary(data: dict) -> str:
    """The key numbers as plain HTML, for a reader with scripts off and for scrapers.

    It sits in a <noscript> element, so a browser with scripts on never shows it.
    """
    from html import escape as e

    cal = data.get("calibration") or {}
    brier = cal.get("brier") or {}
    ds = data.get("dataset") or {}
    rows = "".join(
        f"<li>{e(str(f.get('company')))} ({e(str(f.get('sector')))}): "
        f"{float(f.get('probability') or 0) * 100:.1f}% chance of beating "
        f"the index, {e(str(((f.get('thesis') or {}).get('stance')) or 'no stance'))}</li>"
        for f in data.get("forecasts", [])
    )
    live = "live" in str(ds.get("root", "")).lower()
    sides = (data.get("model") or {}).get("sides_by_model") or {}
    sides_text = ", ".join(f"{k} {v}" for k, v in sides.items()) or "none"
    where = (
        "live NSE"
        if live
        else "anonymised frozen dataset, codes are not NSE tickers, cutoff is its own timeline"
    )
    return (
        "<noscript><section><p><b>This page needs JavaScript for its full views. Key numbers, as "
        f"of {e(str(data.get('as_of')))}:</b></p>"
        f"<p>Data: {where}. "
        f"Arguments written by the model: {e(sides_text)}. "
        f"Brier {e(str(brier.get('calibrated')))} "
        f"({e(str(cal.get('brier_scored_on') or ''))}) against "
        f"{e(str(brier.get('coin_flip_0_5')))} for a coin flip. "
        f"{e(str(cal.get('reading') or ''))}</p><ul>{rows}</ul></section></noscript>"
    )


def _inline_script(html: str, data: dict) -> str:
    """Put the run and the page's own script inside the file: a snapshot has no server."""
    with open(SCRIPT, encoding="utf-8") as fh:
        script = fh.read()
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    inline = (
        f"<script>window.__DATA__={blob};window.__STATIC__=true;</script>\n"
        f'<script type="module">\n{script}\n</script>'
    )
    html = html.replace(MODULE_TAG, inline, 1)
    # the other scripts go in too, so the snapshot has the theme switch, tooltips and tour
    module = ' type="module"'
    for name, kind in (
        ("theme.js", ""),
        ("vendor/echarts.js", " defer"),
        ("charts.js", " defer"),
        ("home.js", module),
        ("manipulation.js", module),
        ("ui.js", module),
    ):
        tag = f'<script{kind} src="{name}"></script>'
        path = os.path.join(HERE, "web", name)
        if tag in html and os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                inline_kind = "" if kind == " defer" else kind  # an inline script runs in place
                html = html.replace(tag, f"<script{inline_kind}>\n{fh.read()}\n</script>", 1)
    return html


def export(outputs: dict, out_dir: str, site_dir: str) -> str:
    os.makedirs(site_dir, exist_ok=True)
    data = collect(out_dir, outputs)
    data["certificate"] = read_certificate(out_dir)
    data["shocks"] = _shocks(outputs, data["certificate"])
    if "unavailable" not in data["shocks"]:  # the hosted app reads these instead of running them
        with open(os.path.join(out_dir, "shocks.json"), "w", encoding="utf-8") as fh:
            json.dump(data["shocks"], fh, ensure_ascii=False)
    with open(TEMPLATE, encoding="utf-8") as fh:
        html = fh.read()
    html = html.replace("<!--NOSCRIPT-->", static_summary(data))
    html = _inline_script(html, data)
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
    fonts = os.path.join(HERE, "web", "fonts")
    shutil.copytree(fonts, os.path.join(site_dir, "fonts"), dirs_exist_ok=True)
    with open(os.path.join(site_dir, ".nojekyll"), "w", encoding="utf-8") as fh:
        fh.write("")
    return path
