"""End-to-end run: screen, read, argue, judge, forecast, size, explain, record."""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Set, Tuple

from . import explain as explain_mod
from . import investor_copy as investor_mod
from . import llm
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
        return {"stance": argument.stance, "strength": round(argument.strength, 3),
                "claims": claims, "text": argument.text,
                "answers": getattr(argument, "answers", None) or {}}

    bull, bear = side("bull"), side("bear")
    bear["answers"] = _rebuttal(bull, bear)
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


def _rebuttal(bull: Dict, bear: Dict) -> Dict:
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
    caught = _caught(docs, screened_dict)

    ledger = TokenLedger(BUDGET["max_llm_tokens"])
    provider = get_provider()
    research = ResearchAgent(corpus, adapter, ledger)
    bull, bear, risk, judge = BullAgent(), BearAgent(), RiskAgent(), JudgeAgent()
    companies = adapter.companies()
    packs, budget_stop, reuse = _gather_packs(research, as_of, companies, provider, ledger, out_dir,
                                              affected)

    verification = _verify_packs(packs, corpus)

    theses = []
    forecasts, calibration = build_forecast(adapter, corpus, packs, as_of,
                                            provider=provider, ledger=ledger, out_dir=out_dir)
    prob_by_company = {f["company"]: f["probability"] for f in forecasts}
    runtime = AgentRuntime(provider=provider, corpus=corpus, ledger=ledger, out_dir=out_dir)
    models_used = [provider.name] if provider.name != "deterministic" else []
    # The debate: model first where a model is available, rules as the fallback.
    model = llm.ChatProvider.from_env()
    debate = _debate(packs, {"bull": bull, "bear": bear, "risk": risk}, runtime,
                     prob_by_company, model, bool(use_model), model_focus)
    for company, pack in packs.items():
        args = debate["arguments"][company]
        theses.append(judge.decide(pack, args, prob_by_company.get(company, 0.5),
                                   FORECAST["horizon_days"], runtime))

    for f in forecasts:
        f["horizon_days"] = FORECAST["horizon_days"]
        f["thesis"] = next((t.to_dict() for t in theses if t.company == f["company"]), None)
        reasoning = _reasoning(f, packs[f["company"]], debate["arguments"][f["company"]])
        reasoning["argued_by"] = debate["argued_by"].get(f["company"], "rules")
        verdict = debate["verdicts"].get(f["company"], {})
        reasoning["judge_note"] = verdict.get("reason", "")
        reasoning["moved_by_claim"] = verdict.get("moved_by_claim", "")
        reasoning["change_my_mind"] = verdict.get("change_my_mind", "")
        f["reasoning"] = reasoning

    book = build_book(forecasts, calibration["base_rate"])
    scenarios = stress(book)
    book["stress_tests"] = scenarios
    prev_probs = {f["company"]: f["probability"] for f in prev_meta.get("forecasts", [])}
    rate_view = _rate_hike_view(prev_probs, forecasts, calibration.get("macro_tone") or {})

    outputs = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "as_of": as_of,
        "horizon_days": FORECAST["horizon_days"],
        "dataset": {"root": dataset_dir if dataset_dir in ("live", "live-nse") else os.path.abspath(dataset_dir),
                    "companies": len(adapter.companies()), "documents": len(docs),
                    "manifest": adapter.manifest(),
                    "warnings": list(getattr(adapter, "warnings", []))},
        "providers": {"declaration": DECLARATION, "active": provider.name,
                      "models_used": models_used,
                      "token_ledger": ledger.to_dict()},
        "desk_capabilities": {
            "calibrated_probability": True,
            "verbatim_quote_check": True,
            "rumour_and_injection_screen": True,
            "competitor_gap": ("Per-stock calibrated probability, verbatim quote verification, and "
                               "rumour/injection screening before any model prompt"),
        },
        "ai_disclosure": {
            "models_at_runtime": models_used or ["deterministic-local-engine (no API)"],
            "purpose": "research and education only, not investment advice or a recommendation",
            "traces_may_be_unfaithful": True,
        },
        "incremental_rerun": {
            "recomputed_companies": sorted(affected) if affected else companies,
            "used_cache": bool(reuse),
        },
        "rate_shock_view": rate_view,
        "model": _model_block(model, debate, bool(use_model), model_focus),
        "passage_index": {
            p.passage_id: {"text": p.text, "start": p.start, "doc_id": p.doc_id,
                           "source_url": p.source_url, "fetched_at": p.fetched_at}
            for p in corpus.passages if p.status == "usable"},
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


def _debate(packs: Dict[str, EvidencePack], agents: Dict, runtime: AgentRuntime,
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


def _model_block(model, debate: Dict, use_model: bool,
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
    note = _model_note(model, mode, len(by_model), len(by_rules), use_model, debate["stop"])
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


def _model_note(model, mode: str, n_model: int, n_rules: int, use_model: bool,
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
