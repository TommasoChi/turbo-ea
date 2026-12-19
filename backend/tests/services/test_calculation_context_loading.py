"""The shared calculation context loads only what the formulas read (no N+1)."""

from __future__ import annotations

import uuid
from contextlib import contextmanager

from sqlalchemy import event

from app.models.calculation import Calculation
from app.services import calculation_engine
from app.services.calculation_engine import (
    build_shared_context,
    execute_calculation,
    preview_fill_for_card,
    run_calculations_for_card,
)
from app.services.calculation_needs import FormulaNeeds, formula_needs
from tests.conftest import (
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
)

ITC_ONLY = FormulaNeeds(relation_types=frozenset({"app_to_itc"}))
EVERYTHING = FormulaNeeds(
    all_relation_types=True,
    data=True,
    children=True,
    parent=True,
    hierarchy_level=True,
    ppm=True,
)


@contextmanager
def count_queries(db):
    """Statements sent on the test connection inside the block."""
    seen: list[str] = []
    conn = db.bind.sync_connection

    def _on(_c, _cur, statement, *_a):
        seen.append(statement)

    event.listen(conn, "before_cursor_execute", _on)
    try:
        yield seen
    finally:
        event.remove(conn, "before_cursor_execute", _on)


async def _landscape(db, *, itc=3, org=2):
    """An Application with a parent, a child, ``itc`` IT Components and ``org`` Organizations."""
    await create_card_type(db, key="Application", label="Application")
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_card_type(db, key="Organization", label="Organization")
    await create_relation_type(db, key="app_to_itc")
    await create_relation_type(
        db, key="app_to_org", source_type_key="Application", target_type_key="Organization"
    )
    parent = await create_card(db, name="Parent")
    card = await create_card(db, name="App", parent_id=parent.id)
    await create_card(db, name="Child", parent_id=card.id)
    for i in range(itc):
        other = await create_card(db, card_type="ITComponent", name=f"itc{i}")
        await create_relation(db, type_key="app_to_itc", source_id=card.id, target_id=other.id)
    for i in range(org):
        other = await create_card(db, card_type="Organization", name=f"org{i}")
        await create_relation(db, type_key="app_to_org", source_id=card.id, target_id=other.id)
    return card


def _ids(context, key):
    return [e["id"] for e in context["relations"][key]]


async def test_everything_is_loaded_without_needs(db):
    card = await _landscape(db)
    everything = await build_shared_context(db, card)
    assert await build_shared_context(db, card, needs=EVERYTHING) == everything
    assert len(everything["relations"]["app_to_itc"]) == 3
    assert len(everything["relations"]["app_to_org"]) == 2
    assert everything["parent"] is not None
    assert len(everything["children"]) == 1
    assert everything["hierarchy_level"] == 2


async def test_only_named_relation_types_are_read(db):
    card = await _landscape(db)
    ctx = await build_shared_context(db, card, needs=ITC_ONLY)
    assert len(ctx["relations"]["app_to_itc"]) == 3
    assert ctx["relation_count"]["app_to_itc"] == 3
    assert ctx["relations"]["app_to_org"] == []
    assert ctx["relation_count"]["app_to_org"] == 0
    assert ctx["children"] == []
    assert ctx["children_count"] == 0
    assert ctx["parent"] is None
    assert ctx["hierarchy_level"] == 1


async def test_related_cards_are_read_in_one_query(db):
    card = await _landscape(db, itc=40, org=0)
    with count_queries(db) as many:
        await build_shared_context(db, card, needs=ITC_ONLY)
    card2 = await create_card(db, name="Small")
    for i in range(2):
        other = await create_card(db, card_type="ITComponent", name=f"s{i}")
        await create_relation(db, type_key="app_to_itc", source_id=card2.id, target_id=other.id)
    with count_queries(db) as few:
        await build_shared_context(db, card2, needs=ITC_ONLY)
    assert len(many) == 3
    assert len(few) == 3
    assert not any("archimate_relation_mappings" in query for query in [*many, *few])


async def test_versioned_relation_metadata_does_not_change_context(db):
    from sqlalchemy import select

    from app.models.archimate_relation_mapping import ArchimateRelationMapping
    from app.models.relation_type import RelationType

    card = await _landscape(db)
    expected = await build_shared_context(db, card, needs=ITC_ONLY)
    types = list(await db.scalars(select(RelationType)))
    db.add_all(
        [
            ArchimateRelationMapping(
                relation_type_id=row.id,
                archimate_version=version,
                relationship="Association",
                inverse=True,
            )
            for row in types
            for version in ("3.2", "4.0")
        ]
    )
    await db.flush()
    with count_queries(db) as seen:
        actual = await build_shared_context(db, card, needs=ITC_ONLY)
    assert actual == expected
    assert len(seen) == 3
    assert not any("archimate_relation_mappings" in query for query in seen)


async def test_no_relation_type_named_reads_no_relation(db):
    card = await _landscape(db)
    with count_queries(db) as seen:
        ctx = await build_shared_context(db, card, needs=FormulaNeeds(data=True))
    assert len(seen) == 1
    assert not any("archimate_relation_mappings" in query for query in seen)
    assert not any("FROM relations" in s for s in seen)
    assert ctx["relations"] == {"app_to_itc": [], "app_to_org": []}
    assert ctx["relation_count"] == {"app_to_itc": 0, "app_to_org": 0}


async def test_children_parent_level_only_when_named(db):
    card = await _landscape(db)
    full = await build_shared_context(db, card)
    kids = await build_shared_context(db, card, needs=FormulaNeeds(children=True))
    assert kids["children"] == full["children"] and kids["children_count"] == 1
    assert kids["parent"] is None and kids["hierarchy_level"] == 1
    par = await build_shared_context(db, card, needs=FormulaNeeds(parent=True))
    assert par["parent"] == full["parent"] and par["parent"] is not None
    assert par["children"] == [] and par["hierarchy_level"] == 1
    lvl = await build_shared_context(db, card, needs=FormulaNeeds(hierarchy_level=True))
    assert lvl["hierarchy_level"] == full["hierarchy_level"] == 2
    assert lvl["children"] == [] and lvl["parent"] is None


async def test_inactive_and_out_of_effect_stay_out(db):
    card = await _landscape(db, itc=1, org=0)
    archived = await create_card(db, card_type="ITComponent", name="old", status="ARCHIVED")
    await create_relation(db, type_key="app_to_itc", source_id=card.id, target_id=archived.id)
    ended = await create_card(db, card_type="ITComponent", name="ended")
    await create_relation(
        db,
        type_key="app_to_itc",
        source_id=card.id,
        target_id=ended.id,
        lifecycle={"endOfLife": "2000-01-01"},
    )
    ctx = await build_shared_context(db, card, needs=ITC_ONLY)
    assert [e["name"] for e in ctx["relations"]["app_to_itc"]] == ["itc0"]
    assert ctx["relation_count"]["app_to_itc"] == 1


async def test_one_entry_per_relation_in_row_order(db):
    card = await _landscape(db, itc=2, org=0)
    await create_relation_type(db, key="app_to_itc2")
    await create_relation_type(
        db, key="app_to_app", source_type_key="Application", target_type_key="Application"
    )
    for _ in range(2):
        other = await create_card(db, card_type="ITComponent", name="shared")
        for key in ("app_to_itc", "app_to_itc2"):
            await create_relation(db, type_key=key, source_id=card.id, target_id=other.id)
    await create_relation(db, type_key="app_to_app", source_id=card.id, target_id=card.id)
    everything = await build_shared_context(db, card)
    named = FormulaNeeds(relation_types=frozenset({"app_to_itc", "app_to_itc2", "app_to_app"}))
    got = await build_shared_context(db, card, needs=named)
    assert got["relations"] == everything["relations"]
    assert got["relation_count"] == everything["relation_count"]
    assert len(everything["relations"]["app_to_itc"]) == 4
    assert _ids(everything, "app_to_app") == [str(card.id)]


async def test_related_cards_in_chunks(db, monkeypatch):
    card = await _landscape(db, itc=5, org=0)
    monkeypatch.setattr(calculation_engine, "_RELATED_CHUNK", 2)
    with count_queries(db) as seen:
        ctx = await build_shared_context(db, card, needs=ITC_ONLY)
    assert len(ctx["relations"]["app_to_itc"]) == 5
    assert len([s for s in seen if "FROM cards" in s]) == 3


async def test_related_chunk_size():
    assert calculation_engine._RELATED_CHUNK == 10_000


async def test_run_passes_the_needs_of_its_calculations(db):
    card = await _landscape(db)
    card.attributes = {"x": 1}
    for name, formula, target in (
        ("n", "relation_count.app_to_itc", "count"),
        ("d", "data.x", "copy"),
    ):
        db.add(
            Calculation(
                id=uuid.uuid4(),
                name=name,
                formula=formula,
                target_type_key="Application",
                target_field_key=target,
                is_active=True,
            )
        )
    await db.flush()
    with count_queries(db) as seen:
        results = await run_calculations_for_card(db, card)
    assert [r["success"] for r in results] == [True, True]
    assert not any("cards.parent_id =" in s for s in seen)
    assert card.attributes["count"] == 3


async def test_safety_net_loads_every_type(db):
    card = await _landscape(db)
    ctx = await build_shared_context(db, card, needs=formula_needs("len(relations)"))
    assert len(ctx["relations"]["app_to_itc"]) == 3
    assert len(ctx["relations"]["app_to_org"]) == 2


async def test_test_endpoint_context_uses_the_formula(db):
    card = await _landscape(db)
    card.attributes = {"x": 1}
    calc = Calculation(
        id=uuid.uuid4(),
        name="c",
        formula="data.x",
        target_type_key="Application",
        target_field_key="y",
    )
    with count_queries(db) as seen:
        assert await execute_calculation(db, calc, card) == (True, None)
    # apply_calculation then writes the card, so only the context statements are counted.
    assert len([s for s in seen if "FROM relation_types" in s]) == 1
    assert not any("archimate_relation_mappings" in query for query in seen)
    assert not any("FROM relations" in s for s in seen)
    assert not any("cards.parent_id =" in s for s in seen)


async def test_preview_fill_context_uses_the_formula(db):
    card = await _landscape(db)
    card.attributes = {"x": 1}
    calc = Calculation(
        id=uuid.uuid4(),
        name="c",
        formula="data.x",
        target_type_key="Application",
        target_field_key="y",
        only_when_empty=True,
    )
    with count_queries(db) as seen:
        outcome = await preview_fill_for_card(db, calc, card)
    assert outcome.reason != "error"
    assert not any("FROM relations" in s for s in seen)
    assert not any("cards.parent_id =" in s for s in seen)


async def test_one_card_reached_twice_is_read_once(db, monkeypatch):
    card = await _landscape(db, itc=0, org=0)
    await create_relation_type(db, key="app_to_itc2")
    other = await create_card(db, card_type="ITComponent", name="shared")
    for key in ("app_to_itc", "app_to_itc2"):
        await create_relation(db, type_key=key, source_id=card.id, target_id=other.id)
    monkeypatch.setattr(calculation_engine, "_RELATED_CHUNK", 1)
    needs = FormulaNeeds(relation_types=frozenset({"app_to_itc", "app_to_itc2"}))
    with count_queries(db) as seen:
        ctx = await build_shared_context(db, card, needs=needs)
    assert len([s for s in seen if "FROM cards" in s]) == 1
    assert len(ctx["relations"]["app_to_itc"]) == len(ctx["relations"]["app_to_itc2"]) == 1


async def test_a_stored_formula_the_parser_overflows_on_fails_without_breaking_the_save(db):
    await create_card_type(db, key="Application", label="Application")
    calc = Calculation(
        name="Deep",
        target_type_key="Application",
        target_field_key="costBudget",
        formula="-" * 100000 + "1",
        is_active=True,
    )
    db.add(calc)
    await db.flush()
    card = await create_card(db, card_type="Application", attributes={})
    [result] = await run_calculations_for_card(db, card)
    assert result["success"] is False
    assert result["error"]
    assert calc.last_error == result["error"]
