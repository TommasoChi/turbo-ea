"""Whether a change concerns the calculations of a card."""

from __future__ import annotations

import uuid

import pytest

from app.models.calculation import Calculation
from app.services.calculation_engine import Change, change_concerns_calculations, concerns
from tests.conftest import create_card, create_card_type


def calc(formula: str, target: str = "out", *, only_when_empty: bool = False) -> Calculation:
    return Calculation(
        formula=formula,
        target_field_key=target,
        only_when_empty=only_when_empty,
        target_type_key="Application",
    )


@pytest.mark.parametrize(
    ("calcs", "change", "expected"),
    [
        ([], Change(field=True, parent=True, relation_types=frozenset({"relA"})), False),
        ([calc("data.x")], Change(), False),
        ([calc("relations.relA")], Change(written_attributes=frozenset({"out"})), True),
        ([calc("relations.relA")], Change(written_attributes=frozenset({"other"})), False),
        ([calc("data.x")], Change(field=True), True),
        ([calc("relation_count.relA")], Change(field=True), False),
        ([calc("relations.relA", only_when_empty=True)], Change(field=True), True),
        ([calc("TODAY()")], Change(field=True), True),
        ([calc("ppm.capexBudget")], Change(field=True), False),
        ([calc("data.x")], Change(parent=True), True),
        ([calc("children_count")], Change(parent=True), True),
        ([calc("parent.name")], Change(parent=True), True),
        ([calc("hierarchy_level")], Change(level_move=True), True),
        ([calc("data.x")], Change(level_move=True), True),
        ([calc("relation_count.relA")], Change(parent=True), False),
        ([calc("relation_count.relA")], Change(level_move=True), False),
        ([calc("relations.relB")], Change(relation_types=frozenset({"relA"})), False),
        ([calc("relations.relA")], Change(relation_types=frozenset({"relA"})), True),
        ([calc("len(relations)")], Change(relation_types=frozenset({"relA"})), True),
        (
            [calc("data.x"), calc("relations.relA")],
            Change(relation_types=frozenset({"relA"})),
            True,
        ),
        ([calc("data.x")], Change(relation_types=frozenset({"relA"})), False),
        ([calc("data.x")], Change(field=False, parent=False), False),
        ([calc("len(relations)")], Change(), False),
        ([calc("hierarchy_level")], Change(field=True), False),
        ([calc("parent.name")], Change(field=True), False),
        ([calc("children_count")], Change(field=True), False),
        (
            [calc("data.x", "a"), calc("relations.relA", "out")],
            Change(written_attributes=frozenset({"out"})),
            True,
        ),
        (
            [calc("relations.relA", only_when_empty=True), calc("relation_count.relA")],
            Change(field=True),
            True,
        ),
        ([calc("TODAY()"), calc("relation_count.relA")], Change(field=True), True),
        ([calc("TODAY()")], Change(parent=True), True),
        ([calc("relations.relA", only_when_empty=True)], Change(level_move=True), True),
    ],
)
def test_concerns(calcs, change, expected):
    assert concerns(calcs, change) is expected


def test_a_formula_that_does_not_parse_reads_the_fields():
    assert concerns([calc("1 +")], Change(field=True)) is True


async def test_only_active_calculations_of_the_cards_type_count(db):
    await create_card_type(db, key="Application")
    await create_card_type(db, key="ITComponent")
    card = await create_card(db, card_type="Application", name="A")
    for target_type, active in (("Application", False), ("ITComponent", True)):
        db.add(
            Calculation(
                id=uuid.uuid4(),
                name="c",
                formula="data.x",
                target_type_key=target_type,
                target_field_key="out",
                is_active=active,
            )
        )
    await db.flush()
    assert await change_concerns_calculations(db, card, Change(field=True)) is False
    db.add(
        Calculation(
            id=uuid.uuid4(),
            name="live",
            formula="data.x",
            target_type_key="Application",
            target_field_key="out",
            is_active=True,
        )
    )
    await db.flush()
    assert await change_concerns_calculations(db, card, Change(field=True)) is True
