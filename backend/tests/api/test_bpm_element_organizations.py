"""Integration tests for the M:N step ↔ Organization links on process flows.

Covers:
- PUT /bpm/processes/{id}/elements/{element_id} with organization_ids
  (set, extend, clear, validation)
- GET /bpm/processes/{id}/elements serialization of `organizations`
- Draft pre-linking (draft-elements PUT/GET) and publish applying the links
- Step ↔ Organization links are informative only: no relProcessToOrg
  card-to-card relation is ever created from them
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.app_settings import AppSettings
from app.models.card_type import CardType
from app.models.process_element import ProcessElement, ProcessElementOrganization
from app.models.relation import Relation
from app.models.stakeholder import Stakeholder
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_relation_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)

SIMPLE_BPMN = """\
<?xml version="1.0" encoding="UTF-8"?>
<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL"
             id="definitions_1">
  <process id="Process_1" isExecutable="false">
    <task id="task_quote" name="Create Quote" />
    <task id="task_invoice" name="Send Invoice" />
  </process>
</definitions>
"""


@pytest.fixture
async def org_env(db):
    """Roles, types, users, a BusinessProcess with two extracted elements."""
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(
        db,
        key="viewer",
        label="Viewer",
        permissions={"bpm.view": True, "bpm.edit": False},
    )
    await create_card_type(db, key="BusinessProcess", label="Business Process")
    await create_card_type(db, key="Organization", label="Organization")
    await create_card_type(db, key="Application", label="Application")
    await create_relation_type(
        db,
        key="relProcessToOrg",
        label="is owned by",
        source_type_key="BusinessProcess",
        target_type_key="Organization",
    )

    admin = await create_user(db, email="admin@test.com", role="admin")
    viewer = await create_user(db, email="viewer@test.com", role="viewer")

    process = await create_card(
        db, card_type="BusinessProcess", name="Order to Cash", user_id=admin.id
    )
    org_sales = await create_card(db, card_type="Organization", name="Sales", user_id=admin.id)
    org_finance = await create_card(db, card_type="Organization", name="Finance", user_id=admin.id)
    app = await create_card(db, card_type="Application", name="CRM", user_id=admin.id)

    elem = ProcessElement(
        process_id=process.id,
        bpmn_element_id="task_quote",
        element_type="task",
        name="Create Quote",
        lane_name="Sales",
        sequence_order=0,
    )
    db.add(elem)
    await db.flush()

    return {
        "admin": admin,
        "viewer": viewer,
        "process": process,
        "org_sales": org_sales,
        "org_finance": org_finance,
        "app": app,
        "elem": elem,
    }


async def _junction_org_ids(db, element_id):
    rows = await db.execute(
        select(ProcessElementOrganization.organization_id).where(
            ProcessElementOrganization.element_id == element_id
        )
    )
    return {row[0] for row in rows.all()}


class TestElementOrganizationLinks:
    async def test_replacing_links_removes_a_cone_visible_link_and_keeps_a_hidden_link(
        self, client, db, org_env
    ):
        await create_role(
            db, key="process_manager", permissions={"bpm.edit": True, "bpm.view": True}
        )
        manager = await create_user(db, role="process_manager")
        report = org_env["viewer"]
        sales, finance = org_env["org_sales"], org_env["org_finance"]
        process, element = org_env["process"], org_env["elem"]
        root = await create_card(db, card_type="Organization", name="Manager position")
        branch = await create_card(
            db, card_type="Organization", name="Report position", parent_id=root.id
        )
        root.organization_cone_state = branch.organization_cone_state = "connected"
        position = await create_stakeholder_role_def(
            db, card_type_key="Organization", key="responsible", permissions={}
        )
        position.is_position_role = True
        await create_stakeholder_role_def(
            db, card_type_key="Organization", key="reader", permissions={"card.view": True}
        )
        db.add_all(
            [
                Stakeholder(card_id=root.id, user_id=manager.id, role="responsible"),
                Stakeholder(card_id=branch.id, user_id=report.id, role="responsible"),
                Stakeholder(card_id=sales.id, user_id=report.id, role="reader"),
                ProcessElementOrganization(element_id=element.id, organization_id=sales.id),
                ProcessElementOrganization(element_id=element.id, organization_id=finance.id),
                AppSettings(id="default", organization_visibility_cones=True),
            ]
        )
        org_type = (await db.scalars(select(CardType).where(CardType.key == "Organization"))).one()
        org_type.role_permissions = {"process_manager": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        process_id, element_id, sales_id, finance_id = process.id, element.id, sales.id, finance.id
        headers = auth_headers(manager)
        db.expire_all()

        elements = f"/api/v1/bpm/processes/{process_id}/elements"
        visible = await client.get(elements, headers=headers)
        assert visible.status_code == 200, visible.text
        assert [org["id"] for org in visible.json()[0]["organizations"]] == [str(sales_id)]

        clear = await client.put(
            f"{elements}/{element_id}", headers=headers, json={"organization_ids": []}
        )
        assert clear.status_code == 200, clear.text
        assert await _junction_org_ids(db, element_id) == {finance_id}

    async def test_link_multiple_orgs_to_one_step(self, client, db, org_env):
        process, elem = org_env["process"], org_env["elem"]
        sales, finance = org_env["org_sales"], org_env["org_finance"]
        process_id, elem_id = process.id, elem.id
        sales_id, finance_id = sales.id, finance.id
        headers = auth_headers(org_env["admin"])

        resp = await client.put(
            f"/api/v1/bpm/processes/{process_id}/elements/{elem_id}",
            json={"organization_ids": [str(sales_id), str(finance_id)]},
            headers=headers,
        )
        assert resp.status_code == 200
        assert await _junction_org_ids(db, elem_id) == {sales_id, finance_id}

        # Expire the shared test session so the GET's selectinload repopulates
        # the (noload) organizations relationship on the identity-mapped row.
        db.expire_all()
        elems = (
            await client.get(f"/api/v1/bpm/processes/{process_id}/elements", headers=headers)
        ).json()
        quote = next(e for e in elems if e["bpmn_element_id"] == "task_quote")
        assert {o["name"] for o in quote["organizations"]} == {"Sales", "Finance"}

        # Informative only: linking a step never creates a card-to-card
        # relation (process <-> Organization relations live on the card).
        rels = await db.execute(
            select(Relation).where(
                Relation.type == "relProcessToOrg",
                Relation.source_id == process_id,
            )
        )
        assert rels.scalars().all() == []

    async def test_replace_and_clear_org_links(self, client, db, org_env):
        process, elem = org_env["process"], org_env["elem"]
        sales, finance = org_env["org_sales"], org_env["org_finance"]
        headers = auth_headers(org_env["admin"])

        await client.put(
            f"/api/v1/bpm/processes/{process.id}/elements/{elem.id}",
            json={"organization_ids": [str(sales.id), str(finance.id)]},
            headers=headers,
        )
        # Remove one (chip delete sends the remaining list).
        resp = await client.put(
            f"/api/v1/bpm/processes/{process.id}/elements/{elem.id}",
            json={"organization_ids": [str(finance.id)]},
            headers=headers,
        )
        assert resp.status_code == 200
        assert await _junction_org_ids(db, elem.id) == {finance.id}

        # Clear all.
        resp = await client.put(
            f"/api/v1/bpm/processes/{process.id}/elements/{elem.id}",
            json={"organization_ids": []},
            headers=headers,
        )
        assert resp.status_code == 200
        assert await _junction_org_ids(db, elem.id) == set()

    async def test_non_organization_card_404(self, client, db, org_env):
        resp = await client.put(
            f"/api/v1/bpm/processes/{org_env['process'].id}/elements/{org_env['elem'].id}",
            json={"organization_ids": [str(org_env["app"].id)]},
            headers=auth_headers(org_env["admin"]),
        )
        assert resp.status_code == 404
        assert await _junction_org_ids(db, org_env["elem"].id) == set()

    async def test_viewer_cannot_edit(self, client, org_env):
        resp = await client.put(
            f"/api/v1/bpm/processes/{org_env['process'].id}/elements/{org_env['elem'].id}",
            json={"organization_ids": [str(org_env["org_sales"].id)]},
            headers=auth_headers(org_env["viewer"]),
        )
        assert resp.status_code == 403

    async def test_omitting_field_keeps_links(self, client, db, org_env):
        """A PUT that doesn't mention organization_ids leaves the links alone."""
        process, elem, sales = org_env["process"], org_env["elem"], org_env["org_sales"]
        headers = auth_headers(org_env["admin"])
        await client.put(
            f"/api/v1/bpm/processes/{process.id}/elements/{elem.id}",
            json={"organization_ids": [str(sales.id)]},
            headers=headers,
        )
        resp = await client.put(
            f"/api/v1/bpm/processes/{process.id}/elements/{elem.id}",
            json={"custom_fields": {"tcode": "SE16"}},
            headers=headers,
        )
        assert resp.status_code == 200
        assert await _junction_org_ids(db, elem.id) == {sales.id}


class TestDraftOrganizationPreLinking:
    async def test_draft_prelink_and_publish(self, client, db, org_env):
        """Pre-link organizations on a draft, publish, and the junction rows +
        relations land on the extracted elements."""
        process = org_env["process"]
        sales, finance = org_env["org_sales"], org_env["org_finance"]
        process_id = process.id
        sales_id, finance_id = sales.id, finance.id
        headers = auth_headers(org_env["admin"])

        draft = (
            await client.post(
                f"/api/v1/bpm/processes/{process_id}/flow/drafts",
                json={"bpmn_xml": SIMPLE_BPMN},
                headers=headers,
            )
        ).json()
        draft_id = draft["id"]

        resp = await client.put(
            f"/api/v1/bpm/processes/{process_id}/flow/versions/{draft_id}"
            "/draft-elements/task_quote",
            json={"organization_ids": [str(sales_id), str(finance_id)]},
            headers=headers,
        )
        assert resp.status_code == 200

        # The draft merge view resolves the linked org names.
        draft_elems = (
            await client.get(
                f"/api/v1/bpm/processes/{process_id}/flow/versions/{draft_id}/draft-elements",
                headers=headers,
            )
        ).json()
        quote = next(e for e in draft_elems if e["bpmn_element_id"] == "task_quote")
        assert {o["name"] for o in quote["organizations"]} == {"Sales", "Finance"}

        # Submit + approve → published; links applied to the elements table.
        resp = await client.post(
            f"/api/v1/bpm/processes/{process_id}/flow/versions/{draft_id}/submit",
            headers=headers,
        )
        assert resp.status_code == 200
        resp = await client.post(
            f"/api/v1/bpm/processes/{process_id}/flow/versions/{draft_id}/approve",
            headers=headers,
        )
        assert resp.status_code == 200

        db.expire_all()
        elems = (
            await client.get(f"/api/v1/bpm/processes/{process_id}/elements", headers=headers)
        ).json()
        quote = next(e for e in elems if e["bpmn_element_id"] == "task_quote")
        assert {o["name"] for o in quote["organizations"]} == {"Sales", "Finance"}

        # Publishing applies the informative step links but never creates
        # card-to-card relations for organizations.
        rels = await db.execute(
            select(Relation).where(
                Relation.type == "relProcessToOrg",
                Relation.source_id == process_id,
            )
        )
        assert rels.scalars().all() == []

    async def test_clearing_orgs_in_a_draft_clears_them_at_publish(self, client, db, org_env):
        """An explicit clear in a draft has to survive to the elements table.

        The draft link is what publishing reads, so a cleared list that was
        simply dropped from the payload looked like «said nothing», and the
        organizations the step already carried came straight back.
        """
        process_id = org_env["process"].id
        sales_id, finance_id = org_env["org_sales"].id, org_env["org_finance"].id
        elem_id = org_env["elem"].id
        headers = auth_headers(org_env["admin"])

        # The step starts out linked in the published elements table.
        resp = await client.put(
            f"/api/v1/bpm/processes/{process_id}/elements/{elem_id}",
            json={"organization_ids": [str(sales_id), str(finance_id)]},
            headers=headers,
        )
        assert resp.status_code == 200
        assert await _junction_org_ids(db, elem_id) == {sales_id, finance_id}

        draft_id = (
            await client.post(
                f"/api/v1/bpm/processes/{process_id}/flow/drafts",
                json={"bpmn_xml": SIMPLE_BPMN},
                headers=headers,
            )
        ).json()["id"]
        base = f"/api/v1/bpm/processes/{process_id}/flow/versions/{draft_id}"

        resp = await client.put(
            f"{base}/draft-elements/task_quote",
            json={"organization_ids": []},
            headers=headers,
        )
        assert resp.status_code == 200

        draft_elems = (await client.get(f"{base}/draft-elements", headers=headers)).json()
        quote = next(e for e in draft_elems if e["bpmn_element_id"] == "task_quote")
        assert quote["organizations"] == []

        assert (await client.post(f"{base}/submit", headers=headers)).status_code == 200
        assert (await client.post(f"{base}/approve", headers=headers)).status_code == 200

        db.expire_all()
        assert await _junction_org_ids(db, elem_id) == set()

    async def test_a_published_org_link_seeds_a_draft_made_afterwards(self, client, db, org_env):
        """A draft created from the published version starts from its links.

        Editing the published elements table is metadata on top of an approved
        flow; the next draft picks it up, which is what keeps the editor and
        the tables showing one set of links.
        """
        process_id = org_env["process"].id
        sales_id = org_env["org_sales"].id
        headers = auth_headers(org_env["admin"])

        first = (
            await client.post(
                f"/api/v1/bpm/processes/{process_id}/flow/drafts",
                json={"bpmn_xml": SIMPLE_BPMN},
                headers=headers,
            )
        ).json()["id"]
        first_base = f"/api/v1/bpm/processes/{process_id}/flow/versions/{first}"
        assert (await client.post(f"{first_base}/submit", headers=headers)).status_code == 200
        assert (await client.post(f"{first_base}/approve", headers=headers)).status_code == 200

        db.expire_all()
        elems = (
            await client.get(f"/api/v1/bpm/processes/{process_id}/elements", headers=headers)
        ).json()
        quote_row = next(e for e in elems if e["bpmn_element_id"] == "task_quote")
        resp = await client.put(
            f"/api/v1/bpm/processes/{process_id}/elements/{quote_row['id']}",
            json={"organization_ids": [str(sales_id)]},
            headers=headers,
        )
        assert resp.status_code == 200

        # Every request gets its own session in production; the test shares
        # one, so drop the identity map before the seeding query reads the
        # junction rows the PUT above inserted.
        db.expire_all()

        second = (
            await client.post(
                f"/api/v1/bpm/processes/{process_id}/flow/drafts",
                json={"bpmn_xml": "", "based_on_id": first},
                headers=headers,
            )
        ).json()["id"]
        draft_elems = (
            await client.get(
                f"/api/v1/bpm/processes/{process_id}/flow/versions/{second}/draft-elements",
                headers=headers,
            )
        ).json()
        quote = next(e for e in draft_elems if e["bpmn_element_id"] == "task_quote")
        assert {o["name"] for o in quote["organizations"]} == {"Sales"}


async def _deny_view(db, type_key: str, role_key: str) -> None:
    """Switch off the per-card-type View cell for one role."""
    ct = (await db.execute(select(CardType).where(CardType.key == type_key))).scalar_one()
    ct.role_permissions = {role_key: {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()


class TestProcessesByOrganization:
    """GET /bpm/organizations/{organization_id}/processes — the reverse of
    list_elements' `organizations` field: given an Organization, which
    processes/elements point back at it. Added for
    turbo-ea-ext-organization's per-step impact aggregation."""

    async def test_finds_process_and_element_linked_to_org(self, client, db, org_env):
        process, elem, sales = org_env["process"], org_env["elem"], org_env["org_sales"]
        headers = auth_headers(org_env["admin"])
        await client.put(
            f"/api/v1/bpm/processes/{process.id}/elements/{elem.id}",
            json={"organization_ids": [str(sales.id)]},
            headers=headers,
        )

        resp = await client.get(f"/api/v1/bpm/organizations/{sales.id}/processes", headers=headers)
        assert resp.status_code == 200
        body = resp.json()
        assert len(body) == 1
        assert body[0]["process_id"] == str(process.id)
        assert body[0]["process_name"] == "Order to Cash"
        assert [e["bpmn_element_id"] for e in body[0]["elements"]] == ["task_quote"]

    async def test_org_with_no_linked_elements_returns_empty_list(self, client, org_env):
        resp = await client.get(
            f"/api/v1/bpm/organizations/{org_env['org_finance'].id}/processes",
            headers=auth_headers(org_env["admin"]),
        )
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_groups_multiple_elements_of_the_same_process_together(self, client, db, org_env):
        process, sales = org_env["process"], org_env["org_sales"]
        headers = auth_headers(org_env["admin"])
        second_elem = ProcessElement(
            process_id=process.id,
            bpmn_element_id="task_invoice",
            element_type="task",
            name="Send Invoice",
            sequence_order=1,
        )
        db.add(second_elem)
        await db.flush()

        await client.put(
            f"/api/v1/bpm/processes/{process.id}/elements/{org_env['elem'].id}",
            json={"organization_ids": [str(sales.id)]},
            headers=headers,
        )
        await client.put(
            f"/api/v1/bpm/processes/{process.id}/elements/{second_elem.id}",
            json={"organization_ids": [str(sales.id)]},
            headers=headers,
        )

        resp = await client.get(f"/api/v1/bpm/organizations/{sales.id}/processes", headers=headers)
        body = resp.json()
        assert len(body) == 1  # one process entry, not two
        assert {e["bpmn_element_id"] for e in body[0]["elements"]} == {"task_quote", "task_invoice"}

    async def test_non_organization_card_404(self, client, org_env):
        resp = await client.get(
            f"/api/v1/bpm/organizations/{org_env['app'].id}/processes",
            headers=auth_headers(org_env["admin"]),
        )
        assert resp.status_code == 404

    async def test_a_process_the_reader_may_not_see_is_omitted(self, client, db, org_env):
        """The answer names cards, so it owes the card read scope: a View deny
        on BusinessProcess removes the row rather than leaking its name."""
        process, elem, sales = org_env["process"], org_env["elem"], org_env["org_sales"]
        await client.put(
            f"/api/v1/bpm/processes/{process.id}/elements/{elem.id}",
            json={"organization_ids": [str(sales.id)]},
            headers=auth_headers(org_env["admin"]),
        )
        await _deny_view(db, "BusinessProcess", "viewer")

        resp = await client.get(
            f"/api/v1/bpm/organizations/{sales.id}/processes",
            headers=auth_headers(org_env["viewer"]),
        )
        assert resp.status_code == 200
        assert resp.json() == []
        assert "Order to Cash" not in resp.text

    async def test_an_organization_the_reader_may_not_see_is_404(self, client, db, org_env):
        await _deny_view(db, "Organization", "viewer")
        resp = await client.get(
            f"/api/v1/bpm/organizations/{org_env['org_sales'].id}/processes",
            headers=auth_headers(org_env["viewer"]),
        )
        assert resp.status_code == 404
