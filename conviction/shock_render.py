"""Plain-text rendering of a shock result, kept out of `shock` to stay under the file cap."""

from __future__ import annotations

from typing import Any


def render(result: dict[str, Any], top: int = 8) -> str:
    """The result as plain text for a terminal."""
    out = [f"shock on {result['dataset']}, cutoff {result['as_of']}", ""]
    for d in result["documents"]:
        out.append(
            f"{d['doc_id']} ({d['kind']}, {d['company'] or 'market'}): {d['status']}; "
            f"readable by agents: {'yes' if d['in_corpus'] else 'no'}; "
            f"claims quoting it: {d['cited_claims']}"
        )
        for f in d["findings"]:
            out.append(f"    {f['kind']}: {f['reason']}")
    tone = result["market_tone"]
    out += ["", f"market tone {tone['before']:+.4f} to {tone['after']:+.4f}"]
    for src in tone["entered"]:
        out.append(f"    + {src['doc_id']}: {src['quote'][:100]}")
    out += ["", f"{'company':8} {'before':>8} {'after':>8} {'delta':>9}  claims in / out"]
    for c in result["companies"][:top]:
        out.append(
            f"{c['company']:8} {c['before']:8.4f} {c['after']:8.4f} {c['delta']:+9.4f}  "
            f"{len(c['entered'])} / {len(c['left'])}"
        )
        for claim in c["entered"]:
            out.append(f"    + {claim['doc_id']}: {claim['quote'][:100]}")
        for claim in c["left"]:
            out.append(f"    - {claim['doc_id']}: {claim['quote'][:100]}")
        for sig in c["signals"]:
            out.append(f"    ~ {sig['doc_id']} ({sig['polarity']:+}): {sig['quote'][:100]}")
    out += ["", result["summary"]]
    return "\n".join(out)
