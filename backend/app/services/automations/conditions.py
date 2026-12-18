"""Condition evaluation: pure stdlib over a wire-shaped subject.

The engine hands :func:`evaluate` the rule's root group and a
:class:`Subject`: the card as a plain dict, plus the tag ids, stakeholder
rows and relations it fetched, the ``changes`` of an update event, and
today's date. Nothing here touches the database, so the editor's live
summary can trust that a rule reads the same way here as on screen.

Reads are **null-safe**: a missing attribute is "empty", never an error, so
``is_empty`` is how a rule finds cards that lack a value and every other
operator is simply false on one. A field that vanished from the metamodel
is caught by ``model.validate_rule`` before a rule is run, not here.

:func:`fingerprint` hashes exactly the values the rows read. A scheduled
rule fires once per ``(rule, subject, fingerprint)``, so a rule whose input
changed (a moved EOL date) fires again while an unchanged one never does.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from . import model


@dataclass
class Subject:
    """Everything a condition may read about one card."""

    card: dict[str, Any]
    tags: list[str] = field(default_factory=list)
    #: rows of ``{"user_id", "role"}``
    stakeholders: list[dict[str, str]] = field(default_factory=list)
    #: rows of ``{"type", "source_id", "target_id"}``
    relations: list[dict[str, str]] = field(default_factory=list)
    #: ``{field: {"old": ..., "new": ...}}`` from a ``card.updated`` event
    changes: dict[str, dict[str, Any]] = field(default_factory=dict)
    today: date = field(default_factory=date.today)
    #: The card's resolved end-of-life entry: ``{status, source, eol_product,
    #: eol_cycle, eol_date, support_date, latest}``, or ``{}`` when nothing
    #: is recorded (see ``model.EOL_FIELDS``).
    eol: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Reading values
# ---------------------------------------------------------------------------


def current_phase(lifecycle: dict[str, Any] | None, today: date) -> str | None:
    """The phase whose start date is the latest one on or before ``today``,
    mirroring core's ``current_lifecycle_phase`` precedence."""
    if not lifecycle:
        return None
    best: tuple[date, int, str] | None = None
    for idx, phase in enumerate(model.LIFECYCLE_PHASES):
        raw = lifecycle.get(phase)
        d = _to_date(raw)
        if d is None or d > today:
            continue
        key = (d, idx, phase)
        if best is None or key >= best:
            best = key
    return best[2] if best else None


def _to_date(raw: Any) -> date | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw)
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _to_number(raw: Any) -> float | None:
    if raw is None or raw == "" or isinstance(raw, bool):
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def read_field(path: str, subject: Subject) -> Any:
    """The value a condition row reads for ``path``: a scalar, a list, or
    ``None`` for "empty". ``change.*`` paths return the ``{old, new}`` pair."""
    card = subject.card
    if card.get("type") == model.SURVEY_SUBJECT:
        # A survey subject is flat: every field is a key of its dict
        # (see ``model.SURVEY_FIELDS``).
        return card.get(path) if path in model.SURVEY_FIELDS else None
    if path in (
        "name",
        "description",
        "alias",
        "reference",
        "subtype",
        "parent_id",
        "approval_status",
    ):
        return card.get(path)
    if path == "data_quality":
        return _to_number(card.get("data_quality"))
    if path in ("created_at", "updated_at"):
        return _to_date(card.get(path))
    if path == "lifecycle.phase":
        return current_phase(card.get("lifecycle") or {}, subject.today)
    if path == "tags":
        return list(subject.tags)
    head, _, rest = path.partition(".")
    if head == "attributes":
        return (card.get("attributes") or {}).get(rest)
    if head == "lifecycle":
        return _to_date((card.get("lifecycle") or {}).get(rest))
    if head == "eol":
        entry = subject.eol or {}
        if rest == "linked":
            return entry.get("source") == "api" if entry else None
        if rest == "date":
            return _to_date(entry.get("eol_date"))
        if rest == "support_date":
            return _to_date(entry.get("support_date"))
        return entry.get(rest)
    if head == "stakeholders":
        return [s["user_id"] for s in subject.stakeholders if s.get("role") == rest]
    if head == "relations":
        cid = card.get("id")
        return [
            r["target_id"] if r.get("source_id") == cid else r["source_id"]
            for r in subject.relations
            if r.get("type") == rest
        ]
    if head == "change":
        return subject.changes.get(rest)
    return None


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------


def _empty(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return list(value)
    return [value]


def _match_text(op: str, value: Any, expected: Any) -> bool:
    v, e = _text(value).casefold(), _text(expected).casefold()
    if op == "is":
        return v == e
    if op == "is_not":
        return v != e
    if op == "contains":
        return e in v
    if op == "not_contains":
        return e not in v
    if op == "starts_with":
        return v.startswith(e)
    return False


def _match_number(op: str, value: Any, expected: Any) -> bool:
    v = _to_number(value)
    if v is None:
        return False
    if op == "between":
        lo, hi = (_to_number(x) for x in expected)
        return lo is not None and hi is not None and lo <= v <= hi
    e = _to_number(expected)
    if e is None:
        return False
    return {
        "eq": v == e,
        "ne": v != e,
        "gt": v > e,
        "gte": v >= e,
        "lt": v < e,
        "lte": v <= e,
    }.get(op, False)


def _match_date(op: str, value: Any, expected: Any, today: date) -> bool:
    v = _to_date(value)
    if v is None:
        return False
    if op in ("before", "after", "on"):
        e = _to_date(expected)
        if e is None:
            return False
        return {"before": v < e, "after": v > e, "on": v == e}[op]
    days = int(_to_number(expected) or 0)
    if op == "within_next_days":
        return today <= v <= today + timedelta(days=days)
    if op == "within_past_days":
        return today - timedelta(days=days) <= v <= today
    if op == "more_than_days_ago":
        return v < today - timedelta(days=days)
    if op == "more_than_days_ahead":
        return v > today + timedelta(days=days)
    return False


def _match_select(op: str, value: Any, expected: Any) -> bool:
    v = _text(value)
    if op == "is":
        return v == _text(expected)
    if op == "is_not":
        return v != _text(expected)
    if op == "is_one_of":
        return v in {_text(x) for x in _as_list(expected)}
    if op == "is_not_one_of":
        return v not in {_text(x) for x in _as_list(expected)}
    return False


def _match_set(op: str, value: Any, expected: Any) -> bool:
    have = {_text(x) for x in _as_list(value)}
    want = {_text(x) for x in _as_list(expected)}
    if op in ("contains_any", "has_any"):
        return bool(have & want) if want else bool(have)
    if op in ("contains_all", "has_all"):
        return want <= have
    if op in ("contains_none", "has_none"):
        return not (have & want) if want else not have
    return False


def _match_change(op: str, inner_type: str, pair: Any, expected: Any, today: date) -> bool:
    if not isinstance(pair, dict):
        return False
    old, new = pair.get("old"), pair.get("new")
    if op == "changed":
        return old != new
    if op == "changed_from":
        return old != new and _text(old) == _text(expected)
    if op == "changed_to":
        return old != new and _text(new) == _text(expected)
    if inner_type == "number":
        o, n, e = _to_number(old), _to_number(new), _to_number(expected)
        if n is None or e is None:
            return False
        if op == "increased_above":
            return n > e and (o is None or o < n)
        if op == "decreased_below":
            return n < e and (o is None or o > n)
        if op == "crossed_above":
            return n > e and (o is None or o <= e)
        if op == "crossed_below":
            return n < e and (o is None or o >= e)
    if inner_type == "phase":
        # ``changes["lifecycle"]`` carries the whole old/new dicts.
        old_phase = current_phase(old if isinstance(old, dict) else None, today)
        new_phase = current_phase(new if isinstance(new, dict) else None, today)
        if op == "entered_phase":
            return bool(new_phase == expected and old_phase != expected)
        if op == "left_phase":
            return bool(old_phase == expected and new_phase != expected)
    return False


def evaluate_row(row: dict, subject: Subject, mm: model.Metamodel) -> bool:
    path = row["field"]
    op = row["op"]
    expected = row.get("value")
    subject_type = subject.card.get("type", "")
    ftype = model.field_type(path, subject_type, mm)
    if ftype == "change":
        inner_path = path.partition(".")[2]
        inner_type = model.field_type(inner_path, subject_type, mm) or "text"
        # Attribute changes arrive as the whole old/new attributes dict.
        pair = read_field(path, subject)
        head, _, key = inner_path.partition(".")
        if pair is None and head == "attributes":
            whole = subject.changes.get("attributes")
            if isinstance(whole, dict):
                pair = {
                    "old": (whole.get("old") or {}).get(key),
                    "new": (whole.get("new") or {}).get(key),
                }
        if pair is None and inner_path == "lifecycle.phase":
            pair = subject.changes.get("lifecycle")
        return _match_change(op, inner_type, pair, expected, subject.today)

    value = read_field(path, subject)
    if op == "is_empty":
        return _empty(value)
    if op == "is_not_empty":
        return not _empty(value)
    if ftype == "text":
        return _match_text(op, value, expected)
    if ftype == "number":
        return _match_number(op, value, expected)
    if ftype == "boolean":
        if op == "is_true":
            return value is True
        if op == "is_false":
            return value is False
        return False
    if ftype == "date":
        return _match_date(op, value, expected, subject.today)
    if ftype in ("select", "phase", "card"):
        return _match_select(op, value, expected)
    if ftype in ("multiselect", "tags"):
        return _match_set(op, value, expected)
    if ftype == "stakeholder_role":
        holders = _as_list(value)
        if op == "has_anyone":
            return bool(holders)
        if op == "has_nobody":
            return not holders
        if op == "has_user":
            return _text(expected) in {_text(h) for h in holders}
        if op == "not_has_user":
            return _text(expected) not in {_text(h) for h in holders}
        return False
    if ftype == "relation":
        n = len(_as_list(value))
        if op == "has_any":
            return n > 0
        if op == "has_none":
            return n == 0
        e = int(_to_number(expected) or 0)
        return {"count_gte": n >= e, "count_lte": n <= e, "count_eq": n == e}.get(op, False)
    return False


def evaluate(group: dict, subject: Subject, mm: model.Metamodel) -> bool:
    """``True`` when the subject satisfies the group. An empty group is
    always true: a rule with no conditions applies to every subject."""
    members = group.get("members", []) or []
    if not members:
        return True
    mode = group.get("mode", "all")
    results = (
        evaluate(m, subject, mm) if "members" in m else evaluate_row(m, subject, mm)
        for m in members
    )
    return all(results) if mode == "all" else any(results)


# ---------------------------------------------------------------------------
# Fingerprint
# ---------------------------------------------------------------------------


def _rows(group: dict):
    for m in group.get("members", []) or []:
        if "members" in m:
            yield from _rows(m)
        else:
            yield m


def _jsonable(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (list, tuple, set)):
        return sorted(_jsonable(v) for v in value)
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in sorted(value.items())}
    return value


def fingerprint(group: dict, subject: Subject) -> str:
    """A stable hash of exactly the values the rows read on this subject.
    Relative-date operators fold today's date in only through their
    *outcome* bucket, never the date itself, so a nightly run does not
    re-fire merely because the calendar moved."""
    read: dict[str, Any] = {}
    for row in _rows(group):
        path = row["field"]
        read[path] = _jsonable(read_field(path, subject))
    blob = json.dumps(read, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:32]
