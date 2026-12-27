"""Bounds for persisted sort orders and client-side import correlation keys."""

from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.api.v1 import metamodel, stakeholder_roles
from app.api.v1.diagram_groups import GroupCreate, GroupUpdate
from app.api.v1.roles import RoleUpdate
from app.schemas.adr import ADRImportItem
from app.schemas.archimate_catalogue import (
    CatalogueCommand,
    EnterpriseObjectCreate,
    EnterpriseObjectPatch,
    ViewpointCreate,
    ViewpointPatch,
)
from app.schemas.card import CardBulkCreateItem, CardRefInput
from app.schemas.common import StakeholderBulkOperation
from app.schemas.eol_custom import EolCustomCycleCreate, EolCustomCycleUpdate
from app.schemas.principle import PrincipleImportItem
from app.schemas.relation import RelationBulkOperation
from app.schemas.risk import RiskImportItem
from app.schemas.stakeholder_role import StakeholderRoleCreate, StakeholderRoleUpdate
from app.services import principle_service, principles_catalogue_service
from app.services.adr_import_service import DecisionImportRow, chosen_rows

_MIN, _MAX = -(2**31), 2**31 - 1
_SAFE = 2**53 - 1
_OBJECT = {"key": "LocalItem", "name": "Local item"}
_VIEW = {**_OBJECT, "layer": "business"}


def _integer_schema(model, key):
    prop = model.model_json_schema(mode="validation")["properties"][key]
    return next(s for s in prop.get("anyOf", [prop]) if s["type"] == "integer")


@pytest.mark.parametrize(
    ("model", "fields", "default"),
    [
        (metamodel.ComplianceRegulationCreate, {"key": "rule", "label": "Rule"}, 0),
        (metamodel.ComplianceRegulationUpdate, {}, None),
        (EnterpriseObjectCreate, _OBJECT, None),
        (EnterpriseObjectPatch, {}, None),
        (EolCustomCycleCreate, {"cycle": "v1", "eol": False}, None),
        (EolCustomCycleUpdate, {}, None),
        (GroupCreate, {"name": "Group"}, None),
        (GroupUpdate, {}, None),
        (metamodel.PrincipleCreate, {"title": "Title"}, 0),
        (metamodel.PrincipleUpdate, {}, None),
        (metamodel.ResourceTypeCreate, {"kind": "url", "key": "wiki", "label": "Wiki"}, 0),
        (metamodel.ResourceTypeUpdate, {}, None),
        (RoleUpdate, {}, None),
        (StakeholderRoleUpdate, {}, None),
        (ViewpointCreate, _VIEW, None),
        (ViewpointPatch, {}, None),
    ],
)
def test_signed_sort_order(model, fields, default):
    omitted = model.model_validate(fields)
    assert omitted.sort_order == default
    assert "sort_order" not in omitted.model_fields_set
    for value in (_MIN, -1, 0, _MAX):
        assert model.model_validate({**fields, "sort_order": value}).sort_order == value

    for value in (_MIN - 1, _MAX + 1):
        payload = {**fields, "sort_order": value}
        if issubclass(model, CatalogueCommand):
            # Catalogue routes authorize and locate the target before surfacing errors.
            command = model.model_validate(payload)
            with pytest.raises(RequestValidationError) as deferred:
                command.validated_body()
            assert deferred.value.errors()[0]["loc"] == ("body", "sort_order")
        else:
            with pytest.raises(ValidationError) as error:
                model.model_validate(payload)
            assert error.value.errors()[0]["loc"] == ("sort_order",)
    if default is None and model is not StakeholderRoleUpdate:
        assert model.model_validate({**fields, "sort_order": None}).sort_order is None
    else:
        with pytest.raises(ValidationError):
            model.model_validate({**fields, "sort_order": None})
    schema = _integer_schema(model, "sort_order")
    assert (schema["minimum"], schema["maximum"], schema["format"]) == (_MIN, _MAX, "int32")


@pytest.mark.parametrize(
    ("model", "key", "fields"),
    [
        (ADRImportItem, "row_index", {}),
        (CardBulkCreateItem, "row_index", {"type": "Provider", "name": "Test"}),
        (CardRefInput, "row", {"column": "parent", "type": "Provider", "ref": "Test"}),
        (PrincipleImportItem, "row_index", {}),
        (RelationBulkOperation, "row_index", {"type": "uses", "source": {}, "target": {}}),
        (RiskImportItem, "row_index", {"title": "Risk"}),
        (StakeholderBulkOperation, "row_index", {"action": "remove", "stakeholder_id": "id"}),
    ],
)
def test_import_row_key_round_trips_as_a_javascript_number(model, key, fields):
    for value in (-_SAFE, -1, 0, _SAFE):
        assert getattr(model.model_validate({**fields, key: value}), key) == value
    for value in (-_SAFE - 1, _SAFE + 1):
        with pytest.raises(ValidationError) as error:
            model.model_validate({**fields, key: value})
        assert error.value.errors()[0]["loc"] == (key,)
    if model is StakeholderBulkOperation:
        assert model.model_validate(fields).row_index is None
        assert model.model_validate({**fields, key: None}).row_index is None
    schema = _integer_schema(model, key)
    assert (schema["minimum"], schema["maximum"], schema["format"]) == (-_SAFE, _SAFE, "int64")


@pytest.mark.parametrize("current, expected", [(None, 1), (-5, -4), (_MAX, _MAX)])
async def test_automatic_catalogue_orders(monkeypatch, current, expected):
    result = Mock()
    result.scalar_one_or_none.return_value = None
    result.scalar.return_value = current
    db = Mock(execute=AsyncMock(return_value=result), commit=AsyncMock(), refresh=AsyncMock())
    permissions = metamodel.PermissionService
    monkeypatch.setattr(permissions, "require_permission", AsyncMock())
    monkeypatch.setattr(permissions, "invalidate_srd_cache", Mock())
    monkeypatch.setattr(metamodel.audit_log, "record", AsyncMock())
    monkeypatch.setattr(stakeholder_roles, "lock_scoring_configuration", AsyncMock())
    monkeypatch.setattr(stakeholder_roles, "_ensure_type_exists", AsyncMock())
    monkeypatch.setattr(stakeholder_roles, "_audit_srd", AsyncMock())
    user = Mock()
    await metamodel.create_enterprise_object(
        EnterpriseObjectCreate.model_validate(_OBJECT), db, user, ()
    )
    await metamodel.create_viewpoint(ViewpointCreate.model_validate(_VIEW), db, user, ())
    role = StakeholderRoleCreate(key="reviewer", label="Reviewer", counts_for_quality=False)
    await stakeholder_roles.create_stakeholder_role("Provider", role, db, user)
    assert [call.args[0].sort_order for call in db.add.call_args_list] == [expected] * 3


@pytest.mark.parametrize("current, expected", [(2, [12, 22]), (_MAX - 11, [_MAX - 1, _MAX])])
async def test_automatic_principle_orders(monkeypatch, current, expected):
    result = Mock()
    result.scalar_one.return_value = current
    result.scalars.return_value.all.return_value = []
    result.all.return_value = []
    db = Mock(execute=AsyncMock(return_value=result), flush=AsyncMock(), commit=AsyncMock())
    rows = [principle_service.PrincipleImportRow(i, title) for i, title in enumerate(("A", "B"))]
    await principle_service.import_principle_rows(db, rows)
    catalogue = {"principles": [{"id": row.title, "title": row.title} for row in rows]}
    monkeypatch.setattr(principles_catalogue_service, "_load_catalogue", lambda: catalogue)
    await principles_catalogue_service.import_principles(db, ["A", "B"])
    assert [call.args[0].sort_order for call in db.add.call_args_list] == expected * 2


def test_adr_revision_rank_accepts_exact_large_text_and_rejects_unsafe_numbers():
    def item(revision):
        return ADRImportItem.model_validate(
            {"row_index": 1, "title": "ADR", "reference_number": "A", "revision_number": revision}
        )

    for value in (None, "", "not a number", -_SAFE, _SAFE):
        assert item(value).revision_number == value
    for value in (-_SAFE - 1, _SAFE + 1, "9" * 51):
        with pytest.raises(ValidationError):
            item(value)
    ranks = ["9" * 50, "9" * 49 + "8"]
    rows = [DecisionImportRow(**item(rank).model_dump()) for rank in ranks]
    assert rows[0].revision_number == ranks[0]
    assert chosen_rows(rows) == {0}
    schema = _integer_schema(ADRImportItem, "revision_number")
    assert (schema["minimum"], schema["maximum"], schema["format"]) == (-_SAFE, _SAFE, "int64")
