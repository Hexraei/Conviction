"""A shortlist the desk can certify, or nothing.

Each name gets a conformal p-value for the null "this call does not beat the index": its score
is ranked against the scores of earlier resolved calls that did not beat it. A
Benjamini-Hochberg (or Benjamini-Yekutieli) step across the names on one date then keeps the
names that survive at a stated alpha. When none survive the shortlist is empty and says so.

What the guarantee needs: the new score is exchangeable with the calibration scores of
non-winners, and the p-values are independent or positively dependent (BH) or arbitrary (BY).
Neither is proven for a market, so `evaluate` measures the realised false-discovery rate on the
walk-forward panel instead of assuming it. Standard library only.
"""

from __future__ import annotations

import random
from collections.abc import Sequence

Block = list[tuple[float, int]]  # (score, outcome) pairs scored on one date, outcome 1 = beat index
MIN_CALIBRATION = 30  # resolved pairs needed before a date is tested; same bar as forecast.py


def conformal_pvalues(null_scores: Sequence[float], test_scores: Sequence[float]) -> list[float]:
    """p = (1 + #{null scores >= s}) / (n + 1): small when s is high for a non-winner."""
    n = len(null_scores)
    ordered = sorted(null_scores)
    out = []
    for s in test_scores:
        lo, hi = 0, n  # first index with ordered[i] >= s
        while lo < hi:
            mid = (lo + hi) // 2
            if ordered[mid] >= s:
                hi = mid
            else:
                lo = mid + 1
        out.append((1 + n - lo) / (n + 1))
    return out


def step_up(pvalues: Sequence[float], alpha: float, penalty: float = 1.0) -> list[int]:
    """Indices rejected by the step-up rule p_(k) <= k * alpha / (m * penalty), largest k wins."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    cut = 0
    for rank, i in enumerate(order, start=1):
        if pvalues[i] <= rank * alpha / (m * penalty):
            cut = rank
    return sorted(order[:cut])


def benjamini_hochberg(pvalues: Sequence[float], alpha: float) -> list[int]:
    return step_up(pvalues, alpha)


def benjamini_yekutieli(pvalues: Sequence[float], alpha: float) -> list[int]:
    m = len(pvalues)
    return step_up(pvalues, alpha, sum(1.0 / k for k in range(1, m + 1)))


PROCEDURES = {"bh": benjamini_hochberg, "by": benjamini_yekutieli}


def _lag(horizon: int, step: int) -> int:
    return -(-horizon // step)


def calibration_nulls(blocks: Sequence[Block], t: int, horizon: int, step: int) -> list[float]:
    """Scores of non-winners resolved before block t, with the embargo forecast.py uses."""
    seen = blocks[: max(t - _lag(horizon, step) + 1, 0)]
    return [s for block in seen for s, y in block if y == 0]


def _train_size(blocks: Sequence[Block], t: int, horizon: int, step: int) -> int:
    return sum(len(b) for b in blocks[: max(t - _lag(horizon, step) + 1, 0)])


def backtest(
    blocks: Sequence[Block], horizon: int, step: int, alpha: float, procedure: str = "bh"
) -> list[dict]:
    """One row per tested date: how many names were published and how many of those lost."""
    rows = []
    for t, test in enumerate(blocks):
        if _train_size(blocks, t, horizon, step) < MIN_CALIBRATION or not test:
            continue
        pvals = conformal_pvalues(calibration_nulls(blocks, t, horizon, step), [s for s, _ in test])
        picked = PROCEDURES[procedure](pvals, alpha)
        rows.append(
            {
                "block": t,
                "tested": len(test),
                "published": len(picked),
                "false": sum(1 for i in picked if test[i][1] == 0),
                "min_p": min(pvals),
            }
        )
    return rows


def summarise(rows: Sequence[dict]) -> dict:
    """Realised FDR is the mean over dates of false/max(published, 1), the textbook quantity."""
    dates = len(rows)
    fdp = [r["false"] / max(r["published"], 1) for r in rows]
    return {
        "dates_tested": dates,
        "calls_tested": sum(r["tested"] for r in rows),
        "dates_published": sum(1 for r in rows if r["published"]),
        "names_published": sum(r["published"] for r in rows),
        "false_published": sum(r["false"] for r in rows),
        "realised_fdr": (sum(fdp) / dates) if dates else None,
    }


def naive_top_k(blocks: Sequence[Block], horizon: int, step: int, k: int, alpha: float) -> dict:
    """Publish the k best scores every date, no error control. The comparison, not the product.

    Its stated error rate is whatever alpha the page would print beside it; the realised rate is
    the mean share of those k that did not beat the index.
    """
    rows = []
    for t, test in enumerate(blocks):
        if _train_size(blocks, t, horizon, step) < MIN_CALIBRATION or not test:
            continue
        top = sorted(test, key=lambda pair: -pair[0])[:k]
        lost = sum(1 for _, y in top if y == 0)
        rows.append({"tested": len(test), "published": len(top), "false": lost})
    out = summarise(rows)
    out["stated_alpha"] = alpha
    out["k"] = k
    out["breaches_alpha"] = out["realised_fdr"] is not None and out["realised_fdr"] > alpha
    return out


def permutation_control(
    blocks: Sequence[Block], horizon: int, step: int, alpha: float, procedure: str,
    n_perm: int = 1000, seed: int = 7,
) -> dict:
    """Shuffle outcomes across the whole panel, keep scores, rerun. With scores carrying no
    information the realised FDR is the share of shuffled non-winners among what is published, and
    BH promises at most alpha times the non-winner share. `mean_realised_fdr` is that average over
    runs; `observed_*` is the same measure on the real outcomes, for comparison."""
    rng = random.Random(seed)
    sizes = [len(b) for b in blocks]
    flat = [y for b in blocks for _, y in b]
    real = summarise(backtest(blocks, horizon, step, alpha, procedure))
    publishing, names, fdrs, at_least = 0, 0, [], 0
    for _ in range(n_perm):
        rng.shuffle(flat)
        shuffled, at = [], 0
        for block, size in zip(blocks, sizes, strict=False):
            shuffled.append([(s, flat[at + j]) for j, (s, _) in enumerate(block)])
            at += size
        summary = summarise(backtest(shuffled, horizon, step, alpha, procedure))
        names += summary["names_published"]
        fdrs.append(summary["realised_fdr"] or 0.0)
        publishing += 1 if summary["names_published"] else 0
        at_least += 1 if summary["names_published"] >= real["names_published"] else 0
    return {
        "permutations": n_perm,
        "runs_that_publish_anything": publishing,
        "share_of_runs_publishing": publishing / n_perm,
        "mean_names_published": names / n_perm,
        "mean_realised_fdr": sum(fdrs) / n_perm,
        "observed_names_published": real["names_published"],
        "observed_realised_fdr": real["realised_fdr"],
        "share_of_runs_publishing_at_least_as_many_as_observed": at_least / n_perm,
    }


def shortlist(
    blocks: Sequence[Block], scores: dict[str, float], alpha: float, procedure: str = "bh"
) -> dict:
    """Today's shortlist: current scores against every resolved non-winner on the panel."""
    nulls = [s for block in blocks for s, y in block if y == 0]
    codes = sorted(scores)
    pvals = conformal_pvalues(nulls, [scores[c] for c in codes])
    picked = PROCEDURES[procedure](pvals, alpha)
    published = sorted((codes[i] for i in picked), key=lambda c: -scores[c])
    floor = 1.0 / (len(nulls) + 1)
    return {
        "alpha": alpha,
        "procedure": procedure,
        "names_tested": len(codes),
        "calibration_non_winners": len(nulls),
        "smallest_possible_p": round(floor, 4),
        "smallest_p_today": round(min(pvals), 4) if pvals else None,
        "published": [
            {"company": c, "score": round(scores[c], 4), "p_value": round(pvals[codes.index(c)], 4)}
            for c in published
        ],
        "verdict": (
            f"{len(published)} of {len(codes)} names certified at alpha {alpha}"
            if published
            else f"no name can be certified at alpha {alpha}: nothing published"
        ),
    }


def build_section(
    blocks: Sequence[Block], scores: dict[str, float], horizon: int, step: int = 10,
    alphas: Sequence[float] = (0.05, 0.1, 0.2, 0.3), procedure: str = "bh",
) -> dict:
    """The pipeline section: today's shortlist per alpha plus the measured record behind it."""
    record = {}
    for a in alphas:
        s = summarise(backtest(blocks, horizon, step, a, procedure))
        record[str(a)] = s
    return {
        "claim": "names listed here passed a conformal p-value and false-discovery-rate step at "
        "the stated alpha; an empty list is the answer, not an error",
        "does_not_claim": "that any name will beat the index, or that the error rate holds "
        "outside this panel; the guarantee assumes exchangeability the market does not promise",
        "procedure": procedure,
        "today": [shortlist(blocks, scores, a, procedure) for a in alphas],
        "walk_forward_record": record,
        "smallest_alpha_that_can_publish_a_single_name": _min_alpha(blocks, len(scores), procedure),
    }


def _min_alpha(blocks: Sequence[Block], m: int, procedure: str = "bh") -> float | None:
    """The best possible p is 1 / (n0 + 1) and the first step needs p <= alpha / (m * penalty), so
    no name can ever be published below alpha = m * penalty / (n0 + 1)."""
    n0 = sum(1 for block in blocks for _, y in block if y == 0)
    if not m:
        return None
    penalty = sum(1.0 / k for k in range(1, m + 1)) if procedure == "by" else 1.0
    return round(min(1.0, m * penalty / (n0 + 1)), 4)


def build_for_run(adapter, corpus, forecasts: Sequence[dict], as_of: str, horizon: int,
                  alphas: Sequence[float] = (0.05, 0.1, 0.2, 0.3), procedure: str = "bh") -> dict:
    """The section for a pipeline run: panel from forecast.py, today's scores from the forecasts."""
    from .forecast import walk_forward_blocks

    codes = [f["company"] for f in forecasts]
    blocks = walk_forward_blocks(adapter, corpus, codes, as_of, horizon)
    scores = {f["company"]: f["score"] for f in forecasts}
    return build_section(blocks, scores, horizon, alphas=alphas, procedure=procedure)


def study(blocks: Sequence[Block], horizon: int, step: int = 10,
          alphas: Sequence[float] = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5), k: int = 3,
          n_perm: int = 2000) -> dict:
    """Everything the README quotes: realised FDR by alpha, naive top-k, permutation control."""
    out: dict = {"panel_calls": sum(len(b) for b in blocks), "dates": len(blocks)}
    for proc in PROCEDURES:
        out[proc] = {
            str(a): {
                **summarise(backtest(blocks, horizon, step, a, proc)),
                "permutation": permutation_control(blocks, horizon, step, a, proc, n_perm),
            }
            for a in alphas
        }
    out["naive_top_k"] = {str(a): naive_top_k(blocks, horizon, step, k, a) for a in alphas}
    return out
