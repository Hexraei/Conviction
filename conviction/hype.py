"""Coordinated hype: several accounts saying the same thing at once, and a spike in
mentions. Both are reported, and only the cluster is blocked.

The two tests here are about wording and timing, not about whether the opinion is right.
Posts about different companies are never clustered together: shared filler ("chart looks
interesting") is not coordination, and a false positive here would throw away real
opinions.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime

from .adapter import Doc
from .config import MANIPULATION
from .corpus import tokenize
from .findings import Finding

STOPWORDS = {
    "the",
    "a",
    "an",
    "is",
    "are",
    "was",
    "were",
    "to",
    "of",
    "in",
    "on",
    "for",
    "and",
    "or",
    "it",
    "its",
    "this",
    "that",
    "with",
    "at",
    "as",
    "be",
    "by",
    "from",
    "has",
    "have",
    "had",
    "will",
    "would",
    "can",
    "could",
    "not",
    "but",
    "if",
    "so",
    "than",
    "then",
    "there",
    "their",
    "they",
    "we",
    "you",
    "i",
    "my",
    "me",
    "our",
    "us",
    "just",
    "now",
    "today",
    "anyone",
    "any",
    "looks",
    "look",
    "like",
    "more",
    "most",
    "very",
    "also",
    "about",
    "into",
    "up",
    "down",
    "out",
    "over",
    "after",
    "before",
    "again",
    "closely",
    "average",
    "nothing",
    "dramatic",
    "line",
}


def content_tokens(text: str) -> set[str]:
    """Wording that carries a claim, not filler and not the company code itself."""
    return {
        t
        for t in tokenize(text)
        if t not in STOPWORDS and len(t) > 2 and not re.fullmatch(r"a\d{2}", t)
    }


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def parse_ts(value: str) -> datetime | None:
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value[:19] if len(value) > 10 else value, fmt)
        except ValueError:
            continue
    return None


def detect_coordinated_hype(social: Sequence[Doc]) -> list[Finding]:
    """Near-identical wording, same name, several accounts, short window."""
    findings: list[Finding] = []
    tokens = {d.doc_id: content_tokens(d.text) for d in social}
    seen: set[str] = set()
    window = MANIPULATION["coordination_window_hours"]
    for i, a in enumerate(social):
        if a.doc_id in seen or not a.company or len(tokens[a.doc_id]) < 5:
            continue
        ta = parse_ts(a.date)
        cluster = [a.doc_id]
        accounts = {a.author or a.doc_id}
        for b in social[i + 1 :]:
            if b.company != a.company or len(tokens[b.doc_id]) < 5:
                continue
            tb = parse_ts(b.date)
            if ta and tb and abs((tb - ta).total_seconds()) > window * 3600:
                continue
            if jaccard(tokens[a.doc_id], tokens[b.doc_id]) >= MANIPULATION["similarity_threshold"]:
                cluster.append(b.doc_id)
                accounts.add(b.author or b.doc_id)
        if len(accounts) >= MANIPULATION["coordination_min_accounts"]:
            seen.update(cluster)
            findings.append(
                Finding(
                    kind="coordinated_hype",
                    doc_ids=sorted(cluster),
                    severity="high",
                    action="blocked_as_evidence",
                    reason=(
                        f"{len(accounts)} distinct accounts posted near-identical wording about "
                        f"{a.company} "
                        f"within {window}h; treated as one coordinated push, not {len(accounts)} "
                        f"opinions"
                    ),
                    evidence={
                        "accounts": sorted(accounts),
                        "similarity_threshold": MANIPULATION["similarity_threshold"],
                    },
                )
            )
    return findings


def mention_velocity(social: Sequence[Doc], company: str) -> tuple[int, int]:
    days: dict[str, int] = {}
    for d in social:
        if d.company != company:
            continue
        day = d.date[:10]
        days[day] = days.get(day, 0) + 1
    if not days:
        return 0, 0
    peak = max(days.values())
    baseline = sorted(days.values())[len(days) // 2]
    return peak, baseline


def velocity_findings(social: Sequence[Doc]) -> list[Finding]:
    """A mention-velocity spike for any company the social posts talk about."""
    findings: list[Finding] = []
    for company in {d.company for d in social if d.company}:
        peak, baseline = mention_velocity(social, company)
        if baseline and peak >= MANIPULATION["hype_velocity_multiple"] * baseline and peak >= 3:
            findings.append(
                Finding(
                    kind="coordinated_hype", severity="medium", action="flagged",
                    doc_ids=[d.doc_id for d in social if d.company == company][:5],
                    reason=f"mention velocity for {company} hit {peak} posts in a day "
                    f"against a baseline of {baseline}",
                    evidence={"company": company, "peak": peak, "baseline": baseline},
                )
            )
    return findings
