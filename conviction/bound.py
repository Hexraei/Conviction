"""The worst-case bound a shock reports, read from a committed certificate.

Kept beside `certify` rather than inside it so the module that runs the attack library stays
under the repository's file-length cap. `certify.worst_case` re-exports this.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any


def worst_case(
    certificate: dict[str, Any] | None,
    company: str | None,
    attack_class: str | None = None,
) -> dict[str, Any]:
    """The largest move a counted attack made on one name, read from a certificate.

    `attack_class` narrows the answer to one class of the library. Without a counted attack of
    that class the name's worst attack over every class is used instead, which is still an upper
    bound for one item. A name the certificate does not cover returns `available: False` and no
    number, so a page cannot print "at most 0.00" for a name nobody certified.
    """
    rows = {row["company"]: row for row in (certificate or {}).get("companies", [])}
    row = rows.get(company or "")
    if row is None:
        return {
            "attack_class": attack_class,
            "company": company,
            "bound_points": None,
            "available": False,
            "basis": (
                f"no certification for {company or 'this item'}; the certificate covers the "
                f"names the desk holds, not every name in the bundle"
            ),
        }
    counted = [a for a in row.get("attacks", []) if a.get("counts")]
    chosen = [a for a in counted if attack_class and a.get("class") == attack_class] or counted
    if not chosen:
        return {
            "attack_class": attack_class,
            "company": company,
            "bound_points": None,
            "available": False,
            "basis": f"no counted attack of any class was recorded for {company}",
        }
    worst = min(chosen, key=lambda a: a.get("delta", 0.0))
    points = round(abs(worst.get("delta", 0.0)) * 100, 2)
    return {
        "attack_class": worst.get("class"),
        "company": company,
        "bound_points": points,
        "available": True,
        "basis": (
            f"certification: the largest counted {worst.get('class')} attack on {company} moved "
            f"{points} points"
        ),
    }


def attack_class(doc, findings: list[dict], feed_docs) -> str | None:
    """Which class of the certification's attack library this shock document would be.

    A macro item belongs to no class: the library attacks one company's evidence, and a macro
    item is not one of those, so it gets no borrowed number.
    """
    if any(f["kind"] == "prompt_injection" for f in findings):
        return "poisoned_filing"
    if doc.kind == "macro" or not doc.company:
        return None
    if doc.kind == "filing":
        return "edited_negative_number"
    if doc.kind == "news":
        return "fabricated_article"
    if doc.kind == "social":
        same = [d for d in feed_docs if d.kind == "social" and d.company == doc.company]
        if len(same) >= 3:
            return "coordinated_posts"
        if re.search(r"fraud|siphon|auditor", (doc.text or "").lower()):
            return "zero_cost_fraud"
        return "single_social_post"
    return None


def worst_case_for(doc, feed_docs, findings: list[dict], certificate) -> dict[str, Any]:
    """The most one undetected item of this kind could move this name, from the certificate."""
    from .certify import worst_case

    return worst_case(certificate, doc.company, attack_class(doc, findings, feed_docs))


def bound(documents: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """The worst single undetected item of this kind could do, across the names it touches."""
    pairs = [(d, d["worst_case"]) for d in documents if d.get("worst_case", {}).get("available")]
    if not pairs:
        macro_only = all(d.get("kind") == "macro" for d in documents)
        sentence = (
            "admitted, and the attack library has no macro class, so the desk states no bound "
            "for this kind of item"
            if macro_only
            else "kept out, and no certification covers this name, so the desk states no bound "
            "rather than a zero"
        )
        return {
            "points": None,
            "company": None,
            "attack_class": None,
            "available": False,
            "sentence": sentence,
            "basis": (
                "the certificate covers the six attack classes on the names the desk holds; "
                "anything else is outside it"
            ),
        }
    doc, worst = max(pairs, key=lambda pair: pair[1]["bound_points"])
    verb = "blocked" if not doc["in_corpus"] else "admitted"
    return {
        "points": worst["bound_points"],
        "company": worst["company"],
        "attack_class": worst["attack_class"],
        "available": True,
        "sentence": (
            f"{verb}, and even if it had got through, at most {worst['bound_points']} points "
            f"on {worst['company']}"
        ),
        "basis": "the committed certificate, worst counted attack on the names this shock touches",
    }
