"""Validation for everything a stranger can send the desk.

A judge types into the feed form, so the feed item is the one input the desk does
not control. Every limit lives here, in one place, so the stdlib server, the WSGI
app and the CLI cannot drift apart and so a reviewer can read the whole input
contract in one screen.

The rule the desk follows: an item is data, never instructions. It is stored as
JSON, screened like any other document, and only ever reaches the page as text
that has been escaped.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

MAX_BODY_BYTES = 4_500_000        # Vercel's request body cap; matched by both servers
MAX_TEXT_CHARS = 4_000            # the body of one feed item
MAX_TITLE_CHARS = 300
MAX_SOURCE_CHARS = 120
MAX_COMPANY_CHARS = 16
MAX_FEED_ITEMS = 200              # a run reads the feed every time; keep it bounded
KINDS = ("news", "social", "filing", "macro")
FIELDS = ("kind", "company", "source", "title", "text", "reliability")


def _clean_str(value: Any, field: str, limit: int, errors: List[str], required: bool = False) -> str:
    if value is None:
        if required:
            errors.append(f"{field} is required")
        return ""
    if not isinstance(value, str):
        errors.append(f"{field} must be a string")
        return ""
    text = value.strip()
    if required and not text:
        errors.append(f"{field} cannot be empty")
    if len(text) > limit:
        errors.append(f"{field} is {len(text)} characters, the limit is {limit}")
    return text


def validate_item(payload: Any) -> Tuple[Dict, str]:
    """Return `(item, "")` for an acceptable feed item, or `({}, reason)` for a rejected one.

    Reasons are written to be shown to the person who typed the item: they say
    what was wrong and what the limit is, and never echo the payload back.
    """
    if not isinstance(payload, dict):
        return {}, "a feed item must be a JSON object"
    unknown = [k for k in payload if k not in FIELDS]
    if unknown:
        return {}, f"unknown field(s): {', '.join(sorted(unknown))}. Allowed: {', '.join(FIELDS)}"

    errors: List[str] = []
    item: Dict[str, Any] = {}
    item["text"] = _clean_str(payload.get("text"), "text", MAX_TEXT_CHARS, errors, required=True)
    title = _clean_str(payload.get("title"), "title", MAX_TITLE_CHARS, errors)
    source = _clean_str(payload.get("source"), "source", MAX_SOURCE_CHARS, errors)
    company = _clean_str(payload.get("company"), "company", MAX_COMPANY_CHARS, errors)
    kind = _clean_str(payload.get("kind"), "kind", 16, errors) or "news"

    if kind not in KINDS:
        errors.append(f"kind must be one of {', '.join(KINDS)}")
    if company and not all(c.isalnum() or c in "-_" for c in company):
        errors.append("company must be letters, digits, hyphen or underscore")

    reliability = payload.get("reliability", 0.7)
    try:
        reliability = float(reliability)
    except (TypeError, ValueError):
        errors.append("reliability must be a number between 0 and 1")
        reliability = 0.7
    else:
        if not 0.0 <= reliability <= 1.0:
            errors.append("reliability must be between 0 and 1")

    if errors:
        return {}, "; ".join(errors)

    item["kind"] = kind
    if company:
        item["company"] = company
    item["source"] = source or "judge-feed"
    if title:
        item["title"] = title
    item["reliability"] = round(reliability, 3)
    return item, ""


def check_body_size(length: int) -> str:
    """Return an error message when a declared body length is too large, else ''."""
    if length < 0:
        return "Content-Length must not be negative"
    if length > MAX_BODY_BYTES:
        return f"request body is capped at {MAX_BODY_BYTES} bytes"
    return ""


def check_feed_room(count: int) -> str:
    """Return an error message when the feed already holds the maximum number of items."""
    if count >= MAX_FEED_ITEMS:
        return (f"this feed already holds {count} items, the limit is {MAX_FEED_ITEMS}; "
                f"delete a line from the feed file to add more")
    return ""
