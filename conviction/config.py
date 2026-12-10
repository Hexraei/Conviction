"""Tunable policy for the desk. Every number a judge might question lives here."""

from __future__ import annotations

from typing import Any

LIMITS: dict[str, Any] = {
    "max_position": 0.08,  # single-name cap, fraction of paper book
    "max_sector": 0.25,  # sector cap
    "min_cash": 0.05,  # always keep dry powder
    "max_drawdown": 0.10,  # de-risk trigger, estimated peak-to-trough
    "max_names": 10,
    "gross_target": 0.85,  # invested fraction before caps bite
    "risk_scale_on_breach": 0.60,
}

FORECAST: dict[str, Any] = {
    "horizon_days": 20,  # ~4 trading weeks
    "min_prob": 0.05,
    "max_prob": 0.95,
    "min_edge_to_act": 0.03,  # probability edge over base rate before we hold a name
    # {index} is filled from the run's own manifest: "the anonymised index" for the stub
    # bundle, "the NIFTY 50" for a live pull (see forecast.index_label)
    "event": "beats {index} over the next {h} trading days",
}

EVIDENCE: dict[str, Any] = {
    "per_query": 3,
    "top_k": 6,
    "min_reliability": 0.50,  # docs below this can never support a claim
    "recency_half_life_days": 120.0,
    "max_passage_chars": 1400,
}

BUDGET: dict[str, Any] = {
    "max_evidence_cards": 24,
    "max_llm_tokens": 60000,
    "max_docs_per_company": 60,
}

MANIPULATION: dict[str, Any] = {
    "similarity_threshold": 0.55,  # near-duplicate wording for coordination
    "coordination_window_hours": 8,
    "coordination_min_accounts": 3,
    "hype_velocity_multiple": 3.0,
    "unverified_reliability": 0.35,
}

# the judge's stance band on the calibrated probability: one definition for agents, report and page
STANCE_CONSTRUCTIVE = 0.58
STANCE_CAUTIOUS = 0.42
SECTORS_FALLBACK = "Unclassified"
