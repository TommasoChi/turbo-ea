"""Byte caps for BPMN writes and best-effort previews, without a running database."""

from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import pytest
from fastapi import HTTPException, UploadFile

from app.api.v1 import bpm, bpm_workflow
from app.schemas.bpm import DiagramSave, ProcessFlowVersionCreate, ProcessFlowVersionUpdate
from app.schemas.common import SavedReportCreate, SavedReportUpdate

MIB = 1024**2
XML_LIMIT = 10 * MIB
PROCESS_ID = str(UUID(int=1))


def _xml(size: int) -> str:
    # Include a multibyte character so an implementation counting characters fails.
    return "<x>" + "\u00e9" + "a" * (size - 9) + "</x>"


@pytest.mark.parametrize(
    "schema", [DiagramSave, ProcessFlowVersionCreate, ProcessFlowVersionUpdate]
)
def test_bpmn_fields_and_optional_preview(schema):
    for name in ("bpmn_xml", "svg_thumbnail"):
        field = schema.model_json_schema()["properties"][name]
        part = field.get("anyOf", [field])[0]
        assert part["maxLength"] == part["x-maxBytes"] == XML_LIMIT
    xml = _xml(XML_LIMIT)
    assert schema(bpmn_xml=xml, svg_thumbnail=xml).svg_thumbnail == xml
    result = schema(bpmn_xml=xml, svg_thumbnail=xml + "X")
    assert result.bpmn_xml == xml
    assert result.svg_thumbnail is None


@pytest.mark.parametrize("schema", [SavedReportCreate, SavedReportUpdate])
def test_report_thumbnail_includes_data_url_prefix(schema):
    limit = 2 * MIB
    part = schema.model_json_schema()["properties"]["thumbnail"]["anyOf"][0]
    assert part["maxLength"] == part["x-maxBytes"] == limit
    prefix = "data:image/png;base64,"
    image = prefix + "a" * (limit - len(prefix))
    fields: dict[str, object] = {"config": {"view": "costs"}}
    if schema is SavedReportCreate:
        fields.update(name="Costs", report_type="cost")
    assert schema(**fields, thumbnail=image).thumbnail == image
    result = schema(**fields, thumbnail=image + "X").model_dump(exclude_unset=True)
    assert result["thumbnail"] is None
    assert result["config"] == fields["config"]
    assert "thumbnail" not in schema(**fields).model_dump(exclude_unset=True)


@pytest.fixture
def allow_edits(monkeypatch):
    permission = AsyncMock()
    monkeypatch.setattr(bpm.PermissionService, "require_permission", permission)
    monkeypatch.setattr(bpm, "_get_process_or_404", AsyncMock())
    return permission


async def test_import_reads_only_the_limit_plus_one_after_access_check(monkeypatch, allow_edits):
    upload = AsyncMock()
    upload.read.return_value = b"x" * (XML_LIMIT + 1)
    parse = Mock()
    monkeypatch.setattr(bpm, "parse_bpmn", parse)
    allow_edits.side_effect = HTTPException(403)
    with pytest.raises(HTTPException) as denied:
        await bpm.import_bpmn(PROCESS_ID, upload, AsyncMock(), Mock())
    assert denied.value.status_code == 403
    upload.read.assert_not_awaited()
    allow_edits.side_effect = None
    with pytest.raises(HTTPException) as large:
        await bpm.import_bpmn(PROCESS_ID, upload, AsyncMock(), Mock())
    assert large.value.status_code == 413
    upload.read.assert_awaited_once_with(XML_LIMIT + 1)
    parse.assert_not_called()


async def test_import_accepts_exact_limit_and_preserves_invalid_file_error(
    monkeypatch, allow_edits
):
    xml = _xml(XML_LIMIT)
    save = AsyncMock(return_value={"version": 1})
    monkeypatch.setattr(bpm, "_save_diagram", save)
    monkeypatch.setattr(bpm, "parse_bpmn", Mock())
    assert await bpm.import_bpmn(
        PROCESS_ID, UploadFile(BytesIO(xml.encode())), AsyncMock(), Mock()
    ) == {"version": 1}
    assert save.await_args is not None
    assert save.await_args.args[3].bpmn_xml == xml
    with pytest.raises(HTTPException) as invalid:
        await bpm.import_bpmn(PROCESS_ID, UploadFile(BytesIO(b"\xff")), AsyncMock(), Mock())
    assert invalid.value.status_code == 400
    save.assert_awaited_once()


async def test_save_checks_bytes_before_parsing_and_returns_real_byte_count(
    monkeypatch, allow_edits
):
    parse = Mock(return_value=SimpleNamespace(elements=[]))
    monkeypatch.setattr(bpm, "parse_bpmn", parse)
    monkeypatch.setattr(bpm, "validate_bpmn_element_ids", Mock())
    monkeypatch.setattr(bpm, "sync_process_elements", AsyncMock(return_value=[]))
    monkeypatch.setattr(bpm, "sync_process_message_flows", AsyncMock())
    monkeypatch.setattr(bpm, "sync_element_relations", AsyncMock())
    db = Mock(begin_nested=AsyncMock(), execute=AsyncMock(return_value=Mock()))
    db.execute.return_value.scalar_one_or_none.return_value = None
    xml = _xml(XML_LIMIT)
    with pytest.raises(HTTPException) as large:
        await bpm.save_diagram(PROCESS_ID, DiagramSave(bpmn_xml=xml + "X"), db, Mock())
    assert large.value.status_code == 413
    parse.assert_not_called()
    result = await bpm.save_diagram(PROCESS_ID, DiagramSave(bpmn_xml=xml, dry_run=True), db, Mock())
    assert result["bpmn_xml_bytes"] == XML_LIMIT
    parse.assert_called_once_with(xml)


@pytest.fixture
def draft_edits(monkeypatch):
    monkeypatch.setattr(bpm_workflow, "_get_process_or_404", AsyncMock())
    monkeypatch.setattr(bpm_workflow, "_can_edit_draft", AsyncMock(return_value=True))
    monkeypatch.setattr(bpm_workflow, "_version_response", lambda version: {})
    monkeypatch.setattr(bpm_workflow, "_next_revision", AsyncMock(return_value=2))
    monkeypatch.setattr(bpm_workflow, "_validate_draft_ids", Mock())
    version = SimpleNamespace(
        status="draft",
        id=UUID(int=2),
        bpmn_xml="<old/>",
        svg_thumbnail="old",
        draft_element_links={"id": {}},
    )
    result = Mock()
    result.scalar_one_or_none.return_value = version
    db = Mock(execute=AsyncMock(return_value=result), commit=AsyncMock())
    return db, version


async def test_draft_checks_supplied_xml_before_parsing(draft_edits):
    db, version = draft_edits
    xml = _xml(XML_LIMIT)
    with pytest.raises(HTTPException) as create:
        await bpm_workflow.create_draft(
            PROCESS_ID, ProcessFlowVersionCreate(bpmn_xml=xml + "X"), db, Mock()
        )
    assert create.value.status_code == 413
    with pytest.raises(HTTPException) as update:
        await bpm_workflow.update_draft(
            PROCESS_ID, str(version.id), ProcessFlowVersionUpdate(bpmn_xml=xml + "X"), db, Mock()
        )
    assert update.value.status_code == 413
    db.commit.assert_not_awaited()
    assert version.bpmn_xml == "<old/>"
    await bpm_workflow.update_draft(
        PROCESS_ID,
        str(version.id),
        ProcessFlowVersionUpdate(bpmn_xml=xml, svg_thumbnail=xml + "X"),
        db,
        Mock(),
    )
    assert version.bpmn_xml == xml
    assert version.svg_thumbnail is None


async def test_draft_can_reuse_existing_xml_without_new_payload(draft_edits):
    db, version = draft_edits
    version.bpmn_xml = _xml(XML_LIMIT + 1)
    await bpm_workflow.create_draft(
        PROCESS_ID, ProcessFlowVersionCreate(bpmn_xml="", based_on_id=str(version.id)), db, Mock()
    )
    assert db.add.call_args.args[0].bpmn_xml == version.bpmn_xml
    assert db.add.call_args.args[0].svg_thumbnail == version.svg_thumbnail
    await bpm_workflow.update_draft(
        PROCESS_ID, str(version.id), ProcessFlowVersionUpdate(), db, Mock()
    )
    assert version.svg_thumbnail == "old"


def test_openapi_documents_large_bpmn_errors():
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(bpm.router)
    app.include_router(bpm_workflow.router)
    paths = app.openapi()["paths"]
    for method, suffix in [
        ("put", "diagram"),
        ("post", "diagram/import"),
        ("post", "flow/drafts"),
        ("patch", "flow/versions/{version_id}"),
    ]:
        response = paths["/bpm/processes/{process_id}/" + suffix][method]["responses"]["413"]
        assert "10 MiB" in response["description"]
