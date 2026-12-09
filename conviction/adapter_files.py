"""File helpers for the dataset adapter: error type, CSV/JSON readers, bundle resolution."""

from __future__ import annotations

import csv
import json
import os
from collections.abc import Iterable


class DatasetError(RuntimeError):
    """Raised when a bundle cannot be read. The message says what to fix."""


def _norm_row(row: dict[str, str]) -> dict[str, str]:
    return {
        str(k).strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in row.items()
    }


def _read_csv(path: str) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return [_norm_row(r) for r in csv.DictReader(fh)]


def _read_records(path: str) -> list[dict]:
    """Read .jsonl, or .json holding a list (or a dict with a list under a common key)."""
    if path.endswith(".jsonl"):
        out = []
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out
    with open(path, encoding="utf-8") as fh:
        payload = json.load(fh)
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("items", "records", "data", "documents", "results"):
            if isinstance(payload.get(key), list):
                return payload[key]
        return [payload]
    raise DatasetError(f"{path}: expected a list of records, found {type(payload).__name__}")


def _find(base: str, names: Iterable[str]) -> str | None:
    for name in names:
        path = os.path.join(base, name)
        if os.path.exists(path):
            return path
    return None


def _resolve_base(root: str) -> str:
    """Accept the bundle itself or a wrapper folder that contains data/."""
    if not os.path.isdir(root):
        raise DatasetError(
            f"dataset directory not found: {root}. Pass the folder that holds the bundle "
            f"(it should contain prices.csv or prices/, filings, news and social files)."
        )
    markers = (
        "prices.csv",
        "prices.json",
        "prices",
        "manifest.json",
        "companies.json",
        "filings.jsonl",
        "filings.json",
    )
    if any(os.path.exists(os.path.join(root, m)) for m in markers):
        return root
    for nested in ("data", "dataset", "bundle"):
        candidate = os.path.join(root, nested)
        if os.path.isdir(candidate) and any(
            os.path.exists(os.path.join(candidate, m)) for m in markers
        ):
            return candidate
    return root


def _safe_root(root: str) -> str:
    """Resolve a dataset path and refuse one that is not a directory.

    No request can influence this path: it comes from the command line or from
    `CONVICTION_DATASET`. So the job here is not to sanitise a stranger's string but
    to fail loudly on a wrong one. A path that is not a bundle fails at `validate()`
    with a message naming what it looked for, which is the useful error.
    """
    if not root or not root.strip():
        raise DatasetError("dataset path is empty")
    resolved = os.path.abspath(root)
    if not os.path.isdir(resolved):
        raise DatasetError(f"dataset directory not found: {resolved}")
    return resolved
