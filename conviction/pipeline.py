"""End-to-end run: screen, read, argue, judge, forecast, size, explain, record."""
from __future__ import annotations

import json
import os
from datetime import datetime
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

from . import explain as explain_mod
from . import investor_copy as investor_mod
from . import llm
from . import pipeline_debate as debate_mod
from .adapter import Doc, load_dataset
from .agents import (AgentRuntime, Argument, BearAgent, BullAgent, EvidencePack, JudgeAgent,
                     ResearchAgent, RiskAgent)
from .citations import Claim, verify_all
from .config import BUDGET, FORECAST, LIMITS, SECTOR_RATE_SENSITIVITY
from .corpus import Corpus, chunk_document
from .forecast import build_forecast
from .manipulation import screen
from .portfolio import build as build_book, stress
from .providers import DECLARATION, TokenLedger, get_provider

CACHE_FILE = ".pipeline_cache.json"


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


def _load_cache(out_dir: str) -> Optional[Dict]:
    path = os.path.join(out_dir, CACHE_FILE)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError:
        return None


def _save_cache(out_dir: str, packs: Dict[str, EvidencePack]) -> None:
    os.makedirs(out_dir, exist_ok=True)
    payload = {}
    for code, pack in packs.items():
        payload[code] = {
            "company": pack.company,
            "sector": pack.sector,
            "stats": pack.stats.to_dict(),
            "cards": [c.to_dict() for c in pack.cards],
        }
    with open(os.path.join(out_dir, CACHE_FILE), "w", encoding="utf-8") as fh:
        json.dump(payload, fh)


def _pack_from_cache(entry: Dict) -> EvidencePack:
    from .agents import EvidenceCard, EvidencePack, PriceStats
    cards = []
    for c in entry.get("cards", []):
        span = c.get("span", [0, 0])
        cards.append(EvidenceCard(
            card_id=c["card_id"], company=c["company"], doc_id=c["doc_id"],
            passage_id=c["passage_id"], date=c["date"], source=c["source"], kind=c["kind"],
            reliability=c["reliability"], quote=c["quote"], span=(span[0], span[1]),
            signal=c["signal"], topic=c["topic"], source_url=c.get("source_url"),
            fetched_at=c.get("fetched_at")))
    st = entry.get("stats", {})
    return EvidencePack(company=entry["company"], sector=entry["sector"],
                        stats=PriceStats(**st), cards=cards)


def _affected_by_new_feed(feed_docs: Sequence[Doc], prev_feed_ids: Set[str],
                          all_companies: Sequence[str]) -> Optional[Set[str]]:
    new_docs = [d for d in feed_docs if d.doc_id not in prev_feed_ids]
    if not new_docs:
        return None
    touched: Set[str] = set()
    market_wide = False
    for d in new_docs:
        if d.kind == "macro" or not d.company:
            market_wide = True
        else:
            touched.add(d.company)
    if market_wide:
        return set(all_companies)
    return touched


def _gather_packs(research: ResearchAgent, as_of: str, companies: List[str],
                  provider, ledger: TokenLedger, out_dir: str,
                  affected: Optional[Set[str]]) -> Tuple[Dict[str, EvidencePack], Optional[str], bool]:
    packs: Dict[str, EvidencePack] = {}
    budget_stop = None
    cache = _load_cache(out_dir)
    reuse = bool(cache and affected and len(affected) < len(companies))
    if reuse:
        for code, entry in cache.items():
            if code in companies:
                packs[code] = _pack_from_cache(entry)
    for company in companies:
        if reuse and affected and company not in affected and company in packs:
            continue
        if not ledger.can_spend(1):
            budget_stop = company
            break
        pack = research.run(company, as_of)
        packs[company] = pack
        ledger.spend(sum(provider.estimate_tokens(c.quote) for c in pack.cards))
    _save_cache(out_dir, packs)
    return packs, budget_stop, reuse


def _rate_hike_view(prev_probs: Dict[str, float], forecasts: List[Dict],
                    macro: Dict) -> Optional[Dict]:
    tilt = macro.get("tilt_applied_to_every_score", 0.0)
    if tilt >= -0.01:
        return None
    rows = []
    for f in forecasts:
        code = f["company"]
        sector = f["sector"]
        beta = SECTOR_RATE_SENSITIVITY.get(sector, 1.0)
        before = prev_probs.get(code, f["probability"])
        after = f["probability"]
        implied = before + beta * tilt
        rows.append({"company": code, "sector": sector, "sensitivity": beta,
                     "probability_before": round(before, 4), "probability_after": round(after, 4),
                     "macro_tilt": tilt, "implied_from_sensitivity": round(implied, 4)})
    return {
        "scenario": "policy rate hike (macro feed or negative macro tone)",
        "per_sector_sensitivity": SECTOR_RATE_SENSITIVITY,
        "companies": rows,
        "note": ("Probabilities move together on macro shocks; sector sensitivity states how many "
                 "probability points a 0.01 macro tilt tends to move each sector relative to the book."),
    }


def _attach_derived(outputs: Dict, book: Dict, provider=None, ledger=None) -> None:
    gemini_map = investor_mod.build_gemini_map(outputs, provider, ledger) if provider else {}
    outputs["investor_notes"] = investor_mod.build_investor_notes(outputs, gemini_map)
    outputs["risk_panel"] = {
        "limits": LIMITS,
        "exposure_vs_caps": book.get("exposure_vs_caps", {}),
        "limit_checks": book.get("limit_checks", {}),
        "stress_tests": book.get("stress_tests", []),
        "holdings": [{"company": h["company"], "weight": h["weight"],
                      "size_reason": h.get("size_reason", "")} for h in book.get("holdings", [])],
        "disclaimer": investor_mod.DISCLAIMER,
    }
    outputs["explain_md"] = explain_mod.build(outputs)["explain_md"]
    outputs["thesis_md"] = _thesis_markdown(outputs)


@dataclass
class _RunState:
    dataset_dir: str
    docs: List[Doc]
    adapter: object
    as_of: str
    provider: object
    models_used: List[str]
    ledger: TokenLedger
    corpus: Corpus
    packs: Dict[str, EvidencePack]
    budget_stop: Optional[str]
    admitted: int
    dropped_over_cap: int
    cap: int
    screened_dict: Dict
    caught_block: Dict
    forecasts: List[Dict]
    calibration: Dict
    book: Dict
    verification: object
    theses: List
    desk_debate: Dict
    model: object
    use_model: bool
    model_focus: Optional[Sequence[str]]
    affected: Optional[Set[str]]
    companies: List[str]
    reuse: bool
    rate_view: Optional[Dict]
    out_dir: str = ""


def _run_judge_debate(state: _RunState) -> None:
    prob_by_company = {f["company"]: f["probability"] for f in state.forecasts}
    runtime = AgentRuntime(provider=state.provider, corpus=state.corpus, ledger=state.ledger,
                           out_dir=state.out_dir)
    judge, bull, bear, risk = JudgeAgent(), BullAgent(), BearAgent(), RiskAgent()
    agents = {"bull": bull, "bear": bear, "risk": risk}
    state.desk_debate = debate_mod.debate(state.packs, agents, runtime, prob_by_company, state.model,
                                          bool(state.use_model), state.model_focus)
    state.theses = []
    for company, pack in state.packs.items():
        args = state.desk_debate["arguments"][company]
        state.theses.append(judge.decide(pack, args, prob_by_company.get(company, 0.5),
                                         FORECAST["horizon_days"], runtime))
    for f in state.forecasts:
        f["horizon_days"] = FORECAST["horizon_days"]
        f["thesis"] = next((t.to_dict() for t in state.theses if t.company == f["company"]), None)
        block = debate_mod.reasoning(f, state.packs[f["company"]],
                                     state.desk_debate["arguments"][f["company"]])
        block["argued_by"] = state.desk_debate["argued_by"].get(f["company"], "rules")
        verdict = state.desk_debate["verdicts"].get(f["company"], {})
        block["judge_note"] = verdict.get("reason", "")
        block["moved_by_claim"] = verdict.get("moved_by_claim", "")
        block["change_my_mind"] = verdict.get("change_my_mind", "")
        f["reasoning"] = block


def _assemble_outputs(state: _RunState) -> Dict:
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "as_of": state.as_of,
        "horizon_days": FORECAST["horizon_days"],
        "dataset": {"root": state.dataset_dir if state.dataset_dir in ("live", "live-nse")
                    else os.path.abspath(state.dataset_dir),
                    "companies": len(state.adapter.companies()), "documents": len(state.docs),
                    "manifest": state.adapter.manifest(),
                    "warnings": list(getattr(state.adapter, "warnings", []))},
        "providers": {"declaration": DECLARATION, "active": state.provider.name,
                      "models_used": state.models_used,
                      "token_ledger": state.ledger.to_dict()},
        "desk_capabilities": {
            "calibrated_probability": True,
            "verbatim_quote_check": True,
            "rumour_and_injection_screen": True,
            "competitor_gap": ("Per-stock calibrated probability, verbatim quote verification, and "
                               "rumour/injection screening before any model prompt"),
        },
        "ai_disclosure": {
            "models_at_runtime": state.models_used or ["deterministic-local-engine (no API)"],
            "purpose": "research and education only, not investment advice or a recommendation",
            "traces_may_be_unfaithful": True,
        },
        "incremental_rerun": {
            "recomputed_companies": sorted(state.affected) if state.affected else state.companies,
            "used_cache": bool(state.reuse),
        },
        "rate_shock_view": state.rate_view,
        "model": debate_mod.model_block(state.model, state.desk_debate, bool(state.use_model),
                                        state.model_focus),
        "passage_index": {
            p.passage_id: {"text": p.text, "start": p.start, "doc_id": p.doc_id,
                           "source_url": p.source_url, "fetched_at": p.fetched_at}
            for p in state.corpus.passages if p.status == "usable"},
        "budget": {
            "stopped_at": state.budget_stop,
            "message": (f"token budget of {state.ledger.budget} spent before {state.budget_stop}; "
                        f"the run covers {len(state.packs)} of {len(state.adapter.companies())} companies"
                        if state.budget_stop else
                        f"token budget of {state.ledger.budget} not exhausted; all "
                        f"{len(state.adapter.companies())} companies covered"),
            "documents_admitted": state.admitted,
            "documents_dropped_over_cap": state.dropped_over_cap,
            "max_docs_per_company": state.cap,
        },
        "screening": state.screened_dict,
        "caught": state.caught_block,
        "policy": {"min_edge_to_act": FORECAST["min_edge_to_act"],
                   "limits": LIMITS,
                   "horizon_days": FORECAST["horizon_days"],
                   "stance_band": {"constructive": 0.58, "cautious": 0.42}},
        "forecasts": state.forecasts,
        "calibration": state.calibration,
        "portfolio": state.book,
        "citations": {"counts": state.verification.to_dict()["counts"],
                      "verified": [c.to_dict() for c in state.verification.verified],
                      "blocked": state.verification.blocked},
        "theses": [t.to_dict() for t in state.theses],
        "feed_items_used": [d.doc_id for d in state.docs if d.extra.get("injected_at_runtime")],
        "_feed_docs": [{"doc_id": d.doc_id, "company": d.company, "kind": d.kind,
                        "title": d.title} for d in state.docs if d.extra.get("injected_at_runtime")],
    }


def run(dataset_dir: str, out_dir: str, feed_path: Optional[str] = None,
        as_of: Optional[str] = None, provider_name: Optional[str] = None,
        refresh: bool = False, model_focus: Optional[Sequence[str]] = None,
        use_model: bool = True) -> Dict:
    """One full pass of the desk.

    `model_focus` limits the model-argued debate to those companies, which is what the
    judge's live re-run uses: one new feed item means four calls for that company, not
    forty-eight for the book. The other companies still get their deterministic
    arguments, so the page stays complete and says which is which.
    """
    adapter = load_dataset(dataset_dir, refresh=refresh)
    as_of = as_of or adapter.as_of()
    feed_docs = load_feed(feed_path)
    docs = adapter.docs() + feed_docs
    prev_meta_path = os.path.join(out_dir, "run_meta.json")
    prev_meta: Dict = {}
    if os.path.exists(prev_meta_path):
        try:
            with open(prev_meta_path, encoding="utf-8") as fh:
                prev_meta = json.load(fh)
        except json.JSONDecodeError:
            prev_meta = {}
    prev_feed_ids = set(prev_meta.get("feed_items_used", []))
    affected = _affected_by_new_feed(feed_docs, prev_feed_ids, adapter.companies())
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
    caught_block = debate_mod.caught(docs, screened_dict)

    ledger = TokenLedger(BUDGET["max_llm_tokens"])
    provider = get_provider()
    research = ResearchAgent(corpus, adapter, ledger)
    companies = adapter.companies()
    packs, budget_stop, reuse = _gather_packs(research, as_of, companies, provider, ledger, out_dir,
                                              affected)

    verification = _verify_packs(packs, corpus)

    forecasts, calibration = build_forecast(adapter, corpus, packs, as_of,
                                            provider=provider, ledger=ledger, out_dir=out_dir)
    models_used = [provider.name] if provider.name != "deterministic" else []
    model = llm.ChatProvider.from_env()
    book = build_book(forecasts, calibration["base_rate"])
    book["stress_tests"] = stress(book)
    prev_probs = {f["company"]: f["probability"] for f in prev_meta.get("forecasts", [])}
    rate_view = _rate_hike_view(prev_probs, forecasts, calibration.get("macro_tone") or {})

    state = _RunState(dataset_dir, docs, adapter, as_of, provider, models_used, ledger, corpus, packs,
                      budget_stop, len(admitted), dropped_over_cap, cap, screened_dict, caught_block,
                      forecasts, calibration, book, verification, [], {}, model, use_model,
                      model_focus, affected, companies, reuse, rate_view, out_dir)
    _run_judge_debate(state)
    outputs = _assemble_outputs(state)
    _attach_derived(outputs, book, provider=provider, ledger=ledger)
    outputs["diff_vs_previous"] = _diff(out_dir, outputs)
    return outputs


def _verify_packs(packs: Dict[str, EvidencePack], corpus: Corpus):
    """Every card becomes a claim, and every claim is re-checked against the corpus.

    This is the gate the whole product rests on, so it runs on the deterministic cards
    and again on anything a model cites: a card whose quote is not found at its passage
    is removed from the pack before any agent can argue from it.
    """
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
    return verification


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
