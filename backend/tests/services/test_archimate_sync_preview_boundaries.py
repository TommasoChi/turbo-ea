"""Attribute boundaries and review invalidation for selected relationships."""

from dataclasses import replace
from uuid import UUID

import pytest

from app.schemas.archimate_sync import SyncChoice
from app.services.archimate.sync_preview import build_review
from tests.services.test_archimate_sync_preview import CARD, relation_env


@pytest.mark.parametrize(
    "kind,value,valid",
    [
        ("number", 0, True),
        ("number", -2.5, True),
        ("number", True, False),
        ("number", "10", False),
        ("cost", 3, True),
        ("cost", False, False),
        ("percentage", 0, True),
        ("percentage", 100, True),
        ("percentage", -0.01, False),
        ("percentage", 100.01, False),
        ("boolean", True, True),
        ("boolean", False, True),
        ("boolean", 0, False),
        ("text", "a", True),
        ("text", 12, False),
        ("multiline_text", "a\nb", True),
        ("url", "https://example.test", True),
        ("url", "http://example.test", True),
        ("url", "mailto:a@example.test", True),
        ("url", "  https://example.test", True),
        ("url", "example.test", False),
        ("date", "2024-02-29", True),
        ("date", "2025-02-29", False),
        ("date", "2026-1-01", False),
        ("date", "20260101", False),
        ("single_select", "yes", True),
        ("single_select", "no", False),
        ("multiple_select", ["yes", "other"], True),
        ("multiple_select", ["yes", 1], False),
        ("multiple_select", "yes", False),
    ],
)
def test_selected_creation_validates_attributes_without_coercion(kind, value, valid):
    snapshot, facts = relation_env()
    facts = replace(
        facts, cost_read_ids=frozenset(facts.cards), cost_write_ids=frozenset(facts.cards)
    )
    facts.relation_types["uses"].attributes_schema = [
        {"key": "field", "type": kind, "options": ["yes", {"key": "other"}]}
    ]
    plan = build_review(
        snapshot,
        facts,
        [
            SyncChoice(
                subject_id="r",
                action="create_relation",
                relation_type_key="uses",
                attributes={"field": value},
            )
        ],
    )
    (operation,) = [row for row in plan.operations if row.selected]
    assert operation.blocked_reason == (None if valid else "invalid_attributes")
    assert bool(plan.relations) is valid
    if valid:
        assert plan.relations[0].attributes == {"field": value}


@pytest.mark.parametrize("value", [None, "", []])
@pytest.mark.parametrize("required", [True, False])
def test_empty_attribute_respects_required_flag(value, required):
    snapshot, facts = relation_env()
    facts.relation_types["uses"].attributes_schema = [
        {"key": "field", "type": "text", "required": required}
    ]
    plan = build_review(
        snapshot,
        facts,
        [
            SyncChoice(
                subject_id="r",
                action="create_relation",
                relation_type_key="uses",
                attributes={"field": value},
            )
        ],
    )
    (operation,) = [row for row in plan.operations if row.selected]
    assert operation.blocked_reason == ("invalid_attributes" if required else None)


@pytest.mark.parametrize(
    "field,value",
    [
        ("key", "other"),
        ("cardinality", "1:n"),
        ("archimate_type", "Association"),
        ("archimate_reversed", True),
        ("archimate_access", "Read"),
        ("source_type_key", "Application"),
        ("target_type_key", "Application"),
    ],
)
def test_selected_relationship_receipt_invalidates_when_mapping_changes(field, value):
    snapshot, facts = relation_env()
    from app.services.archimate.sync_exchange import SyncLink, parse_sync_snapshot, with_sync_link
    from app.services.archimate.sync_preview import RelationFact

    rid = UUID(int=444)
    snapshot = parse_sync_snapshot(
        with_sync_link(snapshot, "r", SyncLink("inventory", rid, "uses"))
    )
    facts.relations[rid] = RelationFact(rid, "uses", CARD, UUID(int=22), {}, {})
    choices = [SyncChoice(subject_id="r", action="detach_reference")]
    before = build_review(snapshot, facts, choices).review_fingerprint
    setattr(facts.relation_types["uses"], field, value)
    assert build_review(snapshot, facts, choices).review_fingerprint != before


@pytest.mark.parametrize("card_id", [CARD, UUID(int=22)])
@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "ARCHIVED"),
        ("subtype", "Changed"),
        ("type", "Changed"),
    ],
)
def test_relationship_receipt_tracks_both_endpoint_cards(card_id, field, value):
    snapshot, facts = relation_env()
    choices = [SyncChoice(subject_id="r", action="create_relation", relation_type_key="uses")]
    before = build_review(snapshot, facts, choices).review_fingerprint
    setattr(facts.cards[card_id], field, value)
    if field == "type":
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as error:
            build_review(snapshot, facts, choices)
        assert error.value.status_code == 422
        assert error.value.detail == "sync_invalid_operation"
    else:
        assert build_review(snapshot, facts, choices).review_fingerprint != before


@pytest.mark.parametrize("lifecycle", [{"active": "2099-01-01"}, {"endOfLife": "2020-01-01"}])
def test_detach_receipt_invalidates_when_linked_relation_lifecycle_changes(lifecycle):
    from app.services.archimate.sync_exchange import SyncLink, parse_sync_snapshot, with_sync_link
    from app.services.archimate.sync_preview import RelationFact

    snapshot, facts = relation_env()
    rid = UUID(int=444)
    snapshot = parse_sync_snapshot(
        with_sync_link(snapshot, "r", SyncLink("inventory", rid, "uses"))
    )
    facts.relations[rid] = RelationFact(rid, "uses", CARD, UUID(int=22), {}, {})
    choices = [SyncChoice(subject_id="r", action="detach_reference")]
    before = build_review(snapshot, facts, choices).review_fingerprint
    facts.relations[rid] = RelationFact(rid, "uses", CARD, UUID(int=22), {}, lifecycle)
    assert build_review(snapshot, facts, choices).review_fingerprint != before
