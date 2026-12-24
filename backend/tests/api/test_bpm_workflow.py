"""Integration tests for the BPM workflow endpoints (process flow versions).

Covers the draft / pending / published / archived lifecycle:
- GET    /bpm/processes/{id}/flow/published
- GET    /bpm/processes/{id}/flow/drafts
- POST   /bpm/processes/{id}/flow/drafts
- GET    /bpm/processes/{id}/flow/versions/{vid}
- PATCH  /bpm/processes/{id}/flow/versions/{vid}
- DELETE /bpm/processes/{id}/flow/versions/{vid}
- POST   /bpm/processes/{id}/flow/versions/{vid}/submit
- POST   /bpm/processes/{id}/flow/versions/{vid}/approve
- POST   /bpm/processes/{id}/flow/versions/{vid}/reject
- GET    /bpm/processes/{id}/flow/archived
- GET    /bpm/processes/{id}/flow/permissions
"""

from __future__ import annotations

import pathlib
import uuid

import pytest

from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_user,
)

SAMPLE_BPMN = "<bpmn>test</bpmn>"
UPDATED_BPMN = "<bpmn>updated</bpmn>"
SAMPLE_SVG = "<svg>thumbnail</svg>"


# ---------------------------------------------------------------------------
# Shared fixture
# ---------------------------------------------------------------------------


@pytest.fixture
async def wf_env(db):
    """Prerequisite data for BPM workflow tests.

    Creates admin and viewer roles, a BusinessProcess card type,
    an admin user, a viewer user, and an active BusinessProcess card.
    """
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(
        db,
        key="viewer",
        label="Viewer",
        permissions={
            "inventory.view": True,
            "bpm.view": True,
        },
    )
    await create_card_type(
        db,
        key="BusinessProcess",
        label="Business Process",
    )
    admin = await create_user(db, email="admin@test.com", role="admin")
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    process = await create_card(
        db,
        card_type="BusinessProcess",
        name="Test Process",
        user_id=admin.id,
    )
    return {
        "admin": admin,
        "viewer": viewer,
        "process": process,
    }


# ---------------------------------------------------------------------------
# Helper to create a draft via API and return the response JSON
# ---------------------------------------------------------------------------


async def _create_draft(client, process_id, user, bpmn_xml=SAMPLE_BPMN, **kwargs):
    """Shortcut to POST a draft and return the parsed JSON body."""
    body = {"bpmn_xml": bpmn_xml, **kwargs}
    resp = await client.post(
        f"/api/v1/bpm/processes/{process_id}/flow/drafts",
        json=body,
        headers=auth_headers(user),
    )
    return resp


# ---------------------------------------------------------------------------
# GET /bpm/processes/{id}/flow/published
# ---------------------------------------------------------------------------


class TestGetPublishedFlow:
    async def test_no_published_returns_none(self, client, db, wf_env):
        """When no version is published the endpoint returns null."""
        admin = wf_env["admin"]
        process = wf_env["process"]
        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/published",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json() is None

    async def test_get_published_after_approve(self, client, db, wf_env):
        """After a draft is submitted and approved, published returns it."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        # Create draft -> submit -> approve
        draft_resp = await _create_draft(client, process.id, admin)
        assert draft_resp.status_code == 201
        vid = draft_resp.json()["id"]

        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/submit",
            headers=auth_headers(admin),
        )
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/approve",
            headers=auth_headers(admin),
        )

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/published",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data is not None
        assert data["status"] == "published"
        assert data["bpmn_xml"] == SAMPLE_BPMN


# ---------------------------------------------------------------------------
# POST /bpm/processes/{id}/flow/drafts — create draft
# ---------------------------------------------------------------------------


class TestCreateDraft:
    async def test_create_draft(self, client, db, wf_env):
        """Admin can create a draft process flow version."""
        admin = wf_env["admin"]
        process = wf_env["process"]
        resp = await _create_draft(client, process.id, admin)
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "draft"
        assert data["bpmn_xml"] == SAMPLE_BPMN
        assert data["revision"] == 1
        assert data["process_id"] == str(process.id)
        assert data["created_by"] == str(admin.id)

    async def test_create_draft_with_svg(self, client, db, wf_env):
        """Draft can include an SVG thumbnail."""
        admin = wf_env["admin"]
        process = wf_env["process"]
        resp = await _create_draft(client, process.id, admin, svg_thumbnail=SAMPLE_SVG)
        assert resp.status_code == 201
        assert resp.json()["svg_thumbnail"] == SAMPLE_SVG

    async def test_create_draft_increments_revision(self, client, db, wf_env):
        """Each new draft gets a higher revision number."""
        admin = wf_env["admin"]
        process = wf_env["process"]
        r1 = await _create_draft(client, process.id, admin)
        r2 = await _create_draft(client, process.id, admin, bpmn_xml="<bpmn>v2</bpmn>")
        assert r1.json()["revision"] < r2.json()["revision"]

    async def test_viewer_cannot_create_draft(self, client, db, wf_env):
        """Viewer role lacks bpm.edit and should get 403."""
        viewer = wf_env["viewer"]
        process = wf_env["process"]
        resp = await _create_draft(client, process.id, viewer)
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /bpm/processes/{id}/flow/drafts — list drafts
# ---------------------------------------------------------------------------


class TestListDrafts:
    async def test_list_drafts(self, client, db, wf_env):
        """Admin can list draft versions."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        await _create_draft(client, process.id, admin)
        await _create_draft(client, process.id, admin, bpmn_xml="<bpmn>d2</bpmn>")

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/drafts",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) >= 2
        # Summaries should not include bpmn_xml
        for item in data:
            assert "bpmn_xml" not in item
            assert item["status"] in ("draft", "pending")

    async def test_list_drafts_empty(self, client, db, wf_env):
        """No drafts returns an empty list."""
        admin = wf_env["admin"]
        process = wf_env["process"]
        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/drafts",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json() == []


# ---------------------------------------------------------------------------
# PATCH /bpm/processes/{id}/flow/versions/{vid} — update draft
# ---------------------------------------------------------------------------


class TestUpdateDraft:
    async def test_update_draft_bpmn_xml(self, client, db, wf_env):
        """Admin can update the BPMN XML of a draft version."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        resp = await client.patch(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}",
            json={"bpmn_xml": UPDATED_BPMN},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json()["bpmn_xml"] == UPDATED_BPMN

    async def test_update_draft_svg_thumbnail(self, client, db, wf_env):
        """Admin can update the SVG thumbnail of a draft version."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        resp = await client.patch(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}",
            json={"svg_thumbnail": SAMPLE_SVG},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json()["svg_thumbnail"] == SAMPLE_SVG

    async def test_update_non_draft_fails(self, client, db, wf_env):
        """Cannot update a version that is not in draft status (e.g. pending)."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        # Submit to move to pending
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/submit",
            headers=auth_headers(admin),
        )

        resp = await client.patch(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}",
            json={"bpmn_xml": UPDATED_BPMN},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# DELETE /bpm/processes/{id}/flow/versions/{vid} — delete draft
# ---------------------------------------------------------------------------


class TestDeleteDraft:
    async def test_delete_draft(self, client, db, wf_env):
        """Admin can delete a draft version."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        resp = await client.delete(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 204

        # Verify it is gone
        get_resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}",
            headers=auth_headers(admin),
        )
        assert get_resp.status_code == 404

    async def test_delete_non_draft_fails(self, client, db, wf_env):
        """Cannot delete a version that is not in draft status (e.g. pending)."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        # Submit to move to pending
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/submit",
            headers=auth_headers(admin),
        )

        resp = await client.delete(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# POST /bpm/processes/{id}/flow/versions/{vid}/submit — submit for approval
# ---------------------------------------------------------------------------


class TestSubmitForApproval:
    async def test_submit_draft(self, client, db, wf_env):
        """Submitting a draft changes its status to pending."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        resp = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/submit",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "pending"
        assert data["submitted_by"] == str(admin.id)
        assert data["submitted_at"] is not None

    async def test_submit_non_draft_fails(self, client, db, wf_env):
        """Cannot submit a version that is already pending."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        # First submit succeeds
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/submit",
            headers=auth_headers(admin),
        )
        # Second submit should fail
        resp = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/submit",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# POST /bpm/processes/{id}/flow/versions/{vid}/approve
# ---------------------------------------------------------------------------


class TestApproveVersion:
    async def test_notification_omits_archived_links_visible_only_to_inherited_approver(
        self, client, db, wf_env
    ):
        from sqlalchemy import select

        from app.models.app_settings import AppSettings
        from app.models.notification import Notification
        from app.models.process_element import ProcessElement
        from app.models.process_flow_version import ProcessFlowVersion
        from app.models.stakeholder import Stakeholder
        from app.services.card_read_scope import is_card_readable
        from tests.conftest import create_stakeholder_role_def

        await create_role(
            db,
            key="cone_approver",
            permissions={"inventory.view": True, "bpm.view": True, "bpm.approve_flows": True},
        )
        await create_card_type(db, key="Organization", has_hierarchy=True)
        await create_card_type(
            db,
            key="Application",
            role_permissions={
                "viewer": {"inventory.view": False},
                "cone_approver": {"inventory.view": False},
            },
        )
        position = await create_stakeholder_role_def(
            db, card_type_key="Organization", key="position", permissions={}
        )
        position.is_position_role = True
        await create_stakeholder_role_def(
            db, card_type_key="Application", key="reader", permissions={"card.view": True}
        )
        approver = await create_user(db, role="cone_approver", display_name="Approver")
        report = await create_user(db, role="viewer")
        root = await create_card(db, card_type="Organization", name="Approver position")
        child = await create_card(
            db, card_type="Organization", name="Report position", parent_id=root.id
        )
        root.organization_cone_state = child.organization_cone_state = "connected"
        archived = await create_card(
            db, name="Confidential archived application", status="ARCHIVED"
        )
        submitter, process = wf_env["viewer"], wf_env["process"]
        version = ProcessFlowVersion(
            process_id=process.id,
            status="pending",
            revision=1,
            bpmn_xml=(
                '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL">'
                '<process id="Process_1"><task id="Task_1" name="Task"/></process>'
                "</definitions>"
            ),
            created_by=submitter.id,
            submitted_by=submitter.id,
            draft_element_links={"Task_1": {"application_id": str(archived.id)}},
        )
        db.add_all(
            [
                AppSettings(id="default", organization_visibility_cones=True),
                Stakeholder(card_id=root.id, user_id=approver.id, role="position"),
                Stakeholder(card_id=child.id, user_id=report.id, role="position"),
                Stakeholder(card_id=archived.id, user_id=report.id, role="reader"),
                version,
            ]
        )
        await db.flush()
        assert await is_card_readable(db, approver, archived.id, mode="module")
        assert not await is_card_readable(db, submitter, archived.id, mode="module")

        response = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{version.id}/approve",
            headers=auth_headers(approver),
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "published"
        element = await db.scalar(
            select(ProcessElement).where(ProcessElement.process_id == process.id)
        )
        assert element is not None
        assert element.application_id is None
        note = (
            await db.scalars(
                select(Notification).where(
                    Notification.user_id == submitter.id,
                    Notification.type == "process_flow_approved",
                )
            )
        ).one()
        assert note.card_id == process.id
        assert note.actor_id == approver.id
        assert note.title == f"Process flow approved for {process.name}"
        assert note.message == "Approver approved revision 1."
        assert archived.name not in note.message
        assert str(archived.id)[:8] not in note.message

    async def test_approve_pending(self, client, db, wf_env):
        """Approving a pending version publishes it."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/submit",
            headers=auth_headers(admin),
        )

        resp = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "published"
        assert data["approved_by"] == str(admin.id)
        assert data["approved_at"] is not None

    async def test_approve_non_pending_fails(self, client, db, wf_env):
        """Cannot approve a draft that hasn't been submitted."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        resp = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400

    async def test_approve_archives_previous_published(self, client, db, wf_env):
        """When a new version is approved the previously published one is archived."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        # Create first draft, submit, approve (becomes published)
        r1 = await _create_draft(client, process.id, admin, bpmn_xml="<bpmn>v1</bpmn>")
        vid1 = r1.json()["id"]
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid1}/submit",
            headers=auth_headers(admin),
        )
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid1}/approve",
            headers=auth_headers(admin),
        )

        # Create second draft, submit, approve (becomes published, first becomes archived)
        r2 = await _create_draft(client, process.id, admin, bpmn_xml="<bpmn>v2</bpmn>")
        vid2 = r2.json()["id"]
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid2}/submit",
            headers=auth_headers(admin),
        )
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid2}/approve",
            headers=auth_headers(admin),
        )

        # The published endpoint should return v2
        pub_resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/published",
            headers=auth_headers(admin),
        )
        assert pub_resp.json()["id"] == vid2
        assert pub_resp.json()["status"] == "published"

        # v1 should now be archived
        v1_resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid1}",
            headers=auth_headers(admin),
        )
        assert v1_resp.status_code == 200
        assert v1_resp.json()["status"] == "archived"
        assert v1_resp.json()["archived_at"] is not None


# ---------------------------------------------------------------------------
# POST /bpm/processes/{id}/flow/versions/{vid}/reject
# ---------------------------------------------------------------------------


class TestRejectVersion:
    async def test_reject_pending(self, client, db, wf_env):
        """Rejecting a pending version returns it to draft status."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/submit",
            headers=auth_headers(admin),
        )

        resp = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/reject",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "draft"
        # submitted_by / submitted_at should be cleared on reject
        assert data["submitted_by"] is None
        assert data["submitted_at"] is None

    async def test_reject_non_pending_fails(self, client, db, wf_env):
        """Cannot reject a version that is not pending."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        # Draft (not pending) — reject should fail
        resp = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/reject",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# GET /bpm/processes/{id}/flow/versions/{vid} — get specific version
# ---------------------------------------------------------------------------


class TestGetVersion:
    async def test_get_specific_version(self, client, db, wf_env):
        """Can fetch a specific version by ID."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        create_resp = await _create_draft(client, process.id, admin)
        vid = create_resp.json()["id"]

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == vid
        assert data["bpmn_xml"] == SAMPLE_BPMN
        assert data["status"] == "draft"

    async def test_version_not_found(self, client, db, wf_env):
        """Returns 404 for a non-existent version ID."""
        admin = wf_env["admin"]
        process = wf_env["process"]
        fake_vid = uuid.uuid4()

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{fake_vid}",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Process not found (404)
# ---------------------------------------------------------------------------


class TestProcessNotFound:
    async def test_published_process_not_found(self, client, db, wf_env):
        """Returns 404 when the process ID does not exist."""
        admin = wf_env["admin"]
        fake_pid = uuid.uuid4()

        resp = await client.get(
            f"/api/v1/bpm/processes/{fake_pid}/flow/published",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 404

    async def test_create_draft_process_not_found(self, client, db, wf_env):
        """Returns 404 when creating a draft for a non-existent process."""
        admin = wf_env["admin"]
        fake_pid = uuid.uuid4()

        resp = await client.post(
            f"/api/v1/bpm/processes/{fake_pid}/flow/drafts",
            json={"bpmn_xml": SAMPLE_BPMN},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 404

    async def test_list_drafts_process_not_found(self, client, db, wf_env):
        """Returns 404 when listing drafts for a non-existent process."""
        admin = wf_env["admin"]
        fake_pid = uuid.uuid4()

        resp = await client.get(
            f"/api/v1/bpm/processes/{fake_pid}/flow/drafts",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# GET /bpm/processes/{id}/flow/permissions
# ---------------------------------------------------------------------------


class TestGetFlowPermissions:
    async def test_admin_permissions(self, client, db, wf_env):
        """Admin user has full permissions on the process flow."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/permissions",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["can_view_drafts"] is True
        assert data["can_edit_draft"] is True
        assert data["can_approve"] is True

    async def test_viewer_permissions(self, client, db, wf_env):
        """Viewer has view-only permissions (can view drafts but not edit/approve)."""
        viewer = wf_env["viewer"]
        process = wf_env["process"]

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/permissions",
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["can_view_drafts"] is True
        assert data["can_edit_draft"] is False
        assert data["can_approve"] is False

    async def test_permissions_process_not_found(self, client, db, wf_env):
        """Returns 404 for flow permissions on a non-existent process."""
        admin = wf_env["admin"]
        fake_pid = uuid.uuid4()

        resp = await client.get(
            f"/api/v1/bpm/processes/{fake_pid}/flow/permissions",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# GET /bpm/processes/{id}/flow/archived — list archived versions
# ---------------------------------------------------------------------------


class TestListArchived:
    async def test_list_archived_empty(self, client, db, wf_env):
        """Returns empty list when no versions have been archived."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/archived",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_list_archived_after_two_publishes(self, client, db, wf_env):
        """After publishing two versions, the first appears in the archived list."""
        admin = wf_env["admin"]
        process = wf_env["process"]

        # Publish v1
        r1 = await _create_draft(client, process.id, admin, bpmn_xml="<bpmn>v1</bpmn>")
        vid1 = r1.json()["id"]
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid1}/submit",
            headers=auth_headers(admin),
        )
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid1}/approve",
            headers=auth_headers(admin),
        )

        # Publish v2 (archives v1)
        r2 = await _create_draft(client, process.id, admin, bpmn_xml="<bpmn>v2</bpmn>")
        vid2 = r2.json()["id"]
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid2}/submit",
            headers=auth_headers(admin),
        )
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid2}/approve",
            headers=auth_headers(admin),
        )

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/archived",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["id"] == vid1
        assert data[0]["status"] == "archived"
        # Archived list uses summaries — no bpmn_xml
        assert "bpmn_xml" not in data[0]


# ---------------------------------------------------------------------------
# Element ordering (issue #978)
# ---------------------------------------------------------------------------


# Declared end-first with interleaved element types, so neither document order
# nor the parser's old element-type grouping produces the reading order below.
ORDERED_BPMN = """<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="defs_wf">
  <bpmn:process id="P_wf" isExecutable="true">
    <bpmn:endEvent id="Ev_end" name="Closed" />
    <bpmn:sendTask id="Task_inform" name="Inform requester" />
    <bpmn:userTask id="Task_assess" name="Assess request" />
    <bpmn:startEvent id="Ev_start" name="Request raised" />
    <bpmn:sequenceFlow id="wf1" sourceRef="Ev_start" targetRef="Task_assess" />
    <bpmn:sequenceFlow id="wf2" sourceRef="Task_assess" targetRef="Task_inform" />
    <bpmn:sequenceFlow id="wf3" sourceRef="Task_inform" targetRef="Ev_end" />
  </bpmn:process>
</bpmn:definitions>
"""

ORDERED_EXPECTED = ["Request raised", "Assess request", "Inform requester", "Closed"]


class TestElementOrdering:
    """`approve` is a second, independent writer of `process_elements` — the
    ordering guarantee has to hold on this path too, not just on save_diagram.
    """

    async def test_draft_elements_are_listed_in_flow_order(self, client, db, wf_env):
        admin = wf_env["admin"]
        process = wf_env["process"]
        resp = await _create_draft(client, process.id, admin, bpmn_xml=ORDERED_BPMN)
        vid = resp.json()["id"]

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/draft-elements",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text
        elements = resp.json()
        # The pre-link table renders this list positionally, so list order and
        # sequence_order both matter.
        assert [e["name"] for e in elements] == ORDERED_EXPECTED
        assert [e["sequence_order"] for e in elements] == list(range(len(ORDERED_EXPECTED)))

    async def test_approved_elements_are_persisted_in_flow_order(self, client, db, wf_env):
        admin = wf_env["admin"]
        process = wf_env["process"]
        resp = await _create_draft(client, process.id, admin, bpmn_xml=ORDERED_BPMN)
        vid = resp.json()["id"]
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/submit",
            headers=auth_headers(admin),
        )
        resp = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/elements",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text
        assert [e["name"] for e in resp.json()] == ORDERED_EXPECTED


# ---------------------------------------------------------------------------
# Event definitions + message flows on the publish path
# ---------------------------------------------------------------------------

_COLLABORATION_BPMN = (
    pathlib.Path(__file__).resolve().parents[2] / "bpmn_templates" / "collaboration.bpmn"
).read_text()


_TASK_ID = "T" + "\u00e9" * 199
_FLOW_ID = "M" * 200
_LANE_ID = "L" * 200
_BOUNDARY_BPMN = (
    _COLLABORATION_BPMN.replace("Task_HandleRequest", _TASK_ID)
    .replace("MessageFlow_Request", _FLOW_ID)
    .replace("Lane_Service", _LANE_ID)
    # Diagram interchange and sequence flow IDs do not become element rows.
    .replace("Flow_C1", "S" * 201)
)


def _assert_long_id_rejected(response):
    assert response.status_code == 400, response.text
    assert response.json()["detail"] == "BPMN element IDs must not exceed 200 characters"


class TestElementIdLimits:
    async def test_diagram_import_and_dry_run_keep_the_last_valid_version(self, client, wf_env):
        headers = auth_headers(wf_env["admin"])
        base = f"/api/v1/bpm/processes/{wf_env['process'].id}"
        url = f"{base}/diagram"

        async def upload(xml):
            return await client.post(
                f"{url}/import",
                files={"file": ("flow.bpmn", xml.encode(), "application/xml")},
                headers=headers,
            )

        preview = await client.put(
            url, json={"bpmn_xml": _BOUNDARY_BPMN, "dry_run": True}, headers=headers
        )
        assert preview.status_code == 200, preview.text
        assert preview.json()["dry_run"] is True
        assert (await client.get(url, headers=headers)).json() is None
        saved = await upload(_BOUNDARY_BPMN)
        assert saved.status_code == 200, saved.text
        for element_id in (_TASK_ID, _LANE_ID, _FLOW_ID):
            xml = _BOUNDARY_BPMN.replace(element_id, element_id + "x")
            for dry_run in (True, False):
                response = await client.put(
                    url, json={"bpmn_xml": xml, "dry_run": dry_run}, headers=headers
                )
                _assert_long_id_rejected(response)
            _assert_long_id_rejected(await upload(xml))

        current = (await client.get(url, headers=headers)).json()
        assert current["id"] == saved.json()["diagram_id"]
        assert current["bpmn_xml"] == _BOUNDARY_BPMN
        elements = (await client.get(f"{base}/elements", headers=headers)).json()
        assert {_TASK_ID, _LANE_ID} <= {row["bpmn_element_id"] for row in elements}
        flows = (await client.get(f"{base}/message-flows", headers=headers)).json()
        assert _FLOW_ID in {row["bpmn_element_id"] for row in flows}

    async def test_rejected_draft_edits_preserve_xml_and_links(self, client, wf_env):
        process_id = wf_env["process"].id
        admin = wf_env["admin"]
        headers = auth_headers(admin)
        too_long = _TASK_ID + "x"
        invalid_xml = _BOUNDARY_BPMN.replace(_TASK_ID, too_long)
        _assert_long_id_rejected(await _create_draft(client, process_id, admin, invalid_xml))
        draft = await _create_draft(client, process_id, admin, _BOUNDARY_BPMN)
        assert draft.status_code == 201, draft.text
        assert draft.json()["revision"] == 1
        url = f"/api/v1/bpm/processes/{process_id}/flow/versions/{draft.json()['id']}"
        link = {"custom_fields": {"code": "original"}}
        accepted = await client.put(f"{url}/draft-elements/{_TASK_ID}", json=link, headers=headers)
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["bpmn_element_id"] == _TASK_ID

        rejected = await client.put(
            f"{url}/draft-elements/{too_long}",
            json={"custom_fields": {"code": "changed"}},
            headers=headers,
        )
        _assert_long_id_rejected(rejected)
        rejected = await client.patch(
            url, json={"bpmn_xml": invalid_xml, "svg_thumbnail": SAMPLE_SVG}, headers=headers
        )
        _assert_long_id_rejected(rejected)
        current = (await client.get(url, headers=headers)).json()
        assert current["bpmn_xml"] == _BOUNDARY_BPMN
        assert current["svg_thumbnail"] is None
        assert current["draft_element_links"] == {_TASK_ID: link}
        updated_xml = _BOUNDARY_BPMN.replace("Handle request", "Review request")
        updated = await client.patch(url, json={"bpmn_xml": updated_xml}, headers=headers)
        assert updated.status_code == 200
        assert updated.json()["bpmn_xml"] == updated_xml

    async def test_draft_link_checks_access_and_version_before_length(self, client, wf_env):
        process_id = wf_env["process"].id
        admin = wf_env["admin"]
        headers = auth_headers(admin)
        draft = await _create_draft(client, process_id, admin)
        versions = f"/api/v1/bpm/processes/{process_id}/flow/versions"
        url = f"{versions}/{draft.json()['id']}"
        suffix = f"/draft-elements/{_TASK_ID}x"
        denied = await client.put(url + suffix, json={}, headers=auth_headers(wf_env["viewer"]))
        assert denied.status_code == 403
        missing = await client.put(
            f"{versions}/{uuid.UUID(int=1)}{suffix}", json={}, headers=headers
        )
        assert missing.status_code == 404
        assert missing.json()["detail"] == "Version not found"
        assert (await client.post(f"{url}/submit", headers=headers)).status_code == 200
        _assert_long_id_rejected(await client.put(url + suffix, json={}, headers=headers))
        assert (await client.post(f"{url}/approve", headers=headers)).status_code == 200
        published = await client.put(url + suffix, json={}, headers=headers)
        assert published.status_code == 400
        assert published.json()["detail"] == (
            "Element links can only be edited on draft or pending versions"
        )

    async def test_legacy_xml_and_link_keys_cannot_be_cloned_or_published(self, client, db, wf_env):
        from app.models.process_flow_version import ProcessFlowVersion

        process_id = wf_env["process"].id
        admin = wf_env["admin"]
        headers = auth_headers(admin)
        flow = f"/api/v1/bpm/processes/{process_id}/flow"

        async def submit(xml):
            draft = await _create_draft(client, process_id, admin, xml)
            assert draft.status_code == 201, draft.text
            vid = draft.json()["id"]
            submitted = await client.post(f"{flow}/versions/{vid}/submit", headers=headers)
            assert submitted.status_code == 200
            return vid

        original = await submit(_BOUNDARY_BPMN)
        approved = await client.post(f"{flow}/versions/{original}/approve", headers=headers)
        assert approved.status_code == 200, approved.text
        assert approved.json()["bpmn_xml"] == _BOUNDARY_BPMN
        vid = await submit(SAMPLE_BPMN)
        version = await db.get(ProcessFlowVersion, uuid.UUID(vid))
        # Simulate records written before draft IDs were checked.
        for xml, links in (
            (_BOUNDARY_BPMN.replace(_FLOW_ID, _FLOW_ID + "x"), None),
            (SAMPLE_BPMN, {_TASK_ID + "x": {"organization_ids": []}}),
        ):
            version.bpmn_xml = xml
            version.draft_element_links = links
            await db.flush()
            clone = await _create_draft(client, process_id, admin, "", based_on_id=vid)
            _assert_long_id_rejected(clone)
            rejected = await client.post(f"{flow}/versions/{vid}/approve", headers=headers)
            _assert_long_id_rejected(rejected)
            current = (await client.get(f"{flow}/published", headers=headers)).json()
            assert current["id"] == original
            assert current["archived_at"] is None
            await db.refresh(version)
            assert version.status == "pending"
            assert version.approved_by is None
            assert version.bpmn_xml == xml
            assert version.draft_element_links == links

        unfinished = "<definitions><process>"
        draft = await _create_draft(client, process_id, admin, unfinished)
        assert draft.status_code == 201
        clone = await _create_draft(client, process_id, admin, unfinished, based_on_id=vid)
        _assert_long_id_rejected(clone)

    async def test_withdrawal_stays_available_for_a_legacy_published_flow(self, client, db, wf_env):
        from app.models.process_flow_version import ProcessFlowVersion

        admin = wf_env["admin"]
        headers = auth_headers(admin)
        process_id = wf_env["process"].id
        draft = await _create_draft(client, process_id, admin)
        vid = draft.json()["id"]
        url = f"/api/v1/bpm/processes/{process_id}/flow/versions/{vid}"
        assert (await client.post(f"{url}/submit", headers=headers)).status_code == 200
        assert (await client.post(f"{url}/approve", headers=headers)).status_code == 200
        published = await db.get(ProcessFlowVersion, uuid.UUID(vid))
        legacy = _BOUNDARY_BPMN.replace(_TASK_ID, _TASK_ID + "x")
        published.bpmn_xml = legacy
        await db.flush()
        result = await client.post(
            f"{url}/withdraw", json={"reason": "Correct the invalid identifier"}, headers=headers
        )
        assert result.status_code == 200, result.text
        assert result.json()["status"] == "withdrawn"
        assert result.json()["bpmn_xml"] == legacy


class TestEventDefinitionsOnPublish:
    """`approve` is the second writer of the derived rows — the event sub-type
    columns and the message-flow table have to be written on this path too."""

    async def _publish(self, client, process, admin, xml=_COLLABORATION_BPMN):
        resp = await _create_draft(client, process.id, admin, bpmn_xml=xml)
        vid = resp.json()["id"]
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/submit",
            headers=auth_headers(admin),
        )
        resp = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text
        return vid

    async def test_draft_elements_carry_the_definition(self, client, db, wf_env):
        admin = wf_env["admin"]
        process = wf_env["process"]
        resp = await _create_draft(client, process.id, admin, bpmn_xml=_COLLABORATION_BPMN)
        vid = resp.json()["id"]
        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/draft-elements",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text
        by_id = {e["bpmn_element_id"]: e for e in resp.json()}
        assert by_id["EndEvent_Confirmed"]["event_definition_type"] == "message"
        assert by_id["EndEvent_Confirmed"]["definition_name"] == "Confirmation"
        assert by_id["DataObjectReference_Request"]["element_type"] == "dataObjectReference"

    async def test_publish_persists_definitions_and_message_flows(self, client, db, wf_env):
        admin = wf_env["admin"]
        process = wf_env["process"]
        await self._publish(client, process, admin)

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/elements", headers=auth_headers(admin)
        )
        by_id = {e["bpmn_element_id"]: e for e in resp.json()}
        assert by_id["StartEvent_RequestReceived"]["event_definition_type"] == "message"
        assert by_id["StartEvent_RequestReceived"]["definition_name"] == "Request"
        assert by_id["Task_ReceiveConfirmation"]["definition_name"] == "Confirmation"

        resp = await client.get(
            f"/api/v1/bpm/processes/{process.id}/message-flows", headers=auth_headers(admin)
        )
        assert resp.status_code == 200, resp.text
        assert [f["name"] for f in resp.json()] == ["Request", "Confirmation"]

    async def test_republish_keeps_the_interface_link(self, client, db, wf_env):
        admin = wf_env["admin"]
        process = wf_env["process"]
        await create_card_type(db, key="Interface", label="Interface")
        iface = await create_card(db, card_type="Interface", name="Order API", user_id=admin.id)
        await self._publish(client, process, admin)
        flow_id = (
            await client.get(
                f"/api/v1/bpm/processes/{process.id}/message-flows", headers=auth_headers(admin)
            )
        ).json()[0]["id"]
        resp = await client.patch(
            f"/api/v1/bpm/processes/{process.id}/message-flows/{flow_id}",
            json={"interface_id": str(iface.id)},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text

        await self._publish(client, process, admin)
        flows = (
            await client.get(
                f"/api/v1/bpm/processes/{process.id}/message-flows", headers=auth_headers(admin)
            )
        ).json()
        assert flows[0]["id"] == flow_id
        assert flows[0]["interface_id"] == str(iface.id)


# ---------------------------------------------------------------------------
# Notification and to-do links open the Process Flow tab (discussion 1390)
# ---------------------------------------------------------------------------


class TestWorkflowLinks:
    """Every notification and to-do the workflow creates must open the
    Process Flow tab on the right sub-tab. The card page reads ``?tab=`` as a
    tab key and ``?subtab=`` as an index; the old ``?tab=process-flow&
    subtab=drafts`` matched neither and opened the Card tab."""

    DRAFTS = "?tab=processFlow&subtab=1"
    PUBLISHED = "?tab=processFlow&subtab=0"

    @staticmethod
    async def _notifications(db, user_id, notif_type):
        from sqlalchemy import select

        from app.models.notification import Notification

        rows = await db.execute(
            select(Notification).where(
                Notification.user_id == user_id, Notification.type == notif_type
            )
        )
        return list(rows.scalars().all())

    @pytest.fixture
    async def owner(self, db, wf_env):
        from app.models.stakeholder import Stakeholder

        owner = await create_user(db, email="owner@test.com", role="admin")
        db.add(Stakeholder(card_id=wf_env["process"].id, user_id=owner.id, role="processOwner"))
        await db.commit()
        return owner

    async def _submit(self, client, process_id, user):
        vid = (await _create_draft(client, process_id, user)).json()["id"]
        resp = await client.post(
            f"/api/v1/bpm/processes/{process_id}/flow/versions/{vid}/submit",
            headers=auth_headers(user),
        )
        assert resp.status_code == 200
        return vid

    async def test_submit_links_the_drafts_sub_tab(self, client, db, wf_env, owner):
        from sqlalchemy import select

        from app.models.todo import Todo

        admin, process = wf_env["admin"], wf_env["process"]
        await self._submit(client, process.id, admin)

        notes = await self._notifications(db, owner.id, "process_flow_approval_requested")
        assert [n.link for n in notes] == [f"/cards/{process.id}{self.DRAFTS}"]
        todos = (
            (await db.execute(select(Todo).where(Todo.card_id == process.id, Todo.is_system)))
            .scalars()
            .all()
        )
        assert [t.link for t in todos] == [f"/cards/{process.id}{self.DRAFTS}"]
        assert [t.assigned_to for t in todos] == [owner.id]

    async def test_approve_links_the_published_sub_tab(self, client, db, wf_env, owner):
        admin, process = wf_env["admin"], wf_env["process"]
        vid = await self._submit(client, process.id, admin)
        resp = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/approve",
            headers=auth_headers(owner),
        )
        assert resp.status_code == 200

        notes = await self._notifications(db, admin.id, "process_flow_approved")
        assert [n.link for n in notes] == [f"/cards/{process.id}{self.PUBLISHED}"]

    async def test_reject_links_the_drafts_sub_tab(self, client, db, wf_env, owner):
        admin, process = wf_env["admin"], wf_env["process"]
        vid = await self._submit(client, process.id, admin)
        resp = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/reject",
            headers=auth_headers(owner),
        )
        assert resp.status_code == 200

        notes = await self._notifications(db, admin.id, "process_flow_rejected")
        assert [n.link for n in notes] == [f"/cards/{process.id}{self.DRAFTS}"]

    async def test_withdraw_links_the_drafts_sub_tab(self, client, db, wf_env, owner):
        admin, process = wf_env["admin"], wf_env["process"]
        vid = await self._submit(client, process.id, admin)
        await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/approve",
            headers=auth_headers(owner),
        )
        resp = await client.post(
            f"/api/v1/bpm/processes/{process.id}/flow/versions/{vid}/withdraw",
            json={"reason": "Wrong diagram"},
            headers=auth_headers(owner),
        )
        assert resp.status_code == 200

        notes = await self._notifications(db, admin.id, "process_flow_withdrawn")
        assert [n.link for n in notes] == [f"/cards/{process.id}{self.DRAFTS}"]
