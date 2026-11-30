"""Pydantic schemas for the calculations Test endpoint."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


class FillOutcome(BaseModel):
    would_write: bool
    reason: Literal["field_set", "invalid_option", "empty_result", "error"] | None = None
    value: Any = None
    error: str | None = None


class TestResult(BaseModel):
    __test__ = False  # not a pytest class

    success: bool
    error: str | None = None
    computed_value: Any = None
    card_name: str
    fill_outcome: FillOutcome | None = None
