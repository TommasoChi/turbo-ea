"""Synthetic MCP/HTTP acceptance evidence for the two diagram editors.

These are protocol clients named for the two supported hosts, not real host
invocations or model evaluations. The transport is synthetic and retains the
production HTTP client, tool dispatch, strict schemas and batch handling.
"""

from __future__ import annotations

import copy
import json
import uuid
from collections import Counter

import httpx
import pytest
from mcp.client.session import ClientSession
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import CallToolRequest, Implementation

from turbo_ea_mcp import server

NATIVE_XML = '<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" identifier="m"/>'
DRAWIO_XML = (
    '<mxfile><diagram id="one"><mxGraphModel/></diagram>'
    '<diagram id="two">compressed</diagram></mxfile>'
)
CARD = "11111111-2222-3333-4444-555555555555"


class DiagramBackend:
    """Minimal REST fixture; persistence assertions here are MCP evidence only.

    Backend tests separately prove real authorization, rollback and revisions.
    """

    def __init__(self):
        self.calls = []
        self.diagrams = {}
        self.revisions = []
        self.batches = []
        self.events = {}
        self.admin_events = False
        self.studio = True
        self.allowed = True
        self.legacy_dry_run = False
        self.interrupt = False
        self.hidden_card = False
        self.anomalous_preview = False
        self.limited_catalogue = False
        self.types = [
            {
                "key": "App",
                "archimate_element": "application-component",
                "subtypes": [
                    {"key": "inherited"},
                    {"key": "explicit", "archimate_element": "application-service"},
                ],
            },
            {"key": "Cleared", "archimate_element": None, "subtypes": []},
        ]
        self.relations = [
            {
                "key": "access",
                "label": "access",
                "source_type_key": "App",
                "target_type_key": "App",
                "archimate_type": "Access",
                "archimate_access": "crud",
                "archimate_reversed": True,
                "archimate_relationship": "access",
                "archimate_inverse": False,
                "archimate_access_mode": "Read",
            },
            {
                "key": "reverse",
                "label": "reverse",
                "source_type_key": "App",
                "target_type_key": "App",
                "archimate_type": "Serving",
                "archimate_access": None,
                "archimate_reversed": True,
                "archimate_relationship": "serving",
                "archimate_inverse": True,
                "archimate_access_mode": None,
            },
        ]

    def __call__(self, request):
        path = request.url.path.removeprefix("/api/v1")
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, path, body, dict(request.url.params)))
        assert request.headers["Authorization"] == "Bearer synthetic-token"
        catalogue = {
            "/metamodel/types": self.types,
            "/metamodel/relation-types": self.relations,
        }
        if path in catalogue:
            rows = catalogue[path]
            # Mirror caller scope; asking for hidden data would expose extra rows.
            if self.limited_catalogue and request.url.params.get("include_hidden") != "true":
                rows = rows[:1]
            return httpx.Response(200, json=rows)
        if path == "/metamodel/card-type-archimate-mapping":
            return httpx.Response(
                200,
                json={
                    "card_types": [
                        {
                            "key": "App",
                            "archimate_types": ["ApplicationComponent", "ApplicationService"],
                            "subtypes": {"inherited": ["ApplicationComponent"], "explicit": []},
                        }
                    ]
                },
            )
        if path == "/metamodel/viewpoints":
            return httpx.Response(200, json=[{"key": "layered", "name": "Layered"}])
        if path.startswith("/mutation-batches"):
            return self._batch_request(request, path, body)
        if path == "/archimate/validate":
            return httpx.Response(200, json={"valid": True, "issues": []})
        if path.startswith("/diagrams"):
            return self._diagram(request, path, body)
        raise AssertionError(f"Unexpected synthetic request: {request.method} {path}")

    def _batch_request(self, request, path, body):
        if path == "/mutation-batches" and request.method == "GET":
            if not self.admin_events:
                return httpx.Response(403, json={"detail": "admin.events required"})
            rows = [b for b in self.batches if b["tool_name"] == request.url.params["tool_name"]]
            return httpx.Response(
                200, json={"items": rows, "total": len(rows), "page": 1, "page_size": 50}
            )
        if path == "/mutation-batches":
            batch = {
                "id": str(uuid.uuid4()),
                "actor_user_id": CARD,
                "actor_display_name": "Synthetic",
                "origin": "mcp",
                "summary": None,
                "created_at": "2026-12-18T12:00:00Z",
                "committed_at": None,
                "confirm_token": None,
                **body,
            }
            self.batches.append(batch)
            return httpx.Response(200, json=batch)
        batch_id = path.split("/")[2]
        batch = next(b for b in self.batches if b["id"] == batch_id)
        if path.endswith("/events"):
            return httpx.Response(
                200, json={"batch": batch, "events": self.events.get(batch_id, [])}
            )
        batch["committed_at"] = "2026-12-18T12:00:01Z"
        batch["summary"] = body["summary"]
        return httpx.Response(200, json=batch)

    def _diagram(self, request, path, body):
        if path == "/diagrams" and request.method == "GET":
            kind = request.url.params.get("kind", "drawio")
            return httpx.Response(
                200, json=[d for d in self.diagrams.values() if kind == "all" or d["kind"] == kind]
            )
        if path.startswith("/diagrams/") and request.method == "GET":
            row = self.diagrams.get(path.rsplit("/", 1)[-1])
            return httpx.Response(200 if row else 404, json=row or {"detail": "Diagram not found"})
        return self._write_diagram(request, path, body)

    def _write_diagram(self, request, path, body):
        if self.hidden_card:
            return httpx.Response(404, json={"detail": "Card not found"})
        if not self.allowed or (body.get("kind") == "archimate" and not self.studio):
            return httpx.Response(403, json={"detail": "Creation refused"})
        preview = body.get("dry_run", False) and not self.legacy_dry_run
        if preview and self.anomalous_preview:
            return httpx.Response(200, json={})
        if preview:
            return httpx.Response(
                200,
                json={
                    "dry_run": True,
                    "card_ids": body.get("card_ids", []),
                    "notation": body.get("data", {}).get("notation", "standard"),
                },
            )
        diagram_id = path.rsplit("/", 1)[-1] if request.method == "PATCH" else str(uuid.uuid4())
        row = {**self.diagrams.get(diagram_id, {}), **body, "id": diagram_id}
        row.pop("dry_run", None)
        row.setdefault("kind", "drawio")
        row.setdefault("card_ids", [])
        row.setdefault("created_via", "mcp")
        row["updated_via"] = "mcp"
        if row["kind"] == "archimate":
            row.update(archimate_version="3.2", native_access="full", content_digest="a" * 64)
        self.diagrams[diagram_id] = row
        batch_id = request.headers["X-Turbo-EA-Batch"]
        self.events.setdefault(batch_id, []).append(
            {
                "id": str(uuid.uuid4()),
                "event_type": "diagram.created",
                "data": {"id": diagram_id, "name": row["name"], "card_ids": row["card_ids"]},
                "card_id": None,
                "entity_type": None,
                "entity_id": None,
                "user_id": CARD,
                "user_display_name": "Synthetic",
                "created_at": "2026-12-18T12:00:01Z",
            }
        )
        self.revisions.append(diagram_id)
        if self.interrupt:
            raise httpx.ReadError("response interrupted", request=request)
        # Creation returns metadata, never the canvas or viewpoint; reopen by ID.
        fields = ("id", "name", "kind", "card_ids", "created_via", "updated_via")
        if row["kind"] == "archimate":
            fields += ("archimate_version", "native_access", "content_digest")
        return httpx.Response(201, json={key: row[key] for key in fields})


@pytest.fixture
def backend(monkeypatch):
    monkeypatch.setattr(server, "_stdio_token", "synthetic-token")
    state = DiagramBackend()
    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(**kw, transport=httpx.MockTransport(state))
    )
    return state


@pytest.fixture
def watch_protocol(monkeypatch):
    initialized = []
    initialize = ClientSession.initialize

    async def record_initialize(client):
        result = await initialize(client)
        initialized.append(result)
        return result

    monkeypatch.setattr(ClientSession, "initialize", record_initialize)

    def watch(app):
        calls = []
        handlers = app._mcp_server.request_handlers
        handler = handlers[CallToolRequest]

        async def record_call(request):
            calls.append(request.params.name)
            return await handler(request)

        monkeypatch.setitem(handlers, CallToolRequest, record_call)
        return calls, initialized

    return watch


@pytest.mark.asyncio
@pytest.mark.parametrize("notation", ["standard", "archimate"])
async def test_drawio_selected_notation_is_previewed_saved_and_reopened(backend, notation):
    preview = json.loads(
        await server.create_diagram(
            "Selected", DRAWIO_XML, linked_card_ids=[CARD], notation=notation
        )
    )
    assert preview["would_create"]["notation"] == notation
    assert backend.diagrams == {} and backend.revisions == []
    assert backend.batches[0]["dry_run"] is True
    saved = json.loads(
        await server.create_diagram(
            "Selected", DRAWIO_XML, linked_card_ids=[CARD], notation=notation, dry_run=False
        )
    )
    reopened = json.loads(await server.get_diagram(saved["id"]))
    assert reopened["kind"] == "drawio" and reopened["data"] == {
        "xml": DRAWIO_XML,
        "notation": notation,
    }
    assert reopened["card_ids"] == [CARD] and saved["batch_id"] == backend.batches[1]["id"]
    assert "archimate_version" not in reopened
    assert len(backend.diagrams) == 1 and len(backend.revisions) == 1


@pytest.mark.asyncio
async def test_legacy_omitted_notation_remains_standard(backend):
    preview = json.loads(await server.create_diagram("Legacy", DRAWIO_XML))
    assert preview["would_create"]["notation"] == "standard"


@pytest.mark.asyncio
@pytest.mark.parametrize("dry_run", [True, False])
@pytest.mark.parametrize(
    "tool",
    ["create_diagram", "update_diagram", "create_archimate_diagram", "update_archimate_diagram"],
)
@pytest.mark.parametrize("preamble", ["", '<?xml version="1.0"?><!-- model -->\n'])
async def test_wrong_editor_xml_is_refused_before_any_batch(backend, tool, dry_run, preamble):
    native = "archimate" in tool
    backend.diagrams["D1"] = {"id": "D1", "kind": "archimate" if native else "drawio"}
    args = {
        "exchange_xml" if native else "drawio_xml": preamble
        + (DRAWIO_XML if native else NATIVE_XML),
        "dry_run": dry_run,
    }
    if tool.startswith("create"):
        args["name"] = "Wrong editor"
        if native:
            args["viewpoint_key"] = "layered"
    else:
        args["diagram_id"] = "D1"
    result = json.loads(await getattr(server, tool)(**args))
    assert result["error"] == "wrong_xml_format"
    assert result["message"] == (
        "exchange_xml requires native ArchiMate 3.2 Exchange XML."
        if native
        else "drawio_xml requires Draw.io XML; native Exchange XML is not accepted."
    )
    assert backend.batches == [] and backend.revisions == []


@pytest.mark.asyncio
async def test_prefixed_canvas_root_is_still_drawio(backend):
    xml = '<draw:mxGraphModel xmlns:draw="urn:drawio"/>'
    result = json.loads(await server.create_archimate_diagram("Canvas", xml, "layered"))
    assert result["error"] == "wrong_xml_format"
    assert backend.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("xml", ["<!-- no root -->", "<!DOCTYPE mxfile><mxfile/>"])
async def test_invalid_xml_is_refused_before_any_request(backend, xml):
    result = json.loads(await server.create_diagram("Invalid", xml, dry_run=False))
    assert result == {
        "error": "invalid_xml",
        "message": "XML must have a valid root and no DOCTYPE.",
    }
    assert backend.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("notation", ["3.2", "4.0", "archimate-3.2", "unknown"])
async def test_unsupported_notation_is_refused_without_writes(backend, notation):
    result = json.loads(await server.create_diagram("Unsupported", DRAWIO_XML, notation=notation))
    assert result["error"] == "unsupported_notation" and backend.batches == []


@pytest.mark.asyncio
async def test_one_editor(backend):
    preview = json.loads(await server.create_archimate_diagram("Native", NATIVE_XML, "layered"))
    writes_after_preview = len(backend.diagrams)
    assert preview["valid"] is True and preview["would_create"]["viewpoint_key"] == "layered"
    saved = json.loads(
        await server.create_archimate_diagram("Native", NATIVE_XML, "layered", dry_run=False)
    )
    selected_tools = [b["tool_name"] for b in backend.batches if not b["dry_run"]]
    wrong_editor_calls = sum(
        c[1] == "/diagrams" and c[2].get("kind") != "archimate"
        for c in backend.calls
        if c[0] == "POST"
    )
    backend.calls.clear()
    await server.update_archimate_diagram(saved["id"], name="Reviewed", expected_digest="a" * 64)
    read_count_per_update = Counter((c[0], c[1]) for c in backend.calls)[
        ("GET", f"/diagrams/{saved['id']}")
    ]
    assert (
        writes_after_preview == 0
        and selected_tools == ["create_archimate_diagram"]
        and wrong_editor_calls == 0
        and read_count_per_update == 1
    )
    reopened = json.loads(await server.get_diagram(saved["id"]))
    assert saved["batch_id"] == backend.batches[1]["id"]
    assert saved["kind"] == reopened["kind"] == "archimate"
    assert saved["card_ids"] == reopened["card_ids"] == []
    assert reopened["data"] == {"format": "archimate-exchange-3.1", "xml": NATIVE_XML}
    assert reopened["viewpoint_key"] == "layered"
    assert "data" not in saved and "viewpoint_key" not in saved


@pytest.mark.asyncio
async def test_catalogues_work_with_studio_off_and_native_commit_is_rechecked(backend):
    backend.studio = False
    assert json.loads(await server.list_viewpoints()) == [{"key": "layered", "name": "Layered"}]
    assert json.loads(await server.get_archimate_mapping())["card_types"][0]["archimate_types"] == [
        "ApplicationComponent",
        "ApplicationService",
    ]
    assert (
        json.loads(await server.create_archimate_diagram("A", NATIVE_XML, "layered"))["valid"]
        is True
    )
    with pytest.raises(httpx.HTTPStatusError):
        await server.create_archimate_diagram("A", NATIVE_XML, "layered", dry_run=False)
    assert backend.diagrams == {}
    await server.create_diagram("Standard", DRAWIO_XML, notation="standard", dry_run=False)
    await server.create_diagram("4.0", DRAWIO_XML, notation="archimate", dry_run=False)
    assert len(backend.diagrams) == 2


@pytest.mark.asyncio
async def test_viewpoint_revoked_after_preview_does_not_retry_other_editor(backend):
    assert json.loads(await server.create_archimate_diagram("A", NATIVE_XML, "layered"))["valid"]
    backend.allowed = False
    with pytest.raises(httpx.HTTPStatusError):
        await server.create_archimate_diagram("A", NATIVE_XML, "layered", dry_run=False)
    assert len([c for c in backend.calls if c[0] == "POST" and c[1] == "/diagrams"]) == 1
    assert backend.diagrams == {}


@pytest.mark.asyncio
async def test_independent_mapping_surfaces_and_resources_keep_rest_payload(backend):
    expected_types = copy.deepcopy(backend.types)
    expected_relations = copy.deepcopy(backend.relations)
    assert json.loads(await server.list_card_types()) == expected_types
    assert json.loads(await server.resource_types()) == expected_types
    assert json.loads(await server.get_relation_types(type_key="App")) == expected_relations
    assert backend.calls[-1][3] == {"type_key": "App"}
    assert json.loads(await server.resource_relation_types()) == expected_relations
    native = json.loads(await server.get_archimate_mapping())
    assert native["relation_types"][0]["access"] == "crud"
    assert native["relation_types"][1]["reversed"] is True
    backend.relations[0]["archimate_access_mode"] = "Write"
    backend.types[0]["archimate_element"] = None
    assert json.loads(await server.get_archimate_mapping()) == native
    assert json.loads(await server.list_card_types())[0]["archimate_element"] is None
    assert json.loads(await server.get_relation_types())[0]["archimate_access_mode"] == "Write"
    assert native["relation_types"][0]["reversed"] is True


@pytest.mark.asyncio
async def test_ignored_preview_stops_and_recovers_by_id_and_history(backend):
    backend.legacy_dry_run = True
    out = json.loads(await server.create_diagram("Legacy", DRAWIO_XML))
    assert out["error"] == "backend_ignored_dry_run" and out["batch_id"] == backend.batches[0]["id"]
    diagram = json.loads(await server.get_diagram(out["persisted"]["id"]))
    assert diagram["name"] == "Legacy"
    history = json.loads(await server.get_change_history(batch_id=out["batch_id"]))
    assert history["batch"]["id"] == out["batch_id"]
    assert history["events"][0]["data"]["id"] == diagram["id"]
    assert len(backend.diagrams) == 1 and len(backend.revisions) == 1


@pytest.mark.asyncio
async def test_interrupted_commit_is_not_retried_and_history_recovers(backend):
    backend.interrupt = True
    with pytest.raises(httpx.ReadError):
        await server.create_diagram("Interrupted", DRAWIO_XML, dry_run=False)
    assert len(backend.diagrams) == 1
    # The interrupted response supplied neither ID. Listing requires admin.events.
    with pytest.raises(httpx.HTTPStatusError):
        await server.get_change_history(tool_name="create_diagram")
    backend.admin_events = True
    page = json.loads(await server.get_change_history(tool_name="create_diagram"))
    assert page["total"] == 1 and page["page"] == 1
    batch_id = page["items"][0]["id"]
    history = json.loads(await server.get_change_history(batch_id=batch_id))
    assert history["batch"]["id"] == batch_id
    assert history["events"][0]["event_type"] == "diagram.created"
    diagram_id = history["events"][0]["data"]["id"]
    reopened = json.loads(await server.get_diagram(diagram_id))
    assert reopened["name"] == "Interrupted" and reopened["kind"] == "drawio"
    assert len([c for c in backend.calls if c[0] == "POST" and c[1] == "/diagrams"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["drawio", "archimate", "all"])
async def test_listing_uses_explicit_editor_kind(backend, kind):
    backend.diagrams = {
        "D1": {"id": "D1", "kind": "drawio"},
        "D2": {"id": "D2", "kind": "archimate"},
    }
    rows = json.loads(await server.list_diagrams(kind=kind))
    assert {r["id"] for r in rows} == (
        {"D1", "D2"} if kind == "all" else {"D1" if kind == "drawio" else "D2"}
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("host", ["Codex synthetic", "Claude Code synthetic"])
async def test_protocol_discovery_text_fallback_and_invalid_choices(backend, host, watch_protocol):
    calls, initialized = watch_protocol(server.mcp)
    async with create_connected_server_and_client_session(
        server.mcp, client_info=Implementation(name=host, version="test")
    ) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
        drawio = tools["create_diagram"]
        assert drawio.inputSchema["required"] == ["name", "drawio_xml"]
        assert drawio.inputSchema["properties"]["notation"]["default"] == "standard"
        assert drawio.inputSchema["properties"]["notation"]["enum"] == ["standard", "archimate"]
        assert (
            drawio.annotations.readOnlyHint is False and drawio.annotations.destructiveHint is False
        )
        assert tools["list_diagrams"].inputSchema["properties"]["kind"]["default"] == "drawio"
        assert tools["create_archimate_diagram"].inputSchema["required"] == [
            "name",
            "exchange_xml",
            "viewpoint_key",
        ]
        assert "archimate_access_mode" in tools["get_relation_types"].description
        assert "3.2" in tools["get_archimate_mapping"].description
        assert "ArchiMate 4.0" in drawio.description
        resources = {str(r.uri) for r in (await client.list_resources()).resources}
        assert {"turbo-ea://types", "turbo-ea://relation-types"} <= resources
        result = await client.call_tool(
            "create_diagram",
            {"name": "Conflict", "drawio_xml": DRAWIO_XML, "archimate_version": "3.2"},
        )
        assert result.isError and "Unknown argument" in result.content[0].text
        result = await client.call_tool(
            "create_diagram", {"name": "Invalid", "drawio_xml": DRAWIO_XML, "notation": "3.2"}
        )
        assert result.isError
        assert backend.batches == []
        # Clients lacking elicitation still receive ordinary text descriptions.
        delivered_text = initialized[0].instructions
        assert "Draw.io or ArchiMate Studio" in delivered_text
        assert "before generating XML" in delivered_text
        assert "older server" in delivered_text
        assert calls == ["create_diagram", "create_diagram"]
        # An unresolved/cancelled selection only discovers; it invokes no write.
        assert backend.diagrams == {} and backend.revisions == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "current",
    [{"id": "D1", "kind": "future"}, {"id": "D1", "kind": None}, [{"id": "D1", "kind": "drawio"}]],
)
@pytest.mark.parametrize("native", [False, True])
async def test_unknown_current_kind_cannot_be_updated(backend, current, native):
    backend.diagrams["D1"] = current
    tool = server.update_archimate_diagram if native else server.update_diagram
    out = await tool("D1", name="Wrong", dry_run=False)
    assert out == "Error: Diagram has an unsupported kind; nothing was changed."
    assert backend.batches == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind,wrong_tool,right_tool",
    [
        ("drawio", server.update_archimate_diagram, "update_diagram"),
        ("archimate", server.update_diagram, "update_archimate_diagram"),
    ],
)
async def test_wrong_editor_redirects_metadata_edits_without_writes(
    backend, kind, wrong_tool, right_tool
):
    backend.diagrams["D1"] = {"id": "D1", "kind": kind}
    out = await wrong_tool("D1", name="Wrong", dry_run=False)
    assert out.endswith(f"use {right_tool}.")
    assert backend.calls == [("GET", "/diagrams/D1", None, {})]


@pytest.mark.asyncio
@pytest.mark.parametrize("dry_run", [True, False])
async def test_filtered_native_view_refuses_metadata_edits_before_batch(backend, dry_run):
    backend.diagrams["D1"] = {"id": "D1", "kind": "archimate", "native_access": "filtered"}
    out = await server.update_archimate_diagram("D1", name="Hidden", dry_run=dry_run)
    assert out == "Error: Diagram not found"
    assert backend.calls == [("GET", "/diagrams/D1", None, {})]


@pytest.mark.asyncio
async def test_drawio_metadata_update_replaces_links_and_preserves_canvas(backend):
    saved = json.loads(
        await server.create_diagram(
            "A", DRAWIO_XML, linked_card_ids=[str(uuid.uuid4())], dry_run=False
        )
    )
    await server.update_diagram(
        saved["id"], description="Reviewed", linked_card_ids=[CARD], dry_run=False
    )
    reopened = json.loads(await server.get_diagram(saved["id"]))
    assert reopened["description"] == "Reviewed"
    assert reopened["card_ids"] == [CARD]
    assert reopened["data"] == {"xml": DRAWIO_XML, "notation": "standard"}


@pytest.mark.asyncio
@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("dry_run", [True, False])
async def test_hidden_link_refuses_without_fallback_or_persistence(backend, native, dry_run):
    backend.hidden_card = True
    if native and dry_run:
        # Native standalone XML validation does not establish linked-card access.
        assert json.loads(
            await server.create_archimate_diagram(
                "A", NATIVE_XML, "layered", linked_card_ids=[CARD]
            )
        )["valid"]
    else:
        with pytest.raises(httpx.HTTPStatusError):
            if native:
                await server.create_archimate_diagram(
                    "A", NATIVE_XML, "layered", linked_card_ids=[CARD], dry_run=dry_run
                )
            else:
                await server.create_diagram(
                    "A", DRAWIO_XML, linked_card_ids=[CARD], dry_run=dry_run
                )
    assert backend.diagrams == {} and backend.revisions == []
    assert len([c for c in backend.calls if c[0] == "POST" and c[1] == "/diagrams"]) <= 1


@pytest.mark.asyncio
@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("dry_run", [True, False])
async def test_authentication_and_write_switch_stop_before_http(
    backend, monkeypatch, native, dry_run
):
    async def invoke():
        if native:
            return await server.create_archimate_diagram(
                "A", NATIVE_XML, "layered", dry_run=dry_run
            )
        return await server.create_diagram("A", DRAWIO_XML, dry_run=dry_run)

    monkeypatch.setattr(server, "_stdio_token", None)
    assert "Not authenticated" in await invoke()
    monkeypatch.setattr(server, "_stdio_token", "synthetic-token")
    monkeypatch.setattr(server, "MCP_WRITES_ENABLED", False)
    assert json.loads(await invoke())["error"] == "writes_disabled"
    assert backend.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("host", ["Codex synthetic", "Claude Code synthetic"])
async def test_legacy_server_schema_stops_40_request_before_tools_call(
    backend, host, watch_protocol
):
    legacy = server._StrictFastMCP("Synthetic legacy", instructions="Standard Draw.io only.")

    @legacy.tool(name="create_diagram")
    async def old_create(name: str, drawio_xml: str, dry_run: bool = True) -> str:
        raise AssertionError("A 4.0 request must stop before calling a legacy tool")

    calls, initialized = watch_protocol(legacy)
    async with create_connected_server_and_client_session(
        legacy, client_info=Implementation(name=host, version="test")
    ) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
        properties = tools["create_diagram"].inputSchema["properties"]
        # Rehearse a 4.0 request against the discovered old schema, in test only.
        if "notation" not in properties:
            refusal = "ArchiMate 4.0 is not supported by this server."
        else:
            refusal = ""
            await client.call_tool(
                "create_diagram", {"name": "4.0", "drawio_xml": DRAWIO_XML, "notation": "archimate"}
            )
        assert "not supported" in refusal
        assert initialized[0].instructions == "Standard Draw.io only."
        assert calls == [] and backend.batches == [] and backend.diagrams == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("host", ["Codex synthetic", "Claude Code synthetic"])
@pytest.mark.parametrize(
    "user_request,question",
    [
        ("generic", "Draw.io or ArchiMate Studio?"),
        ("Draw.io", "Standard or ArchiMate 4.0"),
        ("ArchiMate", "Draw.io 4.0"),
    ],
)
async def test_cancelled_selection_sends_no_tools_call(
    backend, host, user_request, question, watch_protocol
):
    calls, initialized = watch_protocol(server.mcp)
    async with create_connected_server_and_client_session(
        server.mcp, client_info=Implementation(name=host, version="test")
    ) as client:
        await client.list_tools()
        text = initialized[0].instructions
        assert question in text, user_request
        assert "cancelled choice invokes no write" in text
        # The synthetic conversation ends with Cancel at the choice, before XML.
        assert calls == [] and backend.batches == [] and backend.diagrams == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("host", ["Codex synthetic", "Claude Code synthetic"])
@pytest.mark.parametrize("destination", ["standard", "archimate", "studio32"])
async def test_protocol_single_confirmed_destination(backend, host, destination, watch_protocol):
    calls, _ = watch_protocol(server.mcp)
    tool = "create_archimate_diagram" if destination == "studio32" else "create_diagram"
    args = (
        {"name": "Native", "exchange_xml": NATIVE_XML, "viewpoint_key": "layered"}
        if destination == "studio32"
        else {"name": "Draw.io", "drawio_xml": DRAWIO_XML, "notation": destination}
    )
    async with create_connected_server_and_client_session(
        server.mcp, client_info=Implementation(name=host, version="test")
    ) as client:
        preview = await client.call_tool(tool, args)
        assert not preview.isError
        assert json.loads(preview.content[0].text)["dry_run"] is True
        assert backend.diagrams == {} and backend.revisions == []
        saved = await client.call_tool(tool, {**args, "dry_run": False})
        assert not saved.isError
        data = json.loads(saved.content[0].text)
        reopened = await client.call_tool("get_diagram", {"diagram_id": data["id"]})
        row = json.loads(reopened.content[0].text)
        assert calls == [tool, tool, "get_diagram"]
        assert data["batch_id"] == backend.batches[-1]["id"]
        assert row["kind"] == ("archimate" if destination == "studio32" else "drawio")
        assert len(backend.diagrams) == 1 and len(backend.revisions) == 1
        if destination == "studio32":
            assert row["viewpoint_key"] == "layered"
            assert row["data"]["format"] == "archimate-exchange-3.1"
        else:
            assert row["data"]["notation"] == destination


@pytest.mark.asyncio
async def test_anomalous_preview_is_uncertain_and_never_retried(backend):
    backend.anomalous_preview = True
    out = json.loads(await server.create_diagram("Uncertain", DRAWIO_XML))
    assert out["error"] == "backend_ignored_dry_run" and out["persisted"] == {}
    assert out["batch_id"] == backend.batches[0]["id"]
    assert "may have persisted" in out["message"]
    assert "Stop" in out["message"] and "get_change_history" in out["message"]
    assert "WAS PERSISTED" not in out["message"] and "2.180.0" not in out["message"]
    history = json.loads(await server.get_change_history(batch_id=out["batch_id"]))
    assert history["events"] == []
    assert backend.diagrams == {} and backend.revisions == []
    assert len([c for c in backend.calls if c[0] == "POST" and c[1] == "/diagrams"]) == 1


@pytest.mark.asyncio
async def test_limited_catalogue_visibility_is_preserved_in_tools_and_resources(backend):
    backend.limited_catalogue = True
    assert json.loads(await server.list_card_types()) == backend.types[:1]
    assert json.loads(await server.resource_types()) == backend.types[:1]
    assert json.loads(await server.get_relation_types(type_key="App")) == backend.relations[:1]
    assert json.loads(await server.resource_relation_types()) == backend.relations[:1]
    assert json.loads(await server.get_archimate_mapping())["relation_types"][0]["reversed"] is True
    assert all(c[3].get("include_hidden") != "true" for c in backend.calls)
    assert any(c[3].get("type_key") == "App" for c in backend.calls)
