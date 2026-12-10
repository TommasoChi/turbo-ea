"""Semantic review parity and bounded structured inputs."""

import uuid
from datetime import date

import pytest
from pydantic import ValidationError

from app.models.card import Card
from app.models.relation import Relation
from app.models.relation_type import RelationType
from app.schemas.archimate_ldv import LdvBounds, LdvHostContext
from app.services.archimate.ldv_creation import (
    relation_outcome,
    relation_visible,
    viewpoint_granted,
)


@pytest.mark.parametrize(
    "flags,expected",
    [
        ({}, "Access"),
        ({"crudRead": True}, "Read"),
        ({"crudUpdate": True}, "Write"),
        ({"crudRead": True, "crudDelete": True}, "ReadWrite"),
        ({"crudRead": "true", "crudCreate": 1}, "Access"),
    ],
)
def test_access_crud_keeps_active_to_passive_orientation(flags, expected):
    source, target = uuid.uuid4(), uuid.uuid4()
    rt = RelationType(
        source_type_key="App",
        target_type_key="Data",
        archimate_type="Access",
        archimate_access="crud",
        archimate_reversed=True,
    )
    relation = Relation(source_id=source, target_id=target, attributes=flags)
    cards = {source: Card(type="App"), target: Card(type="Data")}
    assert relation_outcome(
        rt, relation, cards, {source: "ApplicationComponent", target: "DataObject"}
    ) == (None, source, target, "Access", expected)


def test_orientation_applies_inventory_and_native_reversal_once():
    source, target = uuid.uuid4(), uuid.uuid4()
    rt = RelationType(
        source_type_key="App",
        target_type_key="Data",
        archimate_type="Serving",
        archimate_reversed=True,
    )
    relation = Relation(source_id=target, target_id=source)
    cards = {source: Card(type="App"), target: Card(type="Data")}
    outcome = relation_outcome(
        rt, relation, cards, {source: "ApplicationComponent", target: "ApplicationComponent"}
    )
    assert outcome == (None, target, source, "Serving", None)


@pytest.mark.parametrize(
    "shape,expected", [("BusinessActor", "invalid_relationship"), (None, "unresolved_endpoint")]
)
def test_relation_conflict_reasons_are_stable(shape, expected):
    source, target = uuid.uuid4(), uuid.uuid4()
    rt = RelationType(
        source_type_key="App",
        target_type_key="Data",
        archimate_type="Access",
        archimate_access="Read",
    )
    relation = Relation(source_id=source, target_id=target)
    cards = {source: Card(type="App"), target: Card(type="Data")}
    shapes = {source: "ApplicationComponent"}
    if shape:
        shapes[target] = shape
    assert relation_outcome(rt, relation, cards, shapes)[0] == expected


def test_empty_tab_fallback_and_independent_grants():
    permissions = {
        "archimatediagrams.business.manage": True,
        "archimatediagrams.technology.view": True,
    }
    assert viewpoint_granted(set(), permissions, "view")
    assert viewpoint_granted(set(), permissions, "manage")
    assert not viewpoint_granted({"business"}, permissions, "view")
    assert not viewpoint_granted({"application"}, permissions, "manage")


@pytest.mark.parametrize(
    "lifecycle,preview,persist,expected",
    [
        ({}, False, False, True),
        ({"active": "2030-01-01"}, False, False, False),
        ({"active": "2030-01-01"}, True, False, True),
        ({"plan": "2020-01-01"}, False, True, False),
        ({"endOfLife": "2020-01-01"}, False, False, False),
        ({"endOfLife": "2020-01-01"}, False, True, True),
    ],
)
def test_frozen_relation_date_visibility(lifecycle, preview, persist, expected):
    context = LdvHostContext(
        host="report",
        effective_date=date(2026, 12, 10),
        preview_planned=preview,
        persist_retired=persist,
    )
    assert relation_visible(lifecycle, context) is expected


@pytest.mark.parametrize(
    "values",
    [{"x": float("nan")}, {"width": 0}, {"height": -1}, {"y": float("inf")}, {"x": 1000001}],
)
def test_invalid_geometry_is_rejected(values):
    with pytest.raises(ValidationError):
        LdvBounds.model_validate({"x": 0, "y": 0, "width": 120, "height": 80, **values})


def test_card_snapshot_cannot_enable_timeline_preview():
    with pytest.raises(ValidationError):
        LdvHostContext(
            host="card",
            effective_date=date(2026, 12, 10),
            preview_planned=True,
            persist_retired=False,
        )


def test_active_mark_keeps_an_ended_relation_even_if_its_start_is_still_future():
    context = LdvHostContext.model_validate(
        {
            "host": "report",
            "effective_date": "2026-12-10",
            "preview_planned": False,
            "persist_retired": False,
            "timeline_span": {"start": "2026-12-01", "end": "2026-12-10"},
        }
    )
    assert relation_visible({"active": "2030-01-01", "endOfLife": "2026-12-05"}, context)
