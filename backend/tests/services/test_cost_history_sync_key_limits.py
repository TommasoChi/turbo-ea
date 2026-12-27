"""Cost history writes preserve rows with legacy field keys."""

from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException, Request

from app.api.v1 import metamodel
from app.models.card import Card
from app.models.card_type import CardType
from app.services import cost_history


@pytest.mark.parametrize("with_legacy", [False, True])
async def test_sync_preserves_boundary_key_without_truncation(monkeypatch, caplog, with_legacy):
    valid = "k" * 64
    legacy = valid + "x"
    fields = _schema(valid)
    if with_legacy:
        fields.extend(_schema(legacy))
    card_type = CardType(fields_schema=fields)
    card = Card(id=uuid4(), type="Custom", attributes={valid: 23, legacy: 37})
    db = Mock(execute=AsyncMock(), flush=AsyncMock())
    db.execute.side_effect = [
        Mock(scalar_one_or_none=Mock(return_value=value)) for value in (card_type, None, None)
    ]
    monkeypatch.setattr(cost_history, "get_fiscal_year_start", AsyncMock(return_value=1))

    await cost_history.sync_current_fy_history(db, card)

    db.add.assert_called_once()
    row = db.add.call_args.args[0]
    assert (row.field_key, row.value) == (valid, 23)
    assert db.execute.await_count == 2
    warning = "Skipping cost history for field keys longer than 64 characters"
    assert caplog.messages == ([warning] if with_legacy else [])


def _schema(key, kind="cost"):
    return [{"fields": [{"key": key, "type": kind}]}]


@pytest.mark.parametrize("old", [None, _schema("a" * 65, "text"), _schema("b" * 65)])
async def test_reject_new_long_cost_keys_before_saving_type(monkeypatch, old):
    fields = _schema("a" * 65)
    http = Request({"type": "http", "query_string": b""})
    db = AsyncMock()
    result = db.execute.return_value = Mock()
    result.scalar.return_value = 0
    result.scalar_one_or_none.return_value = (
        CardType(key="Custom", label="Custom", fields_schema=old) if old else None
    )
    monkeypatch.setattr(metamodel.PermissionService, "require_permission", AsyncMock())
    monkeypatch.setattr(metamodel, "reauthorize_after_lock", AsyncMock())
    monkeypatch.setattr(metamodel, "load_element_mappings", AsyncMock(return_value={}))
    monkeypatch.setattr(metamodel.mapping_profiles, "prepare_elements", AsyncMock())
    monkeypatch.setattr(metamodel.extension_registry, "refresh_from_db", AsyncMock())

    with pytest.raises(HTTPException) as exc:
        if old is None:
            create = metamodel.MetamodelTypeCreateRequest.model_validate(
                {"key": "Custom", "label": "Custom", "fields_schema": fields}
            )
            await metamodel.create_type(http, create, db, Mock())
        else:
            patch = metamodel.MetamodelTypePatchRequest.model_validate({"fields_schema": fields})
            await metamodel.update_type("Custom", http, patch, db, Mock())

    assert exc.value.status_code == 422
    assert exc.value.detail == "Cost field keys must be at most 64 characters"
    db.commit.assert_not_awaited()


def test_allow_boundary_non_cost_and_existing_long_keys():
    key = "a" * 65
    metamodel._guard_cost_fields("Custom", None, _schema("é" * 64))
    metamodel._guard_cost_fields("Custom", None, _schema(key, "text"))
    metamodel._guard_cost_fields("Custom", _schema(key), _schema(key))
    metamodel._guard_cost_fields("Application", None, _schema(key))
