"""Cost history key limits at both workspace import boundaries."""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card_type import CardType
from app.services.card_resolver import CardResolver, ResolveResult
from app.services.extensions.registry import extension_registry
from app.services.workspace_io import append_only, applier
from app.services.workspace_io.bundle import WorkspaceBundle
from app.services.workspace_io.entities import apply_entity_section
from app.services.workspace_io.sections import ENTITY_SECTIONS


async def test_history_refuses_one_overlong_key_without_truncating_or_losing_its_sibling():
    section = next(s for s in ENTITY_SECTIONS if s.sheet == "CardCostHistory")
    db = MagicMock(spec=AsyncSession)
    db.execute.return_value = MagicMock()
    resolver = MagicMock(spec=CardResolver)
    resolver.resolve.return_value = ResolveResult("resolved", uuid4())
    key = "x" * 64
    row = {"card_id__ref": "Migrate", "card_id__type": "Initiative", "fiscal_year": 2024}
    rows = [
        {**row, "id": str(uuid4()), "field_key": key + "y", "value": 20},
        {**row, "id": str(uuid4()), "field_key": key, "value": 10},
    ]
    bundle = WorkspaceBundle({}, {section.sheet: rows})
    result = applier.SectionResult(section.sheet)

    await apply_entity_section(db, section, bundle, result, resolver, {})

    assert (result.created, result.updated, result.conflict) == (1, 0, 1)
    assert len(result.errors) == 1
    assert "field_key" in result.errors[0] and "64" in result.errors[0]
    saved = db.add.call_args.args[0]
    assert (saved.field_key, saved.value) == (key, 10)


def _schema(key, kind="cost"):
    return [{"section": "Custom", "fields": [{"key": key, "type": kind, "label": "Custom"}]}]


@pytest.mark.parametrize(("append", "rejected"), [(False, "Existing"), (True, "Initiative")])
async def test_card_types_refuse_only_new_overlong_cost_keys(monkeypatch, append, rejected):
    key = "x" * 65
    current = CardType(key="Provider", label="Old", fields_schema=_schema(key))
    db = MagicMock(spec=AsyncSession)
    types = MagicMock()
    stored = CardType(key="Existing", label="Keep", fields_schema=_schema("budget"))
    types.all.return_value = [current, stored]
    db.scalars.side_effect = [types, []]
    monkeypatch.setattr(extension_registry, "refresh_from_db", AsyncMock())
    monkeypatch.setattr(applier.card_type_categories, "ensure_categories", AsyncMock())
    rows = [
        {"key": rejected, "label": "Bad", "fields_schema": _schema(key)},
        {"key": "Broken", "lifecycle_stages": [{"key": "!"}]},
        {"key": "Provider", "label": "Renamed", "fields_schema": _schema(key)},
        {"key": "Other", "label": "Valid", "fields_schema": _schema(key[:64])},
        {"key": "Plain", "label": "Text", "fields_schema": _schema(key, "text")},
        {"key": "Application", "label": "Items", "fields_schema": _schema(key)},
    ]
    result = applier.SectionResult("CardTypes")
    bundle = WorkspaceBundle({}, {"CardTypes": rows})
    timeline = {"type_rejected": False}
    with append_only.append_only_run(append) as ledger:
        await applier._apply_card_types(db, bundle, result, dry_run=True, timeline_state=timeline)
    assert (result.created, result.updated, result.failed) == (3, 1, 2)
    assert timeline["type_rejected"] is (rejected == "Initiative")
    assert len(result.errors) == 2
    assert "Broken" in result.errors[1] and "invalid lifecycle stages" in result.errors[1]
    assert rejected in result.errors[0] and "64" in result.errors[0]
    assert (stored.label, stored.fields_schema) == ("Keep", _schema("budget"))
    assert (current.label, current.fields_schema) == ("Renamed", _schema(key))
    assert {call.args[0].key for call in db.add.call_args_list} == {"Other", "Plain", "Application"}
    if ledger is not None:
        assert not ledger.created(append_only.CARD_TYPE, rejected)
        assert ledger.created(append_only.CARD_TYPE, "Other")
