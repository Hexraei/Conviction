"""One finding: what the screen decided about a document, and why.

It lives in its own module so that the detectors, the clustering and the screen can
all produce one without importing each other in a circle.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Finding:
    kind: str  # prompt_injection | hidden_text | encoded_payload | lookalike_source |
    # planted_rumour | coordinated_hype | unverified_news
    doc_ids: list[str]
    severity: str  # high | medium | low
    action: str  # quarantined | passages_quarantined | blocked_as_evidence | sanitized | flagged
    reason: str
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "doc_ids": self.doc_ids,
            "severity": self.severity,
            "action": self.action,
            "reason": self.reason,
            "evidence": self.evidence,
        }
