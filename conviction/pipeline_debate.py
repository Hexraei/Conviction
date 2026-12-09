"""Debate assembly and model-run reporting for the pipeline."""
from __future__ import annotations

import os
from typing import Dict, List, Optional, Sequence

from . import llm
from .adapter import Doc
from .agents import AgentRuntime, Argument, EvidencePack

def reasoning(forecast: Dict, pack: EvidencePack, arguments: Sequence[Argument]) -> Dict:
    """The debate behind one company's probability, with every claim traceable.

    Each side lists the claims it actually argued from, as the exact quote and the
    passage it came from, so a reader can check the reasoning instead of trusting a
    number. The judge line says where the probability landed and why, using the same
    strengths the judge used, and names the band it was compared against.
    """
    cards = {c.card_id: c for c in pack.cards}

    def side(name: str) -> Dict:
        argument = next((a for a in arguments if a.agent == name), None)
        if argument is None:
            return {"stance": "none", "strength": 0.0, "claims": []}
        claims = [{"quote": cards[cid].quote, "passage_id": cards[cid].passage_id,
                   "doc_id": cards[cid].doc_id, "topic": cards[cid].topic,
                   "source_url": cards[cid].source_url,
                   "reliability": round(cards[cid].reliability, 2)}
                  for cid in argument.card_ids if cid in cards]
        return {"stance": argument.stance, "strength": round(argument.strength, 3),
                "claims": claims, "text": argument.text,
                "answers": getattr(argument, "answers", None) or {}}

    bull, bear = side("bull"), side("bear")
    bear["answers"] = rebuttal(bull, bear)
    risk_argument = next((a for a in arguments if a.agent == "risk"), None)
    points = []
    if risk_argument and risk_argument.text.startswith("Risk flags: "):
        points = [p.strip(" .") for p in risk_argument.text[len("Risk flags: "):].rstrip(".").split("; ")]
    probability = forecast["probability"]
    stance = (forecast.get("thesis") or {}).get("stance", "-")
    risk_strength = risk_argument.strength if risk_argument else 0.0
    reason = (f"{stance} at {probability:.1%}: bull {bull['strength']:.2f} against bear "
              f"{bear['strength']:.2f}, with the risk case discounted to {0.3 * risk_strength:.2f}. "
              f"The stance band is 0.58 constructive, 0.42 cautious.")
    # what would change the desk's mind, when the model did not supply a sentence:
    # name the topic whose evidence would have to move, never a number we do not have
    top = max(pack.cards, key=lambda c: abs(c.signal) * c.reliability) if pack.cards else None
    fallback_flip = (f"A new filing that moves the {top.topic} evidence the other way would "
                     f"change this call." if top else
                     "New evidence on this company would change this call; none was usable here.")
    return {"probability": round(probability, 4), "stance": stance, "judge_reason": reason,
            "change_my_mind": fallback_flip,
            "bull": bull, "bear": bear,
            "risk": {"stance": risk_argument.stance if risk_argument else "none",
                     "strength": round(risk_strength, 3), "points": points},
            "dissent": (forecast.get("thesis") or {}).get("dissent", [])}


def rebuttal(bull: Dict, bear: Dict) -> Dict:
    """What the bear said back to the bull, and who said it.

    When the model supplies a rebuttal it is used as written. When it does not, the
    desk does not leave the column empty and does not pretend a debate happened: it
    sets the bear's own strongest evidence against the bull's, or says plainly that
    the bear found no counter. Either way the page names which of the two it is.
    """
    answers = dict(bear.get("answers") or {})
    if answers.get("text"):
        answers["source"] = "model"
        return answers
    bull_top = (bull.get("claims") or [{}])[0].get("quote", "")
    bear_top = (bear.get("claims") or [{}])[0].get("quote", "")
    if bear_top:
        return {"target": bull_top, "source": "rules", "no_counter": False,
                "text": f"Set against it, the bear's own evidence reads: \"{bear_top}\""}
    return {"target": bull_top, "source": "rules", "no_counter": True,
            "text": "The bear found no counter to this in the evidence it was given."}


def caught(docs: Sequence[Doc], screened: Dict) -> Dict:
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
        group["excerpt"] = (first.text[:240] if first else "")
        if group["action"] == "flagged":
            continue
        findings.append({
            "kind": group["kind"], "action": group["action"], "reason": group["reason"],
            "doc_id": group["doc_ids"][0], "count": len(group["doc_ids"]),
            "excerpt": (first.text[:240] if first else ""),
        })
    return {"findings": findings[:3], "passages": screened["quarantined_passages"][:2]}


def debate(packs: Dict[str, EvidencePack], agents: Dict, runtime: AgentRuntime,
            probabilities: Dict[str, float], model, use_model: bool,
            model_focus: Optional[Sequence[str]]) -> Dict:
    """Run every company's debate: model where it can, rules where it cannot.

    The model may choose which sentences make each case and write the prose around
    them. It cannot set a strength, a probability or the stance band, and every claim
    it returns must be a verbatim substring of the card it cites or it is blocked and
    counted. A refusal or a failure degrades that company to rules; it never leaves a
    side of the page empty and it never stops the run.
    """
    # a committed cache of replies is enough to argue the run: with no key the desk
    # replays what the model said when it was asked, and says so on the page
    cache_dir = getattr(model, "cache_dir", None)
    ready = bool(use_model and (model.available() or (cache_dir and os.path.isdir(cache_dir))))
    focus = {c.upper() for c in model_focus} if model_focus else None
    out = {"arguments": {}, "records": [], "blocked": [], "verdicts": {},
           "argued_by": {}, "stop": ""}
    failures = 0
    for company, pack in packs.items():
        wanted = ready and (focus is None or company in focus) and not out["stop"]
        if not wanted:
            out["arguments"][company] = [agents[r].argue(pack, runtime) for r in
                                         ("bull", "bear", "risk")]
            out["argued_by"][company] = "rules"
            continue
        result = llm.debate(pack, agents, model, probabilities.get(company, 0.5))
        out["arguments"][company] = result["arguments"]
        out["records"].extend(result["records"])
        out["blocked"].extend(result["blocked"])
        if result["verdict"]:
            out["verdicts"][company] = result["verdict"]
        out["argued_by"][company] = ("model" if any(r.ok and r.role != "judge"
                                                   for r in result["records"]) else "rules")
        if getattr(model, "key_rejected", False):
            out["stop"] = f"key refused by the provider: {model.last_error}"
        elif out["argued_by"][company] == "rules":
            failures += 1
            if failures >= 2:
                out["stop"] = (f"provider failing ({model.last_error or 'no reply'}); "
                               f"remaining companies argued by rules")
        else:
            failures = 0
    return out


def model_block(model, debate: Dict, use_model: bool,
                 model_focus: Optional[Sequence[str]]) -> Dict:
    """What the model did on this run, in the terms a judge would ask about.

    The page prints `mode` and `note` verbatim, so these words decide whether a reader
    can tell a model-argued run from a rules-only one without opening the code.
    """
    argued_by = debate["argued_by"]
    records = debate["records"]
    by_model = sorted(c for c, how in argued_by.items() if how == "model")
    by_rules = sorted(c for c, how in argued_by.items() if how != "model")
    mode = "model" if by_model and not by_rules else ("partial" if by_model else "rules-only")
    note = model_note(model, mode, len(by_model), len(by_rules), use_model, debate["stop"])
    ok = sum(1 for r in records if r.ok)
    return {
        "mode": mode,
        "note": note,
        "provider": model.name if model.available() else "none",
        "base_url": model.base_url,
        "model": model.model,
        "key_status": ("missing" if not model.available()
                       else ("refused: " + model.last_error
                             if getattr(model, "key_rejected", False) else "accepted")),
        "focused_on": sorted(c.upper() for c in model_focus) if model_focus else [],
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


def model_note(model, mode: str, n_model: int, n_rules: int, use_model: bool,
                stop: str) -> str:
    """One sentence, in plain words, that says why the run looks the way it does."""
    if not use_model:
        return "rules-only: the model path was switched off for this run"
    if not model.available():
        replayed = getattr(model, "cache_hits", 0)
        if replayed:
            return (f"{replayed} cached replies replayed: no CONVICTION_API_KEY in the "
                    f"environment, so the committed run was replayed rather than argued live")
        return ("rules-only: no CONVICTION_API_KEY in the environment, so every case was "
                "argued by the deterministic agents")
    if model.key_rejected:
        return f"rules-only: the provider refused the key ({model.last_error})"
    if stop:
        return f"partial: {stop}"
    if mode == "model":
        return f"all {n_model} companies argued by {model.model}"
    if mode == "partial":
        return (f"{n_model} of {n_model + n_rules} companies argued by {model.model}, "
                f"the rest by rules")
    return "rules-only: the model returned nothing usable"

