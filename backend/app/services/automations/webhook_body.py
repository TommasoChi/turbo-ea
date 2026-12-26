"""The body of a webhook call. Pure: no database, no session.

A receiver has no read scope, so both lists of fields are allowlists: no parent, no other end of a
relation, no person, and no cost or licence value.
"""

from __future__ import annotations

import json

from app.services.cost_field_filter import strip_change_keys

from . import episodes, model, webhook

_CARD_FIELDS = (
    "id",
    "type",
    "subtype",
    "name",
    "description",
    "reference",
    "alias",
    "status",
    "approval_status",
    "lifecycle",
    "attributes",
    "data_quality",
    "created_at",
    "updated_at",
)
_SURVEY_KEYS = ("id", *model.SURVEY_FIELDS)


def _encode(body: dict) -> bytes:
    return json.dumps(body, ensure_ascii=False).encode()


def build(
    *,
    trigger: str,
    rule: dict,
    fire_key: str,
    timestamp: str,
    subject: dict,
    survey: bool,
    changes: dict | None,
    drop: frozenset[str],
) -> bytes:
    """The JSON as sent. ``drop`` are the cost and licence keys; a body over the limit keeps only
    the subject's ``id`` and ``name``."""
    what = "survey" if survey else "card"
    shown = {k: subject.get(k) for k in (_SURVEY_KEYS if survey else _CARD_FIELDS)}
    if not survey:
        shown["attributes"] = {
            k: v for k, v in (shown["attributes"] or {}).items() if k not in drop
        }
    if changes is not None:
        kept = {k: v for k, v in changes.items() if k in _CARD_FIELDS}
        changes = (strip_change_keys({"changes": kept}, drop) or {})["changes"]
    body = {
        "rule": {"id": rule.get("id"), "name": rule.get("name")},
        "trigger": trigger,
        what: shown,
        "changes": changes,
        "fire_key": episodes.short_ref(fire_key),
        "timestamp": timestamp,
    }
    sent = _encode(body)
    if len(sent) <= webhook.MAX_BODY_BYTES:
        return sent
    short = {"id": subject.get("id"), "name": subject.get("name")}
    return _encode({**body, what: short, "changes": None})
