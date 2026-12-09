"""Tunable policy for the desk. Every number a judge might question lives here."""
from __future__ import annotations

LIMITS = {
    "max_position": 0.08,      # single-name cap, fraction of paper book
    "max_sector": 0.25,        # sector cap
    "min_cash": 0.05,          # always keep dry powder
    "max_drawdown": 0.10,      # de-risk trigger, estimated peak-to-trough
    "max_names": 10,
    "gross_target": 0.85,      # invested fraction before caps bite
    "risk_scale_on_breach": 0.60,
}

FORECAST = {
    "horizon_days": 20,            # ~4 trading weeks
    "min_prob": 0.05,
    "max_prob": 0.95,
    "min_edge_to_act": 0.03,       # probability edge over base rate before we hold a name
    "event": "beats the anonymised index over the next {h} trading days",
}

EVIDENCE = {
    "per_query": 3,
    "top_k": 6,
    "min_reliability": 0.50,       # docs below this can never support a claim
    "recency_half_life_days": 120.0,
    "max_passage_chars": 1400,
}

BUDGET = {
    "max_evidence_cards": 24,
    "max_llm_tokens": 60000,
    "max_docs_per_company": 12,
}

MANIPULATION = {
    "similarity_threshold": 0.55,   # near-duplicate wording for coordination
    "coordination_window_hours": 8,
    "coordination_min_accounts": 3,
    "hype_velocity_multiple": 3.0,
    "unverified_reliability": 0.35,
}

SECTORS_FALLBACK = "Unclassified"

EDGE_TO_EXCESS = 0.20          # horizon excess return per 1.0 probability edge (unitless)
EDGE_TO_EXCESS_CAP = 0.08      # per-name cap on mapped excess return

FORECAST_CALIBRATION = {
    "walk_forward_lookback_days": 250,
    "walk_forward_step": 5,
    "holdout_fraction": 0.30,   # trailing share of walk-forward pairs for Brier reporting
}

SECTOR_RATE_SENSITIVITY = {
    "Financials": 1.45,
    "Real Estate": 1.35,
    "Materials": 1.15,
    "Industrials": 1.10,
    "Energy": 1.05,
    "Utilities": 0.95,
    "Consumer Discretionary": 1.00,
    "Consumer Staples": 0.85,
    "Health Care": 0.90,
    "Information Technology": 0.80,
    "Telecom": 1.00,
    "Unclassified": 1.00,
}
