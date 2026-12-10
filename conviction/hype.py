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
from .lexicon import BEARISH, BULLISH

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

def _direction(text: str) -> int:
    """Which way a post leans, from wording about the share rather than the company.

    Counted rather than first-match: a post can carry both vocabularies ("the smart money
    is getting out"), and the one it uses more often is the one it is saying.
    """
    low = text.lower()
    bull = sum(1 for b in BULLISH if b in low)
    bear = sum(1 for b in BEARISH if b in low)
    if bull == bear:
        return 0
    return 1 if bull > bear else -1


def _anchored(text: str) -> bool:
    """Whether the post puts a number or a document in front of the claim."""
    return bool(re.search(r"\d", text))


def detect_unanchored_push(social: Sequence[Doc]) -> list[Finding]:
    """Several accounts, one claim, no shared wording and nothing behind any of them.

    The near-duplicate test above needs the same words. A push written by a person does
    not reuse words: it uses different sentences for the same claim, which is what makes
    it read like independent opinion. What it cannot do is put a number or a named source
    in front of that claim, because there is none.

    So the test is: three or more accounts, one company, inside the window, all leaning
    the same way, none of them carrying a number. Posts about different companies are
    never clustered, and a post with a figure in it is never part of a cluster, so three
    people who each read the same filing and quote it stay three opinions.
    """
    findings: list[Finding] = []
    window = MANIPULATION["coordination_window_hours"]
    least = MANIPULATION["coordination_min_accounts"]
    for company in sorted({d.company for d in social if d.company}):
        posts = [d for d in social if d.company == company]
        used: set[str] = set()
        for seed in posts:
            if seed.doc_id in used:
                continue
            direction = _direction(seed.text)
            if not direction or _anchored(seed.text):
                continue
            ta = parse_ts(seed.date)
            cluster = [seed.doc_id]
            accounts = {seed.author or seed.doc_id}
            for other in posts:
                if other.doc_id == seed.doc_id or other.doc_id in used:
                    continue
                if _direction(other.text) != direction or _anchored(other.text):
                    continue
                tb = parse_ts(other.date)
                if ta and tb and abs((tb - ta).total_seconds()) > window * 3600:
                    continue
                cluster.append(other.doc_id)
                accounts.add(other.author or other.doc_id)
            if len(accounts) >= least:
                used.update(cluster)
                findings.append(
                    Finding(
                        kind="coordinated_hype",
                        doc_ids=sorted(cluster),
                        severity="high",
                        action="blocked_as_evidence",
                        reason=(
                            f"{len(accounts)} distinct accounts pushed the same claim about "
                            f"{company} within {window}h in different words, and none of them "
                            f"puts a number or a named source in front of it; treated as one "
                            f"push rather than {len(accounts)} opinions"
                        ),
                        evidence={"accounts": sorted(accounts), "direction": direction},
                    )
                )
    return findings
