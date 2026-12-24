"""Publish database lookup and multipart limits without altering request handling."""

from typing import Any

from app import models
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
    # These two limits live on the routers, which also import request schemas.
    from app.api.v1 import card_logos, workspace

    uploads = {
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
    }
    for path, operations in schema["paths"].items():
        if not path.startswith("/api/v1/"):
            continue
        route = path.removeprefix("/api/v1")
        for method, operation in operations.items():
            if not isinstance(operation, dict):
                continue
            for param in operation.get("parameters", []):
                if param["in"] == "path":
                    prefix, segment, _ = route.partition("{" + param["name"] + "}")
                    if limit := _PATH_LIMITS.get(prefix + segment):
                        param["schema"].setdefault("maxLength", limit)
            if byte_limit := uploads.get((method, route)):
                form = operation["requestBody"]["content"]["multipart/form-data"]["schema"]
                body = schema["components"]["schemas"][form["$ref"].split("/")[-1]]
                file = body["properties"]["file"]
                # The card logo can be supplied by icon name instead of a file.
                for part in file.get("anyOf", [file]):
                    if part.get("format") == "binary":
                        part["x-maxBytes"] = byte_limit
