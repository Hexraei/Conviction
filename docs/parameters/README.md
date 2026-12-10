# Parameters, one file per setting

Each file gives the value, where it acts, and why. The value in each file is checked against the code by `tests/test_docs.py`, so a value cannot change without its file changing. Settings from `conviction/config.py` come first.

| Setting | Value | File |
|---|---|---|
| `max_position` | `0.08` | [max_position.md](max_position.md) |
| `max_sector` | `0.25` | [max_sector.md](max_sector.md) |
| `min_cash` | `0.05` | [min_cash.md](min_cash.md) |
| `max_drawdown` | `0.1` | [max_drawdown.md](max_drawdown.md) |
| `max_names` | `10` | [max_names.md](max_names.md) |
| `gross_target` | `0.85` | [gross_target.md](gross_target.md) |
| `risk_scale_on_breach` | `0.6` | [risk_scale_on_breach.md](risk_scale_on_breach.md) |
| `horizon_days` | `20` | [horizon_days.md](horizon_days.md) |
| `min_prob` | `0.05` | [min_prob.md](min_prob.md) |
| `max_prob` | `0.95` | [max_prob.md](max_prob.md) |
| `min_edge_to_act` | `0.03` | [min_edge_to_act.md](min_edge_to_act.md) |
| `per_query` | `3` | [per_query.md](per_query.md) |
| `top_k` | `6` | [top_k.md](top_k.md) |
| `min_reliability` | `0.5` | [min_reliability.md](min_reliability.md) |
| `recency_half_life_days` | `120.0` | [recency_half_life_days.md](recency_half_life_days.md) |
| `max_passage_chars` | `1400` | [max_passage_chars.md](max_passage_chars.md) |
| `max_evidence_cards` | `24` | [max_evidence_cards.md](max_evidence_cards.md) |
| `max_llm_tokens` | `60000` | [max_llm_tokens.md](max_llm_tokens.md) |
| `max_docs_per_company` | `60` | [max_docs_per_company.md](max_docs_per_company.md) |
| `similarity_threshold` | `0.55` | [similarity_threshold.md](similarity_threshold.md) |
| `coordination_window_hours` | `8` | [coordination_window_hours.md](coordination_window_hours.md) |
| `coordination_min_accounts` | `3` | [coordination_min_accounts.md](coordination_min_accounts.md) |
| `hype_velocity_multiple` | `3.0` | [hype_velocity_multiple.md](hype_velocity_multiple.md) |
| `unverified_reliability` | `0.35` | [unverified_reliability.md](unverified_reliability.md) |
| `feature_weights` | `momentum_20 0.9, momentum_60 0.7, rel_strength_20 0.8, vol_60 -0.6, drawdown_120 0.3, volume_trend 0.2, sentiment 0.6` | [feature_weights.md](feature_weights.md) |
| `platt_slope_floor` | `0.2` | [platt_slope_floor.md](platt_slope_floor.md) |
| `macro_tilt` | `0.45` | [macro_tilt.md](macro_tilt.md) |
| `walk_forward_step` | `10` | [walk_forward_step.md](walk_forward_step.md) |
| `correlation` | `0.35` | [correlation.md](correlation.md) |
| `min_position_weight` | `0.005` | [min_position_weight.md](min_position_weight.md) |
| `risk_parity_scale` | `0.3` | [risk_parity_scale.md](risk_parity_scale.md) |
| `drawdown_multiple` | `3.0` | [drawdown_multiple.md](drawdown_multiple.md) |
| `exit_invested_floor` | `0.50` | [exit_invested_floor.md](exit_invested_floor.md) |
| `stance_band` | `constructive above 0.58, cautious below 0.42` | [stance_band.md](stance_band.md) |

See also [`../PARAMETERS.md`](../PARAMETERS.md) for the same settings grouped by area, and [`../LIMITS.md`](../LIMITS.md) for the caps.
