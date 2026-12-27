"""Runtime and generated contracts for XML models and imported snapshots."""

from io import BytesIO
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks, HTTPException, UploadFile

from app.api.v1 import archimate, diagrams, migration
from app.main import app
from app.services.archimate.validate import validate_exchange
from app.services.extensions.bridges import ExtensionBridgeError, _DiagramArtifactBridge

XML_BYTES = 10 * 1024 * 1024
SNAPSHOT_BYTES = 40 * 1024 * 1024


def test_xml_limits_are_documented_on_strings():
    components = app.openapi()["components"]["schemas"]
    for schema, key in (
        ("ValidateBody", "xml"),
        ("ArchimateSyncPreviewRequest", "snapshot_xml"),
        ("ArchimateSyncApplyRequest", "snapshot_xml"),
    ):
        xml = components[schema]["properties"][key]
        assert xml["maxLength"] == xml["x-maxBytes"] == XML_BYTES
    for schema in ("DiagramCreate", "DiagramUpdate"):
        data = components[schema]["properties"]["data"]
        obj = next(option for option in data["anyOf"] if option["type"] == "object")
        xml = obj["properties"]["xml"]
        assert xml["maxLength"] == xml["x-maxBytes"] == XML_BYTES
        assert obj["additionalProperties"] is True


def test_multipart_limits_are_bytes():
    schema = app.openapi()
    assert "413" in schema["paths"]["/api/v1/migration/upload"]["post"]["responses"]
    for path, limit in (
        ("/migration/upload", SNAPSHOT_BYTES),
        ("/bpm/processes/{process_id}/diagram/import", XML_BYTES),
    ):
        content = schema["paths"]["/api/v1" + path]["post"]["requestBody"]["content"]
        ref = content["multipart/form-data"]["schema"]["$ref"]
        file = schema["components"]["schemas"][ref.split("/")[-1]]["properties"]["file"]
        assert file["x-maxBytes"] == limit
        assert "maxLength" not in file


async def test_validate_returns_issues_instead_of_request_wide_error(monkeypatch):
    header = '<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" identifier="m">'
    doc = header + "<name>model</name></model>"
    xml = doc.ljust(XML_BYTES)
    assert validate_exchange(xml) == []
    monkeypatch.setattr(archimate, "require_archimate_permission", AsyncMock())
    result = await archimate.validate(archimate.ValidateBody(xml=xml[:-1] + "é"))
    assert not result["valid"]
    assert result["issues"][0]["code"] == "too_large"


def test_drawio_checks_utf8_bytes_and_allows_omitted_canvas():
    diagrams.check_kind_data("drawio", None)
    diagrams.check_kind_data("drawio", {})
    diagrams.check_kind_data("drawio", {"xml": None})
    with pytest.raises(HTTPException, match="must be text"):
        diagrams.check_kind_data("drawio", {"xml": ["not", "text"]})
    xml = "é" * (XML_BYTES // 2)
    diagrams.check_kind_data("drawio", {"xml": xml})
    with pytest.raises(HTTPException) as exc:
        diagrams.check_kind_data("drawio", {"xml": xml + "a", "notation": "archimate"})
    assert exc.value.status_code == 422


async def test_extension_cannot_write_oversized_drawio(monkeypatch):
    bridge = _DiagramArtifactBridge(AsyncMock(), Mock())
    monkeypatch.setattr(bridge, "_require_manage", AsyncMock())
    with pytest.raises(ExtensionBridgeError, match="XML"):
        await bridge.create_diagram("Test", {"xml": "x" * (XML_BYTES + 1)}, (), uuid4())


async def test_migration_bounds_read_after_authorization(monkeypatch):
    monkeypatch.setattr(migration, "MAX_SNAPSHOT_BYTES", 16)
    permission = AsyncMock(side_effect=HTTPException(403))
    monkeypatch.setattr(migration.PermissionService, "require_permission", permission)
    stream = BytesIO(b"X" * 100)
    file = UploadFile(stream)
    with pytest.raises(HTTPException) as denied:
        await migration.upload_snapshot(BackgroundTasks(), "leanix", "Demo", file)
    assert denied.value.status_code == 403
    assert stream.tell() == 0
    permission.side_effect = None
    with pytest.raises(HTTPException) as too_large:
        await migration.upload_snapshot(BackgroundTasks(), "leanix", "Demo", file)
    assert too_large.value.status_code == 413
    assert stream.tell() == 17
    with pytest.raises(HTTPException) as invalid:
        await migration.upload_snapshot(
            BackgroundTasks(), "leanix", "Demo", UploadFile(BytesIO(b"X" * 16))
        )
    assert invalid.value.status_code == 400
    assert "does not match" in invalid.value.detail
