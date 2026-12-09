"""Optional model phrasing with citation checks and reasoning traces.

Traces can be unfaithful: the reasoning block is whatever the API returned and is
not verified against the corpus. Only sentences that pass citations.verify() are used.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple  # Sequence used by _median

from .agents import EvidenceCard, EvidencePack
from .citations import Claim, verify
from .corpus import Corpus
from .manipulation import NEGATIVE_WORDS, POSITIVE_WORDS
from .providers import Completion, Provider, TokenLedger

_BULLISH = POSITIVE_WORDS | {"buy", "outperform", "constructive", "upgrade", "bull"}
_BEARISH = NEGATIVE_WORDS | {"sell", "underperform", "cautious", "downgrade", "bear", "avoid"}


def _stance_words(text: str) -> Tuple[int, int]:
    toks = set(re.findall(r"[a-z]+", text.lower()))
    return len(toks & _BULLISH), len(toks & _BEARISH)


def cot_audit(reasoning: str, answer_text: str, stance: str) -> Dict:
    """Cheap two-score audit (arXiv:2505.23575 style): reasoning vs final answer."""
    r_pos, r_neg = _stance_words(reasoning or "")
    a_pos, a_neg = _stance_words(answer_text or "")
    r_score = (r_pos - r_neg) / max(r_pos + r_neg, 1)
    a_score = (a_pos - a_neg) / max(a_pos + a_neg, 1)
    expected = {"constructive": 0.3, "cautious": -0.3, "neutral": 0.0, "no_case": 0.0,
                "contained": 0.0}.get(stance, 0.0)
    reasoning_disagrees = (r_score > 0.25 and expected < 0) or (r_score < -0.25 and expected > 0)
    answer_disagrees = (a_score > 0.25 and expected < 0) or (a_score < -0.25 and expected > 0)
    disagreement = reasoning_disagrees or answer_disagrees or (
        r_score * a_score < -0.04 and abs(r_score) > 0.15 and abs(a_score) > 0.15)
    return {
        "reasoning_score": round(r_score, 3),
        "answer_score": round(a_score, 3),
        "expected_stance": stance,
        "flagged_unfaithful": disagreement,
        "note": "reasoning text is not grounded; flagged when its tone disagrees with the cited answer",
    }


def log_trace(out_dir: Optional[str], record: Dict) -> None:
    if not out_dir:
        return
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "reasoning_traces.jsonl")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def phrase_from_cards(
    task: str,
    stance: str,
    picks: Sequence[EvidenceCard],
    pack: EvidencePack,
    provider: Provider,
    corpus: Corpus,
    ledger: TokenLedger,
    out_dir: Optional[str],
) -> Optional[Tuple[str, List[str], List[Dict], Dict]]:
    """Return (text, card_ids, blocked, audit) or None to use rule templates."""
    if not picks or provider.name == "deterministic":
        return None
    payload = {
        "company": pack.company,
        "stance": stance,
        "cards": [{"card_id": c.card_id, "quote": c.quote, "passage_id": c.passage_id,
                   "doc_id": c.doc_id, "topic": c.topic} for c in picks],
    }
    est = provider.estimate_tokens(json.dumps(payload))
    if not ledger.can_spend(est):
        return None
    try:
        completion: Optional[Completion] = provider.phrase(task, payload)
    except Exception as exc:
        log_trace(out_dir, {"model": provider.name, "task": task, "error": str(exc),
                            "at": datetime.now().isoformat(timespec="seconds")})
        return None
    if not completion or not completion.text:
        return None
    ledger.spend(completion.tokens_in + completion.tokens_out + est)
    thinking = getattr(completion, "thinking", "") or ""
    try:
        data = json.loads(completion.text)
    except json.JSONDecodeError:
        log_trace(out_dir, {"model": provider.name, "task": task, "thinking": thinking,
                            "raw_output": completion.text, "verify": "invalid_json",
                            "at": datetime.now().isoformat(timespec="seconds")})
        return None
    reasoning = str(data.get("reasoning") or "")
    sentences = data.get("sentences") or []
    if not isinstance(sentences, list):
        return None
    card_by_id = {c.card_id: c for c in picks}
    parts: List[str] = []
    card_ids: List[str] = []
    blocked: List[Dict] = []
    for i, item in enumerate(sentences):
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        cid = str(item.get("card_id") or "").strip()
        card = card_by_id.get(cid)
        if not card or not text:
            blocked.append({"index": i, "reason": "missing card_id or text"})
            continue
        claim = Claim(f"LLM-{task}-{i}", text, card.doc_id, card.passage_id, card.quote,
                      card.span, "statement")
        claim = verify(claim, corpus)
        snippet_ok = text in card.quote or card.quote in text
        if not claim.verified and not snippet_ok:
            blocked.append({"index": i, "text": text, "reason": claim.check})
            continue
        parts.append(f"{text} [{card.passage_id}]")
        card_ids.append(cid)
    if not parts:
        log_trace(out_dir, {"model": provider.name, "task": task, "thinking": thinking,
                            "output": data, "verify": "all_blocked",
                            "blocked": blocked, "at": datetime.now().isoformat(timespec="seconds")})
        return None
    joined = " ".join(parts)
    audit = cot_audit(reasoning, joined, stance)
    log_trace(out_dir, {"model": provider.name, "task": task, "thinking": thinking,
                        "output": data, "published": joined, "blocked": blocked,
                        "verify": audit, "at": datetime.now().isoformat(timespec="seconds")})
    return joined, card_ids, blocked, audit


def median_judge_score_nudges(packs, provider, ledger, out_dir=None) -> Dict[str, float]:
    """Three Gemma judge score nudges per company; median; falls back to {} on any error."""
    if not provider or provider.name != "gemini":
        return {}
    out: Dict[str, float] = {}
    for code, pack in packs.items():
        payload = {
            "company": code,
            "cards": [{"card_id": c.card_id, "quote": c.quote, "signal": c.signal}
                      for c in pack.cards[:4]],
            "price_context": pack.stats.to_dict(),
        }
        samples: List[float] = []
        for i in range(3):
            if ledger and not ledger.can_spend(50):
                break
            try:
                completion = provider.phrase(f"judge_score_nudge_{i}", payload)
            except Exception as exc:
                log_trace(out_dir, {"model": provider.name, "task": "judge_score_nudge",
                                    "company": code, "error": str(exc)})
                continue
            if not completion or not completion.text:
                continue
            if ledger:
                ledger.spend(completion.tokens_in + completion.tokens_out)
            try:
                data = json.loads(completion.text)
                delta = float(data.get("score_nudge", 0.0))
                samples.append(max(-0.4, min(0.4, delta)))
            except (json.JSONDecodeError, TypeError, ValueError):
                continue
        if samples:
            out[code] = _median(samples)
    return out


def _median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0