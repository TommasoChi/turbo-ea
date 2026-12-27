"""Check request strings without requiring a configured database or external providers."""

from datetime import UTC, date, datetime
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from pydantic import BaseModel, TypeAdapter, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import (
    calculations,
    capability_catalogue,
    diagrams,
    ops,
    process_catalogue,
    saved_reports,
    settings,
    surveys,
    users,
    value_stream_catalogue,
)
from app.main import app
from app.models.saved_report import SavedReport
from app.models.user import User
from app.schemas import archimate_sync, common, stakeholder_role, turbolens
from app.schemas.archimate_ldv import LdvTimelineSpan


@pytest.mark.parametrize(
    ("model", "key", "limit", "kind"),
    [
        (settings.AiSettingsPayload, "enabled_types", 100, "list"),
        (settings.AiSettingsPayload, "provider_url", 8192, "str"),
        (settings.EmailSettingsPayload, "app_base_url", 8192, "str"),
        (settings.EmailSettingsPayload, "oauth_token_endpoint", 8192, "str"),
        (settings.EmailSettingsPayload, "smtp_host", 512, "str"),
        (settings.EnabledLocalesPayload, "locales", 64, "list"),
        (settings.SsoSettingsPayload, "authorization_endpoint", 8192, "str"),
        (settings.SsoSettingsPayload, "issuer_url", 8192, "str"),
        (settings.SsoSettingsPayload, "jwks_uri", 8192, "str"),
        (settings.SsoSettingsPayload, "token_endpoint", 8192, "str"),
        (settings.SsoSettingsPayload, "domain", 512, "str"),
        (capability_catalogue.ImportRequest, "locale", 64, "str"),
        (process_catalogue.ImportRequest, "locale", 64, "str"),
        (value_stream_catalogue.ImportRequest, "locale", 64, "str"),
        (common.WebPortalCreate, "allowed_email_domains", 512, "list"),
        (common.WebPortalUpdate, "allowed_email_domains", 512, "list"),
        (diagrams.DiagramPublishRequest, "allowed_email_domains", 512, "list"),
        (common.DocumentCreate, "url", 8192, "str"),
        (common.DocumentUpdate, "url", 8192, "str"),
        (common.TagGroupCreate, "restrict_to_types", 100, "list"),
        (common.TagGroupUpdate, "restrict_to_types", 100, "list"),
        (surveys.SurveyCreate, "target_roles", 50, "list"),
        (surveys.SurveyUpdate, "target_roles", 50, "list"),
        (archimate_sync.SyncChoice, "element_type", 64, "str"),
        (stakeholder_role.StakeholderRoleOrder, "keys", 50, "list"),
        (turbolens.SecurityScanRequest, "regulations", 100, "list"),
        (calculations.ValidateRequest, "target_type_key", 100, "str"),
        (turbolens.TurboLensCommitRequest, "renamed_cards", 500, "dict"),
        (turbolens.TurboLensCommitRequest, "start_date", 64, "str"),
        (turbolens.TurboLensCommitRequest, "end_date", 64, "str"),
    ],
)
def test_request_string_boundaries(model: type[BaseModel], key: str, limit: int, kind: str) -> None:
    field = model.model_fields[key]
    schema = model.model_json_schema()["properties"][field.alias or key]
    node = schema.get("anyOf", [schema])[0]
    if kind == "list":
        node = node["items"]
    elif kind == "dict":
        node = node["additionalProperties"]
    assert node["maxLength"] == limit

    def payload(value: str) -> object:
        if kind == "list":
            return [value]
        if kind == "dict":
            return {"card": value}
        return value

    adapter: TypeAdapter[object] = TypeAdapter(field.rebuild_annotation())
    valid = payload("a" * limit)
    assert adapter.validate_python(valid) == valid
    with pytest.raises(ValidationError, match="string_too_long"):
        adapter.validate_python(payload("a" * (limit + 1)))


@pytest.mark.parametrize(
    ("model", "key", "limit"),
    [
        ("DiagramUpdate", "expected_digest", 64),
        ("DrawioElement", "archimate_element", 64),
        ("DrawioRelation", "archimate_access_mode", 16),
        ("DrawioRelation", "archimate_relationship", 64),
        ("FieldSettingsUpdate", "visible_columns", 100),
        ("PmlSectionConfig", "visible_columns", 100),
        ("PmlProviderSource", "budget_field_key", 100),
        ("StoreInstallIn", "key", 64),
        ("SubtypeEdit", "archimate_element", 64),
        ("TranslateRequest", "namespaces", 50),
        ("MetamodelTypeCreateRequest", "archimate_element", 64),
        ("MetamodelRelationCreateRequest", "archimate_relationship", 64),
        ("MetamodelRelationCreateRequest", "archimate_access", 16),
        ("MetamodelRelationCreateRequest", "archimate_type", 64),
        ("MetamodelTypePatchRequest", "archimate_element", 64),
        ("MetamodelRelationPatchRequest", "archimate_relationship", 64),
        ("MetamodelRelationPatchRequest", "archimate_access", 16),
        ("MetamodelRelationPatchRequest", "archimate_type", 64),
        ("SavedReportCreate", "shared_with", 45),
        ("SavedReportUpdate", "shared_with", 45),
    ],
)
def test_deferred_request_limits(model: str, key: str, limit: int) -> None:
    prop = app.openapi()["components"]["schemas"][model]["properties"][key]
    node = prop.get("anyOf", [prop])[0]
    assert node.get("items", node)["maxLength"] == limit


def test_access_choices_remain_handler_validated() -> None:
    models = app.openapi()["components"]["schemas"]
    provider = models["UserUpdate"]["properties"]["auth_provider"]
    assert provider["anyOf"][0]["enum"] == ["local", "sso"]
    assert users.UserUpdate.model_validate({"auth_provider": "other"}).auth_provider == "other"
    mode = models["DiagramPublishRequest"]["properties"]["access_mode"]
    assert mode["enum"] == ["public", "sso"]
    request = diagrams.DiagramPublishRequest.model_validate({"access_mode": "other"})
    assert request.access_mode == "other"


@pytest.mark.parametrize("create", [True, False])
async def test_report_shares_skip_invalid_ids_individually(
    monkeypatch: pytest.MonkeyPatch, create: bool
) -> None:
    owner = User(id=UUID(int=1))
    recipient = User(id=UUID(int=2))
    report = SavedReport(id=UUID(int=3), owner_id=owner.id, visibility="shared")
    data = {"shared_with": ["bad", recipient.id.urn, "-" * 15 + recipient.id.hex]}
    db = MagicMock(spec=AsyncSession)
    db.execute.return_value = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = report
    db.execute.return_value.scalars.return_value.all.return_value = [recipient]
    monkeypatch.setattr(saved_reports.PermissionService, "require_permission", AsyncMock())
    monkeypatch.setattr(saved_reports, "_load_report", AsyncMock(return_value=report))
    monkeypatch.setattr(saved_reports, "_serialize", MagicMock())
    if create:
        body = common.SavedReportCreate.model_validate(
            {**data, "visibility": "shared", "name": "Shared", "report_type": "cost", "config": {}}
        )
        await saved_reports.create_saved_report(body, db, owner)
        report = db.add.call_args.args[0]
    else:
        patch = common.SavedReportUpdate.model_validate(data)
        await saved_reports.update_saved_report(str(report.id), patch, db, owner)

    query = db.execute.await_args.args[0]
    assert list(query.compile().params.values()) == [[recipient.id]]
    assert report.shared_with_users == [recipient]
    db.commit.assert_awaited_once()


@pytest.mark.parametrize(
    ("method", "path", "part", "limit"),
    [
        ("post", "/admin/extensions/install", "file", 200 * 1024 * 1024),
        ("post", "/cards/{card_id}/file-attachments", "category", 50),
        ("put", "/file-attachments/{attachment_id}/content", "category", 50),
        ("post", "/cards/{card_id}/logo", "icon_slug", 76),
        ("post", "/migration/upload", "source_key", 20),
        ("post", "/migration/upload", "name", 255),
    ],
)
def test_form_parts(method: str, path: str, part: str, limit: int) -> None:
    spec = app.openapi()
    content = spec["paths"]["/api/v1" + path][method]["requestBody"]["content"]
    name = content["multipart/form-data"]["schema"]["$ref"].split("/")[-1]
    prop = spec["components"]["schemas"][name]["properties"][part]
    node = prop.get("anyOf", [prop])[0]
    if part == "file":
        assert node["format"] == "binary"
        assert node["x-maxBytes"] == limit
        assert "maxLength" not in node
    else:
        assert node["maxLength"] == limit


def test_rescue_expiry_preserves_timestamp_and_offset_parsing() -> None:
    data = {
        "request_id": "request-id",
        "operator_email": "test@example.org",
        "operator_name": "Operator",
        "reason": "Recovery",
        "expires_at": "0" * 64,
    }
    parse = ops.RescueAccessRequest.model_validate
    assert parse(data).expires_at == datetime(1970, 1, 1, tzinfo=UTC)
    data["expires_at"] = "0" * 65
    with pytest.raises(ValidationError, match="at most 64"):
        parse(data)
    data["expires_at"] = "2026-01-02T03:04:05.001+02:00"
    assert parse(data).expires_at == datetime.fromisoformat(data["expires_at"])


def test_timeline_dates_preserve_date_parsing() -> None:
    span = LdvTimelineSpan.model_validate({"start": "0" * 64, "end": "2026-01-02"})
    assert (span.start, span.end) == (date(1970, 1, 1), date(2026, 1, 2))
    with pytest.raises(ValidationError, match="at most 64"):
        LdvTimelineSpan.model_validate({"start": "2026-01-02", "end": "0" * 65})
    schemas = app.openapi()["components"]["schemas"]
    assert schemas["LdvHostContext"]["properties"]["effective_date"]["maxLength"] == 64
    for key in ("start", "end"):
        assert schemas["LdvTimelineSpan"]["properties"][key]["maxLength"] == 64
