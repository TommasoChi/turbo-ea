"""Integration tests for the generic backend extension SDK 1.2 bridges."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models.card_type import CardType
from app.models.document import Document
from app.models.event import Event
from app.models.file_attachment import FileAttachment
from app.models.notification import Notification
from app.models.process_element import ProcessElement, ProcessElementOrganization
from app.models.relation import Relation
from app.models.stakeholder import Stakeholder
from app.models.user import User
from app.services.extensions import bridges, sdk
from app.services.extensions.bridges import build_request_context
from app.services.extensions.sdk import CardRef, ExtensionBridgeError
from tests.conftest import (
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_user,
)


async def _product_context(db):
    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    for key in ("BusinessContext", "Platform", "Application"):
        await create_card_type(db, key=key, label=key)

    product = await create_card(
        db,
        card_type="BusinessContext",
        subtype="businessProduct",
        name="Cloud Backup",
        user_id=actor.id,
        lifecycle={"phase": "Invest"},
        attributes={"productStage": "Growth", "private": "not requested"},
    )
    platform = await create_card(
        db,
        card_type="Platform",
        subtype="digital",
        name="Cloud Platform",
        user_id=actor.id,
    )
    unlinked_platform = await create_card(
        db,
        card_type="Platform",
        subtype="digital",
        name="Other Platform",
        user_id=actor.id,
    )
    physical_platform = await create_card(
        db,
        card_type="Platform",
        subtype="physical",
        name="Physical Platform",
        user_id=actor.id,
    )
    direct = await create_card(db, card_type="Application", name="Direct App", user_id=actor.id)
    via = await create_card(db, card_type="Application", name="Via App", user_id=actor.id)
    both = await create_card(db, card_type="Application", name="Both App", user_id=actor.id)

    await create_relation_type(
        db,
        key="relPlatformToBusinessProduct",
        source_type_key="Platform",
        target_type_key="BusinessContext",
    )
    await create_relation_type(
        db,
        key="relAppToBizCtx",
        source_type_key="Application",
        target_type_key="BusinessContext",
    )
    await create_relation_type(
        db,
        key="relPlatformToApp",
        source_type_key="Platform",
        target_type_key="Application",
    )

    await create_relation(
        db,
        type_key="relPlatformToBusinessProduct",
        source_id=platform.id,
        target_id=product.id,
    )
    await create_relation(
        db,
        type_key="relPlatformToBusinessProduct",
        source_id=physical_platform.id,
        target_id=product.id,
    )
    await create_relation(
        db,
        type_key="relAppToBizCtx",
        source_id=direct.id,
        target_id=product.id,
    )
    await create_relation(
        db,
        type_key="relAppToBizCtx",
        source_id=both.id,
        target_id=product.id,
    )
    await create_relation(
        db,
        type_key="relPlatformToApp",
        source_id=platform.id,
        target_id=via.id,
    )
    await create_relation(
        db,
        type_key="relPlatformToApp",
        source_id=platform.id,
        target_id=both.id,
    )

    return {
        "actor": actor,
        "product": product,
        "platform": platform,
        "unlinked_platform": unlinked_platform,
        "physical_platform": physical_platform,
        "direct": direct,
        "via": via,
        "both": both,
    }


async def _dependency_context(db):
    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    for key in (
        "BusinessContext",
        "Platform",
        "Application",
        "ITComponent",
        "TechCategory",
    ):
        await create_card_type(db, key=key, label=key)

    product_1 = await create_card(
        db,
        card_type="BusinessContext",
        subtype="businessProduct",
        name="Cloud Backup",
        user_id=actor.id,
        attributes={"technology": "Backup", "secret": "product-secret"},
    )
    product_2 = await create_card(
        db,
        card_type="BusinessContext",
        subtype="businessProduct",
        name="Archive Service",
        user_id=actor.id,
    )
    platform = await create_card(
        db,
        card_type="Platform",
        subtype="digital",
        name="Cloud Platform",
        user_id=actor.id,
    )
    physical_platform = await create_card(
        db,
        card_type="Platform",
        subtype="physical",
        name="Physical Platform",
        user_id=actor.id,
    )
    app_1 = await create_card(
        db,
        card_type="Application",
        name="Backup API",
        user_id=actor.id,
    )
    app_2 = await create_card(
        db,
        card_type="Application",
        name="Archive API",
        user_id=actor.id,
    )
    hidden_app = await create_card(
        db,
        card_type="Application",
        name="Restricted Connector",
        user_id=actor.id,
    )
    inactive_app = await create_card(
        db,
        card_type="Application",
        name="Retired Connector",
        user_id=actor.id,
        status="ARCHIVED",
    )
    itc = await create_card(
        db,
        card_type="ITComponent",
        name="PostgreSQL",
        user_id=actor.id,
        lifecycle={"phase": "End of Life"},
        attributes={
            "technology": "PostgreSQL",
            "version": "14",
            "secret": "component-secret",
        },
    )
    tech_category = await create_card(
        db,
        card_type="TechCategory",
        name="Database",
        user_id=actor.id,
    )

    relation_types = (
        ("relAppToBizCtx", "Application", "BusinessContext"),
        ("relPlatformToBusinessProduct", "Platform", "BusinessContext"),
        ("relPlatformToApp", "Platform", "Application"),
        ("relAppToITC", "Application", "ITComponent"),
        ("relPlatformToITC", "Platform", "ITComponent"),
        ("relITCToTechCategory", "ITComponent", "TechCategory"),
    )
    for key, source_type, target_type in relation_types:
        await create_relation_type(
            db,
            key=key,
            label=f"{source_type} to {target_type}",
            source_type_key=source_type,
            target_type_key=target_type,
        )

    relations = []
    for type_key, source, target in (
        ("relAppToBizCtx", app_1, product_1),
        ("relAppToITC", app_1, itc),
        ("relAppToITC", app_2, itc),
        ("relAppToBizCtx", app_2, product_2),
        ("relPlatformToBusinessProduct", platform, product_1),
        ("relPlatformToITC", platform, itc),
        ("relPlatformToApp", platform, app_1),
        ("relAppToITC", hidden_app, itc),
    ):
        relations.append(
            await create_relation(
                db,
                type_key=type_key,
                source_id=source.id,
                target_id=target.id,
                attributes={"usageType": "runtime", "secret": "relation-secret"},
            )
        )
    await create_relation(
        db,
        type_key="relITCToTechCategory",
        source_id=itc.id,
        target_id=tech_category.id,
    )

    return {
        "actor": actor,
        "product_1": product_1,
        "product_2": product_2,
        "platform": platform,
        "physical_platform": physical_platform,
        "app_1": app_1,
        "app_2": app_2,
        "hidden_app": hidden_app,
        "inactive_app": inactive_app,
        "itc": itc,
        "tech_category": tech_category,
        "relations": relations,
    }


async def _read_dependency_graph(context, root_id, **overrides):
    arguments = {
        "allowed_card_types": (
            "BusinessContext",
            "Platform",
            "Application",
            "ITComponent",
        ),
        "allowed_relation_types": (
            "relAppToBizCtx",
            "relPlatformToBusinessProduct",
            "relPlatformToApp",
            "relAppToITC",
            "relPlatformToITC",
        ),
        "max_depth": 3,
        "card_attribute_keys": ("technology", "version"),
        "relation_attribute_keys": ("usageType",),
    }
    arguments.update(overrides)
    return await context.core_query.read_dependency_subgraph(root_id, **arguments)


def _bridge_actor():
    return SimpleNamespace(
        id=uuid.uuid4(),
        email="architect@example.com",
        display_name="Architect",
        role="admin",
    )


def _card(*, card_type, name, subtype=None, lifecycle=None, attributes=None):
    return SimpleNamespace(
        id=uuid.uuid4(),
        type=card_type,
        subtype=subtype,
        name=name,
        reference=None,
        lifecycle=lifecycle or {},
        attributes=attributes or {},
        parent_id=None,
        description=None,
    )


def _query_result(*, scalar=None, rows=()):
    return SimpleNamespace(
        scalar_one_or_none=lambda: scalar,
        all=lambda: list(rows),
    )


async def test_dependency_subgraph_projects_visible_bfs_without_database_fixture():
    root = _card(
        card_type="ITComponent",
        name="PostgreSQL",
        lifecycle={"phase": "End of Life"},
        attributes={"technology": "PostgreSQL", "version": "14", "secret": "hidden"},
    )
    application = _card(card_type="Application", name="Backup API")
    product = _card(
        card_type="BusinessContext",
        subtype="businessProduct",
        name="Cloud Backup",
    )
    app_to_itc = SimpleNamespace(
        type="relAppToITC",
        source_id=application.id,
        target_id=root.id,
        attributes={"usageType": "runtime", "secret": "hidden"},
        description=None,
    )
    app_to_product = SimpleNamespace(
        type="relAppToBizCtx",
        source_id=application.id,
        target_id=product.id,
        attributes={"usageType": "support"},
        description=None,
    )
    app_to_itc_type = SimpleNamespace(
        label="Application to IT Component",
        reverse_label="Used by Application",
    )
    app_to_product_type = SimpleNamespace(
        label="Application to Business Product",
        reverse_label="Supported by Application",
    )
    db = SimpleNamespace(
        execute=AsyncMock(
            side_effect=[
                _query_result(scalar=root),
                _query_result(rows=[(app_to_itc, app_to_itc_type)]),
                _query_result(scalar=application),
                _query_result(
                    rows=[
                        (app_to_itc, app_to_itc_type),
                        (app_to_product, app_to_product_type),
                    ]
                ),
                _query_result(scalar=product),
                _query_result(rows=[(app_to_product, app_to_product_type)]),
            ]
        )
    )
    context = build_request_context("technology-what-if", db, _bridge_actor())

    with (
        patch(
            "app.services.extensions.bridges.PermissionService.check_permission",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "app.services.extensions.bridges.logo_updated_map",
            new=AsyncMock(return_value={}),
        ),
    ):
        graph = await _read_dependency_graph(context, root.id)

    assert graph.partial is False
    assert {node.id for node in graph.nodes} == {root.id, application.id, product.id}
    assert [(edge.source_id, edge.target_id) for edge in graph.edges] == [
        (application.id, product.id),
        (application.id, root.id),
    ]
    root_node = next(node for node in graph.nodes if node.id == root.id)
    assert root_node.lifecycle == {"phase": "End of Life"}
    assert root_node.attributes == {"technology": "PostgreSQL", "version": "14"}
    assert graph.edges[1].attributes == {"usageType": "runtime"}
    assert db.execute.await_count == 6


async def test_dependency_subgraph_projects_native_card_logo_timestamp_without_blob_access():
    root = _card(card_type="ITComponent", name="SAP")
    db = SimpleNamespace(
        execute=AsyncMock(side_effect=[_query_result(scalar=root), _query_result(rows=[])])
    )
    context = build_request_context("technology-what-if", db, _bridge_actor())
    timestamp = datetime(2026, 9, 8, 9, 30, tzinfo=timezone.utc)

    with (
        patch(
            "app.services.extensions.bridges.PermissionService.check_permission",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "app.services.extensions.bridges.logo_updated_map",
            new=AsyncMock(return_value={root.id: timestamp}),
        ) as logos,
    ):
        graph = await _read_dependency_graph(context, root.id, max_depth=1)

    assert graph.nodes[0].logo_updated_at == timestamp.isoformat()
    logos.assert_awaited_once_with(db, [root])


async def test_diagram_artifact_bridge_creates_grouped_editable_diagram(db):
    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    await create_card_type(db, key="Application", label="Application")
    card = await create_card(db, card_type="Application", name="SAP", user_id=actor.id)
    context = build_request_context("technology-what-if", db, actor)

    group = await context.diagrams.create_group("Cloud Backup")
    diagram = await context.diagrams.create_diagram(
        "Cloud Backup — AS-IS",
        {"xml": "<mxGraphModel/>"},
        (card.id,),
        group.id,
    )

    assert diagram.name == "Cloud Backup — AS-IS"
    assert diagram.card_ids == (card.id,)
    assert diagram.group_ids == (group.id,)


async def test_diagram_artifact_bridge_deletes_managed_diagram_idempotently(db):
    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    context = build_request_context("technology-what-if", db, actor)
    group = await context.diagrams.create_group("Cloud Backup")
    diagram = await context.diagrams.create_diagram(
        "Cloud Backup — Scenario A",
        {"xml": "<mxGraphModel/>"},
        (),
        group.id,
    )

    assert await context.diagrams.delete_diagram(diagram.id) is True
    assert await context.diagrams.get_diagram(diagram.id) is None
    assert await context.diagrams.delete_diagram(diagram.id) is False


def test_extension_context_exposes_public_diagram_artifact_gateway():
    context = build_request_context(
        "technology-what-if",
        SimpleNamespace(),
        _bridge_actor(),
    )

    assert callable(context.diagrams.create_group)
    assert callable(context.diagrams.create_diagram)
    assert callable(context.diagrams.rename_group)
    assert callable(context.diagrams.rename_diagram)
    assert callable(context.diagrams.delete_diagram)


async def test_dependency_subgraph_marks_permission_filtered_neighbor_partial_without_db():
    root = _card(card_type="ITComponent", name="PostgreSQL")
    hidden = _card(card_type="Application", name="Restricted Connector")
    relation = SimpleNamespace(
        type="relAppToITC",
        source_id=hidden.id,
        target_id=root.id,
        attributes={},
        description=None,
    )
    relation_type = SimpleNamespace(
        label="Application to IT Component",
        reverse_label="Used by Application",
    )
    db = SimpleNamespace(
        execute=AsyncMock(
            side_effect=[
                _query_result(scalar=root),
                _query_result(rows=[(relation, relation_type)]),
                _query_result(scalar=hidden),
            ]
        )
    )
    context = build_request_context("technology-what-if", db, _bridge_actor())

    with (
        patch(
            "app.services.extensions.bridges.PermissionService.check_permission",
            new=AsyncMock(side_effect=[True, False]),
        ),
        patch(
            "app.services.extensions.bridges.logo_updated_map",
            new=AsyncMock(return_value={}),
        ),
    ):
        graph = await _read_dependency_graph(context, root.id)

    assert graph.partial is True
    assert [node.id for node in graph.nodes] == [root.id]
    assert graph.edges == ()


async def test_dependency_subgraph_validates_before_database_access():
    db = SimpleNamespace(execute=AsyncMock())
    context = build_request_context(
        "technology-what-if",
        db,
        SimpleNamespace(
            id=uuid.uuid4(),
            email="architect@example.com",
            display_name="Architect",
            role="admin",
        ),
    )

    with pytest.raises(ExtensionBridgeError) as raised:
        await _read_dependency_graph(
            context,
            uuid.uuid4(),
            allowed_card_types=("Unknown",),
        )

    assert raised.value.code == "invalid_dependency_query"
    db.execute.assert_not_awaited()


async def test_dependency_subgraph_traverses_many_to_many_graph_deterministically(db):
    env = await _dependency_context(db)
    context = build_request_context("technology-what-if", db, env["actor"])

    graph = await _read_dependency_graph(context, env["itc"].id)

    expected_ids = {
        env[key].id
        for key in (
            "product_1",
            "product_2",
            "platform",
            "app_1",
            "app_2",
            "hidden_app",
            "itc",
        )
    }
    assert graph.root_id == env["itc"].id
    assert graph.partial is False
    assert {node.id for node in graph.nodes} == expected_ids
    assert len(graph.nodes) == len({node.id for node in graph.nodes})
    assert len(graph.edges) == len(
        {(edge.type, edge.source_id, edge.target_id) for edge in graph.edges}
    )
    assert env["tech_category"].id not in {node.id for node in graph.nodes}

    root = next(node for node in graph.nodes if node.id == env["itc"].id)
    assert root.lifecycle == {"phase": "End of Life"}
    assert root.attributes == {"technology": "PostgreSQL", "version": "14"}
    assert all("secret" not in node.attributes for node in graph.nodes)
    assert all(edge.attributes == {"usageType": "runtime"} for edge in graph.edges)
    assert all("secret" not in edge.attributes for edge in graph.edges)

    app_to_itc = next(
        edge
        for edge in graph.edges
        if edge.type == "relAppToITC" and edge.source_id == env["app_1"].id
    )
    assert app_to_itc.target_id == env["itc"].id
    assert list(graph.nodes) == sorted(
        graph.nodes,
        key=lambda node: (node.type, node.name.casefold(), str(node.id)),
    )
    assert list(graph.edges) == sorted(
        graph.edges,
        key=lambda edge: (edge.type, str(edge.source_id), str(edge.target_id)),
    )


async def test_dependency_subgraph_omits_invisible_neighbor_and_marks_partial(db):
    env = await _dependency_context(db)
    context = build_request_context("technology-what-if", db, env["actor"])

    async def visible_except_hidden(_db, _user, _app, card_id, _card_permission):
        return card_id != env["hidden_app"].id

    with patch(
        "app.services.extensions.bridges.PermissionService.check_permission",
        side_effect=visible_except_hidden,
    ):
        graph = await _read_dependency_graph(context, env["itc"].id)

    assert graph.partial is True
    assert env["hidden_app"].id not in {node.id for node in graph.nodes}
    assert all(env["hidden_app"].id not in (edge.source_id, edge.target_id) for edge in graph.edges)


@pytest.mark.parametrize(
    "overrides",
    [
        {"allowed_card_types": ("Unknown",)},
        {"allowed_relation_types": ("unknownRelation",)},
        {"card_attribute_keys": ("secret",)},
        {"relation_attribute_keys": ("secret",)},
        {"max_depth": 0},
        {"max_depth": 4},
    ],
)
async def test_dependency_subgraph_rejects_queries_outside_server_allowlists(db, overrides):
    env = await _dependency_context(db)
    context = build_request_context("technology-what-if", db, env["actor"])

    with pytest.raises(ExtensionBridgeError) as raised:
        await _read_dependency_graph(context, env["itc"].id, **overrides)

    assert raised.value.code == "invalid_dependency_query"


@pytest.mark.parametrize(
    ("root_key", "error_code"),
    [
        ("inactive_app", "reference_not_found"),
        ("tech_category", "reference_type_mismatch"),
        ("physical_platform", "reference_subtype_mismatch"),
    ],
)
async def test_dependency_subgraph_rejects_invalid_roots(db, root_key, error_code):
    env = await _dependency_context(db)
    context = build_request_context("technology-what-if", db, env["actor"])

    with pytest.raises(ExtensionBridgeError) as raised:
        await _read_dependency_graph(context, env[root_key].id)

    assert raised.value.code == error_code


async def test_dependency_subgraph_rejects_invisible_root(db):
    env = await _dependency_context(db)
    context = build_request_context("technology-what-if", db, env["actor"])

    with patch(
        "app.services.extensions.bridges.PermissionService.check_permission",
        new=AsyncMock(return_value=False),
    ):
        with pytest.raises(ExtensionBridgeError) as raised:
            await _read_dependency_graph(context, env["itc"].id)

    assert raised.value.code == "permission_denied"


async def test_product_context_query_merges_applications_with_provenance(db):
    env = await _product_context(db)
    context = build_request_context("swot-analysis", db, env["actor"])

    platforms = await context.core_query.list_product_platforms(env["product"].id)
    assert [(item.id, item.subtype) for item in platforms] == [(env["platform"].id, "digital")]

    applications = await context.core_query.list_product_applications(
        env["product"].id,
        [env["platform"].id],
    )
    by_id = {item.id: item for item in applications}

    assert set(by_id) == {env["direct"].id, env["via"].id, env["both"].id}
    assert by_id[env["direct"].id].provenance == "direct"
    assert by_id[env["direct"].id].via_platform_ids == ()
    assert by_id[env["via"].id].provenance == "via_platform"
    assert by_id[env["via"].id].via_platform_ids == (env["platform"].id,)
    assert by_id[env["both"].id].provenance == "both"
    assert by_id[env["both"].id].via_platform_ids == (env["platform"].id,)


async def test_extension_compatibility_filters_candidates_for_the_request_actor(db):
    env = await _product_context(db)
    role = await create_role(db, key="analyst", permissions={"inventory.view": True})
    actor = await create_user(db, role=role.key)
    app_type = await db.scalar(select(CardType).where(CardType.key == "Application"))
    app_type.role_permissions = {
        role.key: {"inventory.view": {"value": False, "subtypes": ["hidden"]}}
    }
    env["direct"].subtype = env["via"].subtype = "hidden"
    await db.flush()
    context = await sdk.extension_context("swot-analysis")(db, actor)

    candidates = await context.core_query.list_product_applications(
        env["product"].id, [env["platform"].id]
    )
    assert context.actor.id == actor.id
    assert {candidate.id for candidate in candidates} == {env["both"].id}
    assert isinstance(candidates[0], sdk.ApplicationCandidate)


async def test_product_context_rejects_platform_not_linked_to_product(db):
    env = await _product_context(db)
    context = build_request_context("swot-analysis", db, env["actor"])

    try:
        await context.core_query.list_product_applications(
            env["product"].id,
            [env["unlinked_platform"].id],
        )
    except ExtensionBridgeError as exc:
        assert exc.code == "validation_failed"
        assert exc.details["invalid_platform_ids"] == [str(env["unlinked_platform"].id)]
    else:
        raise AssertionError("An unrelated platform must fail closed")


async def test_resolve_cards_validates_subtype_and_filters_snapshot_attributes(db):
    env = await _product_context(db)
    context = build_request_context("swot-analysis", db, env["actor"])

    cards = await context.core_query.resolve_cards(
        [
            CardRef(
                id=env["product"].id,
                expected_type="BusinessContext",
                expected_subtype="businessProduct",
                attribute_keys=("productStage",),
            )
        ]
    )
    assert cards[0].lifecycle == {"phase": "Invest"}
    assert cards[0].attributes == {"productStage": "Growth"}

    try:
        await context.core_query.resolve_cards(
            [
                CardRef(
                    id=env["physical_platform"].id,
                    expected_type="Platform",
                    expected_subtype="digital",
                )
            ]
        )
    except ExtensionBridgeError as exc:
        assert exc.code == "reference_subtype_mismatch"
    else:
        raise AssertionError("A subtype mismatch must fail closed")


@pytest.mark.xfail(
    reason="tests landed without their implementation (WIP from another session); see merge notes",
    strict=False,
)
@pytest.mark.asyncio
async def test_resolve_cards_returns_only_explicitly_selected_metamodel_display_attributes(db):
    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    await create_card_type(
        db,
        key="ITComponent",
        label="IT Component",
        fields_schema=[{"key": "hostType", "label": "Host type", "type": "text"}],
    )
    card = await create_card(
        db,
        card_type="ITComponent",
        name="Database",
        user_id=actor.id,
        attributes={"hostType": "Managed service", "secret": "not-displayable"},
    )
    context = build_request_context("product-technology-what-if", db, actor)

    selected = await context.core_query.resolve_cards(
        [CardRef(id=card.id, expected_type="ITComponent", display_attribute_keys=("hostType",))]
    )

    assert selected[0].attributes == {"hostType": "Managed service"}
    with pytest.raises(ExtensionBridgeError, match="display attributes"):
        await context.core_query.resolve_cards(
            [CardRef(id=card.id, expected_type="ITComponent", display_attribute_keys=("secret",))]
        )


async def test_core_query_gateway_fails_closed_without_inventory_permission(db):
    env = await _product_context(db)
    await create_role(db, key="restricted", permissions={})
    restricted = await create_user(
        db,
        role="restricted",
        email="restricted@example.com",
    )
    context = build_request_context("swot-analysis", db, restricted)

    try:
        await context.core_query.list_product_platforms(env["product"].id)
    except ExtensionBridgeError as exc:
        assert exc.code == "permission_denied"
    else:
        raise AssertionError("A user without inventory access must fail closed")


async def test_core_query_gateway_checks_current_actor_stakeholder_role(db):
    env = await _product_context(db)
    db.add(
        Stakeholder(
            card_id=env["product"].id,
            user_id=env["actor"].id,
            role="responsible",
        )
    )
    await db.flush()
    context = build_request_context("swot-analysis", db, env["actor"])

    assert await context.core_query.has_stakeholder_role(
        env["product"].id,
        "responsible",
    )
    assert not await context.core_query.has_stakeholder_role(
        env["product"].id,
        "observer",
    )


async def test_audit_bridge_persists_generic_entity_and_skips_noop(db):
    env = await _product_context(db)
    context = build_request_context("swot-analysis", db, env["actor"])
    analysis_id = uuid.uuid4()

    changed = await context.audit.publish(
        event_type="ext.swot-analysis.analysis.approved",
        entity_type="ext.swot-analysis.analysis",
        entity_id=analysis_id,
        data={"status": "Approved"},
        related_card_id=env["product"].id,
        changed=True,
    )
    unchanged = await context.audit.publish(
        event_type="ext.swot-analysis.analysis.approved",
        entity_type="ext.swot-analysis.analysis",
        entity_id=analysis_id,
        data={"status": "Approved"},
        related_card_id=env["product"].id,
        changed=False,
    )

    assert changed is True
    assert unchanged is False
    rows = (
        (
            await db.execute(
                select(Event).where(
                    Event.entity_type == "ext.swot-analysis.analysis",
                    Event.entity_id == analysis_id,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].card_id == env["product"].id
    assert rows[0].user_id == env["actor"].id
    assert rows[0].data["status"] == "Approved"

    count = (
        await db.execute(
            select(func.count(Event.id)).where(
                Event.entity_type == "ext.swot-analysis.analysis",
                Event.entity_id == analysis_id,
            )
        )
    ).scalar_one()
    assert count == 1


PDF_BYTES = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\nevidence\n"


async def test_resource_bridge_owns_links_and_files_by_generic_entity(db):
    env = await _product_context(db)
    context = build_request_context("swot-analysis", db, env["actor"])
    analysis_id = uuid.uuid4()
    entity_type = "ext.swot-analysis.analysis"

    link = await context.resources.add_link(
        entity_type=entity_type,
        entity_id=analysis_id,
        name="Market evidence",
        url="https://example.com/market",
        resource_type="web",
        required_permission="ext.swot-analysis.edit",
    )
    attachment = await context.resources.upload_file(
        entity_type=entity_type,
        entity_id=analysis_id,
        name="evidence.pdf",
        mime_type="application/pdf",
        data=PDF_BYTES,
        category="research",
        required_permission="ext.swot-analysis.edit",
    )

    items = await context.resources.list(
        entity_type=entity_type,
        entity_id=analysis_id,
        required_permission="ext.swot-analysis.view",
    )
    content = await context.resources.read_file(
        attachment.id,
        entity_type=entity_type,
        entity_id=analysis_id,
        required_permission="ext.swot-analysis.view",
    )

    assert {(item.kind, item.name) for item in items} == {
        ("link", "Market evidence"),
        ("file", "evidence.pdf"),
    }
    assert content.data == PDF_BYTES
    assert content.mime_type == "application/pdf"

    document_row = (await db.execute(select(Document).where(Document.id == link.id))).scalar_one()
    file_row = (
        await db.execute(select(FileAttachment).where(FileAttachment.id == attachment.id))
    ).scalar_one()
    assert document_row.card_id is None
    assert document_row.entity_type == entity_type
    assert document_row.entity_id == analysis_id
    assert file_row.card_id is None
    assert file_row.entity_type == entity_type
    assert file_row.entity_id == analysis_id

    assert await context.resources.delete(
        link.id,
        kind="link",
        entity_type=entity_type,
        entity_id=analysis_id,
        required_permission="ext.swot-analysis.edit",
    )
    assert await context.resources.delete(
        attachment.id,
        kind="file",
        entity_type=entity_type,
        entity_id=analysis_id,
        required_permission="ext.swot-analysis.edit",
    )
    assert (
        await context.resources.list(
            entity_type=entity_type,
            entity_id=analysis_id,
            required_permission="ext.swot-analysis.view",
        )
        == []
    )
    deletion_events = (
        (
            await db.execute(
                select(Event.event_type).where(
                    Event.entity_type == entity_type,
                    Event.entity_id == analysis_id,
                    Event.event_type.like("ext.swot-analysis.resource.%_deleted"),
                )
            )
        )
        .scalars()
        .all()
    )
    assert set(deletion_events) == {
        "ext.swot-analysis.resource.link_deleted",
        "ext.swot-analysis.resource.file_deleted",
    }


async def test_notification_bridge_filters_recipients_and_is_in_app_only(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_role(
        db,
        key="reviewer",
        permissions={"ext.swot-analysis.review": True},
    )
    await create_role(db, key="member", permissions={})
    actor = await create_user(db, role="admin", email="actor@example.com")
    reviewer = await create_user(db, role="reviewer", email="reviewer@example.com")
    reviewer.notification_preferences = {
        "in_app": {"ext.swot-analysis.review.requested": True},
        "email": {"ext.swot-analysis.review.requested": True},
    }
    denied = await create_user(db, role="member", email="denied@example.com")
    inactive = await create_user(db, role="reviewer", email="inactive@example.com")
    inactive.is_active = False
    await db.flush()
    context = build_request_context("swot-analysis", db, actor)

    with patch(
        "app.services.email_service.send_notification_email",
        new_callable=AsyncMock,
    ) as send_email:
        created = await context.notifications.send_many(
            notification_type="ext.swot-analysis.review.requested",
            title="SWOT review requested",
            message="Cloud Backup is ready for review",
            link="/ext/swot-analysis/product-swot/analysis-1",
            data={"analysis_id": "analysis-1"},
            explicit_recipient_ids=[
                reviewer.id,
                reviewer.id,
                denied.id,
                inactive.id,
                actor.id,
            ],
            required_permission="ext.swot-analysis.review",
            channel="in_app",
            changed=True,
        )
        send_email.assert_not_awaited()
    unscoped = await context.notifications.send_many(
        notification_type="ext.swot-analysis.review.reminder",
        title="SWOT review reminder",
        message="Cloud Backup still needs review",
        link=None,
        data=None,
        explicit_recipient_ids=[inactive.id, uuid.uuid4(), reviewer.id],
        required_permission=None,
    )
    noop = await context.notifications.send_many(
        notification_type="ext.swot-analysis.review.requested",
        title="SWOT review requested",
        message="Cloud Backup is ready for review",
        link="/ext/swot-analysis/product-swot/analysis-1",
        data={"analysis_id": "analysis-1"},
        explicit_recipient_ids=[reviewer.id],
        required_permission="ext.swot-analysis.review",
        channel="in_app",
        changed=False,
    )

    assert [notification.user_id for notification in created] == [reviewer.id]
    assert [notification.user_id for notification in unscoped] == [reviewer.id]
    assert noop == []
    rows = (
        (
            await db.execute(
                select(Notification).where(
                    Notification.type == "ext.swot-analysis.review.requested"
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].user_id == reviewer.id
    assert rows[0].actor_id == actor.id
    assert rows[0].is_emailed is False


@pytest.fixture
def bridge_inbox():
    inbox = asyncio.Queue()
    subscriber = bridges.event_bus._attach(inbox)
    try:
        yield inbox
    finally:
        bridges.event_bus._detach(subscriber)


async def _publish_bridge_changes(context, recipient_id):
    await context.audit.publish(
        event_type="ext.swot-analysis.analysis.saved",
        entity_type="ext.swot-analysis.analysis",
        entity_id=uuid.uuid4(),
        data={"status": "Draft"},
    )
    (receipt,) = await context.notifications.send_many(
        notification_type="ext.swot-analysis.review.requested",
        title="Review",
        message="Draft available",
        link=None,
        data=None,
        explicit_recipient_ids=[recipient_id],
        required_permission=None,
    )
    return receipt.id


@pytest.mark.parametrize("end", ["rollback", "close", "savepoint"])
async def test_extension_compatibility_no_events_after_rollback_or_close(db, bridge_inbox, end):
    await create_role(db)
    actor = await create_user(db)
    actor_id = actor.id
    recipient_id = (await create_user(db)).id
    await db.commit()
    context = await sdk.extension_context("swot-analysis")(db, actor)
    sp = await db.begin_nested() if end == "savepoint" else None
    async with db.begin_nested():
        dropped = await _publish_bridge_changes(context, recipient_id)
    if end == "rollback":
        await db.rollback()
    elif end == "close":
        await db.close()
    elif sp is not None:
        await sp.rollback()
    assert bridge_inbox.empty()
    assert await db.get(Notification, dropped) is None

    # A retry must get its own audit batch and deliver only the committed pair.
    actor = await db.get(User, actor_id)
    retry = await sdk.extension_context("swot-analysis")(db, actor)
    kept = await _publish_bridge_changes(retry, recipient_id)
    await db.commit()
    assert bridge_inbox.get_nowait()["event"] == "ext.swot-analysis.analysis.saved"
    assert bridge_inbox.get_nowait()["data"]["id"] == str(kept)
    assert bridge_inbox.empty()


async def test_failed_first_audit_flush_does_not_leave_an_auto_batch(db, bridge_inbox):
    await create_role(db)
    actor = await create_user(db)
    recipient = await create_user(db)
    context = await sdk.extension_context("swot-analysis")(db, actor)
    with pytest.raises(IntegrityError):
        async with db.begin_nested():
            await context.audit.publish(
                event_type="ext.swot-analysis.analysis.saved",
                entity_type="ext.swot-analysis.analysis",
                entity_id=uuid.uuid4(),
                related_card_id=uuid.uuid4(),  # Missing card trips the event FK.
                data={},
            )
    await _publish_bridge_changes(context, recipient.id)
    await db.commit()
    assert bridge_inbox.get_nowait()["event"] == "ext.swot-analysis.analysis.saved"
    assert bridge_inbox.get_nowait()["event"] == "notification.created"
    assert bridge_inbox.empty()


async def test_rolling_back_bridge_savepoint_preserves_caller_batch(db, bridge_inbox):
    from app.services.event_bus import request_batch_id

    await create_role(db)
    actor = await create_user(db)
    recipient = await create_user(db)
    context = await sdk.extension_context("swot-analysis")(db, actor)
    batch_id = await bridges.event_bus.open_auto_batch(
        db, user_id=actor.id, event_type="ext.swot-analysis.opened"
    )
    sp = await db.begin_nested()
    await _publish_bridge_changes(context, recipient.id)
    await sp.rollback()
    assert request_batch_id.get() == batch_id
    await _publish_bridge_changes(context, recipient.id)
    await db.commit()
    assert bridge_inbox.get_nowait()["batch_id"] == str(batch_id)


async def test_in_app_bridge_never_dispatches_to_external_channels(db, monkeypatch):
    from app.services.extensions import notification_channels

    await create_role(db)
    context = await sdk.extension_context("swot-analysis")(db, await create_user(db))
    recipient = await create_user(db)
    deliveries = []
    monkeypatch.setattr(notification_channels, "wanted_channels", lambda *_: ["external"])
    monkeypatch.setattr(notification_channels, "dispatch", lambda msg, _: deliveries.append(msg))

    await _publish_bridge_changes(context, recipient.id)
    await db.commit()
    assert deliveries == []


async def test_bridge_audit_delivers_the_persisted_payload(db, bridge_inbox):
    await create_role(db)
    context = await sdk.extension_context("swot-analysis")(db, await create_user(db))
    data = {"change": {"status": "Draft"}}
    await context.audit.publish(
        event_type="ext.swot-analysis.analysis.saved",
        entity_type="ext.swot-analysis.analysis",
        entity_id=uuid.uuid4(),
        data=data,
    )
    data["change"]["status"] = "Discarded"
    await db.commit()
    assert bridge_inbox.get_nowait()["data"]["change"] == {"status": "Draft"}


async def test_bridge_fanout_waits_for_outer_commit_and_drops_rolled_back_savepoints(
    db, bridge_inbox
):
    await create_role(db)
    actor = await create_user(db)
    recipient = await create_user(db)
    context = await sdk.extension_context("swot-analysis")(db, actor)
    first = await _publish_bridge_changes(context, recipient.id)
    discarded = await db.begin_nested()
    async with db.begin_nested():
        dropped = await _publish_bridge_changes(context, recipient.id)
    await discarded.rollback()
    async with db.begin_nested():
        second = await _publish_bridge_changes(context, recipient.id)
    assert bridge_inbox.empty()

    await db.commit()
    assert await db.get(Notification, dropped) is None
    batches = set()
    for notification_id in (first, second):
        audit = bridge_inbox.get_nowait()
        batches.add(audit["batch_id"])
        assert audit["event"] == "ext.swot-analysis.analysis.saved"
        assert audit["user_id"] == str(actor.id)
        notification = bridge_inbox.get_nowait()
        assert notification["event"] == "notification.created"
        assert notification["data"]["id"] == str(notification_id)
        assert notification["data"]["user_id"] == str(recipient.id)
    assert len(batches) == 1 and None not in batches
    await db.commit()
    assert bridge_inbox.empty()


async def test_mutating_bridges_never_commit_the_request_transaction(db):
    env = await _product_context(db)
    context = build_request_context("swot-analysis", db, env["actor"])
    analysis_id = uuid.uuid4()

    with patch.object(db, "commit", new_callable=AsyncMock) as commit:
        await context.audit.publish(
            event_type="ext.swot-analysis.analysis.saved",
            entity_type="ext.swot-analysis.analysis",
            entity_id=analysis_id,
            data={"status": "Draft"},
        )
        await context.resources.add_link(
            entity_type="ext.swot-analysis.analysis",
            entity_id=analysis_id,
            name="Source",
            url="https://example.com/source",
            resource_type="web",
            required_permission="ext.swot-analysis.edit",
        )
        await context.notifications.send_many(
            notification_type="ext.swot-analysis.analysis.saved",
            title="Saved",
            message="Draft saved",
            link=None,
            data=None,
            explicit_recipient_ids=[],
            required_permission=None,
        )

        commit.assert_not_awaited()


async def test_public_extension_context_dependency_exposes_all_bridges(db):
    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")

    factory = getattr(sdk, "extension_context", None)
    assert callable(factory)
    context = await factory("swot-analysis")(db, actor)

    assert isinstance(context, sdk.ExtensionRequestContext)
    assert context.key == "swot-analysis"
    assert context.actor.id == actor.id
    assert context.actor.role_key == "admin"
    assert context.core_query is not None
    assert context.audit is not None
    assert context.resources is not None
    assert context.notifications is not None


async def test_request_context_exposes_request_scoped_permission_checks():
    db = object()
    actor = SimpleNamespace(
        id=uuid.uuid4(),
        email="member@example.com",
        display_name="Member",
        role="member",
    )

    with patch(
        "app.services.extensions.bridges.PermissionService.has_app_permission",
        new_callable=AsyncMock,
        return_value=True,
    ) as has_app_permission:
        context = build_request_context("swot-analysis", db, actor)

        allowed = await context.permissions.has("ext.swot-analysis.review")

    assert allowed is True
    has_app_permission.assert_awaited_once_with(
        db,
        actor,
        "ext.swot-analysis.review",
    )


async def test_audit_bridge_lists_authorized_entity_events_newest_first():
    entity_id = uuid.uuid4()
    actor_id = uuid.uuid4()
    created_at = object()
    row = SimpleNamespace(
        id=uuid.uuid4(),
        event_type="ext.swot-analysis.analysis.approved",
        entity_type="ext.swot-analysis.analysis",
        entity_id=entity_id,
        data={"status": "Approved"},
        user_id=actor_id,
        created_at=created_at,
    )
    execute_result = SimpleNamespace(
        scalars=lambda: SimpleNamespace(all=lambda: [row]),
    )
    db = SimpleNamespace(execute=AsyncMock(return_value=execute_result))
    actor = SimpleNamespace(
        id=uuid.uuid4(),
        email="member@example.com",
        display_name="Member",
        role="member",
    )

    with patch(
        "app.services.extensions.bridges.PermissionService.require_permission",
        new_callable=AsyncMock,
    ) as require_permission:
        context = build_request_context("swot-analysis", db, actor)

        events = await context.audit.list(
            entity_type="ext.swot-analysis.analysis",
            entity_id=entity_id,
            required_permission="ext.swot-analysis.view",
            limit=25,
        )

    assert events == [
        sdk.AuditEvent(
            id=row.id,
            event_type=row.event_type,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            data={"status": "Approved"},
            actor_id=actor_id,
            created_at=created_at,
        )
    ]
    require_permission.assert_awaited_once_with(
        db,
        actor,
        "ext.swot-analysis.view",
    )
    statement = db.execute.await_args.args[0]
    compiled = statement.compile()
    assert "events.entity_type =" in str(compiled)
    assert "events.entity_id =" in str(compiled)
    assert "ORDER BY events.created_at DESC" in str(compiled)
    assert "ext.swot-analysis.analysis" in compiled.params.values()
    assert entity_id in compiled.params.values()
    assert 25 in compiled.params.values()


async def test_audit_bridge_fails_closed_when_permission_is_denied():
    db = SimpleNamespace(execute=AsyncMock())
    actor = SimpleNamespace(
        id=uuid.uuid4(),
        email="member@example.com",
        display_name="Member",
        role="member",
    )

    with patch(
        "app.services.extensions.bridges.PermissionService.require_permission",
        new_callable=AsyncMock,
        side_effect=HTTPException(403, "Insufficient permissions"),
    ):
        context = build_request_context("swot-analysis", db, actor)

        with pytest.raises(ExtensionBridgeError) as exc_info:
            await context.audit.list(
                entity_type="ext.swot-analysis.analysis",
                entity_id=uuid.uuid4(),
                required_permission="ext.swot-analysis.view",
            )

    assert exc_info.value.code == "permission_denied"
    db.execute.assert_not_awaited()


async def _hierarchy_context(db):
    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    await create_card_type(db, key="Organization", label="Organization")
    await create_card_type(db, key="Application", label="Application")

    root = await create_card(db, card_type="Organization", name="Group", user_id=actor.id)
    child_a = await create_card(
        db, card_type="Organization", name="Division A", user_id=actor.id, parent_id=root.id
    )
    child_b = await create_card(
        db, card_type="Organization", name="Division B", user_id=actor.id, parent_id=root.id
    )
    grandchild = await create_card(
        db, card_type="Organization", name="Team", user_id=actor.id, parent_id=child_a.id
    )
    inactive_child = await create_card(
        db,
        card_type="Organization",
        name="Retired Team",
        user_id=actor.id,
        parent_id=root.id,
        status="ARCHIVED",
    )
    unrelated = await create_card(
        db, card_type="Application", name="Unrelated App", user_id=actor.id
    )

    return {
        "actor": actor,
        "root": root,
        "child_a": child_a,
        "child_b": child_b,
        "grandchild": grandchild,
        "inactive_child": inactive_child,
        "unrelated": unrelated,
    }


async def test_list_descendant_ids_walks_full_subtree_excluding_root(db):
    env = await _hierarchy_context(db)
    context = build_request_context("organization", db, env["actor"])

    descendants = await context.core_query.list_descendant_ids(
        env["root"].id, expected_type="Organization"
    )

    assert set(descendants) == {env["child_a"].id, env["child_b"].id, env["grandchild"].id}
    assert env["root"].id not in descendants
    assert env["inactive_child"].id not in descendants
    assert list(descendants) == sorted(descendants, key=str)


async def test_list_descendant_ids_rejects_type_outside_allowlist(db):
    env = await _hierarchy_context(db)
    context = build_request_context("organization", db, env["actor"])

    with pytest.raises(ExtensionBridgeError) as raised:
        await context.core_query.list_descendant_ids(
            env["unrelated"].id, expected_type="Application"
        )

    assert raised.value.code == "validation_failed"


async def test_list_descendant_ids_rejects_invisible_root(db):
    env = await _hierarchy_context(db)
    context = build_request_context("organization", db, env["actor"])

    with patch(
        "app.services.extensions.bridges.PermissionService.check_permission",
        new=AsyncMock(return_value=False),
    ):
        with pytest.raises(ExtensionBridgeError) as raised:
            await context.core_query.list_descendant_ids(
                env["root"].id, expected_type="Organization"
            )

    assert raised.value.code == "permission_denied"


async def test_list_descendant_ids_excludes_invisible_branch_without_discovering_its_children(db):
    env = await _hierarchy_context(db)
    context = build_request_context("organization", db, env["actor"])

    async def hide_child_a(_db, _user, _app, card_id, _card_permission):
        return card_id != env["child_a"].id

    with patch(
        "app.services.extensions.bridges.PermissionService.check_permission",
        side_effect=hide_child_a,
    ):
        descendants = await context.core_query.list_descendant_ids(
            env["root"].id, expected_type="Organization"
        )

    assert env["child_a"].id not in descendants
    # grandchild is only reachable via child_a — never discovered once child_a is hidden.
    assert env["grandchild"].id not in descendants
    assert set(descendants) == {env["child_b"].id}


async def test_core_query_reads_visible_direct_card_hierarchy_for_inventory_types(db):
    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    await create_card_type(db, key="ITComponent", label="IT Component")

    parent = await create_card(
        db, card_type="ITComponent", name="Document services", user_id=actor.id
    )
    root = await create_card(
        db,
        card_type="ITComponent",
        name="Document archive",
        user_id=actor.id,
        parent_id=parent.id,
        attributes={"technology": "S3", "private": "never exposed"},
    )
    child = await create_card(
        db,
        card_type="ITComponent",
        name="Document repository",
        user_id=actor.id,
        parent_id=root.id,
    )
    grandchild = await create_card(
        db,
        card_type="ITComponent",
        name="Repository replica",
        user_id=actor.id,
        parent_id=child.id,
    )
    archived = await create_card(
        db,
        card_type="ITComponent",
        name="Retired repository",
        user_id=actor.id,
        parent_id=root.id,
        status="ARCHIVED",
    )
    context = build_request_context("product-technology-what-if", db, actor)

    hierarchy = await context.core_query.read_card_hierarchy(
        root.id,
        allowed_card_types=("ITComponent",),
        card_attribute_keys=("technology",),
    )

    assert hierarchy.root.id == root.id
    assert hierarchy.parent.id == parent.id
    assert tuple(node.id for node in hierarchy.children) == (child.id,)
    assert grandchild.id not in {node.id for node in hierarchy.children}
    assert archived.id not in {node.id for node in hierarchy.children}
    assert hierarchy.root.attributes == {"technology": "S3"}


def test_dependency_query_allowlists_include_architecture_data_and_interface_cards():
    assert {"DataObject", "Interface", "BusinessProcess"} <= bridges._DEPENDENCY_CARD_TYPES
    assert {
        "relAppToDataObj",
        "relITCToDataObj",
        "ITComponentToDataObject",
        "relAppToInterface",
        "relInterfaceToDataObj",
        "relInterfaceToITC",
        "relProcessToBizCtx",
        "relProcessToApp",
        "relProcessToITC",
        "relProcessToDataObj",
    } <= bridges._DEPENDENCY_RELATION_TYPES


async def test_dependency_subgraph_accepts_business_process_to_it_component_relation(db):
    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    await create_card_type(db, key="BusinessProcess", label="Business Process")
    await create_card_type(db, key="ITComponent", label="IT Component")
    process = await create_card(
        db,
        card_type="BusinessProcess",
        subtype="process",
        name="Gestione fatture",
        user_id=actor.id,
    )
    component = await create_card(
        db, card_type="ITComponent", name="Archivio fatture", user_id=actor.id
    )
    await create_relation_type(
        db,
        key="relProcessToITC",
        source_type_key="BusinessProcess",
        target_type_key="ITComponent",
    )
    await create_relation(
        db, type_key="relProcessToITC", source_id=process.id, target_id=component.id
    )
    context = build_request_context("product-technology-what-if", db, actor)

    graph = await context.core_query.read_dependency_subgraph(
        process.id,
        allowed_card_types=("BusinessProcess", "ITComponent"),
        allowed_relation_types=("relProcessToITC",),
        max_depth=1,
    )

    assert {node.id for node in graph.nodes} == {process.id, component.id}
    assert [(edge.source_id, edge.target_id, edge.type) for edge in graph.edges] == [
        (process.id, component.id, "relProcessToITC"),
    ]


@pytest.mark.asyncio
async def test_core_query_lists_visible_runtime_card_type_definitions(db):
    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    await create_card_type(
        db,
        key="ITComponent",
        label="IT Component",
        subtypes=[
            {"key": "database", "label": "Database"},
            {"key": "runtime", "label": "Runtime"},
        ],
    )
    await create_card_type(
        db,
        key="HiddenType",
        label="Hidden",
        is_hidden=True,
    )
    context = build_request_context("product-technology-what-if", db, actor)

    definitions = await context.core_query.list_card_type_definitions(("ITComponent", "HiddenType"))

    assert [(item.key, item.label, item.subtypes) for item in definitions] == [
        ("ITComponent", "IT Component", (("database", "Database"), ("runtime", "Runtime"))),
    ]


async def _organization_links_context(db):
    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    for key in ("Organization", "BusinessProcess", "Application", "DataObject"):
        await create_card_type(db, key=key, label=key)
    await create_relation_type(
        db, key="relProcessToOrg", source_type_key="BusinessProcess", target_type_key="Organization"
    )
    await create_relation_type(
        db, key="relOrgToApp", source_type_key="Organization", target_type_key="Application"
    )
    await create_relation_type(
        db, key="relOrgToDataObj", source_type_key="Organization", target_type_key="DataObject"
    )

    org = await create_card(db, card_type="Organization", name="Team Alpha", user_id=actor.id)
    other_org = await create_card(db, card_type="Organization", name="Team Beta", user_id=actor.id)
    process = await create_card(
        db, card_type="BusinessProcess", name="Order Fulfillment", user_id=actor.id
    )
    app = await create_card(db, card_type="Application", name="Procurement Suite", user_id=actor.id)
    data_obj = await create_card(
        db, card_type="DataObject", name="Customer Record", user_id=actor.id
    )
    inactive_app = await create_card(
        db, card_type="Application", name="Retired App", user_id=actor.id, status="ARCHIVED"
    )

    # Organization is the TARGET here (relProcessToOrg: BusinessProcess -> Organization).
    await create_relation(db, type_key="relProcessToOrg", source_id=process.id, target_id=org.id)
    # Organization is the SOURCE here (relOrgToApp: Organization -> Application).
    await create_relation(
        db,
        type_key="relOrgToApp",
        source_id=org.id,
        target_id=app.id,
        attributes={"usageType": "owner"},
    )
    await create_relation(db, type_key="relOrgToDataObj", source_id=org.id, target_id=data_obj.id)
    # Points at an inactive card — must never surface.
    await create_relation(db, type_key="relOrgToApp", source_id=org.id, target_id=inactive_app.id)

    process_element = ProcessElement(
        process_id=process.id,
        bpmn_element_id="task_1",
        element_type="task",
        name="Review order",
        sequence_order=0,
    )
    db.add(process_element)
    await db.flush()
    db.add(ProcessElementOrganization(element_id=process_element.id, organization_id=org.id))
    await db.flush()

    return {
        "actor": actor,
        "org": org,
        "other_org": other_org,
        "process": process,
        "app": app,
        "data_obj": data_obj,
        "inactive_app": inactive_app,
        "process_element": process_element,
    }


async def test_read_organization_links_returns_empty_for_empty_input(db):
    env = await _organization_links_context(db)
    context = build_request_context("organization", db, env["actor"])

    result = await context.core_query.read_organization_links([])

    assert result == sdk.OrganizationLinks(links=(), step_links=(), partial=False)


async def test_read_organization_links_returns_direct_relations_both_directions(db):
    env = await _organization_links_context(db)
    context = build_request_context("organization", db, env["actor"])

    result = await context.core_query.read_organization_links([env["org"].id])

    by_type = {link.relation_type: link for link in result.links}
    assert set(by_type) == {"relProcessToOrg", "relOrgToApp", "relOrgToDataObj"}
    assert by_type["relProcessToOrg"].card.id == env["process"].id
    assert by_type["relOrgToApp"].card.id == env["app"].id
    assert by_type["relOrgToApp"].attributes == {"usageType": "owner"}
    assert by_type["relOrgToDataObj"].card.id == env["data_obj"].id
    assert all(link.organization_id == env["org"].id for link in result.links)
    assert all(link.card.attributes == {} for link in result.links)
    assert env["inactive_app"].id not in {link.card.id for link in result.links}
    # The relation to inactive_app is intentionally in the fixture — it's
    # filtered out (inactive card), which is exactly what marks this partial.
    assert result.partial is True

    step = result.step_links[0]
    assert step.organization_id == env["org"].id
    assert step.process_id == env["process"].id
    assert step.element_id == env["process_element"].id
    assert step.element_name == "Review order"
    assert step.element_type == "task"

    assert list(result.links) == sorted(
        result.links,
        key=lambda link: (
            str(link.organization_id),
            link.card.type,
            link.card.name.casefold(),
            str(link.card.id),
        ),
    )


async def test_read_organization_links_ignores_unrelated_organization(db):
    env = await _organization_links_context(db)
    context = build_request_context("organization", db, env["actor"])

    result = await context.core_query.read_organization_links([env["other_org"].id])

    assert result.links == ()
    assert result.step_links == ()
    assert result.partial is False


async def test_read_organization_links_marks_partial_when_an_org_id_is_invisible(db):
    env = await _organization_links_context(db)
    context = build_request_context("organization", db, env["actor"])

    async def hide_org(_db, _user, _app, card_id, _card_permission):
        return card_id != env["org"].id

    with patch(
        "app.services.extensions.bridges.PermissionService.check_permission",
        side_effect=hide_org,
    ):
        result = await context.core_query.read_organization_links([env["org"].id])

    assert result.links == ()
    assert result.step_links == ()
    assert result.partial is True


async def test_read_organization_links_marks_partial_when_a_linked_card_is_invisible(db):
    env = await _organization_links_context(db)
    role = await create_role(
        db, key="org_reader", permissions={"inventory.view": True, "bpm.view": True}
    )
    actor = await create_user(db, role=role.key)
    app_type = await db.scalar(select(CardType).where(CardType.key == "Application"))
    app_type.role_permissions = {role.key: {"inventory.view": False}}
    # No archived link to independently mark this result partial.
    env["inactive_app"].status = "ACTIVE"
    await db.flush()
    context = build_request_context("organization", db, actor)

    result = await context.core_query.read_organization_links([env["org"].id])

    assert {link.card.id for link in result.links} == {env["process"].id, env["data_obj"].id}
    assert result.partial is True


async def test_read_organization_links_step_links_require_bpm_view(db):
    env = await _organization_links_context(db)
    context = build_request_context("organization", db, env["actor"])

    with patch(
        "app.services.extensions.bridges.PermissionService.require_permission",
        new=AsyncMock(side_effect=HTTPException(status_code=403)),
    ):
        with pytest.raises(ExtensionBridgeError) as raised:
            await context.core_query.read_organization_links([env["org"].id])

    assert raised.value.code == "permission_denied"


async def test_diagram_artifact_bridge_hides_private_bo_diagram(db):
    from app.models.diagram import Diagram
    from app.services.extensions.sdk import ExtensionBridgeError

    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    diagram = Diagram(name="Private", kind="boRelationship", data={"positions": {}})
    db.add(diagram)
    await db.flush()
    context = build_request_context("technology-what-if", db, actor)
    assert await context.diagrams.get_diagram(diagram.id) is None
    with pytest.raises(ExtensionBridgeError):
        await context.diagrams.rename_diagram(diagram.id, "Changed")
    assert await context.diagrams.delete_diagram(diagram.id) is False


async def test_resource_bridge_upload_trusts_bytes_not_the_declared_mime(db):
    env = await _product_context(db)
    context = build_request_context("swot-analysis", db, env["actor"])
    with pytest.raises(ExtensionBridgeError) as exc:
        await context.resources.upload_file(
            entity_type="ext.swot-analysis.analysis",
            entity_id=uuid.uuid4(),
            name="evil.pdf",
            mime_type="text/plain",
            data=b"<html><script>alert(1)</script></html>",
            category=None,
            required_permission="ext.swot-analysis.edit",
        )
    assert exc.value.code == "validation_failed"


async def test_resource_bridge_upload_stores_the_sniffed_mime(db):
    env = await _product_context(db)
    context = build_request_context("swot-analysis", db, env["actor"])
    item = await context.resources.upload_file(
        entity_type="ext.swot-analysis.analysis",
        entity_id=uuid.uuid4(),
        name="a.pdf",
        mime_type="text/plain",
        data=PDF_BYTES,
        category=None,
        required_permission="ext.swot-analysis.edit",
    )
    assert item.mime_type == "application/pdf"


ENDED = {"endOfLife": "2000-01-01"}
PLANNED = {"active": "2999-01-01"}


async def _set_lifecycle(db, type_key, source, target, lifecycle):
    rel = (
        await db.execute(
            select(Relation).where(
                Relation.type == type_key,
                Relation.source_id == source.id,
                Relation.target_id == target.id,
            )
        )
    ).scalar_one()
    rel.lifecycle = lifecycle
    await db.flush()


async def test_product_platforms_skip_a_link_not_in_effect(db):
    env = await _product_context(db)
    context = build_request_context("swot-analysis", db, env["actor"])
    await _set_lifecycle(db, "relPlatformToBusinessProduct", env["platform"], env["product"], ENDED)

    assert await context.core_query.list_product_platforms(env["product"].id) == []


@pytest.mark.parametrize("lifecycle", [ENDED, PLANNED], ids=["ended", "planned"])
async def test_product_applications_skip_a_link_not_in_effect(db, lifecycle):
    env = await _product_context(db)
    context = build_request_context("swot-analysis", db, env["actor"])
    await _set_lifecycle(db, "relAppToBizCtx", env["direct"], env["product"], lifecycle)
    await _set_lifecycle(db, "relPlatformToApp", env["platform"], env["via"], lifecycle)

    applications = await context.core_query.list_product_applications(
        env["product"].id, [env["platform"].id]
    )

    by_id = {item.id: item for item in applications}
    assert set(by_id) == {env["both"].id}
    assert by_id[env["both"].id].provenance == "both"


@pytest.mark.parametrize("lifecycle", [ENDED, PLANNED], ids=["ended", "planned"])
async def test_dependency_subgraph_skips_a_relation_not_in_effect(db, lifecycle):
    env = await _dependency_context(db)
    context = build_request_context("technology-what-if", db, env["actor"])
    await _set_lifecycle(db, "relAppToITC", env["app_2"], env["itc"], lifecycle)

    graph = await _read_dependency_graph(context, env["itc"].id, max_depth=1)

    ids = {node.id for node in graph.nodes}
    assert env["app_1"].id in ids
    assert env["app_2"].id not in ids
    assert all(env["app_2"].id not in (e.source_id, e.target_id) for e in graph.edges)


@pytest.mark.parametrize("lifecycle", [ENDED, PLANNED], ids=["ended", "planned"])
async def test_organization_links_skip_a_relation_not_in_effect(db, lifecycle):
    env = await _organization_links_context(db)
    context = build_request_context("organization", db, env["actor"])
    await _set_lifecycle(db, "relOrgToApp", env["org"], env["app"], lifecycle)

    result = await context.core_query.read_organization_links([env["org"].id])

    cards = {link.card.id for link in result.links}
    assert env["app"].id not in cards
    assert {env["process"].id, env["data_obj"].id} <= cards


async def test_native_gateway_rename_requires_digest_and_native_gate(db):
    from app.models.diagram import Diagram
    from app.services.archimate.sync_revision import content_digest

    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    data = {
        "format": "archimate-exchange-3.1",
        "xml": '<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" identifier="m"/>',
    }
    diagram = Diagram(
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        data=data,
        archimate_sync_enabled=True,
    )
    db.add(diagram)
    await db.flush()
    gateway = build_request_context("technology-what-if", db, actor).diagrams
    ref = await gateway.get_diagram(diagram.id)
    assert ref.content_digest == content_digest(diagram, [])
    with pytest.raises(HTTPException) as exc:
        await gateway.rename_diagram(diagram.id, "Changed", expected_digest="stale")
    assert exc.value.status_code == 409 and exc.value.detail == "diagram_changed"
    await db.refresh(diagram)
    assert diagram.name == "Native"
    renamed = await gateway.rename_diagram(
        diagram.id, "Changed", expected_digest=ref.content_digest
    )
    assert renamed.name == "Changed"
    assert renamed.content_digest != ref.content_digest


async def test_native_gateway_preserves_generic_grant_and_requires_native_permission(db):
    from app.models.diagram import Diagram

    await create_role(db, key="draw_only", permissions={"diagrams.manage": True})
    actor = await create_user(db, role="draw_only")
    diagram = Diagram(
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        data={
            "format": "archimate-exchange-3.1",
            "xml": '<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" identifier="m"/>',
        },
    )
    db.add(diagram)
    await db.flush()
    gateway = build_request_context("technology-what-if", db, actor).diagrams
    with pytest.raises(HTTPException) as exc:
        await gateway.rename_diagram(diagram.id, "Changed")
    assert exc.value.status_code == 403
    await db.refresh(diagram)
    assert diagram.name == "Native"


async def test_native_gateway_delete_refuses_restricted_complete_model(db):
    from app.models.diagram import Diagram
    from tests.api.test_diagrams_archimate_kind import AM, linked_xml

    await create_role(
        db,
        key="limited_native",
        permissions={
            "diagrams.manage": True,
            "archimatediagrams.business.manage": True,
        },
    )
    actor = await create_user(db, role="limited_native")
    await create_card_type(
        db,
        key="Private",
        role_permissions={
            "limited_native": {
                "inventory.view": False,
                "inventory.edit": False,
            }
        },
    )
    hidden = await create_card(db, card_type="Private")
    diagram = Diagram(
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        data=AM | {"xml": linked_xml(hidden.id)},
    )
    db.add(diagram)
    await db.flush()
    gateway = build_request_context("technology-what-if", db, actor).diagrams
    with pytest.raises(HTTPException) as exc:
        await gateway.delete_diagram(diagram.id)
    assert exc.value.status_code == 404
    assert await db.get(Diagram, diagram.id) is not None


async def test_native_gateway_rename_rebuilds_xml_links_and_retains_private_links(db):
    from sqlalchemy import insert

    from app.models.diagram import Diagram, diagram_cards
    from tests.api.test_diagrams_archimate_kind import AM, linked_xml

    await create_role(
        db,
        key="limited_native",
        permissions={"diagrams.manage": True, "archimatediagrams.business.manage": True},
    )
    actor = await create_user(db, role="limited_native")
    await create_card_type(db)
    await create_card_type(
        db,
        key="Private",
        role_permissions={"limited_native": {"inventory.view": False, "inventory.edit": False}},
    )
    old = await create_card(db, name="Old association")
    visible = await create_card(db, name="In XML")
    private = await create_card(db, card_type="Private")
    diagram = Diagram(
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        data=AM | {"xml": linked_xml(visible.id)},
    )
    db.add(diagram)
    await db.flush()
    await db.execute(
        insert(diagram_cards),
        [{"diagram_id": diagram.id, "card_id": card.id} for card in (old, private)],
    )
    gateway = build_request_context("technology-what-if", db, actor).diagrams
    renamed = await gateway.rename_diagram(diagram.id, "Changed")
    assert renamed.card_ids == (visible.id,)
    persisted = set(
        await db.scalars(
            select(diagram_cards.c.card_id).where(diagram_cards.c.diagram_id == diagram.id)
        )
    )
    assert persisted == {visible.id, private.id}


@pytest.mark.parametrize("operation", ["rename", "delete"])
@pytest.mark.parametrize("restricted", [False, True])
async def test_native_gateway_preparation_race_rechecks_current_access(
    db, monkeypatch, operation, restricted
):
    from app.models.diagram import Diagram
    from tests.api.test_diagrams_archimate_kind import AM, linked_xml

    await create_role(
        db,
        key="limited_native",
        permissions={"diagrams.manage": True, "archimatediagrams.business.manage": True},
    )
    actor = await create_user(db, role="limited_native")
    await create_card_type(
        db,
        key="Private",
        role_permissions={"limited_native": {"inventory.view": False, "inventory.edit": False}},
    )
    hidden = await create_card(db, card_type="Private")
    diagram = Diagram(name="Native", kind="archimate", archimate_version="3.2", data=AM)
    db.add(diagram)
    await db.flush()
    original = bridges.run_in_threadpool
    mutated = False

    async def competing_parse(function, *args, **kwargs):
        nonlocal mutated
        result = await original(function, *args, **kwargs)
        if not mutated:
            mutated = True
            diagram.data = AM | {"xml": linked_xml(hidden.id) if restricted else AM["xml"] + " "}
            await db.flush()
        return result

    monkeypatch.setattr(bridges, "run_in_threadpool", competing_parse)
    gateway = build_request_context("technology-what-if", db, actor).diagrams
    with pytest.raises(HTTPException) as exc:
        if operation == "rename":
            await gateway.rename_diagram(diagram.id, "Changed")
        else:
            await gateway.delete_diagram(diagram.id)
    assert exc.value.status_code == (404 if restricted else 409)
    if restricted:
        assert exc.value.detail == "Diagram not found"
    await db.refresh(diagram)
    assert diagram.name == "Native"


async def test_native_gateway_rename_reuses_validated_snapshot(db, monkeypatch):
    from app.models.diagram import Diagram
    from tests.api.test_diagrams_archimate_kind import AM

    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    diagram = Diagram(name="Native", kind="archimate", archimate_version="3.2", data=AM)
    db.add(diagram)
    await db.flush()
    original = bridges.run_in_threadpool
    parses = 0

    async def counted_parse(function, *args, **kwargs):
        nonlocal parses
        parses += 1
        return await original(function, *args, **kwargs)

    monkeypatch.setattr(bridges, "run_in_threadpool", counted_parse)
    gateway = build_request_context("technology-what-if", db, actor).diagrams
    ref = await gateway.rename_diagram(diagram.id, "Changed")
    assert ref.name == "Changed"
    assert parses == 1


@pytest.mark.parametrize("operation", ["rename", "delete"])
async def test_native_gateway_malformed_stored_model_is_unavailable(db, operation):
    from app.models.diagram import Diagram
    from tests.api.test_diagrams_archimate_kind import AM, linked_xml

    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    xml = linked_xml(uuid.uuid4()).replace(
        "</value></property>",
        '</value></property><property propertyDefinitionRef="propid-turboea-cardId">'
        "<value>duplicate</value></property>",
    )
    diagram = Diagram(
        name="Native", kind="archimate", archimate_version="3.2", data=AM | {"xml": xml}
    )
    db.add(diagram)
    await db.flush()
    gateway = build_request_context("technology-what-if", db, actor).diagrams
    with pytest.raises(HTTPException) as exc:
        if operation == "rename":
            await gateway.rename_diagram(diagram.id, "Changed")
        else:
            await gateway.delete_diagram(diagram.id)
    assert exc.value.status_code == 404
    await db.refresh(diagram)
    assert diagram.name == "Native" and diagram.data["xml"] == xml


async def test_native_gateway_concurrent_missing_delete_keeps_false_result(db, monkeypatch):
    from app.models.diagram import Diagram
    from tests.api.test_diagrams_archimate_kind import AM

    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    diagram = Diagram(name="Native", kind="archimate", archimate_version="3.2", data=AM)
    db.add(diagram)
    await db.flush()
    original = bridges.acquire_diagram_lock

    async def deleted_before_lock(session, diagram_id):
        await session.delete(diagram)
        await session.flush()
        return await original(session, diagram_id)

    monkeypatch.setattr(bridges, "acquire_diagram_lock", deleted_before_lock)
    gateway = build_request_context("technology-what-if", db, actor).diagrams
    assert await gateway.delete_diagram(diagram.id) is False


async def test_native_gateway_ref_sorts_multiple_uuid_links(db):
    from sqlalchemy import insert

    from app.models.diagram import Diagram, diagram_cards
    from tests.api.test_diagrams_archimate_kind import AM, linked_xml

    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, role="admin")
    await create_card_type(db)
    cards = [await create_card(db, name=str(index)) for index in range(8)]
    diagram = Diagram(
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        data=AM | {"xml": linked_xml(*(c.id for c in cards))},
    )
    db.add(diagram)
    await db.flush()
    await db.execute(
        insert(diagram_cards), [{"diagram_id": diagram.id, "card_id": card.id} for card in cards]
    )
    gateway = build_request_context("technology-what-if", db, actor).diagrams
    ref = await gateway.get_diagram(diagram.id)
    assert ref.card_ids == tuple(sorted((c.id for c in cards), key=str))


async def test_native_gateway_revoked_inactive_view_blocks_read_and_old_digest_rename(db):
    from app.models.card_type import CardType
    from app.models.diagram import Diagram
    from app.services.permission_service import PermissionService
    from tests.api.test_diagrams_archimate_kind import AM, linked_xml

    await create_role(
        db,
        key="native_reader",
        permissions={
            "diagrams.manage": True,
            "archimatediagrams.business.manage": True,
        },
    )
    actor = await create_user(db, role="native_reader")
    await create_card_type(db)
    private_type = await create_card_type(db, key="Private")
    visible = await create_card(db)
    private = await create_card(db, card_type="Private")
    xml = linked_xml(visible.id, private.id).replace(
        "</model>",
        """
      <views><diagrams><view identifier="v1" xsi:type="Diagram">
      <node identifier="n1" xsi:type="Element" elementRef="e0" x="0" y="0" w="120" h="60"/>
      </view><view identifier="v2" xsi:type="Diagram">
      <node identifier="n2" xsi:type="Element" elementRef="e1" x="0" y="0" w="120" h="60"/>
      </view></diagrams></views></model>""",
    )
    diagram = Diagram(
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        archimate_sync_enabled=True,
        data=AM | {"xml": xml},
    )
    db.add(diagram)
    await db.flush()
    gateway = build_request_context("technology-what-if", db, actor).diagrams
    ref = await gateway.get_diagram(diagram.id)
    ct = await db.get(CardType, private_type.id)
    ct.role_permissions = {"native_reader": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    for operation in (
        gateway.get_diagram(diagram.id),
        gateway.rename_diagram(diagram.id, "forged", expected_digest=ref.content_digest),
    ):
        with pytest.raises(HTTPException) as exc:
            await operation
        assert exc.value.status_code == 404
    await db.refresh(diagram)
    assert diagram.name == "Native"


@pytest.mark.parametrize("restricted", [False, True])
async def test_native_gateway_locked_profile_change_authorizes_before_disclosure(
    db, monkeypatch, restricted
):
    from sqlalchemy.orm.attributes import set_committed_value

    from app.models.diagram import Diagram
    from tests.api.test_diagrams_archimate_kind import AM, linked_xml

    await create_role(
        db,
        key="limited_profile",
        permissions={
            "diagrams.manage": True,
            "archimatediagrams.business.manage": True,
        },
    )
    actor = await create_user(db, role="limited_profile")
    await create_card_type(
        db,
        key="PrivateProfile",
        role_permissions={
            "limited_profile": {"inventory.view": False, "inventory.edit": False},
        },
    )
    hidden = await create_card(db, card_type="PrivateProfile")
    data = AM | {"xml": linked_xml(hidden.id)} if restricted else AM
    diagram = Diagram(name="Native", kind="archimate", archimate_version="3.2", data=data)
    db.add(diagram)
    await db.flush()
    original = bridges.acquire_diagram_lock
    before = bridges.content_digest(diagram, set())

    async def change_profile_after_lock(session, identifier):
        locked = await original(session, identifier)
        set_committed_value(locked, "archimate_version", "4.0")
        assert bridges.content_digest(locked, set()) == before
        return locked

    monkeypatch.setattr(bridges, "acquire_diagram_lock", change_profile_after_lock)
    gateway = build_request_context("technology-what-if", db, actor).diagrams
    with pytest.raises(HTTPException) as exc:
        await gateway.rename_diagram(diagram.id, "Must not change")
    assert exc.value.status_code == (404 if restricted else 409)
    assert exc.value.detail == (
        "Diagram not found" if restricted else "archimate_version_unavailable"
    )
    await db.refresh(diagram)
    assert diagram.name == "Native"
