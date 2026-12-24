"""Limits enforced inside handlers must be visible to clients without changing validation."""

from app.api.v1 import card_logos, diagrams, settings, workspace
from app.main import app
from app.services.archimate.taxonomy import TAB_LAYERS
from app.services.attachment_validation import (
    MAX_ATTACHMENT_BYTES,
    MAX_BRANDING_IMAGE_BYTES,
    MAX_DOCUMENT_IMAGE_BYTES,
)
from app.services.card_costs import COST_ITEM_TYPES
from app.services.card_flags import EOL_BUCKETS
from app.services.card_query import MAX_QUERY_CHARS
from app.services.cost_attribution import ATTRIBUTIONS
from app.services.cost_filters import MAX_FILTER_CHARS
from app.services.data_quality_bands import DQ_BAND_BOUNDS
from app.services.portal_card_filters import VISITOR_FILTERS_MAX_CHARS
from app.services.value_chain_report import STREAM_RELATED_MODES


def _string(schema):
    return next(s for s in schema.get("anyOf", [schema]) if s.get("type") == "string")


def _query(path, name):
    params = app.openapi()["paths"]["/api/v1" + path]["get"]["parameters"]
    param = next(p for p in params if p["in"] == "query" and p["name"] == name)
    return _string(param["schema"])


def test_openapi_single_uuid_filters_allow_urn_length():
    for path, name in (
        ("/todos", "assigned_to"),
        ("/adr", "card_id"),
        ("/adr", "initiative_id"),
        ("/diagrams", "card_id"),
        ("/diagrams", "group_id"),
        ("/events", "card_id"),
        ("/relations", "card_id"),
        ("/reports/licensing", "card_id"),
        ("/reports/dependencies", "center_id"),
        ("/soaw", "initiative_id"),
        ("/risks", "owner_id"),
        ("/risks/metrics", "owner_id"),
        ("/risks/mitigation-tasks/export", "owner_id"),
        ("/cards", "parent_id"),
    ):
        schema = _query(path, name)
        assert schema.get("maxLength") == 45, (path, name)
        assert schema.get("format") == "uuid", (path, name)


def test_openapi_json_filter_lengths():
    assert _query("/cards", "query")["maxLength"] == MAX_QUERY_CHARS
    for name in ("filters", "attr_filters", "relation_filters"):
        param = _query("/web-portals/public/{slug}/cards", name)
        assert param["maxLength"] == VISITOR_FILTERS_MAX_CHARS
    for path in ("cost-sankey", "cost-treemap", "ppm/build-cost"):
        assert _query("/reports/" + path, "card_filters")["maxLength"] == MAX_FILTER_CHARS


def test_openapi_closed_queries():
    scopes = ("orphaned", "stale", *("eol_" + b for b in EOL_BUCKETS))
    for path, name, choices in (
        ("/diagrams", "kind", (*diagrams.DIAGRAM_KINDS, "all")),
        ("/diagrams/viewpoints-for-tab", "tab", TAB_LAYERS),
        ("/diagrams/viewpoints-for-tab/{viewpoint_key}/suggested-cards", "tab", TAB_LAYERS),
        ("/reports/cost-filter-options", "type", COST_ITEM_TYPES),
        ("/reports/capability-heatmap", "metric", ("app_count", "total_cost", "risk_count")),
        ("/reports/capability-heatmap", "attribution", ATTRIBUTIONS),
        ("/reports/data-quality/cards", "band", DQ_BAND_BOUNDS),
        ("/reports/data-quality/cards", "scope", scopes),
        ("/reports/value-chain/{category_id}", "related", STREAM_RELATED_MODES),
    ):
        assert set(_query(path, name)["enum"]) == set(choices)


def test_openapi_report_keys_and_release_versions():
    for name in ("x_axis", "y_axis", "size_field", "color_field"):
        assert _query("/reports/portfolio", name)["maxLength"] == 65
    for path in ("cost-sankey", "cost-treemap"):
        assert _query("/reports/" + path, "cost_field")["maxLength"] == 65
    for name in ("version", "from_version"):
        assert _query("/settings/release-notes", name)["maxLength"] == 24


def test_openapi_settings_choices_preserve_handler_validation():
    for model, name, choices in (
        (settings.DateFormatPayload, "date_format", settings.ALLOWED_DATE_FORMATS),
        (settings.EmailSettingsPayload, "method", settings.ALLOWED_EMAIL_METHODS),
        (settings.AiSettingsPayload, "provider_type", settings._VALID_PROVIDER_TYPES),
        (settings.SsoSettingsPayload, "provider", {"", "google", "microsoft", "okta", "oidc"}),
    ):
        prop = app.openapi()["components"]["schemas"][model.__name__]["properties"][name]
        assert set(prop["enum"]) == set(choices)
        assert prop["default"] in choices
        assert model.model_validate({name: "unknown"}).model_dump()[name] == "unknown"


def test_openapi_upload_limits_are_bytes():
    schema = app.openapi()
    for method, path, limit in (
        ("post", "/costs/import", MAX_ATTACHMENT_BYTES),
        ("post", "/licenses/import", MAX_ATTACHMENT_BYTES),
        ("put", "/file-attachments/{attachment_id}/content", MAX_ATTACHMENT_BYTES),
        ("post", "/adr/{adr_id}/files", MAX_ATTACHMENT_BYTES),
        ("post", "/cards/{card_id}/file-attachments", MAX_ATTACHMENT_BYTES),
        ("post", "/cards/{card_id}/logo", card_logos.MAX_CARD_LOGO_SIZE),
        ("post", "/document-images/{kind}", MAX_DOCUMENT_IMAGE_BYTES),
        ("post", "/settings/favicon", MAX_BRANDING_IMAGE_BYTES),
        ("post", "/settings/logo", MAX_BRANDING_IMAGE_BYTES),
        ("post", "/admin/workspace/import", workspace.MAX_BUNDLE_BYTES),
    ):
        operation = schema["paths"]["/api/v1" + path][method]
        form = operation["requestBody"]["content"]["multipart/form-data"]["schema"]
        body = schema["components"]["schemas"][form["$ref"].split("/")[-1]]
        file = _string(body["properties"]["file"])
        assert file["format"] == "binary"
        assert file["x-maxBytes"] == limit
        assert "maxLength" not in file
