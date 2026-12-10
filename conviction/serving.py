"""Which data the hosted page is showing, and whether a committed run can be served.

The page must never break and must never lie about its data. Two questions decide both,
and they are asked here rather than in the HTTP app so they can be tested without a
server:

* is there a committed live pull in the repository, complete enough to serve?
* do the committed outputs describe the same bundle the app is serving?

A half-copied bundle (a dataset without its outputs, or outputs from a different pull)
answers no to the first, and the app keeps the stub.
"""

from __future__ import annotations

import json
import os

LIVE_NAME = "live-nse"  # the manifest name a live NSE pull writes


def bundle_name(path: str) -> str:
    """The manifest name of the dataset bundle at `path`, or "" when there is none."""
    try:
        with open(os.path.join(path, "manifest.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return ""
    return str(manifest.get("name") or "") if isinstance(manifest, dict) else ""


def run_meta(out_dir: str) -> dict:
    """outputs/run_meta.json in `out_dir`, or {} when it is missing or unreadable."""
    try:
        with open(os.path.join(out_dir, "run_meta.json"), encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    return meta if isinstance(meta, dict) else {}


def ran_name(meta: dict) -> str:
    """The manifest name the run recorded for the data it read."""
    dataset = meta.get("dataset") if isinstance(meta, dict) else None
    manifest = (dataset or {}).get("manifest") or {}
    return str(manifest.get("name") or "") if isinstance(manifest, dict) else ""


def committed_live(bundle: str, outputs: str) -> str:
    """The committed live bundle to serve, or "" when the repo does not carry a usable one.

    Usable means both halves are present and describe the same data: the bundle says it is
    a live NSE pull, and the outputs beside it were produced from one.
    """
    if bundle_name(bundle) != LIVE_NAME:
        return ""
    return bundle if ran_name(run_meta(outputs)) == LIVE_NAME else ""


def served_name(dataset: str) -> str:
    """The manifest name of the bundle `dataset` refers to, or "" when it cannot be read."""
    if dataset in ("live", "live-nse", "live5"):
        return LIVE_NAME  # the adapter pulls a live NSE bundle; its manifest says so
    return bundle_name(dataset)


def committed_outputs(out_dir: str) -> dict:
    """A committed run's outputs, rebuilt from `out_dir` as the page needs them.

    run_meta.json keeps a trimmed forecast list (company and probability only), so the keys
    the per-file JSONs own are dropped and `export.collect` fills them back in. The
    plain-English copy is committed as Markdown beside them and is kept byte for byte.
    """
    from . import export

    meta = dict(run_meta(out_dir))
    explain = os.path.join(out_dir, "explain.md")
    if os.path.isfile(explain):
        with open(explain, encoding="utf-8") as fh:
            meta["explain_md"] = fh.read()
    trimmed = ("forecasts", "calibration", "portfolio", "screening", "citations")
    return export.collect(out_dir, {k: v for k, v in meta.items() if k not in trimmed})


def committed_dataset(dataset: str, out_dir: str, meta: dict | None = None) -> bool:
    """True when the committed outputs in `out_dir` describe the bundle `dataset` names.

    A committed run is only a committed run if it describes the same data: the stub bundle
    for the default deployment, or a live NSE pull when the app serves live. Anything else
    must be computed, not served, or the page would show one dataset's numbers under
    another dataset's label.
    """
    meta = run_meta(out_dir) if meta is None else meta
    served = served_name(dataset)
    return bool(served) and served == ran_name(meta)


def health(dataset: str, out_dir: str, has_committed_live: bool) -> dict:
    """Labels and booleans only: no server path leaves this process."""
    live = served_name(dataset) == "live-nse"
    committed = committed_dataset(dataset, out_dir)
    return {
        "ok": True,
        "dataset": "live" if live else "committed stub" if committed else "custom",
        "committed_run_available": committed,
        "committed_live_bundle": has_committed_live,  # what the repo carries
    }


_TYPES = {".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2"}


def static_assets(web_dir: str, skip: tuple = ("app.js",)) -> dict:
    """The page's other scripts, the charting library and the fonts: path -> (bytes, type).

    Read once at import, like the page. Only .js and .woff2 files are served, from the web
    folder and its vendor and fonts subfolders, so nothing else in the repo is reachable.
    """
    out = {}
    for sub in ("", "vendor", "fonts"):
        folder = os.path.join(web_dir, sub)
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            ctype = _TYPES.get(os.path.splitext(name)[1])
            if ctype and name not in skip:
                with open(os.path.join(folder, name), "rb") as fh:
                    out[f"/{sub}/{name}".replace("//", "/")] = (fh.read(), ctype)
    return out
