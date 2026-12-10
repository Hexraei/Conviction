"""Helpers for the end-to-end run: reasoning, model block, thesis markdown, diff."""

from __future__ import annotations

import json
import os
from collections.abc import Sequence

from .adapter import Doc
from .agents import (
    Argument,
    EvidencePack,
    _pct0,
)
from .config import STANCE_CAUTIOUS, STANCE_CONSTRUCTIVE
from .forecast import index_label
from .price_bear import add_to_bear
from .stance import EVIDENCE_MARGIN, band_stance


def _reasoning(
    forecast: dict, pack: EvidencePack, arguments: Sequence[Argument], as_of: str = ""
) -> dict:
    """The debate behind one company's probability, with every claim traceable.

    Each side lists the claims it actually argued from, as the exact quote and the
    passage it came from, so a reader can check the reasoning instead of trusting a
    number. The judge line says where the probability landed and why, using the same
    strengths the judge used, and names the band it was compared against.
    """
    cards = {c.card_id: c for c in pack.cards}

    def side(name: str) -> dict:
        argument = next((a for a in arguments if a.agent == name), None)
        if argument is None:
            return {"stance": "none", "strength": 0.0, "claims": []}
        claims = [
            {
                "quote": cards[cid].quote,
                "passage_id": cards[cid].passage_id,
                "doc_id": cards[cid].doc_id,
                "topic": cards[cid].topic,
                "source_url": cards[cid].source_url,
                "reliability": round(cards[cid].reliability, 2),
            }
            for cid in argument.card_ids
            if cid in cards
        ]
        return {
            "stance": argument.stance,
            "strength": round(argument.strength, 3),
            "claims": claims,
            "text": argument.shown,
            "argued_by": argument.argued_by,
            "answers": getattr(argument, "answers", None) or {},
        }

    bull, bear = side("bull"), side("bear")
    bear["answers"] = _rebuttal(bull, bear, pack.stats)
    # the price record is added after the rebuttal, so what the bear answers is unchanged
    bear = add_to_bear(bear, pack.company, pack.stats.to_dict(), as_of)
    risk_argument = next((a for a in arguments if a.agent == "risk"), None)
    points = []
    if risk_argument and risk_argument.text.startswith("Risk flags: "):
        points = [
            p.strip(" .") for p in risk_argument.text[len("Risk flags: ") :].rstrip(".").split("; ")
        ]
    probability = forecast["probability"]
    stance = (forecast.get("thesis") or {}).get("stance", "-")
    risk_strength = risk_argument.strength if risk_argument else 0.0
    balance = bull["strength"] - bear["strength"] - 0.3 * risk_strength
    decided = (
        "decided it" if abs(balance) >= EVIDENCE_MARGIN else "was a tie, so the probability band decided"
    )
    reason = (
        f"{stance} at {probability:.1%}: evidence balance {balance:+.2f}, from bull "
        f"{bull['strength']:.2f} against bear {bear['strength']:.2f} with the risk case "
        f"discounted to {0.3 * risk_strength:.2f}. The balance {decided}. "
        f"The probability band alone ({STANCE_CONSTRUCTIVE} constructive, {STANCE_CAUTIOUS} "
        f"cautious) would read {band_stance(probability)}."
    )
    # what would change the desk's mind, when the model did not supply a sentence:
    # name the topic whose evidence would have to move, never a number we do not have
    top = max(pack.cards, key=lambda c: abs(c.signal) * c.reliability) if pack.cards else None
    fallback_flip = (
        f"A new filing that moves the {top.topic} evidence the other way would change this call."
        if top
        else "New evidence on this company would change this call; none was usable here."
    )
    return {
        "probability": round(probability, 4),
        "stance": stance,
        "judge_reason": reason,
        "change_my_mind": fallback_flip,
        "bull": bull,
        "bear": bear,
        "risk": {
            "stance": risk_argument.stance if risk_argument else "none",
            "strength": round(risk_strength, 3),
            "points": points,
            "argued_by": risk_argument.argued_by if risk_argument else "rules",
        },
        "dissent": (forecast.get("thesis") or {}).get("dissent", []),
    }


def _rebuttal(bull: dict, bear: dict, stats=None) -> dict:
    """What the bear said back to the bull, and who said it.

    When the model supplies a rebuttal it is used as written. When it does not, the
    desk does not leave the column empty and does not pretend a debate happened: it
    sets the bear's own strongest evidence against the bull's, and when the bear has no
    quoted counter at all it answers from the price the desk measured, which is the
    evidence it does hold. Either way the page names which of the two it is.
    """
    answers = dict(bear.get("answers") or {})
    if answers.get("text"):
        answers["source"] = "model"
        return answers
    bull_top = (bull.get("claims") or [{}])[0].get("quote", "")
    bear_top = (bear.get("claims") or [{}])[0].get("quote", "")
    if bear_top:
        against = (
            f'Set against it, the bear\'s own evidence reads: "{bear_top}"'
            if bull_top
            else f'No bull case was quoted, so the bear stands on its own evidence: "{bear_top}"'
        )
        return {
            "target": bull_top,
            "source": "rules",
            "basis": "quote",
            "no_counter": False,
            "text": against,
        }
    if stats is not None and stats.last_close and stats.vol_60:
        return {
            "target": bull_top,
            "source": "rules",
            "basis": "price",
            "no_counter": False,
            "text": (
                "No quoted counter survived screening for this name, so the bear answers "
                f"from the price: {stats.vol_60:.0%} volatility annualised and "
                f"{_pct0(stats.drawdown_120)} off its 120-day peak."
            ),
        }
    return {
        "target": bull_top,
        "source": "rules",
        "no_counter": True,
        "text": "The bear found no counter to this in the evidence it was given.",
    }


def _caught(docs: Sequence[Doc], screened: dict) -> dict:
    """The two things a demo run should be able to show: what was refused, and why.

    Every finding that actually changed the evidence pool (blocked as evidence or
    quarantined) carries the opening of the document that triggered it, so the page
    can quote the thing it stopped instead of asserting that something was stopped.
    """
    docs_by_id = {d.doc_id: d for d in docs}
    findings = []
    for group in screened["grouped_findings"]:
        first = docs_by_id.get(group["doc_ids"][0])
        # the table on the page can show the text behind a finding, not just its id
        group["excerpt"] = first.text[:240] if first else ""
        if group["action"] == "flagged":
            continue
        findings.append(
            {
                "kind": group["kind"],
                "action": group["action"],
                "reason": group["reason"],
                "doc_id": group["doc_ids"][0],
                "count": len(group["doc_ids"]),
                "excerpt": (first.text[:240] if first else ""),
            }
        )
    return {"findings": findings[:3], "passages": screened["quarantined_passages"][:2]}


def _model_block(model, debate: dict, use_model: bool, model_focus: Sequence[str] | None) -> dict:
    """What the model did on this run, in the terms a judge would ask about.

    The page prints `mode` and `note` verbatim, so these words decide whether a reader
    can tell a model-argued run from a rules-only one without opening the code.
    """
    argued_by = debate["argued_by"]
    records = debate["records"]
    by_model = sorted(c for c, how in argued_by.items() if how == "model")
    by_rules = sorted(c for c, how in argued_by.items() if how != "model")
    mode = "model" if by_model and not by_rules else ("partial" if by_model else "rules-only")
    note = _model_note(model, mode, len(by_model), len(by_rules), use_model, debate["stop"])
    total = len(argued_by)
    sides = {
        role: sum(1 for r in records if r.ok and r.role == role)
        for role in ("bull", "bear", "risk", "judge")
    }
    if records:
        note += (
            f". Sides the model actually wrote, of {total} companies: "
            + ", ".join(f"{role} {n}" for role, n in sides.items())
            + "; a company counts as model-argued only when it made both bull and bear"
        )
    ok = sum(1 for r in records if r.ok)
    return {
        "mode": mode,
        "note": note,
        "provider": model.name if model.available() else "none",
        "base_url": model.base_url,
        "model": model.model,
        "key_status": (
            "missing"
            if not model.available()
            else (
                "refused: " + model.last_error
                if getattr(model, "key_rejected", False)
                else "accepted"
            )
        ),
        "focused_on": sorted(c.upper() for c in model_focus) if model_focus else [],
        "sides_by_model": sides,
        "companies_argued_by_model": by_model,
        "companies_rules_only": by_rules,
        "calls": [r.to_dict() for r in records],
        "keys_configured": len(getattr(model, "keys", []) or []),
        "keys_served": {f"key_{i + 1}": n for i, n in sorted(getattr(model, "served", {}).items())},
        "cache_hits": getattr(model, "cache_hits", 0),
        "calls_ok": ok,
        "calls_failed": len(records) - ok,
        "tokens_in": sum(r.tokens_in for r in records),
        "tokens_out": sum(r.tokens_out for r in records),
        "blocked_model_claims": list(debate["blocked"]),
        "stopped": debate["stop"],
    }


def _model_note(model, mode: str, n_model: int, n_rules: int, use_model: bool, stop: str) -> str:
    """One sentence, in plain words, that says why the run looks the way it does."""
    if not use_model:
        return "rules-only: the model path was switched off for this run"
    if not model.available():
        replayed = getattr(model, "cache_hits", 0)
        if replayed:
            return (
                f"{replayed} recorded model replies replayed: this page is a committed run, "
                f"generated with no CONVICTION_API_KEY set and replayed from the reply cache, not "
                f"argued live"
            )
        return (
            "rules-only: this run was generated with no CONVICTION_API_KEY set, so every case was "
            "argued by the deterministic agents"
        )
    if model.key_rejected:
        return f"rules-only: the provider refused the key ({model.last_error})"
    if stop:
        return f"partial: {stop}"
    if mode == "model":
        return f"all {n_model} companies argued by {model.model}"
    if mode == "partial":
        return (
            f"{n_model} of {n_model + n_rules} companies argued by {model.model}, the rest by rules"
        )
    return "rules-only: the model returned nothing usable"


def _thesis_markdown(outputs: dict) -> str:
    label = index_label((outputs.get("dataset") or {}).get("manifest"))
    lines = [
        f"# Thesis sheet, cutoff {outputs['as_of']}\n",
        f"Horizon: {outputs['horizon_days']} trading days. Probabilities are to beat {label}.\n",
    ]
    for f in outputs["forecasts"]:
        t = f.get("thesis") or {}
        lines.append(f"## {f['company']} ({f['sector']}), {f['probability'] * 100:.0f}%\n")
        lines.append(
            f"Stance: {t.get('stance', 'n/a')}. Score {f['score']:+.2f} (cross-sectional).\n"
        )
        if f["drivers"]:
            lines.append("Drivers, each quoted from the dataset:")
            for d in f["drivers"]:
                lines.append(f'- "{d["claim"]}" [{d["passage_id"]}] (signal {d["signal"]:+.2f})')
            lines.append("")
        if t.get("dissent"):
            lines.append("Where the desk disagrees with itself:")
            for d in t["dissent"]:
                lines.append(f"- {d['view']}: {d['text']}")
            lines.append("")
    return "\n".join(lines)


def _diff(out_dir: str, outputs: dict) -> dict:
    path = os.path.join(out_dir, "run_meta.json")
    if not os.path.exists(path):
        return {"first_run": True}
    try:
        with open(path, encoding="utf-8") as fh:
            prev = json.load(fh)
    except json.JSONDecodeError:
        return {"first_run": True}
    prev_p = {f["company"]: f["probability"] for f in prev.get("forecasts", [])}
    now_p = {f["company"]: f["probability"] for f in outputs["forecasts"]}
    moved = [
        {
            "company": c,
            "before": round(prev_p[c], 4),
            "after": round(now_p[c], 4),
            "change": round(now_p[c] - prev_p[c], 4),
        }
        for c in sorted(now_p)
        if c in prev_p and abs(now_p[c] - prev_p[c]) >= 0.005
    ]
    prev_hold = {h["company"] for h in prev.get("portfolio", {}).get("holdings", [])}
    now_hold = {h["company"] for h in outputs["portfolio"]["holdings"]}
    affected = []
    for doc_id in outputs["feed_items_used"]:
        doc = next((d for d in outputs.get("_feed_docs", []) if d["doc_id"] == doc_id), None)
        if not doc:
            continue
        touched = [c for c in now_p if c in prev_p and abs(now_p[c] - prev_p[c]) >= 0.001]
        if doc.get("company"):
            touched = [doc["company"]] if doc["company"] in now_p else touched
        affected.append(
            {
                "feed_item": doc_id,
                "company": doc.get("company"),
                "kind": doc.get("kind"),
                "effect": [
                    {
                        "company": c,
                        "before": round(prev_p.get(c, 0), 4),
                        "after": round(now_p[c], 4),
                    }
                    for c in touched
                ],
            }
        )
    return {
        "previous_run": prev.get("generated_at"),
        "probability_changes": moved,
        "added_positions": sorted(now_hold - prev_hold),
        "removed_positions": sorted(prev_hold - now_hold),
        "new_feed_items": outputs["feed_items_used"],
        "feed_item_effects": affected,
    }
