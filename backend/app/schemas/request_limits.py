"""Publish lookup keys and multipart limits without altering request handling."""

from typing import Any

from app import models
from app.schemas.payload_sizes import MAX_SNAPSHOT_BYTES, MAX_XML_BYTES
from app.services.attachment_validation import (
    MAX_ATTACHMENT_BYTES,
    MAX_BRANDING_IMAGE_BYTES,
    MAX_DOCUMENT_IMAGE_BYTES,
)

# Match through the named segment, including subresources of the same key.
# Only exact comparisons qualify. A normalized or composite value may be longer.
_PATH_LIMITS = {
    "/web-portals/public/{slug}": models.WebPortal.slug.type.length,
    "/diagrams/public/{slug}": models.Diagram.public_slug.type.length,
    "/custom-locales/{code}": models.CustomLocale.code.type.length,
    "/custom-locales/catalogue/{code}": models.CustomLocale.code.type.length,
    "/roles/{key}": models.Role.key.type.length,
    "/calculations/recalculate/{type_key}": models.CardType.key.type.length,
    "/metamodel/categories/{key}": models.CardTypeCategory.key.type.length,
    "/metamodel/types/{key}": models.CardType.key.type.length,
    "/metamodel/types/{type_key}": models.CardType.key.type.length,
    "/metamodel/types/{type_key}/stakeholder-roles/{role_key}": (
        models.StakeholderRoleDefinition.key.type.length
    ),
    "/metamodel/enterprise-objects/{key}": models.EnterpriseObject.key.type.length,
    "/metamodel/viewpoints/{key}": models.ArchimateViewpoint.key.type.length,
    "/metamodel/viewpoints/{key}/objects/{enterprise_object_key}": (
        models.ArchimateViewpointObject.enterprise_object_key.type.length
    ),
    "/diagrams/viewpoints-for-tab/{viewpoint_key}": models.ArchimateViewpoint.key.type.length,
    "/metamodel/cost-item-types/{key}": models.CostItemType.key.type.length,
    "/metamodel/license-metrics/{key}": models.LicenseMetric.key.type.length,
    "/metamodel/license-metrics/{metric_key}": models.LicenseMetric.key.type.length,
    "/metamodel/license-metrics/{metric_key}/types/{key}": models.LicenseType.key.type.length,
    "/eol/custom-products/{key}": models.EolCustomProduct.key.type.length,
}


def document_request_limits(schema: dict[str, Any]) -> None:
    # Import routers here because they also import request schemas.
    from app.api.v1 import bpm, card_logos, extensions, workspace
    from app.services.automations import templates

    template_keys = {
        ("get", "/bpm/templates/{template_key}"): sorted(t["key"] for t in bpm.TEMPLATES),
        ("post", "/automations/templates/{template_key}/use"): sorted(templates.BY_KEY),
    }

    uploads = {
        ("post", "/migration/upload"): MAX_SNAPSHOT_BYTES,
        ("post", "/bpm/processes/{process_id}/diagram/import"): MAX_XML_BYTES,
        ("post", "/costs/import"): MAX_ATTACHMENT_BYTES,
        ("post", "/licenses/import"): MAX_ATTACHMENT_BYTES,
        ("post", "/adr/{adr_id}/files"): MAX_ATTACHMENT_BYTES,
        ("post", "/cards/{card_id}/file-attachments"): MAX_ATTACHMENT_BYTES,
        ("put", "/file-attachments/{attachment_id}/content"): MAX_ATTACHMENT_BYTES,
        ("post", "/cards/{card_id}/logo"): card_logos.MAX_CARD_LOGO_SIZE,
        ("post", "/document-images/{kind}"): MAX_DOCUMENT_IMAGE_BYTES,
        ("post", "/settings/favicon"): MAX_BRANDING_IMAGE_BYTES,
        ("post", "/settings/logo"): MAX_BRANDING_IMAGE_BYTES,
        ("post", "/admin/workspace/import"): workspace.MAX_BUNDLE_BYTES,
        ("post", "/admin/extensions/install"): extensions._STORE_BUNDLE_MAX_BYTES,
    }
    for path, operations in schema["paths"].items():
        if not path.startswith("/api/v1/"):
            continue
        route = path.removeprefix("/api/v1")
        for method, operation in operations.items():
            if not isinstance(operation, dict):
                continue
            _document_path_parameters(route, operation, template_keys.get((method, route)))
            if byte_limit := uploads.get((method, route)):
                form = operation["requestBody"]["content"]["multipart/form-data"]["schema"]
                body = schema["components"]["schemas"][form["$ref"].split("/")[-1]]
                file = body["properties"]["file"]
                # The card logo can be supplied by icon name instead of a file.
                for part in file.get("anyOf", [file]):
                    if part.get("format") == "binary":
                        part["x-maxBytes"] = byte_limit


def _document_path_parameters(
    route: str, operation: dict[str, Any], template_keys: list[str] | None
) -> None:
    for param in operation.get("parameters", []):
        if param["in"] != "path":
            continue
        prefix, segment, _ = route.partition("{" + param["name"] + "}")
        if limit := _PATH_LIMITS.get(prefix + segment):
            param["schema"].setdefault("maxLength", limit)
        if param["name"] == "template_key" and template_keys:
            param["schema"].setdefault("enum", template_keys)
