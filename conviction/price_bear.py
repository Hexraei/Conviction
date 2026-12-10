"""The bear may quote the desk's own committed price record, labelled as such.

A price fact is not a document: it has no passage in the corpus, so it is not screened or
counted as one. It is recomputed from the same price statistics the page already prints, and
each claim says it is the price record. Only facts that point against holding are quoted; a
name whose price record shows nothing against it keeps an empty bear side.
"""

from __future__ import annotations

DRAWDOWN_MIN = 0.10  # at least this far below the 120-day high
VOL_MIN = 0.45  # the same annualised volatility the risk agent flags

SOURCE_KIND = "price_record"


def _sentences(company: str, stats: dict, as_of: str) -> list[tuple[str, str]]:
    out = []
    dd = stats.get("drawdown_120") or 0.0
    if dd <= -DRAWDOWN_MIN:
        low = f"{company} closed {abs(dd):.1%} below its 120-day high on {as_of}."
        out.append(("drawdown_120", low))
    rel = stats.get("rel_strength_20") or 0.0
    if rel < 0:
        out.append(
            (
                "rel_strength_20",
                f"{company} trailed the NIFTY 50 by {abs(rel) * 100:.1f} percentage points "
                f"over the 20 trading days to {as_of}.",
            )
        )
    vol = stats.get("vol_60") or 0.0
    if vol >= VOL_MIN:
        out.append(
            (
                "vol_60",
                f"{company} realised {vol:.0%} annualised volatility "
                f"over the 60 trading days to {as_of}.",
            )
        )
    return out


def price_claims(company: str, stats: dict, as_of: str) -> list[dict]:
    """The bear's price-record claims for one name, in the shape the debate payload uses."""
    return [
        {
            "quote": text,
            "passage_id": f"PRICE-{company}#{metric}",
            "doc_id": f"PRICE-{company}",
            "topic": "price",
            "source_url": None,
            "reliability": None,
            "source_kind": SOURCE_KIND,
            "source": "Price record",
        }
        for metric, text in _sentences(company, stats, as_of)
    ]


def verify_price_claim(claim: dict, company: str, stats: dict, as_of: str) -> bool:
    """A price claim holds only if recomputing it from the statistics gives the same sentence."""
    return any(
        claim.get("passage_id") == f"PRICE-{company}#{m}" and claim.get("quote") == t
        for m, t in _sentences(company, stats, as_of)
    )


def add_to_bear(bear: dict, company: str, stats: dict, as_of: str) -> dict:
    """Append the price claims after any filing claims, never replacing evidence."""
    extra = price_claims(company, stats, as_of)
    if not extra:
        return bear
    have_filing = bool(bear.get("claims"))
    sentences = " ".join(c["quote"] for c in extra)
    text = (bear.get("text") or "") if have_filing else ""
    return dict(
        bear,
        claims=list(bear.get("claims") or []) + extra,
        text=(text + " Price record: " + sentences).strip()
        if have_filing
        else "Price record: " + sentences,
    )
