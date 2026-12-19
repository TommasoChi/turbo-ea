"""Version history of free-draw diagrams (discussion #1526): the three routes
under ``/diagrams/{id}/versions`` and the versions ``PATCH /diagrams/{id}``
records."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models.card import Card
from app.models.diagram import Diagram, diagram_cards
from app.models.diagram_version import DiagramVersion
from app.models.event import Event
from app.models.relation import Relation
from app.services.diagram_versions import MAX_DIAGRAM_VERSIONS
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_diagram,
    create_relation,
    create_relation_type,
    create_role,
    create_user,
)

PAGE_A = (
    '<mxfile><diagram id="p1" name="Page-1"><mxGraphModel><root><mxCell id="0"/>'
    '<mxCell id="a" value="first"/></root></mxGraphModel></diagram>'
    '<diagram id="p2" name="Page-2"><mxGraphModel><root><mxCell id="0"/>'
    '<mxCell id="b" value="second page"/></root></mxGraphModel></diagram></mxfile>'
)
PAGE_B = '<mxGraphModel><root><mxCell id="0"/><mxCell id="c" value="later"/></root></mxGraphModel>'


def _xml(n: int) -> str:
    cell = f'<mxCell id="v" value="save {n}"/>'
    return f'<mxGraphModel><root><mxCell id="0"/>{cell}</root></mxGraphModel>'


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="reader", label="Reader", permissions={"diagrams.view": True})
    admin = await create_user(db, email="admin@test.com", role="admin", display_name="Ada Admin")
    reader = await create_user(db, email="reader@test.com", role="reader")
    return {"admin": admin, "reader": reader}


async def _patch(client, user, diagram_id, **body):
    resp = await client.patch(
        f"/api/v1/diagrams/{diagram_id}", json=body, headers=auth_headers(user)
    )
    assert resp.status_code == 200, resp.text
    return resp


async def _versions(db, diagram_id) -> list[DiagramVersion]:
    rows = await db.execute(
        select(DiagramVersion)
        .where(DiagramVersion.diagram_id == diagram_id)
        .order_by(DiagramVersion.version_no)
    )
    return list(rows.scalars().all())


async def _list(client, user, diagram_id) -> list[dict]:
    resp = await client.get(f"/api/v1/diagrams/{diagram_id}/versions", headers=auth_headers(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


# ── what a save records ────────────────────────────────────────────────────────


class TestSavesRecordVersions:
    async def test_first_save_of_a_drawn_diagram_keeps_the_old_canvas_as_baseline(
        self, client, db, env
    ):
        admin = env["admin"]
        d = await create_diagram(db, data={"xml": PAGE_A, "thumbnail": "t0"})
        d.updated_at = datetime(2020, 5, 1, 12, 0, tzinfo=UTC)
        await db.flush()

        await _patch(client, admin, d.id, data={"xml": PAGE_B})

        rows = await _versions(db, d.id)
        assert [(r.version_no, r.kind) for r in rows] == [(1, "baseline"), (2, "save")]
        baseline, save = rows
        assert baseline.data == {"xml": PAGE_A, "thumbnail": "t0"}
        assert baseline.saved_by is None
        assert baseline.created_at == datetime(2020, 5, 1, 12, 0, tzinfo=UTC)
        assert (baseline.page_count, baseline.xml_chars) == (2, len(PAGE_A))
        assert save.data["xml"] == PAGE_B
        assert save.saved_by == admin.id
        assert (save.page_count, save.xml_chars) == (1, len(PAGE_B))
        assert save.restored_from is None

    async def test_first_save_of_an_empty_diagram_records_no_baseline(self, client, db, env):
        d = await create_diagram(db, data={})
        await _patch(client, env["admin"], d.id, data={"xml": PAGE_B})
        rows = await _versions(db, d.id)
        assert [(r.version_no, r.kind) for r in rows] == [(1, "save")]

    async def test_later_saves_add_one_version_each_and_no_second_baseline(self, client, db, env):
        d = await create_diagram(db, data={"xml": PAGE_A})
        await _patch(client, env["admin"], d.id, data={"xml": _xml(1)})
        await _patch(client, env["admin"], d.id, data={"xml": _xml(2)})
        rows = await _versions(db, d.id)
        assert [(r.version_no, r.kind) for r in rows] == [
            (1, "baseline"),
            (2, "save"),
            (3, "save"),
        ]

    async def test_a_view_only_change_is_kept_before_the_next_canvas_save(self, client, db, env):
        admin = env["admin"]
        d = await create_diagram(db, data={})
        await _patch(client, admin, d.id, data={"xml": PAGE_A})
        await _patch(client, admin, d.id, data={"xml": PAGE_A, "view": {"mode": "card_type"}})
        assert len(await _versions(db, d.id)) == 1  # a view change records nothing itself

        await _patch(client, admin, d.id, data={"xml": PAGE_B})
        rows = await _versions(db, d.id)
        assert [(r.version_no, r.kind) for r in rows] == [(1, "save"), (2, "baseline"), (3, "save")]
        assert rows[1].data["xml"] == PAGE_A
        assert rows[1].data["view"] == {"mode": "card_type"}
        assert rows[1].saved_by is None
        assert rows[2].data["xml"] == PAGE_B

    async def test_the_channel_is_recorded(self, client, db, env):
        d = await create_diagram(db, data={"xml": PAGE_A})
        d.updated_via = "web"
        await db.flush()
        resp = await client.patch(
            f"/api/v1/diagrams/{d.id}",
            json={"data": {"xml": PAGE_B}},
            headers={**auth_headers(env["admin"]), "X-Turbo-EA-Origin": "mcp"},
        )
        assert resp.status_code == 200
        baseline, saved = await _versions(db, d.id)
        assert saved.saved_via == "mcp"
        assert baseline.saved_via is None

        resp = await client.post(
            f"/api/v1/diagrams/{d.id}/versions/{baseline.id}/restore",
            headers={**auth_headers(env["admin"]), "X-Turbo-EA-Origin": "web"},
        )
        assert resp.status_code == 200
        history = await _list(client, env["admin"], d.id)
        assert [(v["kind"], v["saved_via"]) for v in history] == [
            ("restore", "web"),
            ("save", "mcp"),
            ("baseline", None),
        ]

    async def test_a_dry_run_records_nothing(self, client, db, env):
        d = await create_diagram(db, data={"xml": PAGE_A})
        diagram_id = d.id  # the dry run's rollback expires the instance
        resp = await _patch(client, env["admin"], diagram_id, data={"xml": PAGE_B}, dry_run=True)
        assert resp.json()["xml_changed"] is True
        assert await _versions(db, diagram_id) == []

    async def test_an_unchanged_xml_records_nothing(self, client, db, env):
        d = await create_diagram(db, data={"xml": PAGE_A})
        await _patch(client, env["admin"], d.id, data={"xml": PAGE_A, "view": {"x": 1}})
        assert await _versions(db, d.id) == []

    async def test_a_name_or_card_link_change_records_nothing(self, client, db, env):
        await create_card_type(db, key="Application", label="Application")
        card = await create_card(db, name="Billing")
        d = await create_diagram(db, data={"xml": PAGE_A})
        await _patch(client, env["admin"], d.id, name="Renamed", card_ids=[str(card.id)])
        assert await _versions(db, d.id) == []

    async def test_pruning_keeps_exactly_the_newest_twenty_and_numbers_keep_rising(
        self, client, db, env
    ):
        d = await create_diagram(db, data={})
        for n in range(1, MAX_DIAGRAM_VERSIONS + 3):
            await _patch(client, env["admin"], d.id, data={"xml": _xml(n)})
        rows = await _versions(db, d.id)
        assert len(rows) == MAX_DIAGRAM_VERSIONS
        assert [r.version_no for r in rows] == list(range(3, MAX_DIAGRAM_VERSIONS + 3))
        assert rows[-1].data["xml"] == _xml(MAX_DIAGRAM_VERSIONS + 2)

        await _patch(client, env["admin"], d.id, data={"xml": _xml(99)})
        rows = await _versions(db, d.id)
        assert len(rows) == MAX_DIAGRAM_VERSIONS
        assert (rows[0].version_no, rows[-1].version_no) == (4, MAX_DIAGRAM_VERSIONS + 3)

    async def test_deleting_the_diagram_removes_its_versions(self, client, db, env):
        d = await create_diagram(db, data={"xml": PAGE_A})
        await _patch(client, env["admin"], d.id, data={"xml": PAGE_B})
        assert len(await _versions(db, d.id)) == 2
        resp = await client.delete(f"/api/v1/diagrams/{d.id}", headers=auth_headers(env["admin"]))
        assert resp.status_code == 204
        db.expunge_all()
        assert await _versions(db, d.id) == []


# ── list and read ──────────────────────────────────────────────────────────────


class TestListAndRead:
    async def test_list_is_newest_first_without_data_or_email(self, client, db, env):
        admin = env["admin"]
        d = await create_diagram(db, data={"xml": PAGE_A})
        await _patch(client, admin, d.id, data={"xml": PAGE_B})

        body = await _list(client, admin, d.id)
        assert [v["version_no"] for v in body] == [2, 1]
        assert [v["is_current"] for v in body] == [True, False]
        newest, baseline = body
        assert set(newest) == {
            "id",
            "version_no",
            "kind",
            "restored_from",
            "created_at",
            "saved_by",
            "saved_via",
            "page_count",
            "xml_chars",
            "notation",
            "is_current",
        }
        assert newest["kind"] == "save"
        assert newest["saved_by"] == {"id": str(admin.id), "display_name": "Ada Admin"}
        assert newest["saved_via"] == "api"
        assert (newest["page_count"], newest["xml_chars"]) == (1, len(PAGE_B))
        assert baseline["kind"] == "baseline"
        assert baseline["saved_by"] is None
        assert baseline["page_count"] == 2
        assert "admin@test.com" not in str(body)
        assert "mxCell" not in str(body)

    async def test_nothing_is_current_once_a_view_only_change_drifted_the_canvas(
        self, client, db, env
    ):
        admin = env["admin"]
        d = await create_diagram(db, data={})
        await _patch(client, admin, d.id, data={"xml": PAGE_A})
        await _patch(client, admin, d.id, data={"xml": PAGE_A, "view": {"mode": "card_type"}})

        body = await _list(client, admin, d.id)
        assert [v["is_current"] for v in body] == [False]
        resp = await client.get(
            f"/api/v1/diagrams/{d.id}/versions/{body[0]['id']}", headers=auth_headers(admin)
        )
        assert resp.json()["is_current"] is False

    async def test_list_of_a_diagram_without_versions_is_empty(self, client, db, env):
        d = await create_diagram(db)
        assert await _list(client, env["admin"], d.id) == []

    async def test_read_returns_the_data_of_every_page(self, client, db, env):
        admin = env["admin"]
        d = await create_diagram(db, data={"xml": PAGE_A, "notation": "archimate"})
        await _patch(client, admin, d.id, data={"xml": PAGE_B})
        baseline = (await _versions(db, d.id))[0]

        resp = await client.get(
            f"/api/v1/diagrams/{d.id}/versions/{baseline.id}", headers=auth_headers(admin)
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["data"] == {"xml": PAGE_A, "notation": "archimate"}
        assert body["version_no"] == 1
        assert body["kind"] == "baseline"
        assert body["is_current"] is False
        assert body["saved_by"] is None
        assert body["page_count"] == 2

        newest = (await _versions(db, d.id))[1]
        resp = await client.get(
            f"/api/v1/diagrams/{d.id}/versions/{newest.id}", headers=auth_headers(admin)
        )
        body = resp.json()
        assert body["is_current"] is True
        assert body["saved_by"] == {"id": str(admin.id), "display_name": "Ada Admin"}
        assert "email" not in str(body["saved_by"])


# ── restore ────────────────────────────────────────────────────────────────────


class TestRestore:
    async def test_restore_puts_every_page_back_as_a_new_version(self, client, db, env):
        admin = env["admin"]
        await create_card_type(db, key="Application", label="Application")
        card = await create_card(db, name="Billing")
        first = PAGE_A.replace('id="a" value="first"', f'id="a" value="first" cardId="{card.id}"')
        d = await create_diagram(db, name="Target", data={"xml": first, "view": {"v": 1}})
        d.description = "kept"
        await db.flush()
        await _patch(client, admin, d.id, data={"xml": PAGE_B})
        assert (await db.get(Diagram, d.id)).data["card_refs"] == []
        baseline = (await _versions(db, d.id))[0]

        resp = await client.post(
            f"/api/v1/diagrams/{d.id}/versions/{baseline.id}/restore",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["version_no"] == 3
        assert body["id"] == str(d.id)
        assert body["name"] == "Target"
        assert body["card_ids"] == []

        stored = (
            await db.execute(
                select(Diagram).where(Diagram.id == d.id).execution_options(populate_existing=True)
            )
        ).scalar_one()
        assert stored.data["xml"] == first
        assert stored.data["view"] == {"v": 1}
        assert stored.data["card_refs"] == [str(card.id)]
        assert (stored.name, stored.description) == ("Target", "kept")

        rows = await _versions(db, d.id)
        assert [(r.version_no, r.kind, r.restored_from) for r in rows] == [
            (1, "baseline", None),
            (2, "save", None),
            (3, "restore", 1),
        ]
        assert rows[2].saved_by == admin.id
        assert rows[2].data["xml"] == first

        listed = await _list(client, admin, d.id)
        assert (listed[0]["kind"], listed[0]["restored_from"], listed[0]["is_current"]) == (
            "restore",
            1,
            True,
        )

    async def test_a_restore_can_be_undone_by_restoring_the_version_before_it(
        self, client, db, env
    ):
        admin = env["admin"]
        d = await create_diagram(db, data={})
        await _patch(client, admin, d.id, data={"xml": PAGE_A})
        await _patch(client, admin, d.id, data={"xml": PAGE_B})
        v1, v2 = await _versions(db, d.id)

        await client.post(
            f"/api/v1/diagrams/{d.id}/versions/{v1.id}/restore", headers=auth_headers(admin)
        )
        resp = await client.post(
            f"/api/v1/diagrams/{d.id}/versions/{v2.id}/restore", headers=auth_headers(admin)
        )
        assert resp.json()["version_no"] == 4
        stored = (
            await db.execute(
                select(Diagram).where(Diagram.id == d.id).execution_options(populate_existing=True)
            )
        ).scalar_one()
        assert stored.data["xml"] == PAGE_B
        rows = await _versions(db, d.id)
        assert [(r.kind, r.restored_from) for r in rows] == [
            ("save", None),
            ("save", None),
            ("restore", 1),
            ("restore", 2),
        ]

    async def test_restore_keeps_a_view_only_change_as_a_restorable_version(self, client, db, env):
        admin = env["admin"]
        d = await create_diagram(db, data={})
        await _patch(client, admin, d.id, data={"xml": PAGE_A})
        await _patch(client, admin, d.id, data={"xml": PAGE_B})
        await _patch(client, admin, d.id, data={"xml": PAGE_B, "view": {"mode": "card_type"}})
        v1 = (await _versions(db, d.id))[0]

        resp = await client.post(
            f"/api/v1/diagrams/{d.id}/versions/{v1.id}/restore", headers=auth_headers(admin)
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["version_no"] == 4
        rows = await _versions(db, d.id)
        assert [(r.version_no, r.kind, r.restored_from) for r in rows] == [
            (1, "save", None),
            (2, "save", None),
            (3, "baseline", None),
            (4, "restore", 1),
        ]
        kept = rows[2]
        assert kept.data["xml"] == PAGE_B
        assert kept.data["view"] == {"mode": "card_type"}
        listed = await _list(client, admin, d.id)
        assert [(v["version_no"], v["is_current"]) for v in listed][:2] == [(4, True), (3, False)]

        # ...and restoring it brings the changed view back.
        resp = await client.post(
            f"/api/v1/diagrams/{d.id}/versions/{kept.id}/restore", headers=auth_headers(admin)
        )
        assert resp.status_code == 200, resp.text
        stored = (
            await db.execute(
                select(Diagram).where(Diagram.id == d.id).execution_options(populate_existing=True)
            )
        ).scalar_one()
        assert stored.data["xml"] == PAGE_B
        assert stored.data["view"] == {"mode": "card_type"}
        assert [r.kind for r in await _versions(db, d.id)][-1] == "restore"
        assert len(await _versions(db, d.id)) == 5

    async def test_restore_publishes_the_version_number_and_never_the_xml(
        self, client, db, env, publish_commit_log
    ):
        admin = env["admin"]
        d = await create_diagram(db, name="Target", data={"xml": PAGE_A})
        await _patch(client, admin, d.id, data={"xml": PAGE_B})
        baseline = (await _versions(db, d.id))[0]
        publish_commit_log.clear()

        await client.post(
            f"/api/v1/diagrams/{d.id}/versions/{baseline.id}/restore",
            headers=auth_headers(admin),
        )
        assert publish_commit_log == [("publish", "diagram.updated", True), ("commit",)]
        events = (
            (
                await db.execute(
                    select(Event)
                    .where(Event.event_type == "diagram.updated")
                    .order_by(Event.created_at)
                )
            )
            .scalars()
            .all()
        )
        restored = [e for e in events if "restored_from_version" in e.data]
        assert len(restored) == 1
        event = restored[0]
        assert event.card_id is None
        assert event.user_id == admin.id
        assert event.data == {
            "id": str(d.id),
            "name": "Target",
            "changes": {},
            "added_card_ids": [],
            "removed_card_ids": [],
            "xml_changed": True,
            "xml_chars": {"old": len(PAGE_B), "new": len(PAGE_A)},
            "restored_from_version": 1,
        }
        assert "mxCell" not in str(event.data)


# ── permission and not-found ───────────────────────────────────────────────────


class TestGuards:
    async def _setup(self, client, db, env):
        d = await create_diagram(db, data={"xml": PAGE_A})
        await _patch(client, env["admin"], d.id, data={"xml": PAGE_B})
        v = (await _versions(db, d.id))[0]
        return d, v

    async def test_each_route_needs_diagrams_manage(self, client, db, env):
        d, v = await self._setup(client, db, env)
        reader = auth_headers(env["reader"])
        base = f"/api/v1/diagrams/{d.id}/versions"
        assert (await client.get(base, headers=reader)).status_code == 403
        assert (await client.get(f"{base}/{v.id}", headers=reader)).status_code == 403
        assert (await client.post(f"{base}/{v.id}/restore", headers=reader)).status_code == 403
        rows = await _versions(db, d.id)
        assert len(rows) == 2

    @pytest.mark.parametrize(
        "path",
        [
            "/api/v1/diagrams/{missing}/versions",
            "/api/v1/diagrams/not-a-uuid/versions",
            "/api/v1/diagrams/{missing}/versions/{v}",
            "/api/v1/diagrams/{d}/versions/{missing}",
            "/api/v1/diagrams/{d}/versions/not-a-uuid",
            "/api/v1/diagrams/not-a-uuid/versions/{v}",
            "/api/v1/diagrams/{other}/versions/{v}",
        ],
    )
    async def test_reads_answer_404(self, client, db, env, path):
        d, v = await self._setup(client, db, env)
        other = await create_diagram(db, name="Other")
        url = path.format(missing=uuid.uuid4(), d=d.id, v=v.id, other=other.id)
        resp = await client.get(url, headers=auth_headers(env["admin"]))
        assert resp.status_code == 404

    @pytest.mark.parametrize(
        "path",
        [
            "/api/v1/diagrams/{missing}/versions/{v}/restore",
            "/api/v1/diagrams/{d}/versions/{missing}/restore",
            "/api/v1/diagrams/{d}/versions/not-a-uuid/restore",
            "/api/v1/diagrams/not-a-uuid/versions/{v}/restore",
            "/api/v1/diagrams/{other}/versions/{v}/restore",
        ],
    )
    async def test_restore_answers_404_and_changes_nothing(self, client, db, env, path):
        d, v = await self._setup(client, db, env)
        other = await create_diagram(db, name="Other", data={"xml": PAGE_B})
        url = path.format(missing=uuid.uuid4(), d=d.id, v=v.id, other=other.id)
        resp = await client.post(url, headers=auth_headers(env["admin"]))
        assert resp.status_code == 404
        assert len(await _versions(db, d.id)) == 2
        assert await _versions(db, other.id) == []
        assert (await db.get(Diagram, other.id)).data["xml"] == PAGE_B


class TestNotFoundDetail:
    """Each 404 says which id was not found, on every route that takes it."""

    @pytest.mark.parametrize(
        ("method", "path", "detail"),
        [
            # list
            ("get", "/api/v1/diagrams/not-a-uuid/versions", "Diagram not found"),
            ("get", "/api/v1/diagrams/{missing}/versions", "Diagram not found"),
            # read
            ("get", "/api/v1/diagrams/not-a-uuid/versions/{v}", "Diagram not found"),
            ("get", "/api/v1/diagrams/{missing}/versions/{v}", "Diagram not found"),
            ("get", "/api/v1/diagrams/{d}/versions/not-a-uuid", "Version not found"),
            ("get", "/api/v1/diagrams/{d}/versions/{missing}", "Version not found"),
            ("get", "/api/v1/diagrams/{other}/versions/{v}", "Version not found"),
            # restore
            ("post", "/api/v1/diagrams/not-a-uuid/versions/{v}/restore", "Diagram not found"),
            ("post", "/api/v1/diagrams/{missing}/versions/{v}/restore", "Diagram not found"),
            ("post", "/api/v1/diagrams/{d}/versions/not-a-uuid/restore", "Version not found"),
            ("post", "/api/v1/diagrams/{d}/versions/{missing}/restore", "Version not found"),
            ("post", "/api/v1/diagrams/{other}/versions/{v}/restore", "Version not found"),
        ],
    )
    async def test_detail_names_what_was_not_found(self, client, db, env, method, path, detail):
        d = await create_diagram(db, data={"xml": PAGE_A})
        await _patch(client, env["admin"], d.id, data={"xml": PAGE_B})
        v = (await _versions(db, d.id))[0]
        other = await create_diagram(db, name="Other", data={"xml": PAGE_B})
        url = path.format(missing=uuid.uuid4(), d=d.id, v=v.id, other=other.id)
        resp = await getattr(client, method)(url, headers=auth_headers(env["admin"]))
        assert resp.status_code == 404
        assert resp.json() == {"detail": detail}


async def test_restore_twenty(client, db, env):
    await create_card_type(db, key="Application", label="Application")
    await create_relation_type(db, target_type_key="Application")
    shown = await create_card(db, name="On canvas")
    linked = await create_card(db, name="Explicit link")
    await create_relation(db, source_id=shown.id, target_id=linked.id)
    first = PAGE_A.replace('id="b"', f'id="b" cardId="{shown.id}"')
    initial = {"xml": first, "notation": "archimate", "labels": ["X"], "thumbnail": "t"}
    d = await create_diagram(db, data=initial, card_ids=[linked.id])
    d.is_published = True
    d.public_slug = "kept"
    d.access_mode = "sso"
    d.allowed_email_domains = ["example.test"]
    await db.flush()
    admin = env["admin"]
    for n in range(2, 21):
        await _patch(client, admin, d.id, data={"xml": _xml(n), "notation": "standard"})
    history = await _list(client, admin, d.id)
    assert [v["version_no"] for v in history] == list(range(20, 0, -1))
    links = select(diagram_cards.c.card_id).where(diagram_cards.c.diagram_id == d.id)
    original_links = set(await db.scalars(links))
    assert original_links == {linked.id}

    async def inventory():
        return [
            list((await db.execute(select(model.__table__).order_by(model.id))).all())
            for model in (Card, Relation)
        ]

    before = await inventory()
    response = await client.post(
        f"/api/v1/diagrams/{d.id}/versions/{history[-1]['id']}/restore",
        headers=auth_headers(admin),
    )
    assert response.status_code == 200, response.text
    assert response.json()["card_ids"] == [str(linked.id)]
    rows = await _versions(db, d.id)
    assert [r.version_no for r in rows] == list(range(2, 22))
    assert (rows[-1].kind, rows[-1].restored_from) == ("restore", 1)
    await db.refresh(d)
    assert d.data == rows[-1].data == {**initial, "card_refs": [str(shown.id)]}
    assert d.is_published and d.public_slug == "kept" and d.access_mode == "sso"
    assert d.allowed_email_domains == ["example.test"]
    assert set(await db.scalars(links)) == original_links
    assert await inventory() == before


@pytest.mark.parametrize("kind", ["archimate", "boRelationship", "future"])
async def test_history_rejects_non_drawio_even_with_existing_revisions(client, db, env, kind):
    d = await create_diagram(db, data={})
    admin = env["admin"]
    await _patch(client, admin, d.id, data={"xml": PAGE_A})
    v = (await _list(client, admin, d.id))[0]
    d.kind = kind
    d.archimate_version = "3.2" if kind == "archimate" else None
    await db.flush()
    url = f"/api/v1/diagrams/{d.id}/versions"
    headers = auth_headers(admin)
    assert (await client.get(url, headers=headers)).status_code == 404
    assert (await client.get(f"{url}/{v['id']}", headers=headers)).status_code == 404
    assert (await client.post(f"{url}/{v['id']}/restore", headers=headers)).status_code == 404
    assert len(await _versions(db, d.id)) == 1


async def test_identical_xml_restore_keeps_previous_notation(client, db, env):
    d = await create_diagram(db, data={})
    admin = env["admin"]
    await _patch(client, admin, d.id, data={"xml": PAGE_A, "notation": "archimate"})
    await _patch(client, admin, d.id, data={"xml": PAGE_A, "notation": "standard"})
    (v,) = await _list(client, admin, d.id)
    assert not v["is_current"]
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    d.updated_at = stamp
    await db.flush()
    response = await client.post(
        f"/api/v1/diagrams/{d.id}/versions/{v['id']}/restore",
        headers=auth_headers(admin),
    )
    assert response.status_code == 200, response.text
    previous, baseline, restored = await _versions(db, d.id)
    assert (baseline.kind, baseline.saved_by, baseline.created_at) == ("baseline", None, stamp)
    assert baseline.data["notation"] == "standard"
    assert restored.data == previous.data and restored.data["notation"] == "archimate"
    assert (restored.kind, restored.restored_from) == ("restore", 1)


async def test_interrupted_restore_rolls_back_canvas_and_history(client, db, env, monkeypatch):
    from app.services.event_bus import event_bus

    d = await create_diagram(db, data={"xml": PAGE_A})
    admin = env["admin"]
    await _patch(client, admin, d.id, data={"xml": PAGE_B})
    diagram_id, before = d.id, d.data
    rows = await _list(client, admin, diagram_id)

    async def interrupt(*_args, **_kwargs):
        raise RuntimeError("interrupted restore")

    monkeypatch.setattr(event_bus, "publish", interrupt)
    with pytest.raises(RuntimeError, match="interrupted restore"):
        await client.post(
            f"/api/v1/diagrams/{diagram_id}/versions/{rows[-1]['id']}/restore",
            headers=auth_headers(admin),
        )
    # The test app shares a session across requests. Simulate request teardown.
    await db.rollback()
    await db.refresh(admin)
    await db.refresh(d)
    assert d.data == before
    assert await _list(client, admin, diagram_id) == rows


async def test_restore_keeps_but_does_not_disclose_hidden_links(client, db, env):
    await create_role(db, key="designer", label="Designer", permissions={"diagrams.manage": True})
    designer = await create_user(db, role="designer")
    await create_card_type(db, role_permissions={"designer": {"inventory.view": False}})
    hidden = await create_card(db)
    d = await create_diagram(db, data={"xml": PAGE_A}, card_ids=[hidden.id])
    await _patch(client, env["admin"], d.id, data={"xml": PAGE_B})
    v = (await _versions(db, d.id))[0]
    response = await client.post(
        f"/api/v1/diagrams/{d.id}/versions/{v.id}/restore",
        headers=auth_headers(designer),
    )
    assert response.status_code == 200, response.text
    assert response.json()["card_ids"] == []
    assert (
        await db.scalar(select(diagram_cards.c.card_id).where(diagram_cards.c.diagram_id == d.id))
        == hidden.id
    )


async def test_studio_xml_save_creates_no_drawio_version(client, db, env):
    from app.models.app_settings import AppSettings
    from app.models.archimate_viewpoint import ArchimateViewpoint

    db.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
    db.add(ArchimateViewpoint(key="organization", name="Organization", layer="business"))
    await db.flush()
    xml = '<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" identifier="m"/>'
    data = {"format": "archimate-exchange-3.1", "xml": xml}
    admin = env["admin"]
    response = await client.post(
        "/api/v1/diagrams",
        json={"name": "Native", "kind": "archimate", "viewpoint_key": "organization", "data": data},
        headers=auth_headers(admin),
    )
    assert response.status_code == 201, response.text
    identifier = uuid.UUID(response.json()["id"])
    await _patch(client, admin, identifier, data={**data, "xml": xml.replace('"m"', '"n"')})
    assert await _versions(db, identifier) == []


async def test_save_uses_the_locked_outgoing_canvas_even_if_already_loaded(client, db, env):
    from sqlalchemy import update

    d = await create_diagram(db, data={"xml": PAGE_A})
    when = datetime(2026, 1, 1, tzinfo=UTC)
    latest = {"xml": PAGE_B, "notation": "archimate"}
    await db.execute(
        update(Diagram)
        .where(Diagram.id == d.id)
        .values(data=latest, updated_at=when)
        .execution_options(synchronize_session=False)
    )
    assert d.data["xml"] == PAGE_A
    await _patch(client, env["admin"], d.id, data={"xml": PAGE_A})
    baseline, current = await _versions(db, d.id)
    assert baseline.data == latest and baseline.created_at == when
    assert current.data["xml"] == PAGE_A


async def test_public_viewer_cannot_read_or_restore_versions(client, db, env):
    d = await create_diagram(db, data={"xml": PAGE_A})
    d.is_published = True
    d.public_slug = "public-test"
    await db.flush()
    await _patch(client, env["admin"], d.id, data={"xml": PAGE_B})
    v = (await _versions(db, d.id))[0]
    base = f"/api/v1/diagrams/{d.id}/versions"
    assert (await client.get(base)).status_code == 401
    assert (await client.get(f"{base}/{v.id}")).status_code == 401
    assert (await client.post(f"{base}/{v.id}/restore")).status_code == 401
    assert len(await _versions(db, d.id)) == 2


@pytest.mark.parametrize(
    ("legacy", "expected"),
    [
        ({}, "standard"),
        ({"notation": "unknown"}, "standard"),
        ({"notation": "standard"}, "standard"),
        ({"notation": "archimate"}, "archimate"),
    ],
)
async def test_history_notation_comes_from_each_revision(client, db, env, legacy, expected):
    admin = env["admin"]
    original = {"xml": PAGE_A, **legacy}
    d = await create_diagram(db, data=original)
    current = "archimate" if expected == "standard" else "standard"
    await _patch(client, admin, d.id, data={"xml": PAGE_B, "notation": current})
    newest, baseline = await _list(client, admin, d.id)
    assert [newest["notation"], baseline["notation"]] == [current, expected]
    detail = await client.get(
        f"/api/v1/diagrams/{d.id}/versions/{baseline['id']}", headers=auth_headers(admin)
    )
    assert detail.status_code == 200
    assert detail.json() == {**baseline, "data": original}


@pytest.mark.parametrize("action", ["preview", "restore"])
@pytest.mark.parametrize("source", ["xml", "single_quote", "later_page", "card_refs", "opaque"])
async def test_restricted_revision_rejects_protected_inventory_content(
    client, db, env, action, source
):
    await create_role(db, key="designer", permissions={"diagrams.manage": True})
    designer = await create_user(db, role="designer")
    card_type = await create_card_type(db)
    card = await create_card(db)
    if source == "single_quote":
        xml = f"<mxGraphModel><object cardId = '{card.id}'/></mxGraphModel>"
    elif source == "later_page":
        xml = (
            "<mxfile><diagram><mxGraphModel/></diagram><diagram><mxGraphModel>"
            f'<object cardId="{card.id}"/></mxGraphModel></diagram></mxfile>'
        )
    elif source == "opaque":
        xml = "<mxfile><diagram><![CDATA[encoded-private-canvas]]></diagram></mxfile>"
    else:
        xml = (
            f'<mxGraphModel><object cardId="{card.id}"/></mxGraphModel>'
            if source == "xml"
            else PAGE_A
        )
    initial = {"xml": xml, "card_refs": [str(card.id)] if source == "card_refs" else []}
    diagram = await create_diagram(db, data=initial)
    await _patch(client, env["admin"], diagram.id, data={"xml": PAGE_B})
    revision = (await _versions(db, diagram.id))[0]
    card_type.role_permissions = {"designer": {"inventory.view": False}}
    await db.flush()
    from app.services.permission_service import PermissionService

    PermissionService.invalidate_type_permission_cache()
    before = dict(diagram.data)
    count = len(await _versions(db, diagram.id))
    url = f"/api/v1/diagrams/{diagram.id}/versions/{revision.id}"
    response = await (
        client.get(url, headers=auth_headers(designer))
        if action == "preview"
        else client.post(url + "/restore", headers=auth_headers(designer))
    )
    assert response.status_code == 404, response.text
    assert str(card.id) not in response.text
    await db.refresh(diagram)
    assert diagram.data == before
    assert len(await _versions(db, diagram.id)) == count


@pytest.mark.parametrize("action", ["preview", "restore"])
@pytest.mark.parametrize("source", ["deleted", "pending", "visible", "unrestricted_opaque"])
async def test_revision_guard_preserves_readable_deleted_and_draft_content(
    client, db, env, action, source
):
    await create_role(db, key="designer", permissions={"diagrams.manage": True})
    designer = await create_user(db, role="designer")
    await create_card_type(db, role_permissions={"designer": {"inventory.view": True}})
    await create_card_type(
        db, key="Private", role_permissions={"designer": {"inventory.view": False}}
    )
    card = await create_card(db)
    ref = (
        str(uuid.uuid4())
        if source == "deleted"
        else "pending-local"
        if source == "pending"
        else str(card.id)
    )
    xml = f'<mxGraphModel><object cardId="{ref}"/></mxGraphModel>'
    if source == "unrestricted_opaque":
        xml = "<mxfile><diagram>opaque-private-canvas</diagram></mxfile>"
    diagram = await create_diagram(db, data={"xml": xml})
    await _patch(client, env["admin"], diagram.id, data={"xml": PAGE_B})
    revision = (await _versions(db, diagram.id))[0]
    caller = env["admin"] if source == "unrestricted_opaque" else designer
    url = f"/api/v1/diagrams/{diagram.id}/versions/{revision.id}"
    response = await (
        client.get(url, headers=auth_headers(caller))
        if action == "preview"
        else client.post(url + "/restore", headers=auth_headers(caller))
    )
    assert response.status_code == 200, response.text
    if action == "preview":
        assert response.json()["data"]["xml"] == xml
    else:
        await db.refresh(diagram)
        assert diagram.data["xml"] == xml


@pytest.mark.parametrize("action", ["preview", "restore"])
@pytest.mark.parametrize("change", ["revoke", "replace", "delete", "revoke_permission"])
async def test_revision_rechecks_scope_and_stored_data_after_unlocked_parse(
    client, db, env, monkeypatch, action, change
):
    from sqlalchemy import delete, update

    from app.services import diagram_version_access
    from app.services.permission_service import PermissionService

    role = await create_role(db, key="designer", permissions={"diagrams.manage": True})
    designer = await create_user(db, role="designer")
    card_type = await create_card_type(db, role_permissions={"designer": {"inventory.view": True}})
    await create_card_type(
        db, key="Private", role_permissions={"designer": {"inventory.view": False}}
    )
    card = await create_card(db)
    xml = f'<mxGraphModel><object cardId="{card.id}"/></mxGraphModel>'
    diagram = await create_diagram(db, data={"xml": xml})
    await _patch(client, env["admin"], diagram.id, data={"xml": PAGE_B})
    revision = (await _versions(db, diagram.id))[0]
    parse = diagram_version_access.run_in_threadpool

    async def change_after_parse(function, data):
        assert not db.in_transaction()
        result = await parse(function, data)
        if change == "revoke_permission":
            role.permissions = {"diagrams.manage": False}
            await db.flush()
        elif change == "revoke":
            card_type.role_permissions = {"designer": {"inventory.view": False}}
            await db.flush()
            PermissionService.invalidate_type_permission_cache()
        elif change == "replace":
            await db.execute(
                update(DiagramVersion)
                .where(DiagramVersion.id == revision.id)
                .values(data={"xml": PAGE_B})
                .execution_options(synchronize_session=False)
            )
        else:
            await db.execute(
                delete(DiagramVersion)
                .where(DiagramVersion.id == revision.id)
                .execution_options(synchronize_session=False)
            )
        return result

    monkeypatch.setattr(diagram_version_access, "run_in_threadpool", change_after_parse)
    url = f"/api/v1/diagrams/{diagram.id}/versions/{revision.id}"
    response = await (
        client.get(url, headers=auth_headers(designer))
        if action == "preview"
        else client.post(url + "/restore", headers=auth_headers(designer))
    )
    assert response.status_code == (403 if change == "revoke_permission" else 404), response.text
    await db.refresh(diagram)
    assert diagram.data["xml"] == PAGE_B


def test_revision_parser_rejects_all_uninspectable_public_page_forms():
    from app.services.diagram_version_access import revision_card_refs
    from tests.api.test_diagrams_publish import OPAQUE_XML

    for xml in OPAQUE_XML:
        with pytest.raises(ValueError, match="Uninspectable revision"):
            revision_card_refs({"xml": xml})


@pytest.mark.parametrize("action", ["preview", "restore"])
async def test_revision_permission_is_fresh_before_any_resource_lookup(client, db, env, action):
    from app.services.permission_service import PermissionService

    role = await create_role(db, key="designer", permissions={"diagrams.manage": True})
    designer = await create_user(db, role="designer")
    assert await PermissionService.has_app_permission(db, designer, "diagrams.manage")
    role.permissions = {"diagrams.manage": False}
    await db.flush()
    url = f"/api/v1/diagrams/{uuid.uuid4()}/versions/{uuid.uuid4()}"
    response = await (
        client.get(url, headers=auth_headers(designer))
        if action == "preview"
        else client.post(url + "/restore", headers=auth_headers(designer))
    )
    assert response.status_code == 403, response.text


@pytest.mark.parametrize("restricted", [False, True])
@pytest.mark.parametrize("change", ["scope", "permission"])
async def test_restore_revalidates_after_waiting_for_diagram_lock(
    client, db, env, monkeypatch, restricted, change
):
    from app.services import diagram_version_access

    role = await create_role(
        db, key="designer", permissions={"diagrams.manage": True, "inventory.view": True}
    )
    designer = await create_user(db, role="designer")
    card_type = await create_card_type(db)
    if restricted:
        await create_card_type(
            db, key="Private", role_permissions={"designer": {"inventory.view": False}}
        )
    card = await create_card(db)
    diagram = await create_diagram(
        db, data={"xml": f'<mxGraphModel><object cardId="{card.id}"/></mxGraphModel>'}
    )
    await _patch(client, env["admin"], diagram.id, data={"xml": PAGE_B})
    revision = (await _versions(db, diagram.id))[0]
    get = diagram_version_access.versions.get_drawio
    changed = False

    async def revoke_on_lock(session, ident, *, for_write=False):
        nonlocal changed
        result = await get(session, ident, for_write=for_write)
        if for_write and not changed:
            changed = True
            if change == "scope":
                card_type.role_permissions = {"designer": {"inventory.view": False}}
            else:
                role.permissions = {"diagrams.manage": False, "inventory.view": True}
            await session.flush()
        return result

    monkeypatch.setattr(diagram_version_access.versions, "get_drawio", revoke_on_lock)
    response = await client.post(
        f"/api/v1/diagrams/{diagram.id}/versions/{revision.id}/restore",
        headers=auth_headers(designer),
    )
    assert changed
    assert response.status_code == (404 if change == "scope" else 403), response.text
    await db.refresh(diagram)
    assert diagram.data["xml"] == PAGE_B


@pytest.mark.parametrize("revocation", ["permission", "account", "new_link", "existing_link"])
async def test_drawio_save_reauthorizes_after_lock(client, db, env, monkeypatch, revocation):
    from app.api.v1 import diagrams
    from app.services.card_read_scope import CardReadScope

    role = await create_role(
        db, key="designer", permissions={"diagrams.manage": True, "inventory.view": True}
    )
    designer = await create_user(db, role="designer")
    card_type = await create_card_type(db)
    card = await create_card(db)
    diagram = await create_diagram(
        db, data={"xml": PAGE_A}, card_ids=[card.id] if revocation == "existing_link" else []
    )
    await CardReadScope.load(db, designer)
    get = diagrams._drawio_or_404
    locked = False

    async def revoke(session, ident, *, for_write=False):
        nonlocal locked
        result = await get(session, ident, for_write=for_write)
        if for_write:
            locked = True
            if revocation == "permission":
                role.permissions = {"diagrams.manage": False, "inventory.view": True}
            elif revocation == "account":
                designer.is_active = False
            else:
                card_type.role_permissions = {"designer": {"inventory.view": False}}
            await session.flush()
        return result

    monkeypatch.setattr(diagrams, "_drawio_or_404", revoke)
    body = {"data": {"xml": PAGE_B}, "name": "Replacement"}
    if revocation == "new_link":
        body["card_ids"] = [str(card.id)]
    response = await client.patch(
        f"/api/v1/diagrams/{diagram.id}", json=body, headers=auth_headers(designer)
    )
    assert locked
    if revocation == "existing_link":
        assert response.status_code == 200, response.text
        assert response.json()["card_ids"] == []
        assert (
            await db.scalar(
                select(diagram_cards.c.card_id).where(diagram_cards.c.diagram_id == diagram.id)
            )
            == card.id
        )
    else:
        assert response.status_code == (
            404 if revocation == "new_link" else 403 if revocation == "permission" else 401
        ), response.text
        await db.refresh(diagram)
        assert diagram.data["xml"] == PAGE_A
        assert diagram.name == "Test Diagram"
        assert await _versions(db, diagram.id) == []
        assert not await db.scalar(
            select(diagram_cards.c.card_id).where(diagram_cards.c.diagram_id == diagram.id)
        )
