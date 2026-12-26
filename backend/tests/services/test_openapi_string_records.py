"""Input string boundaries for records and their dates."""

from datetime import date, datetime, timedelta

import pytest
from pydantic import TypeAdapter, ValidationError

from app.api.v1.metamodel import CardTypeCategoryOrder
from app.api.v1.ppm_field_settings import PreviewRequest
from app.schemas import adr, ppm, relation, risk
from app.schemas.bpm import ProcessAssessmentCreate
from app.schemas.common import TodoCreate, TodoUpdate
from app.schemas.cost_items import CostItemWrite
from app.schemas.date_input import DateTimeInput
from app.schemas.metamodel_type import NativeRelation
from app.schemas.risk_mitigation_task import MitigationTaskCreate, MitigationTaskUpdate
from app.schemas.survey_yearly_items import CostSetOp

_ID = "00000000-0000-4000-8000-000000000001"
_LONG_DATE = "2024-02-29T00:00:00.".ljust(64, "0")
_COST = {"budget_line_id": _ID, "category": "capex", "description": "Fee"}
_INVOICE = {"cost_item_id": _ID, "invoice_id": "INV-1", "amount": "4.00"}
_SET_COST = {"op": "set", "year": 2024, "amount": 1, "key": "license"}
_SCORES = {
    "overall_score": 1,
    "efficiency": 1,
    "effectiveness": 1,
    "compliance": 1,
    "automation": 1,
}


def _property(model, field):
    prop = model.model_json_schema(mode="validation")["properties"][field]
    return next(s for s in prop.get("anyOf", [prop]) if s.get("type") != "null")


@pytest.mark.parametrize(
    ("model", "fields", "keys"),
    [
        (adr.ADRCreate, {"title": "ADR"}, ("decided_on", "effective_from", "valid_until")),
        (adr.ADRUpdate, {}, ("decided_on", "effective_from", "valid_until")),
        (adr.ADRRecordRequest, {"decided_on": "2024-02-29"}, ("decided_on", "effective_from")),
        (CostItemWrite, {"amount": 1}, ("renewal_date",)),
        (CostSetOp, _SET_COST, ("renewal_date",)),
        (MitigationTaskCreate, {"title": "Task"}, ("due_date",)),
        (MitigationTaskUpdate, {}, ("due_date",)),
        (ppm.PpmCostLineCreate, _COST, ("date",)),
        (ppm.PpmCostLineUpdate, {}, ("date",)),
        (ppm.PpmInvoiceCreate, _INVOICE, ("invoice_date",)),
        (ppm.PpmInvoiceUpdate, {}, ("invoice_date",)),
        (ppm.PpmStatusReportCreate, {}, ("report_date",)),
        (ppm.PpmStatusReportUpdate, {}, ("report_date",)),
        (ppm.PpmTaskCreate, {"title": "Task"}, ("start_date", "due_date")),
        (ppm.PpmTaskUpdate, {}, ("start_date", "due_date")),
        (ppm.PpmWbsCreate, {"title": "Work"}, ("start_date", "end_date")),
        (ppm.PpmWbsUpdate, {}, ("start_date", "end_date")),
        (ProcessAssessmentCreate, _SCORES, ("assessment_date",)),
        (risk.RiskCreate, {"title": "Risk"}, ("target_resolution_date",)),
        (risk.RiskImportItem, {"title": "Risk", "row_index": 0}, ("target_resolution_date",)),
        (risk.RiskPromoteRequest, {}, ("target_resolution_date",)),
        (risk.RiskUpdate, {}, ("target_resolution_date",)),
    ],
)
def test_bound_dates_before_parsing(model, fields, keys):
    for key in keys:
        for raw in (_LONG_DATE, "2024-02-29", date(2024, 2, 29)):
            assert getattr(model.model_validate({**fields, key: raw}), key) == date(2024, 2, 29)
        with pytest.raises(ValidationError, match="64 characters"):
            model.model_validate({**fields, key: _LONG_DATE + "0"})
        schema = _property(model, key)
        assert (schema["format"], schema["maxLength"]) == ("date", 64)


def test_native_datetime_and_epoch_inputs_keep_their_meaning():
    timestamp = _LONG_DATE[:58] + "+01:00"
    adapter = TypeAdapter(DateTimeInput)
    assert adapter.validate_python(timestamp).utcoffset() == timedelta(hours=1)
    assert adapter.validate_python(datetime(2024, 2, 29)) == datetime(2024, 2, 29)
    with pytest.raises(ValidationError, match="64 characters"):
        adapter.validate_python(_LONG_DATE[:59] + "+01:00")
    assert adapter.json_schema()["maxLength"] == 64
    assert adr.ADRRecordRequest.model_validate({"decided_on": 0}).decided_on == date(1970, 1, 1)


@pytest.mark.parametrize("model, fields", [(CostItemWrite, {"amount": 1}), (CostSetOp, _SET_COST)])
def test_card_and_survey_keep_renewal_window(model, fields):
    for value in ("1900-01-01", "2200-12-31", None):
        result = model.model_validate({**fields, "renewal_date": value})
        assert result.renewal_date == (date.fromisoformat(value) if value else None)
    for value, error_type in (
        ("1899-12-31", "greater_than_equal"),
        ("2201-01-01", "less_than_equal"),
    ):
        with pytest.raises(ValidationError) as error:
            model.model_validate({**fields, "renewal_date": value})
        assert error.value.errors()[0]["type"] == error_type
    schema = model.model_json_schema()["properties"]["renewal_date"]
    for part in (schema, *schema["anyOf"]):
        assert {"ge", "le"}.isdisjoint(part)


@pytest.mark.parametrize(
    "model, fields",
    [
        (relation.RelationCreate, {"type": "uses", "source_id": _ID, "target_id": _ID}),
        (relation.RelationUpdate, {}),
        (
            relation.RelationBulkOperation,
            {"row_index": 0, "source": {}, "target": {}, "type": "uses"},
        ),
    ],
)
def test_lifecycle_bounds_apply_before_normalization(model, fields):
    dates = {"active": _LONG_DATE, "plan": "", "phaseIn": None}
    assert model.model_validate({**fields, "lifecycle": dates}).lifecycle == {
        "active": "2024-02-29"
    }
    with pytest.raises(ValidationError, match="64 characters"):
        model.model_validate({**fields, "lifecycle": {"active": _LONG_DATE + "0"}})
    with pytest.raises(ValidationError, match="lifecycle must be an object"):
        model.model_validate({**fields, "lifecycle": ["2024-02-29"]})
    values = _property(model, "lifecycle")["additionalProperties"]["anyOf"]
    assert next(item for item in values if item["type"] == "string")["maxLength"] == 64


@pytest.mark.parametrize(
    "model, fields, key, limit",
    [
        (TodoCreate, {"description": "Todo"}, "due_date", 64),
        (TodoUpdate, {}, "due_date", 64),
        (
            NativeRelation,
            {"archimate_type": None, "archimate_reversed": False},
            "archimate_access",
            16,
        ),
        (
            NativeRelation,
            {"archimate_access": None, "archimate_reversed": False},
            "archimate_type",
            64,
        ),
        (PreviewRequest, {"configuration": {}, "sample_values": {}}, "field_key", 100),
    ],
)
def test_string_fields(model, fields, key, limit):
    value = "x" * limit
    assert getattr(model.model_validate({**fields, key: value}), key) == value
    with pytest.raises(ValidationError) as error:
        model.model_validate({**fields, key: value + "x"})
    assert error.value.errors()[0]["loc"] == (key,)
    assert _property(model, key)["maxLength"] == limit


@pytest.mark.parametrize(
    "model, fields, key, limit",
    [
        (adr.ADRCreate, {"title": "ADR"}, "related_decisions", 100),
        (adr.ADRUpdate, {}, "related_decisions", 100),
        (adr.ADRReviseRequest, {}, "consolidates", 100),
        (CardTypeCategoryOrder, {}, "keys", 100),
        (ppm.PpmTaskCreate, {"title": "Task"}, "tags", 200),
        (ppm.PpmTaskUpdate, {}, "tags", 200),
    ],
)
def test_each_reference_or_label_is_bounded(model, fields, key, limit):
    value = "x" * limit
    assert getattr(model.model_validate({**fields, key: [value]}), key) == [value]
    with pytest.raises(ValidationError) as error:
        model.model_validate({**fields, key: [value, value + "x"]})
    assert error.value.errors()[0]["loc"] == (key, 1)
    assert _property(model, key)["items"]["maxLength"] == limit
