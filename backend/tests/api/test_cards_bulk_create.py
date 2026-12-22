"""Integration tests for `POST /cards/bulk-create` and `POST /cards/resolve-refs`."""

from __future__ import annotations

import pytest

from app.core.permissions import MEMBER_PERMISSIONS, VIEWER_PERMISSIONS
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_user,
)


@pytest.fixture
async def bulk_env(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="member", label="Member", permissions=MEMBER_PERMISSIONS)
    await create_role(db, key="viewer", label="Viewer", permissions=VIEWER_PERMISSIONS)
    await create_card_type(db, key="Organization", label="Organization", has_hierarchy=True)
    await create_card_type(db, key="Application", label="Application", has_hierarchy=True)
    admin = await create_user(db, email="admin@test.com", role="admin")
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    return {"admin": admin, "viewer": viewer}


async def test_bulk_create_simple_rows(client, db, bulk_env):
    """Two unrelated cards: both should land as `created`."""
    admin = bulk_env["admin"]
    payload = {
        "cards": [
            {"row_index": 1, "type": "Application", "name": "App A"},
            {"row_index": 2, "type": "Application", "name": "App B"},
        ]
    }
    resp = await client.post("/api/v1/cards/bulk-create", json=payload, headers=auth_headers(admin))
    assert resp.status_code == 200
    body = resp.json()
    assert body["created"] == 2
    assert body["failed"] == 0
    assert [r["status"] for r in body["results"]] == ["created", "created"]


async def test_bulk_create_rejects_duplicate_row_index(client, db, bulk_env):
    """Duplicate `row_index` values (the multi-sheet importer bug in #767)
    must be rejected loudly rather than silently collapsing rows — the
    handler keys parent-resolution / result maps by `row_index`, so a
    duplicate would drop a card while reporting success for both."""
    admin = bulk_env["admin"]
    payload = {
        "cards": [
            {"row_index": 2, "type": "Application", "name": "App from sheet 1"},
            {"row_index": 2, "type": "Organization", "name": "Org from sheet 2"},
        ]
    }
    resp = await client.post("/api/v1/cards/bulk-create", json=payload, headers=auth_headers(admin))
    assert resp.status_code == 422
    assert "row_index" in resp.json()["detail"]
    # Nothing should have been created.
    listing = await client.get("/api/v1/cards", headers=auth_headers(admin))
    names = {c["name"] for c in listing.json()["items"]}
    assert "App from sheet 1" not in names
    assert "Org from sheet 2" not in names


async def test_bulk_create_resolves_same_batch_parent_by_name(client, db, bulk_env):
    """A child row whose parent is created in the same batch must resolve
    against that newly-created parent — this is the whole point of the
    server-side topological sort."""
    admin = bulk_env["admin"]
    payload = {
        "cards": [
            # Intentionally out-of-order: child listed first so the topo
            # sort is doing real work.
            {
                "row_index": 1,
                "type": "Organization",
                "name": "Sales",
                "parent_path": [],
                "parent_name": "NexaTech",
            },
            {"row_index": 2, "type": "Organization", "name": "NexaTech"},
        ]
    }
    resp = await client.post("/api/v1/cards/bulk-create", json=payload, headers=auth_headers(admin))
    assert resp.status_code == 200
    body = resp.json()
    assert body["created"] == 2, body
    # The Sales row should reference NexaTech as parent.
    sales_id = next(r["id"] for r in body["results"] if r["row_index"] == 1)
    nexa_id = next(r["id"] for r in body["results"] if r["row_index"] == 2)
    list_resp = await client.get(f"/api/v1/cards/{sales_id}", headers=auth_headers(admin))
    assert list_resp.json()["parent_id"] == nexa_id


async def test_bulk_create_deep_hierarchy_out_of_order(client, db, bulk_env):
    """A 4-level hierarchy (A / B / C / D) whose rows arrive child-first must
    still create every level and parent each correctly. The topo sort links a
    child to its same-batch parent, but a child names its parent by the FULL
    ancestor chain while the parent row indexes itself by its own (shorter)
    path — so for chains 3+ deep the ordering edge was lost and the deep child
    was processed before its parent existed ("Parent not found"). Regression
    guard for that."""
    admin = bulk_env["admin"]
    # Deliberately reversed: deepest child first, root last.
    payload = {
        "cards": [
            {
                "row_index": 1,
                "type": "Organization",
                "name": "D",
                "parent_path": ["A", "B"],
                "parent_name": "C",
            },
            {
                "row_index": 2,
                "type": "Organization",
                "name": "C",
                "parent_path": ["A"],
                "parent_name": "B",
            },
            {
                "row_index": 3,
                "type": "Organization",
                "name": "B",
                "parent_path": [],
                "parent_name": "A",
            },
            {"row_index": 4, "type": "Organization", "name": "A"},
        ]
    }
    resp = await client.post("/api/v1/cards/bulk-create", json=payload, headers=auth_headers(admin))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["created"] == 4, body
    assert body["failed"] == 0, body
    ids = {r["row_index"]: r["id"] for r in body["results"]}
    # Verify the chain wires up: D→C→B→A.
    d = await client.get(f"/api/v1/cards/{ids[1]}", headers=auth_headers(admin))
    assert d.json()["parent_id"] == ids[2]
    c = await client.get(f"/api/v1/cards/{ids[2]}", headers=auth_headers(admin))
    assert c.json()["parent_id"] == ids[3]
    b = await client.get(f"/api/v1/cards/{ids[3]}", headers=auth_headers(admin))
    assert b.json()["parent_id"] == ids[4]


async def test_bulk_create_unknown_parent_fails_that_row(client, db, bulk_env):
    """A row pointing at a non-existent parent should fail that row only —
    other rows in the same batch must still succeed."""
    admin = bulk_env["admin"]
    payload = {
        "cards": [
            {"row_index": 1, "type": "Application", "name": "Standalone"},
            {
                "row_index": 2,
                "type": "Application",
                "name": "Orphan",
                "parent_name": "Ghost",
            },
        ]
    }
    resp = await client.post("/api/v1/cards/bulk-create", json=payload, headers=auth_headers(admin))
    assert resp.status_code == 200
    body = resp.json()
    assert body["created"] == 1
    assert body["failed"] == 1
    failed = next(r for r in body["results"] if r["row_index"] == 2)
    assert "Parent not found" in (failed["error"] or "")


async def test_bulk_create_viewer_forbidden(client, db, bulk_env):
    viewer = bulk_env["viewer"]
    payload = {"cards": [{"row_index": 1, "type": "Application", "name": "X"}]}
    resp = await client.post(
        "/api/v1/cards/bulk-create", json=payload, headers=auth_headers(viewer)
    )
    assert resp.status_code == 403


async def test_bulk_create_dry_run_validates_without_persisting(client, db, bulk_env):
    """Used by the MCP `create_cards_bulk` tool to preview before commit:
    every validator and resolver runs, but the transaction is rolled back
    so the inventory stays untouched."""
    admin = bulk_env["admin"]
    payload = {
        "cards": [
            {"row_index": 1, "type": "Application", "name": "PreviewApp"},
            {
                "row_index": 2,
                "type": "Application",
                "name": "PreviewChild",
                "parent_name": "PreviewApp",
            },
        ],
        "dry_run": True,
    }
    resp = await client.post("/api/v1/cards/bulk-create", json=payload, headers=auth_headers(admin))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["dry_run"] is True
    assert body["created"] == 2  # would-be-created
    assert body["failed"] == 0
    # No rows persisted — listing Application cards returns nothing of ours.
    list_resp = await client.get(
        "/api/v1/cards", params={"type": "Application"}, headers=auth_headers(admin)
    )
    names = [c["name"] for c in list_resp.json().get("items", [])]
    assert "PreviewApp" not in names
    assert "PreviewChild" not in names


async def test_bulk_create_tags_mcp_origin_on_events(client, db, bulk_env):
    """The `X-Turbo-EA-Origin: mcp` header from the MCP server flows
    through to the audit log: `card.created` events carry `origin: "mcp"`
    in their data payload so admins can filter the timeline."""
    from sqlalchemy import select

    from app.models.event import Event

    admin = bulk_env["admin"]
    payload = {"cards": [{"row_index": 1, "type": "Application", "name": "OriginApp"}]}
    headers = {**auth_headers(admin), "X-Turbo-EA-Origin": "mcp"}
    resp = await client.post("/api/v1/cards/bulk-create", json=payload, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["created"] == 1
    rows = (
        (
            await db.execute(
                select(Event).where(Event.event_type == "card.created").order_by(Event.id.desc())
            )
        )
        .scalars()
        .all()
    )
    assert rows, "no card.created event recorded"
    assert rows[0].data.get("origin") == "mcp"


async def test_bulk_create_no_origin_when_header_absent(client, db, bulk_env):
    """The audit log stays clean of origin tags for plain UI / API calls
    so pre-existing rows are not retroactively rewritten."""
    from sqlalchemy import select

    from app.models.event import Event

    admin = bulk_env["admin"]
    payload = {"cards": [{"row_index": 1, "type": "Application", "name": "WebApp"}]}
    resp = await client.post("/api/v1/cards/bulk-create", json=payload, headers=auth_headers(admin))
    assert resp.status_code == 200
    rows = (
        (
            await db.execute(
                select(Event).where(Event.event_type == "card.created").order_by(Event.id.desc())
            )
        )
        .scalars()
        .all()
    )
    assert rows
    assert "origin" not in rows[0].data


async def test_bulk_create_dry_run_then_commit(client, db, bulk_env):
    """Same payload, dry-run first then commit: rows only appear after commit."""
    admin = bulk_env["admin"]
    payload_rows = [
        {"row_index": 1, "type": "Application", "name": "TwoPhaseApp"},
    ]
    # 1. Dry-run.
    preview = await client.post(
        "/api/v1/cards/bulk-create",
        json={"cards": payload_rows, "dry_run": True},
        headers=auth_headers(admin),
    )
    assert preview.json()["dry_run"] is True
    list_resp = await client.get(
        "/api/v1/cards", params={"type": "Application"}, headers=auth_headers(admin)
    )
    assert "TwoPhaseApp" not in [c["name"] for c in list_resp.json().get("items", [])]
    # 2. Commit.
    commit = await client.post(
        "/api/v1/cards/bulk-create",
        json={"cards": payload_rows, "dry_run": False},
        headers=auth_headers(admin),
    )
    assert commit.json()["created"] == 1
    list_resp = await client.get(
        "/api/v1/cards", params={"type": "Application"}, headers=auth_headers(admin)
    )
    assert "TwoPhaseApp" in [c["name"] for c in list_resp.json().get("items", [])]


async def test_resolve_refs_resolved_and_ambiguous_and_missing(client, db, bulk_env):
    admin = bulk_env["admin"]
    nexa = await create_card(db, card_type="Organization", name="NexaTech", user_id=admin.id)
    sales = await create_card(
        db, card_type="Organization", name="Sales", parent_id=nexa.id, user_id=admin.id
    )
    eng = await create_card(
        db, card_type="Organization", name="Engineering", parent_id=nexa.id, user_id=admin.id
    )
    await create_card(db, card_type="Application", name="CRM", parent_id=sales.id, user_id=admin.id)
    await create_card(db, card_type="Application", name="CRM", parent_id=eng.id, user_id=admin.id)
    erp = await create_card(db, card_type="Application", name="ERP", user_id=admin.id)
    await db.commit()

    payload = {
        "refs": [
            {"row": 1, "column": "rel:supports", "type": "Application", "ref": "ERP"},
            {"row": 2, "column": "rel:supports", "type": "Application", "ref": "CRM"},
            {
                "row": 3,
                "column": "rel:supports",
                "type": "Application",
                "ref": "NexaTech / Sales / CRM",
            },
            {
                "row": 4,
                "column": "rel:supports",
                "type": "Application",
                "ref": "DoesNotExist",
            },
        ]
    }
    resp = await client.post(
        "/api/v1/cards/resolve-refs", json=payload, headers=auth_headers(admin)
    )
    assert resp.status_code == 200, resp.text
    results = {r["row"]: r for r in resp.json()["results"]}
    assert results[1]["status"] == "resolved"
    assert results[1]["id"] == str(erp.id)
    assert results[2]["status"] == "ambiguous"
    assert len(results[2]["candidates"]) == 2
    assert results[3]["status"] == "resolved"
    assert results[4]["status"] == "missing"


async def test_resolve_refs_reads_an_unescaped_slash_as_part_of_the_name(client, db, bulk_env):
    """#1278: a hand-typed `SAP S/4HANA` names the card of that name when no
    card sits at the path "4HANA" under "SAP S"; the escaped form resolves
    too, and a path that does exist still wins over a literal homonym."""
    admin = bulk_env["admin"]
    sap = await create_card(db, card_type="Application", name="SAP S/4HANA", user_id=admin.id)
    ops = await create_card(db, card_type="Application", name="Ops", user_id=admin.id)
    billing = await create_card(
        db, card_type="Application", name="Billing", parent_id=ops.id, user_id=admin.id
    )
    await create_card(db, card_type="Application", name="Ops/Billing", user_id=admin.id)
    await db.commit()

    refs = ["SAP S/4HANA", "SAP S\\/4HANA", "Ops/Billing", "Nowhere/At All"]
    payload = {
        "refs": [
            {"row": i, "column": "rel:supports", "type": "Application", "ref": ref}
            for i, ref in enumerate(refs, start=1)
        ]
    }
    resp = await client.post(
        "/api/v1/cards/resolve-refs", json=payload, headers=auth_headers(admin)
    )
    assert resp.status_code == 200, resp.text
    results = {r["row"]: r for r in resp.json()["results"]}
    assert (results[1]["status"], results[1]["id"]) == ("resolved", str(sap.id))
    assert (results[2]["status"], results[2]["id"]) == ("resolved", str(sap.id))
    assert (results[3]["status"], results[3]["id"]) == ("resolved", str(billing.id))
    assert results[4]["status"] == "missing"
    assert results[4]["id"] is None


async def test_bulk_create_rejects_unclassified_dataobject(client, db, bulk_env):
    await create_card_type(db, key="DataObject", subtypes=[{"key": "data", "label": "Data"}])
    response = await client.post(
        "/api/v1/cards/bulk-create",
        json={
            "cards": [
                {"row_index": 1, "type": "DataObject", "name": "Unclassified"},
                {"row_index": 2, "type": "DataObject", "name": "Classified", "subtype": "data"},
            ]
        },
        headers=auth_headers(bulk_env["admin"]),
    )
    assert response.status_code == 200
    assert response.json()["failed"] == 1
    assert response.json()["created"] == 1


async def test_bulk_create_applies_fill_rule(client, db, bulk_env):
    from sqlalchemy import select

    from app.models.calculation import Calculation
    from app.models.card import Card

    await create_card_type(
        db,
        key="Initiative",
        label="Initiative",
        fields_schema=[
            {"section": "Main", "fields": [{"key": "Priority", "label": "P", "type": "text"}]}
        ],
    )
    db.add(
        Calculation(
            name="Default priority",
            formula='"low"',
            target_type_key="Initiative",
            target_field_key="Priority",
            is_active=True,
            execution_order=0,
            only_when_empty=True,
        )
    )
    await db.flush()
    payload = {
        "cards": [
            {"row_index": 1, "type": "Initiative", "name": "Init A"},
            {
                "row_index": 2,
                "type": "Initiative",
                "name": "Init B",
                "attributes": {"Priority": "high"},
            },
        ]
    }
    resp = await client.post(
        "/api/v1/cards/bulk-create", json=payload, headers=auth_headers(bulk_env["admin"])
    )
    assert resp.status_code == 200
    assert resp.json()["created"] == 2
    rows = (await db.execute(select(Card).where(Card.type == "Initiative"))).scalars().all()
    assert {c.name: c.attributes["Priority"] for c in rows} == {"Init A": "low", "Init B": "high"}


# Only an authorized APPROVED request also needs readiness.
_REQUIRED_SCHEMA = [
    {
        "section": "Ownership",
        "fields": [{"key": "owner", "label": "Owner", "type": "text", "required": True}],
    }
]
_NO_BLOCKERS = {
    "missing_relations": [],
    "missing_tag_groups": [],
    "missing_required_fields": [],
    "data_quality": None,
}


@pytest.fixture
async def approval_bulk_env(db, bulk_env):
    from sqlalchemy import select

    from app.models.card_type import CardType

    creator_perms = {**MEMBER_PERMISSIONS, "inventory.approval_status": False}
    await create_role(db, key="creator", label="Creator", permissions=creator_perms)
    creator = await create_user(db, email="creator@test.com", role="creator")
    app_type = (
        await db.execute(select(CardType).where(CardType.key == "Application"))
    ).scalar_one()
    app_type.fields_schema = _REQUIRED_SCHEMA
    app_type.approval_requires_fields = True
    await db.flush()
    return {**bulk_env, "creator": creator, "app_type": app_type}


async def _bulk(client, user, rows, *, dry_run=False):
    return await client.post(
        "/api/v1/cards/bulk-create",
        json={"cards": rows, "dry_run": dry_run},
        headers=auth_headers(user),
    )


async def _stored_status(db, card_id):
    import uuid as _uuid

    from sqlalchemy import select

    from app.models.card import Card

    return (
        await db.execute(select(Card.approval_status).where(Card.id == _uuid.UUID(card_id)))
    ).scalar_one()


async def test_bulk_approved_passing_the_gate_is_stored_approved(client, db, approval_bulk_env):
    resp = await _bulk(
        client,
        approval_bulk_env["admin"],
        [
            {
                "row_index": 1,
                "type": "Application",
                "name": "Ready",
                "attributes": {"owner": "Ops"},
                "approval_status": "APPROVED",
            }
        ],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    row = body["results"][0]
    assert row["approval_status"] == "APPROVED"
    assert row["approval_blocked"] is None
    assert body["approval_downgraded"] == 0
    assert await _stored_status(db, row["id"]) == "APPROVED"


async def test_bulk_approved_failing_the_gate_lands_as_draft(client, db, approval_bulk_env):
    resp = await _bulk(
        client,
        approval_bulk_env["admin"],
        [
            {"row_index": 1, "type": "Application", "name": "Gap", "approval_status": "APPROVED"},
            {"row_index": 2, "type": "Organization", "name": "Org", "approval_status": "APPROVED"},
        ],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    gap, org = body["results"]
    assert gap["status"] == "created"
    assert gap["approval_status"] == "DRAFT"
    assert gap["approval_blocked"] == {
        "requested": "APPROVED",
        "code": "approval_blocked_policy",
        **_NO_BLOCKERS,
        # Every entry says what it is (#1527).
        "missing_required_fields": [
            {
                "key": "owner",
                "label": "Owner",
                "section": "Ownership",
                "kind": "field",
                "translations": None,
            }
        ],
    }
    # The Organization type has no policy: approved as asked.
    assert org["approval_status"] == "APPROVED"
    assert org["approval_blocked"] is None
    assert body["created"] == 2
    assert body["approval_downgraded"] == 1
    assert await _stored_status(db, gap["id"]) == "DRAFT"
    assert await _stored_status(db, org["id"]) == "APPROVED"


async def test_bulk_approved_with_an_empty_mandatory_builtin_lands_as_draft(
    client, db, approval_bulk_env
):
    """A mandatory built-in attribute gates bulk create like a required field (#1527)."""
    approval_bulk_env["app_type"].section_config = {"__required": ["description"]}
    await db.flush()
    resp = await _bulk(
        client,
        approval_bulk_env["admin"],
        [
            {
                "row_index": 1,
                "type": "Application",
                "name": "Undescribed",
                "attributes": {"owner": "Ops"},
                "approval_status": "APPROVED",
            },
            {
                "row_index": 2,
                "type": "Application",
                "name": "Described",
                "attributes": {"owner": "Ops"},
                "description": "Runs billing",
                "approval_status": "APPROVED",
            },
        ],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    gap, ready = body["results"]
    assert gap["approval_status"] == "DRAFT"
    assert gap["approval_blocked"] == {
        "requested": "APPROVED",
        "code": "approval_blocked_policy",
        **_NO_BLOCKERS,
        "missing_required_fields": [
            {
                "key": "description",
                "label": "Description",
                "section": None,
                "kind": "builtin",
                "translations": None,
            }
        ],
    }
    assert ready["approval_status"] == "APPROVED"
    assert ready["approval_blocked"] is None
    assert body["approval_downgraded"] == 1
    assert await _stored_status(db, gap["id"]) == "DRAFT"
    assert await _stored_status(db, ready["id"]) == "APPROVED"


async def test_bulk_approved_without_a_required_role_holder_lands_as_draft(
    client, db, approval_bulk_env
):
    """A required stakeholder role gates bulk create like a required field
    (#1527): a card just created holds no role, so it lands as DRAFT."""
    from tests.conftest import create_stakeholder_role_def

    await create_stakeholder_role_def(
        db,
        card_type_key="Application",
        key="sponsor",
        label="Sponsor",
        is_required=True,
        translations={"label": {"fr": "Commanditaire"}},
    )
    resp = await _bulk(
        client,
        approval_bulk_env["admin"],
        [
            {
                "row_index": 1,
                "type": "Application",
                "name": "Unsponsored",
                "attributes": {"owner": "Ops"},
                "approval_status": "APPROVED",
            },
        ],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    [row] = body["results"]
    assert row["approval_status"] == "DRAFT"
    assert row["approval_blocked"] == {
        "requested": "APPROVED",
        "code": "approval_blocked_policy",
        **_NO_BLOCKERS,
        "missing_required_fields": [
            {
                "key": "sponsor",
                "label": "Sponsor",
                "section": None,
                "kind": "stakeholder_role",
                "translations": {"label": {"fr": "Commanditaire"}},
            }
        ],
    }
    assert body["approval_downgraded"] == 1
    assert await _stored_status(db, row["id"]) == "DRAFT"


async def test_bulk_approved_blocked_by_a_mandatory_relation_keeps_that_code(
    client, db, approval_bulk_env
):
    from tests.conftest import create_relation_type

    rt = await create_relation_type(
        db,
        key="org_to_app",
        label="runs",
        source_type_key="Organization",
        target_type_key="Application",
    )
    rt.source_mandatory = True
    await db.flush()
    resp = await _bulk(
        client,
        approval_bulk_env["admin"],
        [{"row_index": 1, "type": "Organization", "name": "O", "approval_status": "approved"}],
    )
    row = resp.json()["results"][0]
    assert row["approval_status"] == "DRAFT"
    assert row["approval_blocked"]["code"] == "approval_blocked_mandatory_missing"
    assert row["approval_blocked"]["missing_relations"] == [
        {"key": "org_to_app", "label": "runs", "side": "source", "other_type_key": "Application"}
    ]


@pytest.mark.parametrize("requested", ["APPROVED", "REJECTED", "BROKEN"])
async def test_bulk_status_without_the_approval_permission_lands_as_draft(
    client, db, approval_bulk_env, requested
):
    resp = await _bulk(
        client,
        approval_bulk_env["creator"],
        [
            {
                "row_index": 1,
                "type": "Application",
                "name": f"App {requested}",
                "approval_status": requested,
            }
        ],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    row = body["results"][0]
    assert row["status"] == "created"
    assert row["approval_status"] == "DRAFT"
    assert row["approval_blocked"] == {
        "requested": requested,
        "code": "approval_permission_missing",
        **_NO_BLOCKERS,
    }
    assert body["approval_downgraded"] == 1
    assert await _stored_status(db, row["id"]) == "DRAFT"


async def test_bulk_draft_needs_no_approval_permission(client, db, approval_bulk_env):
    resp = await _bulk(
        client,
        approval_bulk_env["creator"],
        [
            {"row_index": 1, "type": "Application", "name": "D", "approval_status": "DRAFT"},
            {"row_index": 2, "type": "Application", "name": "E"},
            {"row_index": 3, "type": "Application", "name": "F", "approval_status": ""},
        ],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [r["approval_status"] for r in body["results"]] == ["DRAFT"] * 3
    assert [r["approval_blocked"] for r in body["results"]] == [None] * 3
    assert body["approval_downgraded"] == 0


@pytest.mark.parametrize("requested", ["REJECTED", "BROKEN"])
async def test_bulk_rejected_and_broken_are_not_gated(client, db, approval_bulk_env, requested):
    resp = await _bulk(
        client,
        approval_bulk_env["admin"],
        [{"row_index": 1, "type": "Application", "name": "R", "approval_status": requested}],
    )
    row = resp.json()["results"][0]
    assert row["approval_status"] == requested
    assert row["approval_blocked"] is None
    assert await _stored_status(db, row["id"]) == requested


@pytest.mark.parametrize("spelling", ["approved", "Approved", " APPROVED "])
async def test_bulk_approval_status_is_case_insensitive(client, db, approval_bulk_env, spelling):
    resp = await _bulk(
        client,
        approval_bulk_env["admin"],
        [{"row_index": 1, "type": "Organization", "name": "C", "approval_status": spelling}],
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["results"][0]["approval_status"] == "APPROVED"


@pytest.mark.parametrize("value", ["PUBLISHED", "yes", 1, ["APPROVED"]])
async def test_bulk_unknown_approval_status_is_422(client, db, approval_bulk_env, value):
    resp = await _bulk(
        client,
        approval_bulk_env["admin"],
        [{"row_index": 1, "type": "Organization", "name": "X", "approval_status": value}],
    )
    assert resp.status_code == 422


async def test_bulk_dry_run_reports_the_same_downgrade(client, db, approval_bulk_env):
    rows = [
        {"row_index": 1, "type": "Application", "name": "DryGap", "approval_status": "APPROVED"},
        {
            "row_index": 2,
            "type": "Application",
            "name": "DryOk",
            "attributes": {"owner": "Ops"},
            "approval_status": "APPROVED",
        },
    ]
    preview = (await _bulk(client, approval_bulk_env["admin"], rows, dry_run=True)).json()
    assert preview["dry_run"] is True
    assert preview["approval_downgraded"] == 1
    assert [r["approval_status"] for r in preview["results"]] == ["DRAFT", "APPROVED"]
    commit = (await _bulk(client, approval_bulk_env["admin"], rows)).json()
    assert commit["approval_downgraded"] == preview["approval_downgraded"]
    assert [r["approval_status"] for r in commit["results"]] == ["DRAFT", "APPROVED"]
    assert [r["approval_blocked"] for r in commit["results"]] == [
        r["approval_blocked"] for r in preview["results"]
    ]


async def test_bulk_a_failed_row_carries_no_approval_outcome(client, db, approval_bulk_env):
    resp = await _bulk(
        client,
        approval_bulk_env["admin"],
        [
            {
                "row_index": 1,
                "type": "Application",
                "name": "Orphan",
                "parent_name": "Nowhere",
                "approval_status": "APPROVED",
            }
        ],
    )
    body = resp.json()
    row = body["results"][0]
    assert row["status"] == "failed"
    assert row["approval_status"] is None
    assert row["approval_blocked"] is None
    assert body["approval_downgraded"] == 0


async def test_bulk_stored_score_is_still_the_scorer_s(client, db, approval_bulk_env):
    """Bulk create reuses the score it stores for the gate; the stored score
    is unchanged by the approval resolution."""
    import uuid as _uuid

    from sqlalchemy import select

    from app.models.card import Card

    resp = await _bulk(
        client,
        approval_bulk_env["admin"],
        [
            {
                "row_index": 1,
                "type": "Application",
                "name": "Scored",
                "attributes": {"owner": "Ops"},
                "description": "has one",
                "approval_status": "APPROVED",
            }
        ],
    )
    card_id = _uuid.UUID(resp.json()["results"][0]["id"])
    score = (await db.execute(select(Card.data_quality).where(Card.id == card_id))).scalar_one()
    # owner + description filled; lifecycle empty → 2 of 3.
    assert score == 66.7


async def test_bulk_order(client, db, bulk_env):
    await create_role(
        db, key="bpm_admin", permissions={"inventory.view": True, "inventory.create": True}
    )
    user = await create_user(db, role="bpm_admin")
    await create_card_type(db, key="BusinessContext")
    rows = [
        {
            "type": "BusinessContext",
            "subtype": subtype,
            "approval_status": "APPROVED",
            "name": f"Context {i}",
            "row_index": i,
        }
        for i, subtype in enumerate(("process", "customerJourney", "valueStream", "process", None))
    ]

    async def by_index(batch, dry_run):
        response = await _bulk(client, user, batch, dry_run=dry_run)
        assert response.status_code == 200, response.text
        assert response.json()["approval_downgraded"] == 2
        return {
            r["row_index"]: (r["approval_status"], (r["approval_blocked"] or {}).get("code"))
            for r in response.json()["results"]
        }

    approved = ("APPROVED", None)
    denied = ("DRAFT", "approval_permission_missing")
    assert (
        await by_index(rows, True)
        == await by_index(rows[::-1], False)
        == {0: approved, 1: denied, 2: approved, 3: approved, 4: denied}
    )


async def test_bulk_denied_create_does_not_store_draft(client, db, bulk_env):
    from sqlalchemy import select

    from app.models.card import Card

    rows = [
        {"type": "Application", "name": "Denied", "row_index": 1, "approval_status": "APPROVED"}
    ]
    assert (await _bulk(client, bulk_env["viewer"], rows)).status_code == 403
    assert not await db.scalar(select(Card.id).where(Card.name == "Denied"))


@pytest.mark.parametrize("change", ["create", "approval", "quality"])
async def test_bulk_rechecks_preview_on_commit(client, db, approval_bulk_env, change):
    from sqlalchemy import select

    from app.models.card import Card

    role = await create_role(
        db,
        key="approver",
        permissions={
            "inventory.view": True,
            "inventory.create": True,
            "inventory.approval_status": True,
        },
    )
    user = await create_user(db, role="approver")
    rows = [
        {
            "row_index": 7,
            "type": "Application",
            "name": "Changed",
            "approval_status": "APPROVED",
            "attributes": {"owner": "Ops"},
        }
    ]
    preview = await _bulk(client, user, rows, dry_run=True)
    assert preview.json()["results"][0]["approval_status"] == "APPROVED"
    if change == "quality":
        approval_bulk_env["app_type"].approval_min_data_quality = 90
    else:
        key = "inventory.create" if change == "create" else "inventory.approval_status"
        role.permissions = {**role.permissions, key: False}
    await db.flush()
    actual = await _bulk(client, user, rows)
    if change == "create":
        assert actual.status_code == 403
        assert not await db.scalar(select(Card.id).where(Card.name == "Changed"))
    else:
        row = actual.json()["results"][0]
        assert row["approval_status"] == await _stored_status(db, row["id"]) == "DRAFT"
        assert actual.json()["approval_downgraded"] == 1
        assert row["approval_blocked"]["code"] == (
            "approval_permission_missing" if change == "approval" else "approval_blocked_policy"
        )


async def test_bulk_rechecks_create_after_type_lock(client, db, bulk_env, monkeypatch):
    from sqlalchemy import select, update

    from app.models.card import Card
    from app.models.user import User

    actor = bulk_env["admin"]
    execute = db.execute

    async def revoke_on_lock(statement, *args, **kwargs):
        if getattr(statement, "_for_update_arg", None) is not None:
            await execute(
                update(User)
                .where(User.id == actor.id)
                .values(role="viewer")
                .execution_options(synchronize_session=False)
            )
        return await execute(statement, *args, **kwargs)

    monkeypatch.setattr(db, "execute", revoke_on_lock)
    rows = [{"type": "Organization", "row_index": 1, "name": "Late", "approval_status": "APPROVED"}]
    result = await _bulk(client, actor, rows)
    assert result.status_code == 403
    assert not await db.scalar(select(Card.id).where(Card.name == "Late"))


async def test_ppm_bulk_approval_without_inventory(client, db, bulk_env):
    grants = {"inventory.create": True, "ppm.view": True, "inventory.approval_status": True}
    role = await create_role(db, key="portfolio_import", permissions=grants)
    user = await create_user(db, role=role.key)
    await create_card_type(
        db,
        key="Initiative",
        role_permissions={role.key: {"inventory.view": {"value": False, "subtypes": ["hidden"]}}},
    )
    row = {"row_index": 1, "name": "Budget", "type": "Initiative", "approval_status": "APPROVED"}
    hidden = await _bulk(client, user, [{**row, "subtype": "hidden"}])
    assert hidden.status_code == 403
    preview = await _bulk(client, user, [row], dry_run=True)
    assert preview.json()["results"][0]["approval_status"] == "APPROVED"
    role.permissions = {**grants, "ppm.view": False}
    await db.flush()
    denied = await _bulk(client, user, [row])
    result = denied.json()["results"][0]
    assert result["approval_blocked"]["code"] == "approval_permission_missing"
    assert await _stored_status(db, result["id"]) == "DRAFT"


async def test_mixed_approval_requests_in_preview_and_commit(client, db, approval_bulk_env):
    from sqlalchemy import select

    from app.models.card import Card
    from tests.conftest import create_stakeholder_role_def

    role = await create_role(
        db, key="bpm_admin", permissions={"inventory.view": True, "inventory.create": True}
    )
    actor = await create_user(db, role=role.key)
    process = await create_card_type(db, key="BusinessProcess", fields_schema=_REQUIRED_SCHEMA)
    process.approval_requires_fields = True
    await create_card_type(db, key="BusinessContext")
    for key in ("Application", "BusinessProcess"):
        await create_stakeholder_role_def(
            db, card_type_key=key, key="owner", label="Business owner", is_required=True
        )
    rows = [
        {"row_index": 1, "type": "Application", "name": "Denied", "approval_status": "APPROVED"},
        {
            "row_index": 2,
            "type": "BusinessProcess",
            "name": "Blocked",
            "approval_status": "APPROVED",
        },
        {
            "row_index": 3,
            "type": "BusinessContext",
            "subtype": "process",
            "name": "Ready",
            "approval_status": "APPROVED",
        },
    ]
    for preview in (True, False):
        response = await _bulk(client, actor, rows, dry_run=preview)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["failed"] == 0
        assert result["approval_downgraded"] == 2
        denied, blocked, ready = result["results"]
        assert denied["approval_blocked"] == {
            **_NO_BLOCKERS,
            "requested": "APPROVED",
            "code": "approval_permission_missing",
        }
        reason = blocked["approval_blocked"]
        assert reason["code"] == "approval_blocked_policy"
        assert [(entry["key"], entry["kind"]) for entry in reason["missing_required_fields"]] == [
            ("owner", "field"),
            ("owner", "stakeholder_role"),
        ]
        assert ready["approval_blocked"] is None
        stored = dict((await db.execute(select(Card.name, Card.approval_status))).all())
        assert stored == (
            {} if preview else {"Denied": "DRAFT", "Blocked": "DRAFT", "Ready": "APPROVED"}
        )
