"""Stored judge runs: every press is kept, and an identical press reuses the stored run.

A run is stored under `<out>/runs/<run_id>.json` with the item, the model that argued it, the
temperature, the tokens in and out, and the full answer the page rendered (the debate with the
agents' outputs). Reading a stored run needs no key and returns exactly what was stored, so a
judge can replay any run, and a second press with the same item against the same usable
documents answers from the store and says so instead of calling the model again.
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import tempfile
import time
from typing import Any

from . import jobs, judge
from .adapter import load_dataset

# RULE: bump this whenever the prompt text changes. The key does not hash the prompt, so an edit
# under the same version would serve a stored run argued from the old prompt.
# What a press does, in order. The page shows which one is running and which are left.
PHASES = (
    "Checking the item against the stored runs",
    "Screening and scoring every name with your item",
    "Arguing the case for the item's company: bull, bear, risk, judge",
    "Writing the answer and storing the run",
)


def phase(n: int) -> None:
    """Report phase n (1-based) of a press."""
    jobs.report(n, len(PHASES), PHASES[n - 1], list(PHASES[n:]))


PROMPT_VERSION = "debate-v2"


@functools.lru_cache(maxsize=4)
def _doc_ids(dataset: str) -> list[str]:
    """The dataset's document ids, read once per process: the committed bundle does not change."""
    return sorted(d.doc_id for d in load_dataset(dataset).docs())


def cache_key(item: dict, dataset: str) -> str:
    """The item, the sorted ids of the dataset's documents, and the prompt and model version.

    Other feed items are not in the key: the same item pressed twice must hit the store
    whatever else was added between the presses.
    """
    from .llm_client import settings

    cfg = settings()
    ids = _doc_ids(dataset)
    version = f"{PROMPT_VERSION}|{cfg['model']}|{cfg['temperature']}"
    raw = json.dumps({"item": item, "docs": ids, "version": version},
                     sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _dir(out_dir: str) -> str:
    return os.path.join(out_dir, "runs")


def _read(path: str) -> dict | None:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def find(out_dir: str, key: str) -> dict | None:
    return _read(os.path.join(_dir(out_dir), key[:16] + ".json"))


def get(out_dir: str, run_id: str) -> dict | None:
    """A stored run by id; the id is hex only, so it cannot name another path."""
    ok = run_id.isalnum() and len(run_id) == 16
    return _read(os.path.join(_dir(out_dir), run_id + ".json")) if ok else None


def store(out_dir: str, key: str, item: dict, body: dict) -> dict:
    live = body.get("live") or {}
    record: dict[str, Any] = {
        "run_id": key[:16],
        "cache_key": key,
        "stored_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "item": item,
        "model": live.get("model"),
        "temperature": live.get("temperature"),
        "tokens_in": live.get("tokens_in"),
        "tokens_out": live.get("tokens_out"),
        "model_called": bool(live.get("model_called")),
        "body": body,
    }
    os.makedirs(_dir(out_dir), exist_ok=True)
    with open(os.path.join(_dir(out_dir), record["run_id"] + ".json"), "w", encoding="utf-8") as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2)
    return record


def listing(out_dir: str) -> list[dict]:
    rows = []
    d = _dir(out_dir)
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        r = _read(os.path.join(d, name))
        if r:
            rows.append({k: r.get(k) for k in ("run_id", "stored_at", "model", "temperature",
                                                "tokens_in", "tokens_out", "model_called")}
                        | {"title": (r.get("item") or {}).get("title")})
    return rows


def run_item(payload, dataset, feed_path, out_dir, certificate, publish):
    """One press: the stored run when the evidence is identical, else a fresh run, stored."""
    item = payload if isinstance(payload, dict) else {}
    phase(1)
    key = cache_key(item, dataset)
    hit = find(out_dir, key)
    if hit:
        return "200 OK", dict(hit["body"], reused=True, run_id=hit["run_id"],
                              reused_note="Same item, documents, prompt and model as run "
                              + hit["run_id"] + ": the stored run is shown, "
                              "the model was not called again.")
    # Every press runs on its own empty feed, so the evidence it reads is the committed bundle
    # plus this one item. That is what makes the key above cover the whole input, and it keeps a
    # press from appending to, or being changed by, the feed other visitors share.
    with tempfile.TemporaryDirectory(prefix="conviction-press-") as tmp:
        own_feed = os.path.join(tmp, "feed.jsonl")
        open(own_feed, "w", encoding="utf-8").close()
        status, body = judge.add(dataset, payload, own_feed, out_dir, certificate, publish)
    if status.startswith("200"):
        phase(4)
        record = store(out_dir, key, body.get("item") or item, body)
        body["run_id"], body["reused"] = record["run_id"], False
    return status, body
