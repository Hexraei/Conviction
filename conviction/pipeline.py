"""End-to-end run: screen, read, argue, judge, forecast, size, explain, record."""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from . import explain as explain_mod
from .adapter import Doc, load_dataset
from .agents import (Argument, BearAgent, BullAgent, EvidencePack, JudgeAgent, ResearchAgent,
                     RiskAgent)
from .citations import Claim, verify_all
from .config import BUDGET, FORECAST, LIMITS
from .corpus import Corpus, chunk_document
from .forecast import build_forecast
from .manipulation import screen
from .portfolio import build as build_book, stress
from .providers import DECLARATION, TokenLedger, get_provider


def load_feed(path: Optional[str]) -> List[Doc]:
    """Extra feed items: the judges' live 'add an item and re-run' hook."""
    if not path or not os.path.exists(path):
        return []
    docs = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            docs.append(Doc(doc_id=item.get("doc_id") or f"feed-{len(docs):03d}",
                            date=item.get("date", ""), kind=item.get("kind", "news"),
                            source=item.get("source", "judge-feed"),
                            title=item.get("title", ""), text=item.get("text", ""),
                            reliability=float(item.get("reliability", 0.6)),
                            company=item.get("company"),
                            author=item.get("author"),
                            extra={"injected_at_runtime": True}))
    return docs


def _admit_documents(docs: Sequence[Doc]) -> Tuple[List[Doc], int, int]:
    """Keep at most `max_docs_per_company` documents per company, in corpus order.

    The cap is applied where documents are admitted rather than deeper in the desk,
    so the limit in `config.BUDGET` is one the run obeys and the count of what was
    dropped can be reported. Returns (admitted, dropped, cap).
    """
    cap = BUDGET["max_docs_per_company"]
    admitted: List[Doc] = []
    per_company: Dict[str, int] = {}
    dropped = 0
    for doc in docs:
        key = getattr(doc, "company", None) or "-"
        if per_company.get(key, 0) >= cap:
            dropped += 1
            continue
        per_company[key] = per_company.get(key, 0) + 1
        admitted.append(doc)
    return admitted, dropped, cap


def _reasoning(forecast: Dict, pack: EvidencePack, arguments: Sequence[Argument]) -> Dict:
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
        return {"stance": argument.stance, "strength": round(argument.strength, 3), "claims": claims}

    bull, bear = side("bull"), side("bear")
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
    return {"probability": round(probability, 4), "stance": stance, "judge_reason": reason,
            "bull": bull, "bear": bear,
            "risk": {"stance": risk_argument.stance if risk_argument else "none",
                     "strength": round(risk_strength, 3), "points": points},
            "dissent": (forecast.get("thesis") or {}).get("dissent", [])}


def _caught(docs: Sequence[Doc], screened: Dict) -> Dict:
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


def run(dataset_dir: str, out_dir: str, feed_path: Optional[str] = None,
        as_of: Optional[str] = None, provider_name: Optional[str] = None,
        refresh: bool = False) -> Dict:
    adapter = load_dataset(dataset_dir, refresh=refresh)
    as_of = as_of or adapter.as_of()
    docs = adapter.docs() + load_feed(feed_path)
    screened = screen(docs)
    admitted, dropped_over_cap, cap = _admit_documents(screened.usable)
    passages = []
    for doc in admitted:
        passages.extend(chunk_document(doc))
    corpus = Corpus(passages)
    screened_dict = screened.to_dict()
    screened_dict["quarantined_passages"] = [
        {"passage_id": p.passage_id, "doc_id": p.doc_id, "flags": list(p.flags),
         "excerpt": p.text[:240]}
        for p in passages if p.status != "usable"]
    caught = _caught(docs, screened_dict)

    ledger = TokenLedger(BUDGET["max_llm_tokens"])
    provider = get_provider()
    research = ResearchAgent(corpus, adapter, ledger)
    bull, bear, risk, judge = BullAgent(), BearAgent(), RiskAgent(), JudgeAgent()

    packs: Dict[str, EvidencePack] = {}
    budget_stop = None
    for company in adapter.companies():
        # The ledger is charged for the phrasing work the desk does, so the declared
        # token budget bounds a run even with the deterministic engine: when it is
        # gone the run stops cleanly and says where, instead of quietly overspending.
        if not ledger.can_spend(1):
            budget_stop = company
            break
        pack = research.run(company, as_of)
        packs[company] = pack
        ledger.spend(sum(provider.estimate_tokens(c.quote) for c in pack.cards))

    # every card becomes a claim, and every claim is re-checked against the corpus
    claims: List[Claim] = []
    card_claim: Dict[str, str] = {}
    for pack in packs.values():
        for card in pack.cards:
            cid = f"C-{card.card_id}"
            card_claim[card.card_id] = cid
            kind = "number" if any(ch.isdigit() for ch in card.quote) else "statement"
            claims.append(Claim(claim_id=cid, text=card.quote, doc_id=card.doc_id,
                                passage_id=card.passage_id, quote=card.quote,
                                span=card.span, kind=kind,
                                source_url=card.source_url, fetched_at=card.fetched_at))
    verification = verify_all(claims, corpus)
    verified_ids = {c.claim_id for c in verification.verified}
    for pack in packs.values():
        before = len(pack.cards)
        pack.cards = [c for c in pack.cards if card_claim.get(c.card_id) in verified_ids]
        if len(pack.cards) < before:
            pack.blocked_claims = [b for b in verification.blocked
                                   if b["claim_id"].startswith("C-" + pack.company)]

    theses = []
    arguments_by_company: Dict[str, List[Argument]] = {}
    forecasts, calibration = build_forecast(adapter, corpus, packs, as_of)
    prob_by_company = {f["company"]: f["probability"] for f in forecasts}
    for company, pack in packs.items():
        args = [bull.argue(pack, provider), bear.argue(pack, provider), risk.argue(pack, provider)]
        arguments_by_company[company] = args
        thesis = judge.decide(pack, args, prob_by_company.get(company, 0.5), FORECAST["horizon_days"])
        theses.append(thesis)

    for f in forecasts:
        f["horizon_days"] = FORECAST["horizon_days"]
        f["thesis"] = next((t.to_dict() for t in theses if t.company == f["company"]), None)
        f["reasoning"] = _reasoning(f, packs[f["company"]],
                                    arguments_by_company.get(f["company"], []))

    book = build_book(forecasts, calibration["base_rate"])
    scenarios = stress(book)
    book["stress_tests"] = scenarios

    outputs = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "as_of": as_of,
        "horizon_days": FORECAST["horizon_days"],
        "dataset": {"root": dataset_dir if dataset_dir in ("live", "live-nse") else os.path.abspath(dataset_dir),
                    "companies": len(adapter.companies()), "documents": len(docs),
                    "manifest": adapter.manifest(),
                    "warnings": list(getattr(adapter, "warnings", []))},
        "providers": {"declaration": DECLARATION, "active": provider.name,
                      "token_ledger": ledger.to_dict()},
        "budget": {
            "stopped_at": budget_stop,
            "message": (f"token budget of {ledger.budget} spent before {budget_stop}; "
                        f"the run covers {len(packs)} of {len(adapter.companies())} companies"
                        if budget_stop else
                        f"token budget of {ledger.budget} not exhausted; all "
                        f"{len(adapter.companies())} companies covered"),
            "documents_admitted": len(admitted),
            "documents_dropped_over_cap": dropped_over_cap,
            "max_docs_per_company": cap,
        },
        "screening": screened_dict,
        "caught": caught,
        "policy": {"min_edge_to_act": FORECAST["min_edge_to_act"],
                   "limits": LIMITS,
                   "horizon_days": FORECAST["horizon_days"],
                   "stance_band": {"constructive": 0.58, "cautious": 0.42}},
        "forecasts": forecasts,
        "calibration": calibration,
        "portfolio": book,
        "citations": {"counts": verification.to_dict()["counts"],
                      "verified": [c.to_dict() for c in verification.verified],
                      "blocked": verification.blocked},
        "theses": [t.to_dict() for t in theses],
        "feed_items_used": [d.doc_id for d in docs if d.extra.get("injected_at_runtime")],
        "_feed_docs": [{"doc_id": d.doc_id, "company": d.company, "kind": d.kind,
                        "title": d.title} for d in docs if d.extra.get("injected_at_runtime")],
    }
    outputs["explain_md"] = explain_mod.build(outputs)["explain_md"]
    outputs["thesis_md"] = _thesis_markdown(outputs)
    outputs["diff_vs_previous"] = _diff(out_dir, outputs)
    return outputs


def _thesis_markdown(outputs: Dict) -> str:
    lines = [f"# Thesis sheet, cutoff {outputs['as_of']}\n",
             f"Horizon: {outputs['horizon_days']} trading days. Probabilities are to beat the anonymised index.\n"]
    for f in outputs["forecasts"]:
        t = f.get("thesis") or {}
        lines.append(f"## {f['company']} ({f['sector']}), {f['probability']*100:.0f}%\n")
        lines.append(f"Stance: {t.get('stance', 'n/a')}. Score {f['score']:+.2f} (cross-sectional).\n")
        if f["drivers"]:
            lines.append("Drivers, each quoted from the dataset:")
            for d in f["drivers"]:
                lines.append(f"- \"{d['claim']}\" [{d['passage_id']}] (signal {d['signal']:+.2f})")
            lines.append("")
        if t.get("dissent"):
            lines.append("Where the desk disagrees with itself:")
            for d in t["dissent"]:
                lines.append(f"- {d['view']}: {d['text']}")
            lines.append("")
    return "\n".join(lines)


def _diff(out_dir: str, outputs: Dict) -> Dict:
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
    moved = [{"company": c, "before": round(prev_p[c], 4), "after": round(now_p[c], 4),
              "change": round(now_p[c] - prev_p[c], 4)}
             for c in sorted(now_p) if c in prev_p and abs(now_p[c] - prev_p[c]) >= 0.005]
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
        affected.append({"feed_item": doc_id, "company": doc.get("company"),
                         "kind": doc.get("kind"),
                         "effect": [{"company": c, "before": round(prev_p.get(c, 0), 4),
                                     "after": round(now_p[c], 4)} for c in touched]})
    return {"previous_run": prev.get("generated_at"), "probability_changes": moved,
            "added_positions": sorted(now_hold - prev_hold),
            "removed_positions": sorted(prev_hold - now_hold),
            "new_feed_items": outputs["feed_items_used"],
            "feed_item_effects": affected}
