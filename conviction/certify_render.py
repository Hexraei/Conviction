"""Plain-text rendering of a certification result."""

from __future__ import annotations

from typing import Any


def render(result: dict[str, Any]) -> str:
    out = [
        f"certification on {result['dataset']}, cutoff {result['as_of']}",
        "",
        f"{'company':8} {'honest':>8} {'certified':>10} {'fragility':>10}  worst attack",
    ]
    for r in result["companies"]:
        out.append(
            f"{r['company']:8} {r['honest']:8.4f} {r['certified']:10.4f} {r['fragility']:10.4f}  "
            f"{r['worst_attack'] or 'none'}"
        )
        for a in r["attacks"]:
            verdict = (
                f"{a['probability']:.4f} ({a['delta']:+.4f})"
                if a["counts"]
                else "does not count: " + a["reasons"][0][:60]
            )
            out.append(f"    {a['class']:24} cost {a['cost']:8} {verdict}")
    if result["fragility_range"]:
        lo, hi = result["fragility_range"]
        out += ["", f"fragility across {len(result['companies'])} names: {lo:.4f} to {hi:.4f}"]
    out += ["", "weights, sized on the certified number:"]
    out += [
        f"    {h['company']:6} {h['weight'] * 100:5.1f}%  honest {h['honest_probability']:.4f}  "
        f"certified {h['certified_probability']:.4f}{'  (floored)' if h['floored'] else ''}"
        for h in result["book"]["holdings"]
    ]
    return "\n".join(out)
