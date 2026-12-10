"""An interval around a published probability, from the calls the score was checked on.

Bucket the out-of-sample walk-forward calls (the ones the published Brier score uses, each
scored by a curve fitted only on earlier, resolved dates) by predicted probability, and give
each bucket its observed hit rate with a Wilson interval. A forecast carries the interval of
the bucket its probability falls in, or says there are too few calls to give one.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from statistics import NormalDist

BUCKET_WIDTH = 0.1  # ten equal-width buckets over [0, 1]
MIN_CALLS = 20  # a bucket with fewer calls gets no interval
LEVEL = 0.90
_Z = NormalDist().inv_cdf(0.5 + LEVEL / 2)


def wilson(hits: int, n: int, z: float = _Z) -> tuple[float, float]:
    """Wilson score interval for a rate of hits in n calls."""
    if n <= 0:
        raise ValueError("n must be positive")
    p = hits / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(centre - half, 0.0), min(centre + half, 1.0)


def bucket_index(prob: float) -> int:
    """0..9; a probability of exactly 1.0 sits in the top bucket."""
    n = round(1 / BUCKET_WIDTH)
    return min(max(int(prob / BUCKET_WIDTH), 0), n - 1)


def band_table(calls: Sequence[tuple]) -> dict:
    """Per-bucket hit rates from (probability, outcome[, date]) calls; dates are optional."""
    n_buckets = round(1 / BUCKET_WIDTH)
    held: list[list[tuple]] = [[] for _ in range(n_buckets)]
    for call in calls:
        held[bucket_index(call[0])].append(call)
    rows = []
    for i, group in enumerate(held):
        n = len(group)
        hits = sum(c[1] for c in group)
        dates = sorted(c[2] for c in group if len(c) > 2)
        row = {
            "bucket": f"{i * BUCKET_WIDTH:.2f}-{(i + 1) * BUCKET_WIDTH:.2f}",
            "n": n,
            "hits": hits,
            "observed_rate": round(hits / n, 4) if n else None,
            "from": dates[0] if dates else None,
            "to": dates[-1] if dates else None,
        }
        if n >= MIN_CALLS:
            lo, hi = wilson(hits, n)
            row["interval"] = [round(lo, 4), round(hi, 4)]
        rows.append(row)
    dates = sorted(c[2] for c in calls if len(c) > 2)
    return {
        "level": LEVEL,
        "method": "Wilson interval on the out-of-sample walk-forward calls, equal-width buckets",
        "min_calls": MIN_CALLS,
        "observations": len(calls),
        "from": dates[0] if dates else None,
        "to": dates[-1] if dates else None,
        "buckets": rows,
    }


def _window(row: dict, table: dict) -> str:
    start, end = row["from"] or table["from"], row["to"] or table["to"]
    return f"walk-forward calls from {start} to {end}" if start else "walk-forward calls"


def band_for(prob: float, table: dict) -> dict:
    """The bucket reading for one published probability, as data plus one sentence."""
    row = table["buckets"][bucket_index(prob)]
    out = {k: row[k] for k in ("bucket", "n", "observed_rate", "from", "to")}
    out["level"] = table["level"]
    if "interval" not in row:
        out["interval"] = None
        out["text"] = (
            f"bucket {row['bucket']}: too few calls to give an interval "
            f"({row['n']} calls, {table['min_calls']} needed)"
        )
        return out
    lo, hi = row["interval"]
    out["interval"] = row["interval"]
    out["text"] = (
        f"bucket {row['bucket']}: observed {row['observed_rate']:.0%} of {row['n']} calls, "
        f"{table['level']:.0%} interval {lo:.0%}-{hi:.0%}, {_window(row, table)}"
    )
    return out
