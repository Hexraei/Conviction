"""End-to-end run: screen, read, argue, judge, forecast, size, explain, record."""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from . import claims, llm, sentiment
from . import explain as explain_mod
from . import select as select_mod
from .adapter import Doc, load_dataset
from .agents import (
    BearAgent,
    BullAgent,
    EvidencePack,
    JudgeAgent,
    ResearchAgent,
    RiskAgent,
)
from .citations import Claim, verify_all
from .config import BUDGET, FORECAST, LIMITS, STANCE_CAUTIOUS, STANCE_CONSTRUCTIVE
from .corpus import Corpus, chunk_document
from .forecast import build_forecast
from .manipulation import screen
from .montecarlo import monte_carlo
from .pipeline_support import _caught, _diff, _model_block, _reasoning, _thesis_markdown
from .portfolio import build_with_exits, drawdown_backtest, rule_backtest, stress
from .providers import DECLARATION, Provider, TokenLedger


def load_feed(path: str | None) -> list[Doc]:
    """Extra feed items: the judges' live 'add an item and re-run' hook."""
    if not path or not os.path.exists(path):
        return []
    docs: list[Doc] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            docs.append(
                Doc(
                    doc_id=item.get("doc_id") or f"feed-{len(docs):03d}",
                    date=item.get("date", ""),
                    kind=item.get("kind", "news"),
                    source=item.get("source", "judge-feed"),
                    title=item.get("title", ""),
                    text=item.get("text", ""),
                    reliability=float(item.get("reliability", 0.6)),
                    company=item.get("company"),
                    author=item.get("author"),
                    extra={"injected_at_runtime": True},
                )
            )
    return docs


def _admit_documents(docs: Sequence[Doc]) -> tuple[list[Doc], int, int]:
    """Keep at most `max_docs_per_company` documents per company, news before filings.

    The cap is applied where documents are admitted rather than deeper in the desk,
    so the limit in `config.BUDGET` is one the run obeys and the count of what was
    dropped can be reported. Returns (admitted, dropped, cap).
    """
    cap = BUDGET["max_docs_per_company"]
    admitted: list[Doc] = []
    per_company: dict[str, int] = {}
    dropped = 0
    # The item a judge has just added is admitted first. A live bundle fills the
    # company-less bucket (macro) to the cap on its own, and the item the judge added was
    # the one being dropped, so a macro shock moved nothing at all: the page said the item
    # was in the corpus while no agent could read it.
    # Filings arrive by the hundred per company now, so corpus order alone would let the
    # cap fill with filings and drop every headline. News and macro are admitted first,
    # which leaves the mix the run had before the filings went deep.
    # Newest first inside each group: filings arrive oldest first, so the cap used to fill with
    # the stalest announcements in the window. A stable sort keeps news before filings.
    newest_first = sorted(docs, key=lambda d: d.date or "", reverse=True)
    ordered = sorted(
        newest_first,
        key=lambda d: (
            0 if d.extra.get("injected_at_runtime") else 1,
            0 if getattr(d, "kind", None) in ("news", "macro") else 1,
        ),
    )
    keep = set()
    for doc in ordered:
        key = getattr(doc, "company", None) or "-"
        if per_company.get(key, 0) >= cap:
            dropped += 1
            continue
        per_company[key] = per_company.get(key, 0) + 1
        keep.add(id(doc))
    admitted = [doc for doc in docs if id(doc) in keep]
    return admitted, dropped, cap


def _display_root(path: str) -> str:
    """The dataset path as the page shows it: never an absolute path from the host machine."""
    if not os.path.isabs(path):
        return path
    rel = os.path.relpath(path)
    return os.path.basename(path) if rel.startswith("..") else rel


def run(
    dataset_dir: str,
    out_dir: str,
    feed_path: str | None = None,
    as_of: str | None = None,
    provider_name: str | None = None,
    refresh: bool = False,
    model_focus: Sequence[str] | None = None,
    use_model: bool = True,
) -> dict:
    """One full pass of the desk.

    `model_focus` limits the model-argued debate to those companies, which is what the
    judge's live re-run uses: one new feed item means four calls for that company, not
    forty-eight for the book. The other companies still get their deterministic
    arguments, so the page stays complete and says which is which.
    """
    adapter = load_dataset(dataset_dir, refresh=refresh)
    as_of = as_of or adapter.as_of()
    docs = adapter.docs() + load_feed(feed_path)
    corpus, screened_dict, admitted, dropped_over_cap, cap = _screened_corpus(docs)
    caught = _caught(docs, screened_dict)

    ledger = TokenLedger(BUDGET["max_llm_tokens"])
    provider = Provider()
    model = llm.ChatProvider.from_env()
    packs, verification, forecasts, calibration, theses, debate, budget_stop = _argued(
        adapter, corpus, ledger, provider, as_of, model, bool(use_model), model_focus
    )
    selection = select_mod.build_for_run(
        adapter, corpus, forecasts, as_of, FORECAST["horizon_days"]
    )

    # The exit rule is applied, not reported: a held name that has fallen EXIT_DRAWDOWN below
    # its own high leaves the book at this rebalance, and the book is rebuilt from the names
    # that are left, so the freed weight goes to the next names in rank and to cash. The rule
    # test walks the book as it was built, so its before-and-after is the same history twice.
    priced = {f["company"]: adapter.prices(f["company"]) for f in forecasts}
    applied = build_with_exits(forecasts, priced, as_of, calibration["base_rate"])
    book = applied["book"]
    book["stress_tests"] = stress(book)
    book["exit_rule"] = dict(applied["verdict"], held=len(book["holdings"]))
    book["drawdown_backtest"] = drawdown_backtest(
        book["holdings"], priced, as_of, estimate=book["estimated_max_drawdown_horizon"]
    )
    book["monte_carlo"] = monte_carlo(book["holdings"], priced, as_of)
    book["drawdown_rule_test"] = rule_backtest(
        applied["before"]["holdings"],
        priced,
        as_of,
        estimate=applied["before"]["estimated_max_drawdown_horizon"],
    )

    outputs = _record(
        {
            "adapter": adapter,
            "docs": docs,
            "as_of": as_of,
            "dataset_dir": dataset_dir,
            "provider": provider,
            "ledger": ledger,
            "budget_stop": budget_stop,
            "packs": packs,
            "admitted": admitted,
            "dropped": dropped_over_cap,
            "cap": cap,
            "screened_dict": screened_dict,
            "caught": caught,
            "model": model,
            "debate": debate,
            "use_model": bool(use_model),
            "model_focus": model_focus,
            "forecasts": forecasts,
            "calibration": calibration,
            "selection": selection,
            "book": book,
            "verification": verification,
            "theses": theses,
        }
    )
    outputs["sentiment"] = sentiment.report(corpus, docs)
    outputs["explain_md"] = explain_mod.build(outputs)["explain_md"]
    outputs["thesis_md"] = _thesis_markdown(outputs)
    outputs["diff_vs_previous"] = _diff(out_dir, outputs)
    return outputs


def _screened_corpus(docs: Sequence[Doc]) -> tuple[Corpus, dict, list[Doc], int, int]:
    """Screen every document and chunk what survives.

    Returns (corpus, the screening record, admitted documents, documents dropped over the
    per-company cap, that cap).
    """
    screened = screen(docs)
    admitted, dropped, cap = _admit_documents(screened.usable)
    # A claim whose source is fine but which nothing in the bundle backs is admitted and
    # marked unverified, so the desk reads it and the page says what could not be checked.
    by_company: dict[str, list[str]] = {}
    for doc in admitted:
        key = getattr(doc, "company", None) or "-"
        by_company.setdefault(key, []).append(doc.text)
    for doc in admitted:
        key = getattr(doc, "company", None) or "-"
        others = [t for t in by_company.get(key, []) if t is not doc.text]
        found = claims.uncorroborated(doc, others)
        if found is not None:
            screened.findings.append(found)
    passages = []
    for doc in admitted:
        passages.extend(chunk_document(doc))
    record = screened.to_dict()
    record["quarantined_passages"] = _quarantined(passages)
    return Corpus(passages), record, admitted, dropped, cap


def _argued(adapter, corpus, ledger, provider, as_of, model, use_model, model_focus):
    """Research, verify, forecast and argue every company.

    Returns (packs, verification, forecasts, calibration, theses, debate, budget_stop).
    """
    research = ResearchAgent(corpus, adapter, ledger)
    packs, budget_stop = _collect_packs(adapter, research, ledger, provider, as_of)
    verification = _verify_packs(packs, corpus)
    forecasts, calibration = build_forecast(adapter, corpus, packs, as_of)
    prob_by_company = {f["company"]: f["probability"] for f in forecasts}
    # The debate: model first where a model is available, rules as the fallback.
    debate = _debate(
        packs,
        {"bull": BullAgent(), "bear": BearAgent(), "risk": RiskAgent()},
        prob_by_company,
        model,
        use_model,
        model_focus,
    )
    judge = JudgeAgent()
    theses = [
        judge.decide(
            pack,
            debate["arguments"][company],
            prob_by_company.get(company, 0.5),
            FORECAST["horizon_days"],
        )
        for company, pack in packs.items()
    ]
    _attach_theses(forecasts, theses, packs, debate, as_of)
    return packs, verification, forecasts, calibration, theses, debate, budget_stop


def _record(state: dict[str, Any]) -> dict:
    """The run's JSON, assembled from the pieces the pass produced."""
    adapter = state["adapter"]
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "as_of": state["as_of"],
        "horizon_days": FORECAST["horizon_days"],
        "dataset": _dataset_block(adapter, state["docs"], state["dataset_dir"]),
        "providers": {
            "declaration": DECLARATION,
            "active": state["provider"].name,
            "token_ledger": state["ledger"].to_dict(),
        },
        "model": _model_block(
            state["model"], state["debate"], state["use_model"], state["model_focus"]
        ),
        "budget": _budget_block(
            state["ledger"],
            state["budget_stop"],
            len(state["packs"]),
            len(adapter.companies()),
            len(state["admitted"]),
            state["dropped"],
            state["cap"],
        ),
        "screening": state["screened_dict"],
        "caught": state["caught"],
        "policy": _policy_block(),
        "forecasts": state["forecasts"],
        "calibration": state["calibration"],
        "selection": state["selection"],
        "portfolio": state["book"],
        "citations": _citations_block(state["verification"]),
        "theses": [t.to_dict() for t in state["theses"]],
        "feed_items_used": [d.doc_id for d in state["docs"] if d.extra.get("injected_at_runtime")],
        "_feed_docs": [
            {"doc_id": d.doc_id, "company": d.company, "kind": d.kind, "title": d.title}
            for d in state["docs"]
            if d.extra.get("injected_at_runtime")
        ],
    }


def _dataset_block(adapter, docs: Sequence[Doc], dataset_dir: str) -> dict:
    return {
        "root": _display_root(dataset_dir),
        "companies": len(adapter.companies()),
        "documents": len(docs),
        "manifest": adapter.manifest(),
        "warnings": list(getattr(adapter, "warnings", [])),
    }


def _policy_block() -> dict:
    return {
        "min_edge_to_act": FORECAST["min_edge_to_act"],
        "limits": LIMITS,
        "horizon_days": FORECAST["horizon_days"],
        "stance_band": {"constructive": STANCE_CONSTRUCTIVE, "cautious": STANCE_CAUTIOUS},
    }


def _collect_packs(adapter, research, ledger, provider, as_of):
    """Research companies until the token budget runs out; return packs and the stop point."""
    packs: dict[str, EvidencePack] = {}
    for company in adapter.companies():
        # The ledger is charged for the phrasing work the desk does, so the declared
        # token budget bounds a run even with the deterministic engine: when it is
        # gone the run stops cleanly and says where, instead of quietly overspending.
        if not ledger.can_spend(1):
            return packs, company
        pack = research.run(company, as_of)
        packs[company] = pack
        ledger.spend(sum(provider.estimate_tokens(c.quote) for c in pack.cards))
    return packs, None


def _attach_theses(forecasts, theses, packs, debate, as_of) -> None:
    for f in forecasts:
        f["horizon_days"] = FORECAST["horizon_days"]
        f["thesis"] = next((t.to_dict() for t in theses if t.company == f["company"]), None)
        reasoning = _reasoning(
            f, packs[f["company"]], debate["arguments"][f["company"]], as_of
        )
        reasoning["argued_by"] = debate["argued_by"].get(f["company"], "rules")
        f["judge_argued_by"] = debate["judge_argued_by"].get(f["company"], "rules")
        verdict = debate["verdicts"].get(f["company"], {})
        reasoning["judge_note"] = verdict.get("reason", "")
        reasoning["moved_by_claim"] = verdict.get("moved_by_claim", "")
        reasoning["change_my_mind"] = verdict.get("change_my_mind", "")
        f["reasoning"] = reasoning


def _quarantined(passages) -> list[dict]:
    return [
        {
            "passage_id": p.passage_id,
            "doc_id": p.doc_id,
            "flags": list(p.flags),
            "excerpt": p.text[:240],
        }
        for p in passages
        if p.status != "usable"
    ]


def _budget_block(ledger, stopped_at, covered, total, admitted, dropped, cap) -> dict:
    if stopped_at:
        message = (
            f"token budget of {ledger.budget} spent before {stopped_at}; "
            f"the run covers {covered} of {total} companies"
        )
    else:
        message = f"token budget of {ledger.budget} not exhausted; all {total} companies covered"
    return {
        "stopped_at": stopped_at,
        "message": message,
        "documents_admitted": admitted,
        "documents_dropped_over_cap": dropped,
        "max_docs_per_company": cap,
    }


def _citations_block(verification) -> dict:
    return {
        "counts": verification.to_dict()["counts"],
        "verified": [c.to_dict() for c in verification.verified],
        "blocked": verification.blocked,
    }


def _verify_packs(packs: dict[str, EvidencePack], corpus: Corpus):
    """Every card becomes a claim, and every claim is re-checked against the corpus.

    This is the gate the whole product rests on, so it runs on the deterministic cards
    and again on anything a model cites: a card whose quote is not found at its passage
    is removed from the pack before any agent can argue from it.
    """
    claims: list[Claim] = []
    card_claim: dict[str, str] = {}
    for pack in packs.values():
        for card in pack.cards:
            cid = f"C-{card.card_id}"
            card_claim[card.card_id] = cid
            kind = "number" if any(ch.isdigit() for ch in card.quote) else "statement"
            claims.append(
                Claim(
                    claim_id=cid,
                    text=card.quote,
                    doc_id=card.doc_id,
                    passage_id=card.passage_id,
                    quote=card.quote,
                    span=card.span,
                    kind=kind,
                    source_url=card.source_url,
                    fetched_at=card.fetched_at,
                )
            )
    verification = verify_all(claims, corpus)
    verified_ids = {c.claim_id for c in verification.verified}
    for pack in packs.values():
        before = len(pack.cards)
        pack.cards = [c for c in pack.cards if card_claim.get(c.card_id) in verified_ids]
        if len(pack.cards) < before:
            pack.blocked_claims = [
                b for b in verification.blocked if b["claim_id"].startswith("C-" + pack.company)
            ]
    return verification


def _debate(
    packs: dict[str, EvidencePack],
    agents: dict,
    probabilities: dict[str, float],
    model,
    use_model: bool,
    model_focus: Sequence[str] | None,
) -> dict:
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
    out: dict[str, Any] = {
        "arguments": {},
        "records": [],
        "blocked": [],
        "verdicts": {},
        "argued_by": {},
        "judge_argued_by": {},
        "stop": "",
    }
    failures = 0
    for company, pack in packs.items():
        wanted = ready and (focus is None or company in focus) and not out["stop"]
        if not wanted:
            out["arguments"][company] = [agents[r].argue(pack) for r in ("bull", "bear", "risk")]
            out["argued_by"][company] = "rules"
            out["judge_argued_by"][company] = "rules"
            continue
        result = llm.debate(pack, agents, model, probabilities.get(company, 0.5))
        out["arguments"][company] = result["arguments"]
        out["records"].extend(result["records"])
        out["blocked"].extend(result["blocked"])
        if result["verdict"]:
            out["verdicts"][company] = result["verdict"]
        # the judge has its own provenance: on a mixed run the model may write the verdict
        # for a company whose bull and bear cases the rules argued, and the page needs to
        # label that side from its own answer, not from the company-level flag
        out["judge_argued_by"][company] = (
            "model" if any(r.role == "judge" and r.ok for r in result["records"]) else "rules"
        )
        # a company counts as model-argued only when the model made BOTH the bull and the bear case
        made = {r.role for r in result["records"] if r.ok}
        out["argued_by"][company] = "model" if {"bull", "bear"} <= made else "rules"
        if getattr(model, "key_rejected", False):
            out["stop"] = f"key refused by the provider: {model.last_error}"
        elif out["argued_by"][company] == "rules":
            # a side the model declined to argue is a result, not a dead provider: only a
            # provider that stopped answering, twice running, ends the run
            if not any(
                (not r.ok) and (r.note or "").startswith("provider unavailable")
                for r in result["records"]
            ):
                failures = 0
                continue
            failures += 1
            if failures >= 2:
                out["stop"] = (
                    f"provider failing ({model.last_error or 'no reply'}); "
                    f"remaining companies argued by rules"
                )
        else:
            failures = 0
    return out
