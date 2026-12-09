"""Card read scope on the attachment / document WRITE endpoints.

Hidden cards and their attachments do not exist for the caller, even with
``card.manage_documents`` but no ``card.view``. Attachment mutations return
the same 404 body as a missing attachment; readable cards without write
permission still return 403.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.api import deps
from app.api.v1 import file_attachments
from app.core.permissions import VIEWER_PERMISSIONS
from app.models.card_type import CardType
from app.models.document import Document
from app.models.event import Event
from app.models.file_attachment import FileAttachment
from app.models.stakeholder import Stakeholder
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)

PDF = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\ncontent\n"
PDF2 = b"%PDF-1.4\n%second\n"


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="viewer", label="Viewer", permissions=VIEWER_PERMISSIONS)
    admin = await create_user(db, email="admin@test.com", role="admin")
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    await create_card_type(db, key="Application", label="Application")
    card = await create_card(db, card_type="Application", name="Card", user_id=admin.id)
    att = FileAttachment(
        card_id=card.id,
        name="a.pdf",
        mime_type="application/pdf",
        size=len(PDF),
        data=PDF,
        category="spec",
        created_by=admin.id,
    )
    doc = Document(card_id=card.id, name="Doc", url="https://example.com", type="link")
    db.add_all([att, doc])
    await db.flush()
    return {"admin": admin, "viewer": viewer, "card": card, "att": att, "doc": doc}


async def _hide_type(db, role="viewer"):
    ct = (await db.execute(select(CardType).where(CardType.key == "Application"))).scalar_one()
    ct.role_permissions = {role: {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()


async def _steward(db, env, *, can_view=False):
    perms = {"card.manage_documents": True}
    if can_view:
        perms["card.view"] = True
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="steward", permissions=perms
    )
    db.add(Stakeholder(card_id=env["card"].id, user_id=env["viewer"].id, role="steward"))
    await db.flush()
    PermissionService.invalidate_srd_cache()


async def _event_count(db):
    return (await db.execute(select(func.count()).select_from(Event))).scalar_one()


def _replace(client, user, att_id):
    return client.put(
        f"/api/v1/file-attachments/{att_id}/content",
        files={"file": ("b.pdf", PDF2, "application/octet-stream")},
        headers=auth_headers(user),
    )


def _upload(client, user, card_id):
    return client.post(
        f"/api/v1/cards/{card_id}/file-attachments",
        files={"file": ("b.pdf", PDF2, "application/octet-stream")},
        headers=auth_headers(user),
    )


def _patch_att(client, user, att_id):
    return client.patch(
        f"/api/v1/file-attachments/{att_id}",
        json={"name": "renamed.pdf"},
        headers=auth_headers(user),
    )


def _delete_att(client, user, att_id):
    return client.delete(f"/api/v1/file-attachments/{att_id}", headers=auth_headers(user))


def _create_doc(client, user, card_id):
    return client.post(
        f"/api/v1/cards/{card_id}/documents",
        json={"name": "New", "url": "https://example.org"},
        headers=auth_headers(user),
    )


def _patch_doc(client, user, doc_id):
    return client.patch(
        f"/api/v1/documents/{doc_id}", json={"name": "Changed"}, headers=auth_headers(user)
    )


def _delete_doc(client, user, doc_id):
    return client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers(user))


def _assert_hidden(resp, *, detail="Card not found"):
    assert resp.status_code == 404
    assert resp.json() == {"detail": detail}


_CARD, _ATT, _DOC = "card", "att", "doc"
_WRITES = {
    _upload: (_CARD, "Card not found"),
    _create_doc: (_CARD, "Card not found"),
    _replace: (_ATT, "File attachment not found"),
    _patch_att: (_ATT, "File attachment not found"),
    _delete_att: (_ATT, "File attachment not found"),
    _patch_doc: (_DOC, "Document not found"),
    _delete_doc: (_DOC, "Document not found"),
}


class TestHiddenCardAttachments:
    async def test_replace_is_404(self, client, db, env):
        await _hide_type(db)
        await _steward(db, env)
        before = await _event_count(db)
        _assert_hidden(
            await _replace(client, env["viewer"], env["att"].id), detail="File attachment not found"
        )
        await db.refresh(env["att"])
        assert env["att"].name == "a.pdf" and env["att"].data == PDF
        assert await _event_count(db) == before

    async def test_patch_is_404(self, client, db, env):
        await _hide_type(db)
        await _steward(db, env)
        before = await _event_count(db)
        _assert_hidden(
            await _patch_att(client, env["viewer"], env["att"].id),
            detail="File attachment not found",
        )
        await db.refresh(env["att"])
        assert env["att"].name == "a.pdf"
        assert await _event_count(db) == before

    async def test_delete_is_404(self, client, db, env):
        await _hide_type(db)
        await _steward(db, env)
        before = await _event_count(db)
        _assert_hidden(
            await _delete_att(client, env["viewer"], env["att"].id),
            detail="File attachment not found",
        )
        assert await db.get(FileAttachment, env["att"].id) is not None
        assert await _event_count(db) == before

    @pytest.mark.parametrize(
        "write",
        [_upload, _replace, _patch_att, _delete_att, _create_doc, _patch_doc, _delete_doc],
    )
    @pytest.mark.parametrize("global_manage", [False, True])
    async def test_hidden_and_missing_are_indistinguishable(
        self, client, db, env, write, global_manage
    ):
        user = env["viewer"]
        if global_manage:
            await create_role(db, key="file_manager", permissions={"documents.manage": True})
            user = await create_user(db, email="manager@test.com", role="file_manager")
        await _hide_type(db, role=user.role)
        before = await _event_count(db)
        target_key, detail = _WRITES[write]
        hidden = await write(client, user, env[target_key].id)
        missing = await write(client, user, uuid.uuid4())
        _assert_hidden(hidden, detail=detail)
        _assert_hidden(missing, detail=detail)
        assert hidden.content == missing.content
        await db.refresh(env["att"])
        assert env["att"].name == "a.pdf"
        assert env["att"].data == PDF
        assert env["att"].category == "spec"
        assert (
            await db.execute(select(func.count()).select_from(FileAttachment))
        ).scalar_one() == 1
        await db.refresh(env["doc"])
        assert env["doc"].name == "Doc"
        assert (await db.execute(select(func.count()).select_from(Document))).scalar_one() == 1
        assert await _event_count(db) == before

    async def test_steward_upload_is_404(self, client, db, env):
        await _hide_type(db)
        await _steward(db, env)
        before = await _event_count(db)
        _assert_hidden(await _upload(client, env["viewer"], env["card"].id))
        assert (
            await db.execute(select(func.count()).select_from(FileAttachment))
        ).scalar_one() == 1
        assert await _event_count(db) == before


@pytest.mark.parametrize(
    "write", [_upload, _replace, _patch_att, _delete_att, _create_doc, _patch_doc, _delete_doc]
)
async def test_readable_card_without_manage_remains_403(client, db, env, write):
    before = await _event_count(db)
    response = await write(client, env["viewer"], env[_WRITES[write][0]].id)
    assert response.status_code == 403
    assert response.json() == {"detail": "Not enough permissions"}
    await db.refresh(env["att"])
    assert env["att"].name == "a.pdf" and env["att"].data == PDF
    assert (await db.execute(select(func.count()).select_from(FileAttachment))).scalar_one() == 1
    await db.refresh(env["doc"])
    assert env["doc"].name == "Doc"
    assert (await db.execute(select(func.count()).select_from(Document))).scalar_one() == 1
    assert await _event_count(db) == before


async def test_manage_preserves_scope_errors_other_than_not_found(db, env, monkeypatch):
    failure = HTTPException(503, "Read scope unavailable")

    async def unavailable(*args, **kwargs):
        raise failure

    monkeypatch.setattr(deps, "require_card_readable", unavailable)
    with pytest.raises(HTTPException) as caught:
        await file_attachments._load_for_manage(db, env["admin"], str(env["att"].id))
    assert caught.value is failure


@pytest.mark.parametrize("without_inventory_view", [False, True])
async def test_hidden_download_is_indistinguishable_from_missing(
    client, db, env, without_inventory_view
):
    user = env["viewer"]
    if without_inventory_view:
        await create_role(db, key="file_manager", permissions={"documents.view": True})
        user = await create_user(db, email="manager@test.com", role="file_manager")
    await _hide_type(db, role=user.role)

    def download(att_id):
        return client.get(f"/api/v1/file-attachments/{att_id}/download", headers=auth_headers(user))

    hidden = await download(env["att"].id)
    missing = await download(uuid.uuid4())
    _assert_hidden(hidden, detail="File attachment not found")
    _assert_hidden(missing, detail="File attachment not found")
    assert hidden.content == missing.content


class TestReadableStewardAttachments:
    async def test_replace_patch_delete_work(self, client, db, env):
        await _hide_type(db)
        await _steward(db, env, can_view=True)
        v = env["viewer"]
        assert (await _replace(client, v, env["att"].id)).status_code == 200
        assert (await _patch_att(client, v, env["att"].id)).status_code == 200
        assert (await _delete_att(client, v, env["att"].id)).status_code == 204


class TestAdminAttachments:
    async def test_admin_replace_patch_delete_work(self, client, db, env):
        await _hide_type(db)
        a = env["admin"]
        assert (await _replace(client, a, env["att"].id)).status_code == 200
        assert (await _patch_att(client, a, env["att"].id)).status_code == 200
        assert (await _delete_att(client, a, env["att"].id)).status_code == 204

    async def test_entity_attachment_without_a_card_still_works(self, client, db, env):
        att = FileAttachment(
            card_id=None,
            entity_type="risk",
            entity_id=uuid.uuid4(),
            name="e.pdf",
            mime_type="application/pdf",
            size=len(PDF),
            data=PDF,
        )
        db.add(att)
        await db.flush()
        a = env["admin"]
        assert (await _replace(client, a, att.id)).status_code == 200
        assert (await _patch_att(client, a, att.id)).status_code == 200
        assert (await _delete_att(client, a, att.id)).status_code == 204


class TestHiddenCardDocuments:
    async def test_create_is_404(self, client, db, env):
        await _hide_type(db)
        await _steward(db, env)
        before = await _event_count(db)
        _assert_hidden(await _create_doc(client, env["viewer"], env["card"].id))
        count = (await db.execute(select(func.count()).select_from(Document))).scalar_one()
        assert count == 1
        assert await _event_count(db) == before

    async def test_update_is_404(self, client, db, env):
        await _hide_type(db)
        await _steward(db, env)
        before = await _event_count(db)
        _assert_hidden(
            await _patch_doc(client, env["viewer"], env["doc"].id), detail="Document not found"
        )
        await db.refresh(env["doc"])
        assert env["doc"].name == "Doc"
        assert await _event_count(db) == before

    async def test_delete_is_404(self, client, db, env):
        await _hide_type(db)
        await _steward(db, env)
        before = await _event_count(db)
        _assert_hidden(
            await _delete_doc(client, env["viewer"], env["doc"].id), detail="Document not found"
        )
        assert await db.get(Document, env["doc"].id) is not None
        assert await _event_count(db) == before


class TestReadableStewardDocuments:
    async def test_create_update_delete_work(self, client, db, env):
        await _hide_type(db)
        await _steward(db, env, can_view=True)
        v = env["viewer"]
        assert (await _create_doc(client, v, env["card"].id)).status_code == 201
        assert (await _patch_doc(client, v, env["doc"].id)).status_code == 200
        assert (await _delete_doc(client, v, env["doc"].id)).status_code == 204


class TestAdminDocuments:
    async def test_admin_create_update_delete_work(self, client, db, env):
        await _hide_type(db)
        a = env["admin"]
        assert (await _create_doc(client, a, env["card"].id)).status_code == 201
        assert (await _patch_doc(client, a, env["doc"].id)).status_code == 200
        assert (await _delete_doc(client, a, env["doc"].id)).status_code == 204

    async def test_create_on_missing_card_is_404_not_500(self, client, db, env):
        _assert_hidden(await _create_doc(client, env["admin"], uuid.uuid4()))

    async def test_entity_document_without_a_card_still_works(self, client, db, env):
        doc = Document(
            card_id=None,
            entity_type="risk",
            entity_id=uuid.uuid4(),
            name="entity doc",
            url="https://example.com/e",
        )
        db.add(doc)
        await db.flush()
        a = env["admin"]
        assert (await _patch_doc(client, a, doc.id)).status_code == 200
        assert (await _delete_doc(client, a, doc.id)).status_code == 204


class TestExtensionOwnedEntityResources:
    """``ext.<key>.*`` rows are reachable only through the extension bridge."""

    async def _ext_rows(self, db):
        att = FileAttachment(
            card_id=None,
            entity_type="ext.demo.thing",
            entity_id=uuid.uuid4(),
            name="x.pdf",
            mime_type="application/pdf",
            size=len(PDF),
            data=PDF,
        )
        doc = Document(
            card_id=None,
            entity_type="ext.demo.thing",
            entity_id=uuid.uuid4(),
            name="X",
            url="https://example.com",
            type="link",
        )
        db.add_all([att, doc])
        await db.flush()
        return att, doc

    async def test_core_routes_404_even_for_a_full_admin(self, client, db, env):
        att, doc = await self._ext_rows(db)
        a = env["admin"]
        h = auth_headers(a)
        assert (
            await client.get(f"/api/v1/file-attachments/{att.id}/download", headers=h)
        ).status_code == 404
        assert (await _replace(client, a, att.id)).status_code == 404
        assert (await _patch_att(client, a, att.id)).status_code == 404
        assert (await _delete_att(client, a, att.id)).status_code == 404
        assert (await _patch_doc(client, a, doc.id)).status_code == 404
        assert (await _delete_doc(client, a, doc.id)).status_code == 404

    async def test_bulk_delete_skips_them_as_not_found(self, client, db, env):
        att, doc = await self._ext_rows(db)
        r = await client.post(
            "/api/v1/resources/bulk-delete",
            json={
                "refs": [{"kind": "file", "id": str(att.id)}, {"kind": "link", "id": str(doc.id)}]
            },
            headers=auth_headers(env["admin"]),
        )
        assert r.status_code == 200
        assert r.json()["deleted"] == 0
        assert {s["reason"] for s in r.json()["skipped"]} == {"Not found"}
        assert await db.get(FileAttachment, att.id) is not None
        assert await db.get(Document, doc.id) is not None


async def _bulk_delete(client, user, refs):
    return await client.post(
        "/api/v1/resources/bulk-delete",
        json={"refs": [{"kind": k, "id": str(i)} for k, i in refs]},
        headers=auth_headers(user),
    )


async def _bulk_caller(db, env, caller):
    if caller == "steward":
        await _steward(db, env)
        return env["viewer"]
    if caller == "manager":
        await create_role(
            db,
            key="file_manager",
            permissions={"documents.view": True, "documents.manage": True},
        )
        return await create_user(db, email="manager@test.com", role="file_manager")
    return env["viewer"]


class TestBulkDeleteHiddenCard:
    @pytest.mark.parametrize("caller", ["viewer", "steward", "manager"])
    async def test_hidden_rows_answer_like_unknown_ids(self, client, db, env, caller):
        user = await _bulk_caller(db, env, caller)
        await _hide_type(db, role=user.role)
        before = await _event_count(db)
        unknown_file, unknown_doc = uuid.uuid4(), uuid.uuid4()
        refs = [
            ("file", env["att"].id),
            ("link", env["doc"].id),
            ("file", unknown_file),
            ("link", unknown_doc),
        ]
        resp = await _bulk_delete(client, user, refs)
        assert resp.status_code == 200
        body = resp.json()
        assert body["deleted"] == 0
        assert body["skipped"] == [
            {"id": str(i), "kind": k, "reason": "Not found"} for k, i in refs
        ]
        assert await db.get(FileAttachment, env["att"].id) is not None
        assert await db.get(Document, env["doc"].id) is not None
        assert await _event_count(db) == before

    async def test_readable_card_without_the_right_is_insufficient_permissions(
        self, client, db, env
    ):
        resp = await _bulk_delete(
            client, env["viewer"], [("file", env["att"].id), ("link", env["doc"].id)]
        )
        assert resp.json()["deleted"] == 0
        assert {s["reason"] for s in resp.json()["skipped"]} == {
            "Insufficient permissions on this card"
        }
        assert await db.get(FileAttachment, env["att"].id) is not None

    async def test_readable_steward_and_admin_still_delete(self, client, db, env):
        await _hide_type(db)
        await _steward(db, env, can_view=True)
        resp = await _bulk_delete(client, env["viewer"], [("file", env["att"].id)])
        assert resp.json() == {"deleted": 1, "skipped": []}
        resp = await _bulk_delete(client, env["admin"], [("link", env["doc"].id)])
        assert resp.json() == {"deleted": 1, "skipped": []}

    async def test_entity_rows_have_no_card_scope(self, client, db, env):
        att = FileAttachment(
            card_id=None,
            entity_type="risk",
            entity_id=uuid.uuid4(),
            name="e.pdf",
            mime_type="application/pdf",
            size=len(PDF),
            data=PDF,
        )
        db.add(att)
        await db.flush()
        await _hide_type(db)
        denied = await _bulk_delete(client, env["viewer"], [("file", att.id)])
        assert denied.json()["skipped"][0]["reason"] == "Insufficient permissions on this card"
        allowed = await _bulk_delete(client, env["admin"], [("file", att.id)])
        assert allowed.json() == {"deleted": 1, "skipped": []}
