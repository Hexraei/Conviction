"""The model client: one OpenAI-compatible adapter, with keys, retries and fallbacks.

Kept apart from the prompts in `llm.py` so the transport can be tested and read on its
own. Two keys may be configured (CONVICTION_API_KEY, CONVICTION_API_KEY_2); they are
separate organisations, so they are separate daily budgets, and a 429 on one switches
to the other mid-run. Only the count of calls each key served is recorded, never a key.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-120b"
DEFAULT_MAX_TOKENS = 900  # gpt-oss spends thinking inside this budget
MAX_TOKENS_CEILING = 1800
DEFAULT_TEMPERATURE = 0.2


@dataclass
class ModelReply:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    provider: str = "chat-completions"


@dataclass
class CallRecord:
    role: str
    company: str
    ok: bool
    note: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    retries: int = 0

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "company": self.company,
            "ok": self.ok,
            "note": self.note,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "retries": self.retries,
        }


def settings() -> dict:
    """Read the provider settings from the environment, with the Groq defaults."""
    return {
        "api_key": os.environ.get("CONVICTION_API_KEY", "").strip(),
        "api_key_2": os.environ.get("CONVICTION_API_KEY_2", "").strip(),
        "base_url": (os.environ.get("CONVICTION_BASE_URL") or DEFAULT_BASE_URL).rstrip("/"),
        "model": os.environ.get("CONVICTION_MODEL") or DEFAULT_MODEL,
        "max_tokens": int(os.environ.get("CONVICTION_MAX_TOKENS") or DEFAULT_MAX_TOKENS),
        "temperature": float(os.environ.get("CONVICTION_TEMPERATURE") or DEFAULT_TEMPERATURE),
    }


def _budget_deadline() -> float | None:
    """The monotonic instant this provider must stop calling the model, or None."""
    raw = os.environ.get("CONVICTION_MODEL_SECONDS")
    try:
        return time.monotonic() + float(raw) if raw else None
    except ValueError:
        return None


def retry_after_seconds(headers: Any, default: float = 8.0) -> float:
    """How long to wait after a 429: honour retry-after when the provider sends it."""
    for key in ("retry-after", "Retry-After", "x-ratelimit-reset-requests"):
        raw = headers.get(key) if hasattr(headers, "get") else None
        if raw:
            try:
                return max(float(str(raw).strip().rstrip("s")), 1.0)
            except ValueError:
                return default
    return default


def _error_detail(exc, limit: int = 300) -> str:
    """The provider's own words about a failed call, trimmed to something readable."""
    try:
        raw = exc.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - a body we cannot read is not worth failing on
        return ""
    try:
        payload = json.loads(raw)
        error = payload.get("error", payload)
        message = error.get("message") if isinstance(error, dict) else None
        if message:
            return str(message)[:limit]
    except (json.JSONDecodeError, AttributeError):
        pass
    return raw.strip()[:limit]


def _looks_like_key_problem(code: int, detail: str) -> bool:
    """A refused key and a rate limit both arrive as 4xx; only one is worth retrying."""
    if code in (401, 403):
        return True
    lowered = (detail or "").lower()
    markers = (
        "api key",
        "api_key",
        "permission",
        "unauthenticated",
        "unauthorized",
        "credential",
        "not valid",
        "invalid key",
    )
    return code == 400 and any(m in lowered for m in markers)


class ChatProvider:
    """OpenAI-compatible chat completions, with backoff that honours retry-after.

    Two keys can be configured (CONVICTION_API_KEY, CONVICTION_API_KEY_2). They are
    separate organisations, so they are separate daily budgets: a 429 on one switches
    to the other and the run carries on instead of restarting. Only the count of calls
    each key served is ever recorded, never the key.
    """

    name = "chat-completions"

    def __init__(
        self,
        api_key: str = "",
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        timeout: int = 45,
        max_retries: int = 3,
        sleep=time.sleep,
    ):
        self.keys = [api_key] if api_key else []
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = DEFAULT_TEMPERATURE
        self.timeout = timeout
        self.max_retries = max_retries
        self._sleep = sleep
        # A hard wall-clock budget for the whole provider, from CONVICTION_MODEL_SECONDS.
        # The hosted "add an item and re-run" happens while a judge waits, so it may spend
        # only so long on the model: once the budget is gone every further call returns None
        # at once and the deterministic agents answer instead, so a request can never hang
        # on a provider that has stopped responding.
        self.deadline = _budget_deadline()
        self.key_index = 0
        self.served: dict[int, int] = {}  # key slot -> calls it answered, never the key
        self.last_error = ""
        self.last_empty = False
        self.retries = 0
        self.key_rejected = False
        # Every reply is cached on disk by content hash. A committed run is generated
        # once and then replayed, so the page can be rebuilt without spending quota,
        # and a batch of companies can be argued in one sitting without losing the
        # earlier ones. A prompt that has changed gets a new hash and a fresh call.
        self.cache_dir = os.environ.get("CONVICTION_CACHE_DIR", ".cache/llm") or None
        self.cache_hits = 0

    @classmethod
    def from_env(cls) -> ChatProvider:
        s = settings()
        provider = cls(
            api_key=s["api_key"],
            base_url=s["base_url"],
            model=s["model"],
            max_tokens=s["max_tokens"],
        )
        if s["api_key_2"]:
            provider.keys.append(s["api_key_2"])
        provider.temperature = s["temperature"]
        return provider

    def expired(self) -> bool:
        """True when the budget this provider was given is spent."""
        return self.deadline is not None and time.monotonic() >= self.deadline

    def remaining(self) -> float | None:
        """Seconds left in the budget, or None when no budget was set."""
        return None if self.deadline is None else max(0.0, self.deadline - time.monotonic())

    def _can_back_off(self, seconds: float) -> bool:
        """A retry is worth starting only when the budget can also pay for the call."""
        left = self.remaining()
        return left is None or left > seconds + 1.0

    def _call_timeout(self) -> int:
        """The socket timeout for one call: the budget left, never more than the default."""
        left = self.remaining()
        return self.timeout if left is None else max(1, min(self.timeout, int(left)))

    def available(self) -> bool:
        return bool(self.keys)

    def _rotate(self) -> bool:
        if self.key_index + 1 >= len(self.keys):
            return False
        self.key_index += 1
        return True

    def complete(self, system: str, user: str) -> ModelReply | None:
        """One completion, or None with `last_error` set.

        Two attempts at most: the second exists only for a reply that spent the whole
        budget thinking and returned nothing, which is a budget problem, not a
        provider problem.
        """
        # the cache is read before the key is checked: a judge with no key still sees
        # the committed run argued, replayed from stored replies, instead of a page that
        # silently drops to rules because the shell had no secret in it
        cached = self._cache_read(system, user)
        if cached is not None:
            self.cache_hits += 1
            return cached
        if not self.available():
            self.last_error = "no CONVICTION_API_KEY set"
            return None
        if self.expired():
            self.last_error = "the model budget for this request is spent"
            return None
        budget = self.max_tokens
        for _ in range(2):
            reply = self._attempt(system, user, budget)
            if reply is not None:
                self.served[self.key_index] = self.served.get(self.key_index, 0) + 1
                self._cache_write(system, user, reply)
                return reply
            if self.last_empty and budget < MAX_TOKENS_CEILING:
                budget = min(budget * 2, MAX_TOKENS_CEILING)
                self.last_empty = False
                continue
            return None
        return None

    def _cache_path(self, system: str, user: str) -> str | None:
        if not self.cache_dir:
            return None
        digest = hashlib.sha256(f"{self.model}\x00{system}\x00{user}".encode()).hexdigest()[:32]
        return os.path.join(self.cache_dir, digest + ".json")

    def _cache_read(self, system: str, user: str) -> ModelReply | None:
        path = self._cache_path(system, user)
        if not path or not os.path.exists(path):
            return None
        try:
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
            return ModelReply(
                text=payload["text"],
                tokens_in=payload.get("tokens_in", 0),
                tokens_out=payload.get("tokens_out", 0),
                provider="cache",
            )
        except (OSError, KeyError, json.JSONDecodeError):
            return None

    def _cache_write(self, system: str, user: str, reply: ModelReply) -> None:
        path = self._cache_path(system, user)
        if not path or not self.cache_dir:
            return
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        "text": reply.text,
                        "tokens_in": reply.tokens_in,
                        "tokens_out": reply.tokens_out,
                        "model": self.model,
                    },
                    fh,
                )
        except OSError:
            pass  # a cache we cannot write is a slow run, not a broken one

    def _attempt(self, system: str, user: str, max_tokens: int) -> ModelReply | None:
        """The request itself: rotate on a rate limit, back off when there is no key left."""
        body = json.dumps(
            {
                "model": self.model,
                "temperature": self.temperature,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            }
        ).encode()
        url = f"{self.base_url}/chat/completions"
        attempts = 0
        while attempts <= self.max_retries:
            if self.expired():
                self.last_error = "the model budget for this request is spent"
                return None
            attempts += 1
            request = urllib.request.Request(
                url,
                data=body,
                method="POST",
                headers={
                    "Authorization": f"Bearer {self.keys[self.key_index]}",
                    "Content-Type": "application/json",
                    "User-Agent": "conviction-desk/1.0",
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=self._call_timeout()) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                return self._read_payload(payload)
            except urllib.error.HTTPError as exc:
                detail = _error_detail(exc)
                self.last_error = f"HTTP {exc.code}{(': ' + detail) if detail else ''}"
                if _looks_like_key_problem(exc.code, detail):
                    self.key_rejected = True
                    self.last_error = "key refused: " + (detail or f"HTTP {exc.code}")
                    return None
                if exc.code in (429, 500, 502, 503, 504):
                    if self._rotate():
                        continue
                    if attempts <= self.max_retries and self._can_back_off(8.0 * attempts):
                        self.retries += 1
                        self._sleep(retry_after_seconds(exc.headers, default=8.0 * attempts))
                        continue
                return None
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                if attempts <= self.max_retries and self._can_back_off(2.0 * attempts):
                    self.retries += 1
                    self._sleep(2.0 * attempts)
                    continue
                return None
            except (KeyError, IndexError, json.JSONDecodeError) as exc:
                self.last_error = f"unreadable reply: {exc}"
                return None
        return None

    def _read_payload(self, payload: dict) -> ModelReply | None:
        """Take the answer out of a 200, and say so plainly when the budget ate it."""
        choice = (payload.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        usage = payload.get("usage") or {}
        text = (message.get("content") or "").strip()
        if not text:
            thinking = usage.get("completion_tokens_details", {}).get("reasoning_tokens", 0)
            self.last_empty = True
            self.last_error = (
                f"empty reply, finish_reason {choice.get('finish_reason')}, "
                f"{thinking} thinking tokens used the budget"
            )
            return None
        return ModelReply(
            text=text,
            tokens_in=usage.get("prompt_tokens", 0),
            tokens_out=usage.get("completion_tokens", 0),
        )


class FakeProvider:
    """A provider that returns canned replies, so the agent loop is testable offline."""

    name = "fake"

    def __init__(self, replies: list[str], tokens: tuple[int, int] = (100, 50)):
        self._replies = list(replies)
        self._tokens = tokens
        self.calls: list[dict] = []
        self.last_error = ""
        self.retries = 0
        self.served = {0: 0}
        self.keys = ["fake"]
        self.model = "fake-model"
        self.base_url = ""
        self.max_tokens = 0
        self.key_rejected = False
        self.cache_hits = 0

    def available(self) -> bool:
        return True

    def complete(self, system: str, user: str) -> ModelReply | None:
        self.calls.append({"system": system, "user": user})
        if not self._replies:
            self.last_error = "fake provider ran out of replies"
            return None
        return ModelReply(
            text=self._replies.pop(0),
            tokens_in=self._tokens[0],
            tokens_out=self._tokens[1],
            provider=self.name,
        )
