"""Type narrowing for values the caller knows are set."""

from __future__ import annotations


def not_none[T](value: T | None) -> T:
    """Return ``value``; replaces ``assert value is not None`` (Ruff S101)."""
    if value is None:
        raise RuntimeError("expected a value, got None")
    return value
