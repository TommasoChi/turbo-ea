"""Published input array limits match validation at the raw request boundary."""

import pytest
from pydantic import BaseModel, ValidationError

from app.api.v1.diagrams import DiagramGroupsUpdate, DiagramPublishRequest
from app.api.v1.metamodel import CardTypeCategoryOrder
from app.api.v1.servicenow import MappingCreate, MappingUpdate
from app.api.v1.surveys import ApplyBody
from app.api.v1.users import UserBulkDelete, UserBulkUpdate
from app.schemas.adr import ADRCreate, ADRUpdate
from app.schemas.bpm import ElementUpdate
from app.schemas.card import CardBulkUpdate
from app.schemas.common import BookmarkCreate, BookmarkUpdate, SavedReportCreate, SavedReportUpdate
from app.schemas.diagrams import DiagramCreate, DiagramUpdate
from app.schemas.eol_custom import EolCustomProductCreate
from app.schemas.metamodel_type import MetamodelTypeCreateRequest, MetamodelTypePatchRequest
from app.schemas.risk import RiskCardLinkRequest, RiskCreate
from app.schemas.turbolens import ComplianceFindingBulkDecisionUpdate, ComplianceFindingBulkDelete

_ID = "00000000-0000-4000-8000-000000000001"
_REQUIRED: dict[type[BaseModel], dict[str, object]] = {
    ADRCreate: {"title": "Decision"},
    BookmarkCreate: {"name": "View"},
    CardBulkUpdate: {"updates": {"description": "Revised"}},
    ComplianceFindingBulkDecisionUpdate: {"decision": "accepted"},
    DiagramCreate: {"name": "Landscape"},
    MappingCreate: {"connection_id": _ID, "card_type_key": "Provider", "snow_table": "company"},
    RiskCreate: {"title": "Risk"},
    SavedReportCreate: {"name": "Report", "report_type": "cost", "config": {}},
    UserBulkUpdate: {"updates": {"is_active": True}},
}


@pytest.mark.parametrize(
    ("model", "field", "limit", "item"),
    [
        (ADRCreate, "linked_card_ids", 500, _ID),
        (ADRUpdate, "linked_card_ids", 500, _ID),
        (ADRCreate, "related_decisions", 500, "ADR-1"),
        (ADRUpdate, "related_decisions", 500, "ADR-1"),
        (ApplyBody, "response_ids", 10_000, _ID),
        (BookmarkCreate, "columns", 1024, "name"),
        (BookmarkUpdate, "columns", 1024, "name"),
        (BookmarkCreate, "column_state", 1024, {"colId": "name"}),
        (BookmarkUpdate, "column_state", 1024, {"colId": "name"}),
        (BookmarkCreate, "shared_with", 500, {"user_id": _ID}),
        (BookmarkUpdate, "shared_with", 500, {"user_id": _ID}),
        (CardBulkUpdate, "ids", 10_000, _ID),
        (CardTypeCategoryOrder, "keys", 500, "Business"),
        (ComplianceFindingBulkDecisionUpdate, "ids", 10_000, _ID),
        (ComplianceFindingBulkDelete, "ids", 10_000, _ID),
        (DiagramCreate, "card_ids", 10_000, _ID),
        (DiagramUpdate, "card_ids", 10_000, _ID),
        (DiagramGroupsUpdate, "group_ids", 500, _ID),
        (DiagramPublishRequest, "allowed_email_domains", 200, "example.org"),
        (ElementUpdate, "organization_ids", 500, _ID),
        (MappingCreate, "field_mappings", 200, {"turbo_field": "name"}),
        (MappingUpdate, "field_mappings", 200, {"turbo_field": "name"}),
        (MetamodelTypeCreateRequest, "subtypes", 500, {"key": "Technical"}),
        (MetamodelTypePatchRequest, "subtypes", 500, {"key": "Technical"}),
        (RiskCreate, "card_ids", 500, _ID),
        (RiskCardLinkRequest, "card_ids", 500, _ID),
        (SavedReportCreate, "shared_with", 500, _ID),
        (SavedReportUpdate, "shared_with", 500, _ID),
        (UserBulkDelete, "ids", 10_000, _ID),
        (UserBulkUpdate, "ids", 10_000, _ID),
    ],
)
def test_request_array_limit(model, field, limit, item):
    base = _REQUIRED.get(model, {})
    accepted = model.model_validate({**base, field: [item] * limit})
    assert len(getattr(accepted, field)) == limit
    with pytest.raises(ValidationError) as error:
        model.model_validate({**base, field: [item] * (limit + 1)})
    (issue,) = error.value.errors()
    assert issue["loc"] == (field,)
    assert issue["type"] == "too_long"
    schema = model.model_json_schema(mode="validation")["properties"][field]
    array = next(entry for entry in schema.get("anyOf", [schema]) if entry["type"] == "array")
    assert array["maxItems"] == limit
    assert getattr(model.model_validate({**base, field: []}), field) == []
    if "anyOf" in schema:
        omitted = model.model_validate(base)
        assert field not in omitted.model_fields_set
        assert getattr(model.model_validate({**base, field: None}), field) is None


def test_cycle_limit_keeps_the_product_validation_error():
    cycles = [{"cycle": str(i), "eol": False} for i in range(201)]
    product = EolCustomProductCreate.model_validate({"title": "Test", "cycles": cycles[:200]})
    assert len(product.cycles) == 200
    with pytest.raises(ValidationError, match="at most 200 cycles per product"):
        EolCustomProductCreate.model_validate({"title": "Test", "cycles": cycles})
    assert EolCustomProductCreate.model_json_schema()["properties"]["cycles"]["maxItems"] == 200
