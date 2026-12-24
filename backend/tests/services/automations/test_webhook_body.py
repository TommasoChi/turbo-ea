"""The body of a webhook call: an allowlist of fields, no cost, no licence, no other card."""

from __future__ import annotations

import json

from app.services.automations import episodes, webhook, webhook_body
from app.services.card_costs import DERIVED_KEY
from app.services.cost_event_redaction import LICENSE_KEYS
from app.services.cost_field_filter import COST_ITEMS_KEY

RULE = {"id": "r-1", "name": "Tell procurement"}
FIRE_KEY = "r-1:card-1:episode"
DROP = frozenset({"costTotalAnnual", DERIVED_KEY, COST_ITEMS_KEY}) | LICENSE_KEYS
LICENSE_KEY = sorted(LICENSE_KEYS)[0]

CARD = {
    "id": "card-1",
    "type": "Application",
    "subtype": None,
    "name": "Billing",
    "description": "Invoices",
    "reference": "APP-1",
    "alias": None,
    "status": "ACTIVE",
    "approval_status": "DRAFT",
    "lifecycle": {"active": "2026-01-01"},
    "attributes": {
        "notes": "kept",
        "costTotalAnnual": 424242,
        COST_ITEMS_KEY: [{"amount": 535353}],
        LICENSE_KEY: 646464,
    },
    "data_quality": 80.0,
    "created_at": "2026-11-02T09:00:00+00:00",
    "updated_at": "2026-12-23T10:15:00+00:00",
    "parent_id": "parent-id-999",
    "parent_label": "The Parent Name",
    "lifecycle_maintained": None,
}


def _body(**changes) -> dict:
    args = {
        "trigger": "card.updated",
        "rule": RULE,
        "fire_key": FIRE_KEY,
        "timestamp": "2026-12-23T10:15:00+00:00",
        "subject": CARD,
        "survey": False,
        "changes": None,
        "drop": DROP,
        **changes,
    }
    return json.loads(webhook_body.build(**args))


def test_the_body_carries_no_cost_and_names_no_other_card():
    changes = {
        "costTotalAnnual": {"old": 111111, "new": 222222},
        "attributes": {
            "old": {"notes": "a", "costTotalAnnual": 111111, LICENSE_KEY: 777777},
            "new": {"notes": "b", "costTotalAnnual": 222222, LICENSE_KEY: 888888},
        },
        "parent_id": {"old": "parent-id-111", "new": "parent-id-999"},
        COST_ITEMS_KEY: {"old": [], "new": [{"amount": 333333}]},
        LICENSE_KEY: {"old": 1, "new": 999999},
        "name": {"old": "Old Billing", "new": "Billing"},
    }
    body = _body(changes=changes)
    text = json.dumps(body)
    for leak in (
        "424242",
        "535353",
        "646464",
        "111111",
        "222222",
        "333333",
        "777777",
        "888888",
        "999999",
        "parent-id",
        "The Parent Name",
        "costTotalAnnual",
        COST_ITEMS_KEY,
        LICENSE_KEY,
    ):
        assert leak not in text, leak
    assert body["changes"] == {
        "name": {"old": "Old Billing", "new": "Billing"},
        "attributes": {"old": {"notes": "a"}, "new": {"notes": "b"}},
    }
    assert body["card"]["attributes"] == {"notes": "kept"}


def test_the_body_has_the_agreed_keys():
    body = _body()
    assert set(body) == {"rule", "trigger", "card", "changes", "fire_key", "timestamp"}
    assert set(body["card"]) == {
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
    }
    assert body["rule"] == RULE
    assert (body["trigger"], body["changes"]) == ("card.updated", None)
    assert body["timestamp"] == "2026-12-23T10:15:00+00:00"
    assert body["fire_key"] == episodes.short_ref(FIRE_KEY)
    assert "card-1" not in body["fire_key"]

    survey = {
        "id": "s-1",
        "type": "__surveys__",
        "name": "Q4",
        "target_type": "Application",
        "sent_days_ago": 3,
        "requests": 4,
        "answered": 1,
        "pending": 3,
        "completion": 25,
        "people": 2,
    }
    about = _body(subject=survey, survey=True, trigger="schedule")
    assert set(about) == {"rule", "trigger", "survey", "changes", "fire_key", "timestamp"}
    assert about["survey"] == {k: v for k, v in survey.items() if k != "type"}


def test_a_large_body_keeps_only_id_and_name():
    huge = {**CARD, "description": "x" * webhook.MAX_BODY_BYTES}
    changes = {"name": {"old": "a", "new": "b"}}
    body = _body(subject=huge, changes=changes)
    assert body["card"] == {"id": "card-1", "name": "Billing"}
    assert body["changes"] is None


def test_a_body_of_exactly_the_limit_is_kept_whole():
    empty = len(
        webhook_body.build(
            trigger="schedule",
            rule=RULE,
            fire_key=FIRE_KEY,
            timestamp="t",
            subject={**CARD, "description": ""},
            survey=False,
            changes=None,
            drop=DROP,
        )
    )
    room = webhook.MAX_BODY_BYTES - empty
    body = _body(subject={**CARD, "description": "x" * room}, trigger="schedule", timestamp="t")
    assert "description" in body["card"]
    over = _body(
        subject={**CARD, "description": "x" * (room + 1)}, trigger="schedule", timestamp="t"
    )
    assert set(over["card"]) == {"id", "name"}
