"""The token ledger and the declaration of what the desk may call.

The default engine is deterministic: no network, no API key, identical output on every
run, so judges can re-run it offline. The optional model path lives in `llm.py` and is
declared below; every sentence a model returns still has to pass the citation verifier
or it is dropped.
"""

from __future__ import annotations

DECLARATION = {
    "default_provider": "deterministic-local-engine (no network, no model call)",
    "optional_providers": {
        "groq": "openai/gpt-oss-120b, arguments only, needs CONVICTION_API_KEY (llm.py)",
    },
    "ai_coding_assistants": [
        "Claude Code (Anthropic) used by the team during the build",
        "Instinct agent (Anthropic Claude) used for scaffolding, review and docs",
    ],
}


class Provider:
    """The deterministic engine: no network, no key. It only estimates tokens for the ledger."""

    name = "deterministic"

    def estimate_tokens(self, text: str) -> int:
        return max(1, len(text) // 4)


class TokenLedger:
    """Keeps a run inside a declared token budget."""

    def __init__(self, budget: int):
        self.budget = budget
        self.spent = 0

    def can_spend(self, n: int) -> bool:
        return self.spent + n <= self.budget

    def spend(self, n: int) -> None:
        self.spent += n

    def to_dict(self) -> dict:
        return {
            "budget_tokens": self.budget,
            "spent_tokens": self.spent,
            "utilisation": round(self.spent / self.budget, 4) if self.budget else 0.0,
        }
