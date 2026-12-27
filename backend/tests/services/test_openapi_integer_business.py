"""Input limits preserve post-permission errors and legacy score normalization."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import bpm_assessments, settings
from app.schemas.ai_suggest import PortfolioInsightsRequest
from app.schemas.bpm import ProcessAssessmentCreate, ProcessAssessmentUpdate
from app.schemas.ppm import PpmBudgetLineCreate, PpmBudgetLineUpdate, PpmGanttMove
from app.schemas.turbolens import TurboLensArchitectRequest, TurboLensCommitRequest

_ID = "11111111-1111-4111-8111-111111111111"
_SCORES = ("overall_score", "efficiency", "effectiveness", "compliance", "automation")
_COMMIT = {
    "assessmentId": _ID,
    "initiativeName": "Plan",
    "startDate": "2026-01-01",
    "endDate": "2026-12-31",
    "selectedCardIds": [],
}


def _check_range(schema, key, low, high, *, items=False):
    prop = schema.model_json_schema()["properties"][key]
    if items:
        prop = prop["items"]
    (number,) = [p for p in prop.get("anyOf", [prop]) if p["type"] == "integer"]
    assert (number["minimum"], number["maximum"]) == (low, high)


@pytest.mark.parametrize(
    ("schema", "handler", "key", "low", "high"),
    [
        (settings.ArchiveRetentionPayload, settings.update_archive_retention_days, "days", 0, 3650),
        (
            settings.AuditLogRetentionPayload,
            settings.update_audit_log_retention_days,
            "days",
            0,
            3650,
        ),
        (settings.FiscalYearStartPayload, settings.update_fiscal_year_start, "month", 1, 12),
    ],
)
async def test_settings_validate_after_permission(monkeypatch, schema, handler, key, low, high):
    db = MagicMock(spec=AsyncSession)
    db.sync_session = MagicMock()
    row = SimpleNamespace(general_settings={})
    permission = AsyncMock(side_effect=HTTPException(403))
    monkeypatch.setattr(settings.PermissionService, "require_permission", permission)
    monkeypatch.setattr(settings, "_lock_general_settings_row", AsyncMock(return_value=row))
    monkeypatch.setattr(settings, "_audit_setting", AsyncMock())
    monkeypatch.setattr(settings.card_costs, "recompute_all", AsyncMock())
    with pytest.raises(HTTPException) as denied:
        await handler(schema.model_validate({key: high + 1}), db, MagicMock())
    assert denied.value.status_code == 403
    permission.side_effect = None
    for value in (low, high):
        assert await handler(schema.model_validate({key: value}), db, MagicMock()) == {key: value}
    for value in (low - 1, high + 1):
        with pytest.raises(HTTPException) as invalid:
            await handler(schema.model_validate({key: value}), db, MagicMock())
        assert invalid.value.status_code == 422
        assert f"between {low} and {high}" in invalid.value.detail
    _check_range(schema, key, low, high)


@pytest.mark.parametrize(
    ("schema", "key", "payload", "low", "high"),
    [
        (settings.EmailSettingsPayload, "smtp_port", {}, 0, 65535),
        (PortfolioInsightsRequest, "total_apps", {}, 0, 2**53 - 1),
        (PpmBudgetLineCreate, "fiscal_year", {"category": "capex"}, 1900, 2200),
        (PpmBudgetLineUpdate, "fiscal_year", {}, 1900, 2200),
        (PpmGanttMove, "position", {"id": _ID, "kind": "task"}, 0, 2**31 - 1),
        (TurboLensArchitectRequest, "phase", {}, -(2**31), 2**31 - 1),
    ],
)
def test_business_integer_bounds(schema, key, payload, low, high):
    for value in (low, high):
        assert schema.model_validate({**payload, key: value}).model_dump()[key] == value
    for value in (low - 1, high + 1):
        with pytest.raises(ValidationError) as invalid:
            schema.model_validate({**payload, key: value})
        assert invalid.value.errors()[0]["loc"] == (key,)
    _check_range(schema, key, low, high)


def test_defaults_and_omissions():
    email = settings.EmailSettingsPayload.model_validate({})
    assert email.smtp_port == 587
    assert email.model_dump(exclude_unset=True) == {}
    assert PortfolioInsightsRequest().total_apps == 0
    assert TurboLensArchitectRequest.model_validate({"phase": None}).phase is None
    assert PpmBudgetLineUpdate().model_dump(exclude_unset=True) == {}
    with pytest.raises(ValidationError, match="Field cannot be null"):
        PpmBudgetLineUpdate.model_validate({"fiscal_year": None})


@pytest.mark.parametrize("schema", [ProcessAssessmentCreate, ProcessAssessmentUpdate])
@pytest.mark.parametrize("key", _SCORES)
def test_assessment_inputs_still_reach_score_clamping(schema, key):
    body = {"assessment_date": "2026-01-01", **dict.fromkeys(_SCORES, 3)}
    if schema is ProcessAssessmentUpdate:
        body = {}
        assert schema.model_validate({key: None}).model_dump(exclude_unset=True) == {key: None}
    for raw, expected in ((-(2**31), 1), (-5, 1), (0, 1), (3, 3), (99, 5), (2**31 - 1, 5)):
        payload = schema.model_validate({**body, key: raw})
        assert getattr(payload, key) == raw
        assert bpm_assessments._clamp_score(getattr(payload, key)) == expected
    for value in (-(2**31) - 1, 2**31):
        with pytest.raises(ValidationError) as invalid:
            schema.model_validate({**body, key: value})
        assert invalid.value.errors()[0]["loc"] == (key,)
    _check_range(schema, key, -(2**31), 2**31 - 1)


def test_relation_indices_address_the_proposal_not_the_selection():
    key = "selectedRelationIndices"
    indices = [0, 3999, 2**31 - 1]
    assert (
        TurboLensCommitRequest.model_validate({**_COMMIT, key: indices}).selected_relation_indices
        == indices
    )
    for index in (-1, 2**31):
        with pytest.raises(ValidationError) as invalid:
            TurboLensCommitRequest.model_validate({**_COMMIT, key: [0, index]})
        assert invalid.value.errors()[0]["loc"] == (key, 1)
    _check_range(TurboLensCommitRequest, key, 0, 2**31 - 1, items=True)
