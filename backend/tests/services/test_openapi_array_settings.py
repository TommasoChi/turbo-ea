"""Input array sizes in OpenAPI and their runtime enforcement."""

from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import settings
from app.api.v1.custom_locales import TranslateRequest
from app.api.v1.soaw import SoAWCreate, SoAWUpdate
from app.api.v1.surveys import SurveyCreate, SurveyUpdate
from app.api.v1.users import UiPreferencesUpdate
from app.schemas.ai_suggest import PortfolioInsightsRequest
from app.schemas.automations import DraftIn, RuleIn
from app.schemas.bpm import ProcessAssessmentCreate, ProcessAssessmentUpdate
from app.schemas.common import TagGroupCreate, TagGroupUpdate, WebPortalCreate, WebPortalUpdate
from app.schemas.ppm import PpmTaskCreate, PpmTaskUpdate
from app.schemas.turbolens import (
    SecurityScanRequest,
    TurboLensArchitectRequest,
    TurboLensCommitRequest,
)
from app.services import directory_roles
from app.services.automations import model as rule_model

_UUID = "11111111-1111-4111-8111-111111111111"
_REQUIRED: dict[type[BaseModel], dict[str, object]] = {
    PpmTaskCreate: {"title": "Plan"},
    ProcessAssessmentCreate: {
        "assessment_date": "2026-01-01",
        "overall_score": 4,
        "efficiency": 4,
        "effectiveness": 4,
        "compliance": 4,
        "automation": 4,
    },
    SoAWCreate: {"name": "Revision"},
    SurveyCreate: {"name": "Survey", "target_type_key": "Application"},
    TagGroupCreate: {"name": "Tags"},
    WebPortalCreate: {"name": "Site", "slug": "site", "card_type": "Application"},
    TurboLensCommitRequest: {
        "assessmentId": _UUID,
        "initiativeName": "Plan",
        "startDate": "2026-01-01",
        "endDate": "2026-12-31",
        "selectedCardIds": [],
        "selectedRelationIndices": [],
    },
}


def _array_schema(schema, name):
    prop = schema.model_json_schema()["properties"][name]
    (array,) = [item for item in prop.get("anyOf", [prop]) if item.get("type") == "array"]
    return array


@pytest.mark.parametrize(
    ("schema", "name", "item", "limit"),
    [
        (settings.AiSettingsPayload, "enabled_types", "Application", 100),
        (settings.BpmRowOrderPayload, "row_order", "core", 500),
        (settings.EnabledLocalesPayload, "locales", "en", 50),
        (PortfolioInsightsRequest, "active_filters", "Year", 500),
        (PortfolioInsightsRequest, "groups", {"name": "Team"}, 10000),
        (PpmTaskCreate, "tags", "urgent", 200),
        (PpmTaskUpdate, "tags", "urgent", 200),
        (ProcessAssessmentCreate, "action_items", {}, 500),
        (ProcessAssessmentUpdate, "action_items", {}, 500),
        (SecurityScanRequest, "regulations", "custom", 500),
        (SoAWCreate, "version_history", {}, 500),
        (SoAWUpdate, "version_history", {}, 500),
        (SurveyCreate, "fields", {}, 100),
        (SurveyUpdate, "fields", {}, 100),
        (SurveyCreate, "target_roles", "owner", 500),
        (SurveyUpdate, "target_roles", "owner", 500),
        (TagGroupCreate, "restrict_to_types", "Platform", 100),
        (TagGroupUpdate, "restrict_to_types", "Platform", 100),
        (TranslateRequest, "namespaces", "common", 50),
        (TurboLensArchitectRequest, "allQA", {}, 200),
        (TurboLensArchitectRequest, "phase1QA", {}, 100),
        (TurboLensArchitectRequest, "objectiveIds", _UUID, 1000),
        (TurboLensArchitectRequest, "selectedCapabilities", {}, 1000),
        (TurboLensArchitectRequest, "selectedProducts", {}, 1000),
        (TurboLensArchitectRequest, "selectedRecommendations", {}, 1000),
        (TurboLensCommitRequest, "objectiveIds", _UUID, 1000),
        (TurboLensCommitRequest, "selectedCardIds", "new_app_1", 1000),
        (TurboLensCommitRequest, "selectedRelationIndices", 0, 3000),
        (UiPreferencesUpdate, "diagram_libraries", "uml", 500),
        (WebPortalCreate, "allowed_email_domains", "example.org", 200),
        (WebPortalUpdate, "allowed_email_domains", "example.org", 200),
        (WebPortalCreate, "display_fields", "name", 150),
        (WebPortalUpdate, "display_fields", "name", 150),
    ],
)
def test_request_array_limit(schema, name, item, limit):
    body = {**_REQUIRED.get(schema, {}), name: [item] * limit}
    parsed = schema.model_validate(body)
    assert parsed.model_dump(by_alias=True)[name] == body[name]
    with pytest.raises(ValidationError) as exc:
        schema.model_validate({**body, name: [item] * (limit + 1)})
    assert any(e["loc"][0] == name and e["type"] == "too_long" for e in exc.value.errors())
    assert _array_schema(schema, name)["maxItems"] == limit


@pytest.mark.parametrize("name", ["phase1QA", "allQA"])
def test_question_limits_only_apply_to_arrays(name):
    for value in (None, {str(i): "answer" for i in range(201)}):
        body = TurboLensArchitectRequest.model_validate({name: value})
        assert body.model_dump(by_alias=True)[name] == value


@pytest.mark.parametrize("schema", [RuleIn, DraftIn])
def test_action_count_still_returns_a_rule_problem(schema):
    rule = {"name": "Test", "subject_type": "Application", "trigger": {"kind": "card.updated"}}
    actions = [{"kind": "archive_card"}] * 25
    assert not rule_model.structure_problems(schema(**rule, actions=actions).model_dump())
    over = schema(**rule, actions=[*actions, actions[0]])
    assert [p.as_dict() for p in rule_model.structure_problems(over.model_dump())] == [
        {"code": "too_many_actions", "path": "actions", "params": {"max": 25}}
    ]
    assert _array_schema(schema, "actions")["maxItems"] == 25


async def test_sso_role_map_limit_still_returns_400():
    rows = [{"value": str(i), "role": "viewer"} for i in range(100)]
    assert directory_roles.validate_role_map(rows) == rows
    over = settings.SsoSettingsPayload.model_validate(
        {"role_map": [*rows, {"value": "new", "role": "viewer"}]}
    )
    with pytest.raises(HTTPException) as exc:
        await settings._apply_sso_role_mapping(MagicMock(spec=AsyncSession), over, {}, {})
    assert exc.value.status_code == 400
    assert "100" in exc.value.detail
    assert _array_schema(settings.SsoSettingsPayload, "role_map")["maxItems"] == 100


@pytest.mark.parametrize(
    ("schema", "name"), [(settings.AiSettingsPayload, "enabled_types"), (PpmTaskCreate, "tags")]
)
def test_default_arrays_are_independent_and_published(schema, name):
    first = schema.model_validate(_REQUIRED.get(schema, {}))
    getattr(first, name).append("custom")
    second = schema.model_validate(_REQUIRED.get(schema, {}))
    assert getattr(second, name) == []
    assert _array_schema(schema, name)["default"] == []
