"""Integration tests for the /saved-reports endpoints.

These tests require a PostgreSQL test database and an HTTP test client.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import update

from app.api.v1.saved_reports import (
    VALID_REPORT_TYPES,
    _is_valid_report_type,
    _load_report,
    _serialize,
)
from app.core.permissions import MEMBER_PERMISSIONS, VIEWER_PERMISSIONS
from app.models.saved_report import SavedReport
from tests.conftest import (
    auth_headers,
    create_role,
    create_user,
)


@pytest.fixture
async def reports_env(db):
    """Prerequisite data shared by all saved-report tests."""
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(
        db,
        key="member",
        label="Member",
        permissions=MEMBER_PERMISSIONS,
    )
    await create_role(
        db,
        key="viewer",
        label="Viewer",
        permissions=VIEWER_PERMISSIONS,
    )
    admin = await create_user(db, email="admin@test.com", role="admin")
    member = await create_user(db, email="member@test.com", role="member")
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    return {"admin": admin, "member": member, "viewer": viewer}


# -------------------------------------------------------------------
# POST /saved-reports  (create)
# -------------------------------------------------------------------


class TestCreateSavedReport:
    async def test_admin_can_create_private(self, client, db, reports_env):
        admin = reports_env["admin"]
        resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "My Portfolio",
                "report_type": "portfolio",
                "config": {"xAxis": "cost", "yAxis": "risk"},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "My Portfolio"
        assert data["report_type"] == "portfolio"
        assert data["visibility"] == "private"
        assert data["is_owner"] is True

    async def test_member_can_create_public(self, client, db, reports_env):
        member = reports_env["member"]
        resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Public Lifecycle",
                "report_type": "lifecycle",
                "config": {"type": "Application"},
                "visibility": "public",
            },
            headers=auth_headers(member),
        )
        assert resp.status_code == 201
        assert resp.json()["visibility"] == "public"

    async def test_viewer_cannot_create(self, client, db, reports_env):
        viewer = reports_env["viewer"]
        resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Blocked",
                "report_type": "portfolio",
                "config": {},
                "visibility": "private",
            },
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 403

    async def test_invalid_report_type_rejected(self, client, db, reports_env):
        admin = reports_env["admin"]
        resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Bad Type",
                "report_type": "nonexistent_type",
                "config": {},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400

    async def test_extension_report_type_accepted(self, client, db, reports_env):
        admin = reports_env["admin"]
        resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Autonomy Quadrant",
                "report_type": "ext:digital-autonomy:quadrant",
                "config": {"xAxis": "criticality"},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )
        assert resp.status_code == 201
        assert resp.json()["report_type"] == "ext:digital-autonomy:quadrant"

    async def test_build_cost_report_type_accepted(self, client, db, reports_env):
        resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Build cost",
                "report_type": "build-cost",
                "config": {},
                "visibility": "private",
            },
            headers=auth_headers(reports_env["admin"]),
        )
        assert resp.status_code == 201
        assert resp.json()["report_type"] == "build-cost"

    async def test_malformed_extension_report_type_rejected(self, client, db, reports_env):
        admin = reports_env["admin"]
        for bad in ["ext:", "ext:daaf", "ext:DAAF:quadrant", "ext:daaf:", "ext:daaf:a b"]:
            resp = await client.post(
                "/api/v1/saved-reports",
                json={"name": "Bad", "report_type": bad, "config": {}, "visibility": "private"},
                headers=auth_headers(admin),
            )
            assert resp.status_code == 400, bad

    async def test_licensing_report_type_accepted(self, client, db, reports_env):
        admin = reports_env["admin"]
        resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Licenses",
                "report_type": "licensing",
                "config": {"cardType": "Application", "metric": "users", "pickedCardId": None},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )
        assert resp.status_code == 201
        assert resp.json()["report_type"] == "licensing"

    async def test_flexible_portfolio_report_type_accepted(self, client, db, reports_env):
        admin = reports_env["admin"]
        resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "My Flexible View",
                "report_type": "flexible-portfolio",
                "config": {"cardType": "BusinessProcess", "groupByRaw": "rel:Organization"},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["report_type"] == "flexible-portfolio"
        assert data["config"]["cardType"] == "BusinessProcess"


# -------------------------------------------------------------------
# GET /saved-reports  (list)
# -------------------------------------------------------------------


class TestListSavedReports:
    async def test_list_own_reports(self, client, db, reports_env):
        admin = reports_env["admin"]
        # Create a report
        await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Admin Report",
                "report_type": "portfolio",
                "config": {},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )

        resp = await client.get(
            "/api/v1/saved-reports?filter=my",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        names = [r["name"] for r in resp.json()]
        assert "Admin Report" in names

    async def test_public_reports_visible_to_all(self, client, db, reports_env):
        admin = reports_env["admin"]
        member = reports_env["member"]
        # Admin creates a public report
        await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Shared Public",
                "report_type": "cost",
                "config": {},
                "visibility": "public",
            },
            headers=auth_headers(admin),
        )

        # Member can see it
        resp = await client.get(
            "/api/v1/saved-reports?filter=public",
            headers=auth_headers(member),
        )
        assert resp.status_code == 200
        names = [r["name"] for r in resp.json()]
        assert "Shared Public" in names

    async def test_private_not_visible_to_others(self, client, db, reports_env):
        admin = reports_env["admin"]
        member = reports_env["member"]
        # Admin creates a private report
        await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Admin Only",
                "report_type": "matrix",
                "config": {},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )

        # Member should NOT see it in their "all" view
        resp = await client.get(
            "/api/v1/saved-reports?filter=all",
            headers=auth_headers(member),
        )
        assert resp.status_code == 200
        names = [r["name"] for r in resp.json()]
        assert "Admin Only" not in names


# -------------------------------------------------------------------
# GET /saved-reports/{id}
# -------------------------------------------------------------------


class TestGetSavedReport:
    async def test_owner_can_get(self, client, db, reports_env):
        admin = reports_env["admin"]
        create_resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Get Me",
                "report_type": "portfolio",
                "config": {"key": "val"},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )
        report_id = create_resp.json()["id"]

        resp = await client.get(
            f"/api/v1/saved-reports/{report_id}",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Get Me"
        assert resp.json()["config"] == {"key": "val"}

    async def test_non_owner_cannot_get_private(self, client, db, reports_env):
        admin = reports_env["admin"]
        member = reports_env["member"]
        create_resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Private",
                "report_type": "portfolio",
                "config": {},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )
        report_id = create_resp.json()["id"]

        resp = await client.get(
            f"/api/v1/saved-reports/{report_id}",
            headers=auth_headers(member),
        )
        assert resp.status_code == 403

    async def test_get_nonexistent_returns_404(self, client, db, reports_env):
        admin = reports_env["admin"]
        fake_id = str(uuid.uuid4())
        resp = await client.get(
            f"/api/v1/saved-reports/{fake_id}",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 404

    async def test_get_malformed_id_returns_404(self, client, db, reports_env):
        resp = await client.get(
            "/api/v1/saved-reports/not-a-uuid",
            headers=auth_headers(reports_env["admin"]),
        )
        assert (resp.status_code, resp.json()["detail"]) == (404, "Saved report not found")


# -------------------------------------------------------------------
# PATCH /saved-reports/{id}  (update)
# -------------------------------------------------------------------


class TestUpdateSavedReport:
    async def test_owner_can_update(self, client, db, reports_env):
        admin = reports_env["admin"]
        create_resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Old Name",
                "report_type": "portfolio",
                "config": {},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )
        report_id = create_resp.json()["id"]

        resp = await client.patch(
            f"/api/v1/saved-reports/{report_id}",
            json={"name": "New Name"},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "New Name"

    async def test_non_owner_cannot_update(self, client, db, reports_env):
        admin = reports_env["admin"]
        member = reports_env["member"]
        create_resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Protected",
                "report_type": "portfolio",
                "config": {},
                "visibility": "public",
            },
            headers=auth_headers(admin),
        )
        report_id = create_resp.json()["id"]

        resp = await client.patch(
            f"/api/v1/saved-reports/{report_id}",
            json={"name": "Hacked"},
            headers=auth_headers(member),
        )
        assert resp.status_code == 403

    async def test_change_visibility(self, client, db, reports_env):
        admin = reports_env["admin"]
        create_resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Vis Change",
                "report_type": "cost",
                "config": {},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )
        report_id = create_resp.json()["id"]

        resp = await client.patch(
            f"/api/v1/saved-reports/{report_id}",
            json={"visibility": "public"},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json()["visibility"] == "public"

    async def test_update_malformed_id_returns_404(self, client, db, reports_env):
        resp = await client.patch(
            "/api/v1/saved-reports/not-a-uuid",
            json={"name": "New Name"},
            headers=auth_headers(reports_env["admin"]),
        )
        assert (resp.status_code, resp.json()["detail"]) == (404, "Saved report not found")


# -------------------------------------------------------------------
# DELETE /saved-reports/{id}
# -------------------------------------------------------------------


class TestDeleteSavedReport:
    async def test_owner_can_delete(self, client, db, reports_env):
        admin = reports_env["admin"]
        create_resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Delete Me",
                "report_type": "portfolio",
                "config": {},
                "visibility": "private",
            },
            headers=auth_headers(admin),
        )
        report_id = create_resp.json()["id"]

        resp = await client.delete(
            f"/api/v1/saved-reports/{report_id}",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 204

    async def test_non_owner_cannot_delete(self, client, db, reports_env):
        admin = reports_env["admin"]
        member = reports_env["member"]
        create_resp = await client.post(
            "/api/v1/saved-reports",
            json={
                "name": "Not Yours",
                "report_type": "portfolio",
                "config": {},
                "visibility": "public",
            },
            headers=auth_headers(admin),
        )
        report_id = create_resp.json()["id"]

        resp = await client.delete(
            f"/api/v1/saved-reports/{report_id}",
            headers=auth_headers(member),
        )
        assert resp.status_code == 403

    async def test_delete_nonexistent_returns_404(self, client, db, reports_env):
        admin = reports_env["admin"]
        fake_id = str(uuid.uuid4())
        resp = await client.delete(
            f"/api/v1/saved-reports/{fake_id}",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 404

    async def test_delete_malformed_id_returns_404(self, client, db, reports_env):
        resp = await client.delete(
            "/api/v1/saved-reports/not-a-uuid",
            headers=auth_headers(reports_env["admin"]),
        )
        assert (resp.status_code, resp.json()["detail"]) == (404, "Saved report not found")


# -------------------------------------------------------------------
# Exact payloads, visibility, sharing and refusals
# -------------------------------------------------------------------

BASE = "/api/v1/saved-reports"


async def _create(client, user, name="R", **body):
    resp = await client.post(
        BASE,
        json={"name": name, "report_type": "cost", "config": {}, **body},
        headers=auth_headers(user),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _listed(client, user, scope=None):
    resp = await client.get(
        BASE, params={"filter": scope} if scope else {}, headers=auth_headers(user)
    )
    assert resp.status_code == 200
    return [r["name"] for r in resp.json()]


def _person(user):
    return {"id": str(user.id), "display_name": user.display_name, "email": user.email}


class TestReportTypeShape:
    @pytest.mark.parametrize(
        ("value", "valid"),
        [
            ("cost", True),
            ("data-quality", True),
            ("ext:acme:overview", True),
            ("ext:" + "a" * 40 + ":abcde", True),
            ("ext:" + "a" * 40 + ":abcdef", False),
            ("ext:acme", False),
            ("ext:Acme:overview", False),
            ("cost ", False),
            ("xext:acme:overview", False),
        ],
    )
    def test_built_in_or_namespaced_within_the_column(self, value, valid):
        assert _is_valid_report_type(value) is valid


class TestSerialize:
    def test_a_row_without_owner_shares_or_timestamps(self):
        report_id, owner_id = uuid.uuid4(), uuid.uuid4()
        row = SimpleNamespace(
            id=report_id,
            owner_id=owner_id,
            name="N",
            description="D",
            report_type="eol",
            config={"a": 1},
            thumbnail="T",
            visibility="public",
            shared_with_users=None,
            created_at=None,
            updated_at=None,
        )
        expected = {
            "id": str(report_id),
            "owner_id": str(owner_id),
            "owner_name": None,
            "name": "N",
            "description": "D",
            "report_type": "eol",
            "config": {"a": 1},
            "thumbnail": "T",
            "visibility": "public",
            "shared_with": [],
            "shared_with_users": [],
            "is_owner": False,
            "created_at": None,
            "updated_at": None,
        }
        assert _serialize(row, uuid.uuid4()) == expected
        row.owner = None
        assert _serialize(row, owner_id) == {**expected, "is_owner": True}
        row.owner = SimpleNamespace(display_name="Ann")
        row.created_at = datetime(2026, 1, 2, tzinfo=UTC)
        row.updated_at = datetime(2026, 3, 4, tzinfo=UTC)
        assert _serialize(row, owner_id) == {
            **expected,
            "is_owner": True,
            "owner_name": "Ann",
            "created_at": "2026-01-02T00:00:00+00:00",
            "updated_at": "2026-03-04T00:00:00+00:00",
        }


class TestPayload:
    async def test_the_whole_payload_with_owner_and_shares(self, client, db, reports_env):
        admin, member = reports_env["admin"], reports_env["member"]
        created = await _create(
            client,
            admin,
            name="Full",
            description="About",
            thumbnail="data:x",
            config={"k": [1]},
            visibility="shared",
            shared_with=["not-a-uuid", str(member.id)],
        )
        row = await _load_report(db, uuid.UUID(created["id"]))
        assert created == {
            "id": str(row.id),
            "owner_id": str(admin.id),
            "owner_name": admin.display_name,
            "name": "Full",
            "description": "About",
            "report_type": "cost",
            "config": {"k": [1]},
            "thumbnail": "data:x",
            "visibility": "shared",
            "shared_with": [str(member.id)],
            "shared_with_users": [_person(member)],
            "is_owner": True,
            "created_at": row.created_at.isoformat(),
            "updated_at": row.updated_at.isoformat(),
        }
        resp = await client.get(f"{BASE}/{created['id']}", headers=auth_headers(member))
        assert resp.status_code == 200
        assert resp.json() == {**created, "is_owner": False}

    async def test_load_report_picks_the_asked_row_and_answers_none_for_unknown(
        self, client, db, reports_env
    ):
        admin, member = reports_env["admin"], reports_env["member"]
        await _create(client, admin, name="One")
        two = await _create(client, member, name="Two")
        row = await _load_report(db, uuid.UUID(two["id"]))
        assert (row.name, row.owner.id) == ("Two", member.id)
        assert await _load_report(db, uuid.uuid4()) is None


class TestCreateRules:
    async def test_shares_only_apply_to_shared_visibility(self, client, reports_env):
        admin, member = reports_env["admin"], reports_env["member"]
        for visibility in ("private", "public"):
            created = await _create(
                client, admin, visibility=visibility, shared_with=[str(member.id)]
            )
            assert created["shared_with"] == []

    async def test_only_bad_ids_share_with_nobody(self, client, reports_env):
        created = await _create(
            client, reports_env["admin"], visibility="shared", shared_with=["nope"]
        )
        assert created["shared_with"] == []

    async def test_the_default_visibility_is_private(self, client, reports_env):
        assert (await _create(client, reports_env["admin"]))["visibility"] == "private"

    @pytest.mark.parametrize(
        ("body", "detail"),
        [
            ({"visibility": "everyone"}, "visibility must be private, public, or shared"),
            (
                {"report_type": "nope"},
                f"Invalid report_type. Must be one of: {', '.join(sorted(VALID_REPORT_TYPES))}, "
                "or an extension report type shaped "
                "'ext:{extension-key}:{report-id}'",
            ),
        ],
    )
    async def test_refusals(self, client, reports_env, body, detail):
        resp = await client.post(
            BASE,
            json={"name": "x", "report_type": "cost", "config": {}, **body},
            headers=auth_headers(reports_env["admin"]),
        )
        assert (resp.status_code, resp.json()["detail"]) == (400, detail)
        assert await _listed(client, reports_env["admin"]) == []


class TestListFilters:
    async def test_each_filter_and_newest_first(self, client, db, reports_env):
        admin, member = reports_env["admin"], reports_env["member"]
        rows = [
            (member, "mine", {}),
            (admin, "theirs-private", {}),
            (admin, "theirs-public", {"visibility": "public"}),
            (admin, "theirs-shared", {"visibility": "shared", "shared_with": [str(member.id)]}),
        ]
        for day, (owner, name, body) in enumerate(rows, start=1):
            created = await _create(client, owner, name=name, **body)
            await db.execute(
                update(SavedReport)
                .where(SavedReport.id == uuid.UUID(created["id"]))
                .values(updated_at=datetime(2026, 1, day, tzinfo=UTC))
            )
        db.expire_all()
        for user in (admin, member):
            await db.refresh(user)

        everything = ["theirs-shared", "theirs-public", "mine"]
        assert await _listed(client, member) == everything
        assert await _listed(client, member, "all") == everything
        assert await _listed(client, member, "my") == ["mine"]
        assert await _listed(client, member, "shared") == ["theirs-shared"]
        assert await _listed(client, member, "public") == ["theirs-public"]

        resp = await client.get(BASE, headers=auth_headers(member))
        assert [(r["owner_name"], r["is_owner"]) for r in resp.json()] == [
            (admin.display_name, False),
            (admin.display_name, False),
            (member.display_name, True),
        ]
        assert resp.json()[0]["shared_with_users"] == [_person(member)]

    async def test_an_unknown_filter_is_422(self, client, reports_env):
        resp = await client.get(
            BASE, params={"filter": "mine"}, headers=auth_headers(reports_env["admin"])
        )
        assert resp.status_code == 422


class TestAccessAndRefusals:
    async def test_public_is_readable_and_private_is_not(self, client, reports_env):
        admin, member = reports_env["admin"], reports_env["member"]
        public = await _create(client, admin, visibility="public")
        private = await _create(client, admin)
        ok = await client.get(f"{BASE}/{public['id']}", headers=auth_headers(member))
        assert ok.status_code == 200
        no = await client.get(f"{BASE}/{private['id']}", headers=auth_headers(member))
        assert (no.status_code, no.json()["detail"]) == (403, "Access denied")

    @pytest.mark.parametrize(
        ("method", "detail"),
        [
            ("patch", "Only the owner can update this report"),
            ("delete", "Only the owner can delete this report"),
        ],
    )
    async def test_owner_only_writes(self, client, reports_env, method, detail):
        admin, member = reports_env["admin"], reports_env["member"]
        public = await _create(client, admin, visibility="public")
        url = f"{BASE}/{public['id']}"
        kwargs = {"json": {"name": "x"}} if method == "patch" else {}
        no = await client.request(method, url, headers=auth_headers(member), **kwargs)
        assert (no.status_code, no.json()["detail"]) == (403, detail)
        missing = await client.request(
            method, f"{BASE}/{uuid.uuid4()}", headers=auth_headers(member), **kwargs
        )
        assert (missing.status_code, missing.json()["detail"]) == (404, "Saved report not found")
        assert (await client.get(url, headers=auth_headers(admin))).json()["name"] == "R"

    async def test_get_unknown_says_not_found(self, client, reports_env):
        resp = await client.get(
            f"{BASE}/{uuid.uuid4()}", headers=auth_headers(reports_env["admin"])
        )
        assert (resp.status_code, resp.json()["detail"]) == (404, "Saved report not found")

    async def test_delete_removes_only_that_report(self, client, reports_env):
        admin = reports_env["admin"]
        gone = await _create(client, admin, name="gone")
        await _create(client, admin, name="kept")
        resp = await client.delete(f"{BASE}/{gone['id']}", headers=auth_headers(admin))
        assert resp.status_code == 204
        assert await _listed(client, admin) == ["kept"]


class TestUpdateShares:
    async def _patch(self, client, user, report_id, body):
        resp = await client.patch(f"{BASE}/{report_id}", json=body, headers=auth_headers(user))
        assert resp.status_code == 200, resp.text
        return resp.json()

    async def test_unsent_fields_stay_and_shares_are_replaced(self, client, reports_env):
        admin, member, viewer = (reports_env[k] for k in ("admin", "member", "viewer"))
        made = await _create(
            client,
            admin,
            description="keep",
            visibility="shared",
            shared_with=[str(member.id)],
        )
        renamed = await self._patch(client, admin, made["id"], {"name": "New"})
        assert (renamed["name"], renamed["description"], renamed["visibility"]) == (
            "New",
            "keep",
            "shared",
        )
        assert renamed["shared_with"] == [str(member.id)]
        swapped = await self._patch(
            client, admin, made["id"], {"shared_with": ["bad", str(viewer.id)]}
        )
        assert swapped["shared_with"] == [str(viewer.id)]

    async def test_shares_are_cleared(self, client, reports_env):
        admin, shares = reports_env["admin"], [str(reports_env["member"].id)]
        for body in (
            {"shared_with": []},
            {"shared_with": ["bad"]},
            {"visibility": "private", "shared_with": shares},
        ):
            made = await _create(client, admin, visibility="shared", shared_with=shares)
            assert made["shared_with"] == shares
            patched = await self._patch(client, admin, made["id"], body)
            assert patched["shared_with"] == [], body
            assert await _listed(client, reports_env["member"], "shared") == [], body

    @pytest.mark.parametrize(("visibility", "status"), [("private", 403), ("public", 200)])
    async def test_leaving_shared_drops_the_shares(self, client, reports_env, visibility, status):
        admin, member = reports_env["admin"], reports_env["member"]
        made = await _create(client, admin, visibility="shared", shared_with=[str(member.id)])
        patched = await self._patch(client, admin, made["id"], {"visibility": visibility})
        assert patched["shared_with"] == []
        resp = await client.get(f"{BASE}/{made['id']}", headers=auth_headers(member))
        assert resp.status_code == status
        assert await _listed(client, member, "shared") == []
        assert await _listed(client, member, "all") == (["R"] if visibility == "public" else [])

    async def test_a_bad_visibility_is_400_and_changes_nothing(self, client, reports_env):
        admin = reports_env["admin"]
        made = await _create(client, admin)
        resp = await client.patch(
            f"{BASE}/{made['id']}",
            json={"visibility": "everyone", "name": "x"},
            headers=auth_headers(admin),
        )
        assert (resp.status_code, resp.json()["detail"]) == (
            400,
            "visibility must be private, public, or shared",
        )
        after = await client.get(f"{BASE}/{made['id']}", headers=auth_headers(admin))
        assert (after.json()["name"], after.json()["visibility"]) == ("R", "private")
