"""ArchiMate tools: the type mapping, Exchange-format diagram create/update, kind filter."""

# ruff: noqa: E501, the ArchiMate element-name lists are long literals

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from turbo_ea_mcp import server

XML = '<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" identifier="m"/>'


@pytest.fixture
def fake_token(monkeypatch):
    monkeypatch.setattr(server, "_stdio_token", "test-token")
    yield "test-token"


_GET_ARCHIMATE = AsyncMock(return_value={"kind": "archimate", "name": "A", "data": {"xml": XML}})


def _route_writes_through_batch(patch_response: dict):
    """POST/PATCH routers for a tool that runs inside ``mutation_batch``."""
    post_calls: list = []
    patch_calls: list = []

    async def post_router(path, json=None):
        post_calls.append((path, json))
        if path.endswith("/commit"):
            return {"id": "B-001", "committed_at": "now"}
        if path.startswith("/mutation-batches"):
            return {"id": "B-001", "dry_run": (json or {}).get("dry_run", False)}
        return {}

    async def patch_router(path, json=None):
        patch_calls.append((path, json))
        return patch_response

    return post_router, patch_router, post_calls, patch_calls


def _routed_post(responses: dict):
    """A POST router: the mutation batch's own calls are answered, every other path by ``responses``."""
    calls: list = []

    async def post(path, json=None):
        if path.endswith("/commit"):
            return {"id": "B-001", "committed_at": "now"}
        if path.startswith("/mutation-batches"):
            return {"id": "B-001", "dry_run": (json or {}).get("dry_run", False)}
        calls.append((path, json))
        return responses[path]

    return AsyncMock(side_effect=post), calls


class TestGetArchimateMapping:
    @pytest.mark.asyncio
    async def test_combines_types_and_relations_into_a_compact_mapping(self, fake_token):
        card_type_mapping = {
            "card_types": [
                {
                    "key": "Application",
                    "archimate_types": ["ApplicationComponent"],
                    "subtypes": {"microservice": ["ApplicationComponent"]},
                },
                {"key": "BusinessContext", "archimate_types": [], "subtypes": {}},
            ]
        }
        rels = [
            {
                "key": "relAppToITC",
                "label": "uses",
                "source_type_key": "Application",
                "target_type_key": "ITComponent",
                "archimate_type": "Serving",
                "archimate_reversed": True,
                "archimate_access": None,
            }
        ]
        get = AsyncMock(side_effect=[card_type_mapping, rels])
        with patch.object(server.TurboEAClient, "get", get):
            out = json.loads(await server.get_archimate_mapping())
        assert get.await_args_list[0].args == ("/metamodel/card-type-archimate-mapping",)
        assert get.await_args_list[1].args == ("/metamodel/relation-types",)
        assert out["card_types"] == [
            {
                "key": "Application",
                "archimate_types": ["ApplicationComponent"],
                "subtypes": {"microservice": ["ApplicationComponent"]},
            },
            {"key": "BusinessContext", "archimate_types": [], "subtypes": {}},
        ]
        assert out["relation_types"] == [
            {
                "key": "relAppToITC",
                "label": "uses",
                "source": "Application",
                "target": "ITComponent",
                "archimate_type": "Serving",
                "reversed": True,
                "access": None,
            }
        ]
        assert (
            "Serving" in out["notes"]["relationship_types"]
            and "BusinessActor" in out["notes"]["element_types"]
        )

    @pytest.mark.asyncio
    async def test_missing_archimate_fields_and_null_subtypes_degrade_to_defaults(self, fake_token):
        card_type_mapping = {"card_types": [{"key": "T"}]}
        rels = [{"key": "r", "label": "R", "source_type_key": "A", "target_type_key": "B"}]
        with patch.object(
            server.TurboEAClient, "get", AsyncMock(side_effect=[card_type_mapping, rels])
        ):
            out = json.loads(await server.get_archimate_mapping())
        assert out["card_types"] == [{"key": "T", "archimate_types": [], "subtypes": {}}]
        assert out["relation_types"][0]["reversed"] is False
        assert out["relation_types"][0]["archimate_type"] is None
        assert out["relation_types"][0]["access"] is None

    @pytest.mark.asyncio
    async def test_unauthenticated(self, monkeypatch):
        monkeypatch.setattr(server, "_stdio_token", None)
        assert await server.get_archimate_mapping() == "Error: Not authenticated. Please reconnect."

    def test_is_read_only(self):
        tool = server.mcp._tool_manager._tools["get_archimate_mapping"]
        assert tool.annotations.readOnlyHint is True

    def test_the_valid_name_lists_are_exactly_the_taxonomy(self):
        # Pinned in full (not only by size) so a typo in one name is caught here.
        assert (
            server.ARCHIMATE_RELATIONSHIP_TYPES
            == (
                "Composition Aggregation Assignment Realization Serving Access Influence "
                "Triggering Flow Specialization Association"
            ).split()
        )
        assert (
            server.ARCHIMATE_ELEMENT_TYPES
            == (
                "AndJunction ApplicationCollaboration ApplicationComponent ApplicationEvent "
                "ApplicationFunction ApplicationInteraction ApplicationInterface ApplicationProcess "
                "ApplicationService Artifact Assessment BusinessActor BusinessCollaboration "
                "BusinessEvent BusinessFunction BusinessInteraction BusinessInterface BusinessObject "
                "BusinessProcess BusinessRole BusinessService Capability CommunicationNetwork "
                "Constraint Contract CourseOfAction DataObject Deliverable Device DistributionNetwork "
                "Driver Equipment Facility Gap Goal Grouping ImplementationEvent Location Material "
                "Meaning Node OrJunction Outcome Path Plateau Principle Product Representation "
                "Requirement Resource Stakeholder SystemSoftware TechnologyCollaboration "
                "TechnologyEvent TechnologyFunction TechnologyInteraction TechnologyInterface "
                "TechnologyProcess TechnologyService Value ValueStream WorkPackage"
            ).split()
        )

    def test_the_valid_name_lists_match_the_backend_taxonomy(self):
        assert len(server.ARCHIMATE_ELEMENT_TYPES) == 62
        assert server.ARCHIMATE_ELEMENT_TYPES == sorted(server.ARCHIMATE_ELEMENT_TYPES)
        assert {
            "BusinessActor",
            "ApplicationComponent",
            "Grouping",
            "Location",
            "AndJunction",
            "OrJunction",
        } <= set(server.ARCHIMATE_ELEMENT_TYPES)
        assert len(server.ARCHIMATE_RELATIONSHIP_TYPES) == 11
        assert {"Composition", "Serving", "Access", "Association"} <= set(
            server.ARCHIMATE_RELATIONSHIP_TYPES
        )


class TestCreateArchimateDiagram:
    @pytest.mark.asyncio
    async def test_create_leaves_omitted_links_to_the_xml_and_returns_digest(self, fake_token):
        created = {"id": "d1", "content_digest": "a" * 64}
        post, calls = _routed_post({"/diagrams": created})
        with patch.object(server.TurboEAClient, "post", post):
            out = json.loads(
                await server.create_archimate_diagram("A", XML, "layered", dry_run=False)
            )
        assert "card_ids" not in calls[0][1]
        assert out["content_digest"] == created["content_digest"]

    @pytest.mark.asyncio
    async def test_dry_run_validates_and_never_creates(self, fake_token):
        verdict = {
            "valid": False,
            "issues": [{"code": "unknown_element_type", "message": "m", "ref": "a"}],
        }
        post, calls = _routed_post({"/archimate/validate": verdict})
        with patch.object(server.TurboEAClient, "post", post):
            out = json.loads(await server.create_archimate_diagram("A", XML, "layered"))
        assert calls == [("/archimate/validate", {"xml": XML})]
        assert out["dry_run"] is True and out["valid"] is False
        assert out["batch_id"] == "B-001"
        assert out["issues"][0]["code"] == "unknown_element_type"
        assert out["would_create"] == {
            "name": "A",
            "description": "",
            "linked_card_ids": None,
            "kind": "archimate",
            "viewpoint_key": "layered",
        }

    @pytest.mark.asyncio
    async def test_preview_keeps_explicit_empty_links_distinct_from_xml_derivation(
        self, fake_token
    ):
        post, _ = _routed_post({"/archimate/validate": {"valid": True, "issues": []}})
        with patch.object(server.TurboEAClient, "post", post):
            preview = await server.create_archimate_diagram("A", XML, "layered", linked_card_ids=[])
        assert json.loads(preview)["would_create"]["linked_card_ids"] == []

    @pytest.mark.asyncio
    async def test_dry_run_echoes_the_description_and_links(self, fake_token):
        post, _ = _routed_post({"/archimate/validate": {"valid": True, "issues": []}})
        with patch.object(server.TurboEAClient, "post", post):
            out = json.loads(
                await server.create_archimate_diagram(
                    "A", XML, "layered", description="d", linked_card_ids=["c1"]
                )
            )
        assert out["valid"] is True and out["issues"] == []
        assert out["would_create"]["description"] == "d"
        assert out["would_create"]["linked_card_ids"] == ["c1"]

    @pytest.mark.asyncio
    async def test_commit_posts_the_diagram_with_kind_format_and_viewpoint(self, fake_token):
        post, calls = _routed_post({"/diagrams": {"id": "d1"}})
        with patch.object(server.TurboEAClient, "post", post):
            out = json.loads(
                await server.create_archimate_diagram(
                    "A",
                    XML,
                    viewpoint_key="layered",
                    description="x",
                    linked_card_ids=["c1"],
                    dry_run=False,
                )
            )
        assert calls == [
            (
                "/diagrams",
                {
                    "name": "A",
                    "description": "x",
                    "kind": "archimate",
                    "viewpoint_key": "layered",
                    "data": {"format": "archimate-exchange-3.1", "xml": XML},
                    "card_ids": ["c1"],
                },
            )
        ]
        assert out == {"id": "d1", "batch_id": "B-001"}

    @pytest.mark.asyncio
    async def test_commit_without_description_and_explicit_empty_links(self, fake_token):
        post, calls = _routed_post({"/diagrams": {"id": "d1"}})
        with patch.object(server.TurboEAClient, "post", post):
            await server.create_archimate_diagram(
                "A", XML, "layered", linked_card_ids=[], dry_run=False
            )
        body = calls[0][1]
        assert body["description"] is None and body["card_ids"] == []
        assert body["viewpoint_key"] == "layered"

    def test_viewpoint_key_is_a_required_parameter(self):
        import inspect

        param = inspect.signature(server.create_archimate_diagram).parameters["viewpoint_key"]
        assert param.default is inspect.Parameter.empty
        assert "list_viewpoints" in (
            server.mcp._tool_manager._tools["create_archimate_diagram"].description
        )

    @pytest.mark.asyncio
    async def test_commit_is_blocked_when_writes_are_disabled(self, fake_token, monkeypatch):
        monkeypatch.setattr(server, "_writes_disabled_message", lambda: "writes off")
        assert (
            await server.create_archimate_diagram("A", XML, "layered", dry_run=False)
            == "writes off"
        )

    @pytest.mark.asyncio
    async def test_dry_run_is_blocked_when_writes_are_disabled(self, fake_token, monkeypatch):
        monkeypatch.setattr(server, "_writes_disabled_message", lambda: "writes off")
        post = AsyncMock()
        with patch.object(server.TurboEAClient, "post", post):
            assert await server.create_archimate_diagram("A", XML, "layered") == "writes off"
        post.assert_not_called()

    @pytest.mark.asyncio
    async def test_unauthenticated(self, monkeypatch):
        monkeypatch.setattr(server, "_stdio_token", None)
        assert (
            await server.create_archimate_diagram("A", XML, "layered")
            == "Error: Not authenticated. Please reconnect."
        )

    def test_is_an_additive_write(self):
        ann = server.mcp._tool_manager._tools["create_archimate_diagram"].annotations
        assert ann.readOnlyHint is False and not ann.destructiveHint


class TestListViewpoints:
    @pytest.mark.asyncio
    async def test_returns_the_catalog_from_the_metamodel(self, fake_token):
        catalog = [{"key": "layered", "name": "Layered", "objects": ["BusinessActor"]}]
        get = AsyncMock(return_value=catalog)
        with patch.object(server.TurboEAClient, "get", get):
            out = json.loads(await server.list_viewpoints())
        get.assert_awaited_once_with("/metamodel/viewpoints")
        assert out == catalog

    @pytest.mark.asyncio
    async def test_unauthenticated(self, monkeypatch):
        monkeypatch.setattr(server, "_stdio_token", None)
        assert await server.list_viewpoints() == "Error: Not authenticated. Please reconnect."

    def test_is_read_only(self):
        tool = server.mcp._tool_manager._tools["list_viewpoints"]
        assert tool.annotations.readOnlyHint is True


class TestUpdateArchimateDiagram:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("dry_run", [True, False])
    async def test_filtered_diagram_refuses_stale_update_before_batch(self, fake_token, dry_run):
        get = AsyncMock(return_value={"kind": "archimate", "native_access": "filtered"})
        post, _ = _routed_post({})
        update = AsyncMock(return_value={})
        with (
            patch.object(server.TurboEAClient, "get", get),
            patch.object(server.TurboEAClient, "post", post),
            patch.object(server.TurboEAClient, "patch", update),
        ):
            result = await server.update_archimate_diagram(
                "d1", name="Old name", expected_digest="a" * 64, dry_run=dry_run
            )
        assert result == "Error: Diagram not found"
        get.assert_awaited_once_with("/diagrams/d1")
        post.assert_not_awaited()
        update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_stale_digest_is_forwarded_without_retry(self, fake_token):
        reviewed = "a" * 64
        get = AsyncMock(return_value={"kind": "archimate", "content_digest": "b" * 64})
        post, _ = _routed_post({})
        conflict = httpx.HTTPStatusError(
            "diagram_changed",
            request=httpx.Request("PATCH", "https://example.test/diagrams/d1"),
            response=httpx.Response(409),
        )
        update = AsyncMock(side_effect=conflict)
        with (
            patch.object(server.TurboEAClient, "get", get),
            patch.object(server.TurboEAClient, "post", post),
            patch.object(server.TurboEAClient, "patch", update),
            pytest.raises(httpx.HTTPStatusError, match="diagram_changed"),
        ):
            await server.update_archimate_diagram(
                "d1", name="B", expected_digest=reviewed, dry_run=False
            )
        get.assert_awaited_once_with("/diagrams/d1")
        update.assert_awaited_once_with(
            "/diagrams/d1", json={"name": "B", "expected_digest": reviewed}
        )

    @pytest.mark.asyncio
    async def test_update_dry_run_previews_without_patching(self, fake_token):
        get = AsyncMock(
            return_value={
                "kind": "archimate",
                "name": "A",
                "description": "d",
                "content_digest": "c" * 64,
                "data": {"format": "archimate-exchange-3.1", "xml": XML},
                "card_ids": ["c1"],
            }
        )
        post, calls = _routed_post({"/archimate/validate": {"valid": True, "issues": []}})
        patch_mock = AsyncMock()
        with (
            patch.object(server.TurboEAClient, "get", get),
            patch.object(server.TurboEAClient, "post", post),
            patch.object(server.TurboEAClient, "patch", patch_mock),
        ):
            out = json.loads(
                await server.update_archimate_diagram("d1", exchange_xml=XML, name="B")
            )
        get.assert_awaited_once_with("/diagrams/d1")
        assert calls == [("/archimate/validate", {"xml": XML})]
        patch_mock.assert_not_called()
        assert out["dry_run"] is True and out["valid"] is True and out["issues"] == []
        assert out["diagram_id"] == "d1" and out["batch_id"] == "B-001"
        assert out["would_update"] == {
            "data": {"format": "archimate-exchange-3.1", "xml": XML},
            "name": "B",
        }
        assert out["current"] == {
            "name": "A",
            "description": "d",
            "card_ids": ["c1"],
            "xml_chars": len(XML),
            "content_digest": "c" * 64,
        }

    @pytest.mark.asyncio
    async def test_dry_run_without_xml_does_not_validate(self, fake_token):
        get = AsyncMock(
            return_value={"kind": "archimate", "name": "A", "data": {"xml": XML}, "card_ids": []}
        )
        post, calls = _routed_post({})
        with (
            patch.object(server.TurboEAClient, "get", get),
            patch.object(server.TurboEAClient, "post", post),
        ):
            out = json.loads(
                await server.update_archimate_diagram("d1", name="B", linked_card_ids=[])
            )
        assert calls == []
        assert "valid" not in out and "issues" not in out
        assert out["would_update"] == {"name": "B", "card_ids": []}

    @pytest.mark.asyncio
    async def test_update_refuses_a_drawio_diagram(self, fake_token):
        get = AsyncMock(return_value={"kind": "drawio", "name": "D", "data": {"xml": "<m/>"}})
        with patch.object(server.TurboEAClient, "get", get):
            out = await server.update_archimate_diagram("d1", exchange_xml=XML)
        assert out.startswith("Error: diagram d1 is a DrawIO diagram")
        assert out == "Error: diagram d1 is a DrawIO diagram; use update_diagram."

    @pytest.mark.asyncio
    async def test_commit_refuses_a_drawio_diagram_without_opening_a_batch(self, fake_token):
        get = AsyncMock(return_value={"kind": "drawio", "name": "D", "data": {"xml": "<m/>"}})
        post, patch_, post_calls, patch_calls = _route_writes_through_batch({"id": "d1"})
        with (
            patch.object(server.TurboEAClient, "get", get),
            patch.object(server.TurboEAClient, "post", AsyncMock(side_effect=post)),
            patch.object(server.TurboEAClient, "patch", AsyncMock(side_effect=patch_)),
        ):
            out = await server.update_archimate_diagram("d1", name="B", dry_run=False)
        assert out == "Error: diagram d1 is a DrawIO diagram; use update_diagram."
        get.assert_awaited_once_with("/diagrams/d1")
        assert post_calls == [] and patch_calls == []

    @pytest.mark.asyncio
    async def test_update_diagram_dry_run_refuses_an_archimate_diagram(self, fake_token):
        get = AsyncMock(return_value={"kind": "archimate", "name": "A", "data": {"xml": XML}})
        with patch.object(server.TurboEAClient, "get", get):
            out = await server.update_diagram("d1", name="B")
        assert out == "Error: diagram d1 is an ArchiMate diagram; use update_archimate_diagram."

    @pytest.mark.asyncio
    async def test_commit_patches_inside_a_mutation_batch_without_kind(self, fake_token):
        post, patch_, post_calls, patch_calls = _route_writes_through_batch(
            {"id": "d1", "content_digest": "b" * 64}
        )
        with (
            patch.object(server.TurboEAClient, "get", _GET_ARCHIMATE),
            patch.object(server.TurboEAClient, "post", AsyncMock(side_effect=post)),
            patch.object(server.TurboEAClient, "patch", AsyncMock(side_effect=patch_)),
        ):
            out = json.loads(
                await server.update_archimate_diagram(
                    "d1",
                    exchange_xml=XML,
                    name="B",
                    description="d",
                    linked_card_ids=["c1"],
                    dry_run=False,
                )
            )
        assert patch_calls == [
            (
                "/diagrams/d1",
                {
                    "data": {"format": "archimate-exchange-3.1", "xml": XML},
                    "name": "B",
                    "description": "d",
                    "card_ids": ["c1"],
                },
            )
        ]
        assert out["batch_id"] == "B-001" and out["id"] == "d1"
        assert out["content_digest"] == "b" * 64
        assert post_calls[0][0].startswith("/mutation-batches")
        assert post_calls[0][1]["tool_name"] == "update_archimate_diagram"
        assert all(path != "/archimate/validate" for path, _ in post_calls)

    @pytest.mark.asyncio
    async def test_commit_sends_only_the_fields_given(self, fake_token):
        post, patch_, _post_calls, patch_calls = _route_writes_through_batch({"id": "d1"})
        with (
            patch.object(server.TurboEAClient, "get", _GET_ARCHIMATE),
            patch.object(server.TurboEAClient, "post", AsyncMock(side_effect=post)),
            patch.object(server.TurboEAClient, "patch", AsyncMock(side_effect=patch_)),
        ):
            await server.update_archimate_diagram("d1", name="B", dry_run=False)
        assert patch_calls == [("/diagrams/d1", {"name": "B"})]

    @pytest.mark.asyncio
    async def test_commit_is_blocked_when_writes_are_disabled(self, fake_token, monkeypatch):
        monkeypatch.setattr(server, "_writes_disabled_message", lambda: "writes off")
        assert (
            await server.update_archimate_diagram("d1", exchange_xml=XML, dry_run=False)
            == "writes off"
        )
        assert await server.update_archimate_diagram("d1", exchange_xml=XML) == "writes off"

    @pytest.mark.asyncio
    async def test_unauthenticated(self, monkeypatch):
        monkeypatch.setattr(server, "_stdio_token", None)
        assert (
            await server.update_archimate_diagram("d1")
            == "Error: Not authenticated. Please reconnect."
        )

    def test_is_a_destructive_write(self):
        ann = server.mcp._tool_manager._tools["update_archimate_diagram"].annotations
        assert ann.readOnlyHint is False and ann.destructiveHint is True


class TestDiagramReads:
    @pytest.mark.asyncio
    async def test_filtered_read_uses_only_the_scoped_server_projection(self, fake_token):
        row = {"id": "d1", "kind": "archimate", "native_access": "filtered"}
        detail = {**row, "filtered_view": {"nodes": [], "connections": []}}
        get = AsyncMock(side_effect=[[row], detail])
        with patch.object(server.TurboEAClient, "get", get):
            assert json.loads(await server.list_diagrams(kind="archimate")) == [row]
            assert json.loads(await server.get_diagram("d1")) == detail
        assert get.await_count == 2

    @pytest.mark.asyncio
    async def test_list_diagrams_passes_the_kind(self, fake_token):
        get = AsyncMock(return_value=[])
        with patch.object(server.TurboEAClient, "get", get):
            await server.list_diagrams(kind="all")
            await server.list_diagrams(card_id="c1")
        assert get.await_args_list[0].args == ("/diagrams",)
        assert get.await_args_list[0].kwargs == {"params": {"kind": "all"}}
        assert get.await_args_list[1].kwargs == {"params": {"card_id": "c1", "kind": "drawio"}}

    @pytest.mark.asyncio
    async def test_get_diagram_returns_the_kind_and_the_exchange_xml(self, fake_token):
        diagram = {
            "id": "d1",
            "kind": "archimate",
            "content_digest": "a" * 64,
            "data": {"format": "archimate-exchange-3.1", "xml": XML},
        }
        with patch.object(server.TurboEAClient, "get", AsyncMock(return_value=diagram)):
            out = json.loads(await server.get_diagram("d1"))
        assert out["kind"] == "archimate" and out["data"]["xml"] == XML
        assert out["content_digest"] == diagram["content_digest"]

    def test_the_read_docstrings_say_which_kinds_they_cover(self):
        tools = server.mcp._tool_manager._tools
        assert (
            "kind" in tools["get_diagram"].description
            and "data.xml" in tools["get_diagram"].description
        )
        for kind in ("drawio", "archimate", "all"):
            assert kind in tools["list_diagrams"].description

    def test_the_drawio_write_tools_point_at_the_archimate_ones(self):
        tools = server.mcp._tool_manager._tools
        assert "create_archimate_diagram" in tools["create_diagram"].description
        assert "update_archimate_diagram" in tools["update_diagram"].description
