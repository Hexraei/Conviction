"""The judge's live path: add one item to the feed and re-run the desk in front of them.

The handbook requires it ("your system must let judges add an item to the feed and re-run an
analysis live"), so it happens while someone watches: every choice here is about finishing
inside a serverless request without lying about what happened.

* The model is tried first, under a hard wall-clock budget (`MODEL_SECONDS`). When the budget
  is gone the provider answers None at once and the deterministic agents argue instead, so a
  request can never hang on a provider that has stopped responding.
* The answer is the same report the Market Shock tab shows, because it is the same question:
  what did this item do to the desk. One renderer, two entry points, no drift.
* The answer is a pure function of the item and the feed, so the page can ask for it again
  after a reload that lands on a different instance (`replay`).

Kept out of `wsgi`, which stays a thin HTTP shell.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from collections.abc import Callable, Sequence
from typing import Any

from . import doccache, export, inputs, jobs, report
from .shock import MODEL_KEYS, ShockError, rules_only

# Seconds a judge-triggered re-run may spend on the model before the deterministic agents
# answer instead. The request also pays for the clean run and the report, so this keeps the
# worst case far inside the function's limit.
MODEL_SECONDS = float(os.environ.get("CONVICTION_JUDGE_MODEL_SECONDS") or 60)

Publish = Callable[[dict], None]


def read_feed(path: str) -> list[dict]:
    """The feed items already on this instance, as the desk would read them."""
    if not os.path.exists(path):
        return []
    items: list[dict] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return items


def write_feed(path: str, items: Sequence[dict]) -> None:
    """Replace this instance's feed with exactly `items`."""
    with open(path, "w", encoding="utf-8") as fh:
        for item in items:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")


def focus(item: dict) -> list[str] | None:
    """The company a model call is worth making for: the one the item is about."""
    return [str(item["company"]).upper()] if item.get("company") else None


def model_configured() -> bool:
    return any(os.environ.get(k) for k in MODEL_KEYS)


def item_report(
    dataset: str,
    item: dict,
    prior: Sequence[dict],
    certificate: dict | None = None,
    keep_run: bool = False,
) -> dict:
    """What one item did to the desk, in the shape the shock view already renders.

    `keep_run` hands back the runs behind the answer, so a caller that needs the same run for
    its own block does not run the desk a third time. The item's company is focused the way
    the answered run focuses it, so the run handed back is the run that would have been made;
    a configured model is left out of it, and `answered_run` then runs its own.
    """
    code = focus(item)
    return export.run_item(
        dataset,
        item,
        prior,
        certificate=certificate,
        answer={
            "keep_run": keep_run,
            "model_focus": None if (code and model_configured()) else code,
        },
    )


def run_desk(
    dataset: str,
    items: Sequence[dict],
    item: dict,
    out_dir: str,
    publish: Publish | None = None,
) -> dict:
    """One desk run with exactly `items` in the feed, argued by the model where it answers."""
    code = focus(item)
    with tempfile.TemporaryDirectory(prefix="conviction-judge-feed-") as tmp:
        feed = os.path.join(tmp, "feed.jsonl")
        write_feed(feed, items)
        if code and model_configured():
            saved = os.environ.get("CONVICTION_MODEL_SECONDS")
            os.environ["CONVICTION_MODEL_SECONDS"] = str(MODEL_SECONDS)
            try:
                out = _desk(dataset, out_dir, feed, code)
            finally:
                if saved is None:
                    os.environ.pop("CONVICTION_MODEL_SECONDS", None)
                else:
                    os.environ["CONVICTION_MODEL_SECONDS"] = saved
        else:
            with rules_only():
                out = _desk(dataset, out_dir, feed, code)
    if publish:
        publish(out)
    return out


def _desk(dataset: str, out_dir: str, feed: str, code: list[str] | None) -> dict:
    from . import pipeline

    out = pipeline.run(dataset, out_dir, feed_path=feed, model_focus=code)
    try:
        report.write(out, out_dir)
    except OSError:
        pass
    return out


def live_block(run: dict, called: bool) -> dict:
    """What a live press used, read from the run's own model block. Without a key the desk
    argues by rules and says so instead of failing."""
    from .llm_client import settings

    cfg, used = settings(), run.get("model") or {}
    ok = called and bool(used.get("calls_ok"))
    return {
        "model_called": ok,
        "model": cfg["model"] if ok else None,
        "temperature": cfg["temperature"] if ok else None,
        "max_tokens": cfg["max_tokens"],
        "tokens_in": used.get("tokens_in", 0) if ok else 0,
        "tokens_out": used.get("tokens_out", 0) if ok else 0,
        "note": "" if ok else "No model answered this press (no key set, or no company in the "
                "item): the rule-based agents argued it. Stored runs replay with no key.",
    }


def debate(run: dict, code: list[str] | None) -> dict | None:
    """The three cases and the judge line for the company the item is about."""
    if not code:
        return None
    forecast = next((f for f in run.get("forecasts", []) if f.get("company") == code[0]), None)
    if not forecast:
        return None
    reasoning = forecast.get("reasoning") or {}
    return {
        "company": code[0],
        "probability": forecast.get("probability"),
        "stance": (forecast.get("thesis") or {}).get("stance"),
        "reasoning": reasoning,
        "argued_by": reasoning.get("argued_by", "rules"),
        "model": run.get("model", {}),
    }


def answered_run(
    dataset: str,
    items: Sequence[dict],
    item: dict,
    out_dir: str,
    body: dict,
    publish: Publish | None = None,
) -> dict:
    """The run the answer's debate block is read from.

    `item_report` has already run the desk with the item in the feed, and that is the run the
    answer needs, so it is reused instead of run a third time. A configured model makes the
    answered run focus on the item's company, which the shock's run does not do, so that case
    still makes its own run rather than answer from a run the page would not have made.
    """
    runs = body.pop("_runs", None) or {}
    after = runs.get("after")
    code = focus(item)
    if after is not None and not (code and model_configured()):
        if publish:
            publish(after)
        return after
    return run_desk(dataset, items, item, out_dir, publish)


def add(
    dataset: str,
    payload: object,
    feed_path: str,
    out_dir: str,
    certificate: dict | None,
    publish: Publish | None = None,
) -> tuple[str, dict[str, Any]]:
    """POST /api/feed: validate, append, and answer with what the item did. Holds no lock."""
    item, problem = inputs.validate_item(payload)
    if problem:
        return "400 Bad Request", {"error": problem}
    room = inputs.check_feed_room(len(read_feed(feed_path)))
    if room:
        return "400 Bad Request", {"error": room}
    prior = read_feed(feed_path)
    with open(feed_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    doccache.reset()
    t0 = time.monotonic()
    jobs.report(2, 4, "Screening and scoring every name with your item", [
        "Arguing the case for the item's company: bull, bear, risk, judge",
        "Writing the answer and storing the run"])
    try:
        body = item_report(dataset, item, prior, certificate, keep_run=True)
    except ShockError as exc:
        return "400 Bad Request", {"error": str(exc)}
    t1 = time.monotonic()
    jobs.report(3, 4, "Arguing the case for the item's company: bull, bear, risk, judge",
                ["Writing the answer and storing the run"])
    run = answered_run(dataset, prior + [item], item, out_dir, body, publish)
    seconds = {"item_report": round(t1 - t0, 1), "answer": round(time.monotonic() - t1, 1)}
    body.update(
        {
            "item": item,
            "items": prior + [item],
            "replayed": False,
            "applied": True,
            "debate": debate(run, focus(item)),
            # what the desk read from the file and what it had to compute, so the job record
            # says which it was rather than leaving a reader to assume
            "cache": doccache.report(),
            "live": {
                **live_block(run, bool(focus(item)) and model_configured()),
                "seconds": seconds,
            },
        }
    )
    return "200 OK", body


def replay(
    dataset: str,
    payload: object,
    feed_path: str,
    out_dir: str,
    certificate: dict | None,
    publish: Publish | None = None,
) -> tuple[str, dict[str, Any]]:
    """POST /api/feed/replay: the same answer again, from the items alone. Holds no lock.

    State is per instance, so a reload can land on a function that never saw the item. The
    desk is deterministic, so the answer does not have to be stored: the page sends back the
    items it added and gets the identical report anywhere. `apply` also writes them into this
    instance's feed and publishes the run, which is what the page's "apply here" button does.
    """
    body = payload if isinstance(payload, dict) else {}
    raw = body.get("items")
    if not isinstance(raw, list) or not raw:
        return "400 Bad Request", {"error": "items must be a non-empty list"}
    if len(raw) > inputs.MAX_FEED_ITEMS:
        return "400 Bad Request", {"error": f"at most {inputs.MAX_FEED_ITEMS} items"}
    clean: list[dict] = []
    for entry in raw:
        item, problem = inputs.validate_item(entry)
        if problem:
            return "400 Bad Request", {"error": problem}
        clean.append(item)
    apply_here = bool(body.get("apply"))
    doccache.reset()
    try:
        result = item_report(dataset, clean[-1], clean[:-1], certificate, keep_run=True)
    except ShockError as exc:
        return "400 Bad Request", {"error": str(exc)}
    if apply_here:
        write_feed(feed_path, clean)
    run = answered_run(dataset, clean, clean[-1], out_dir, result, publish if apply_here else None)
    result.update(
        {
            "item": clean[-1],
            "items": clean,
            "replayed": True,
            "applied": apply_here,
            "debate": debate(run, focus(clean[-1])),
            "cache": doccache.report(),
        }
    )
    return "200 OK", result
