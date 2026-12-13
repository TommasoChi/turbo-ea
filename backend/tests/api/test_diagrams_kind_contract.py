from __future__ import annotations

from unittest.mock import AsyncMock, call

import pytest
from fastapi import HTTPException

from app.api.v1 import diagrams
from app.models.diagram import Diagram


@pytest.mark.parametrize("kind", ["", "bpmn", "ARCHIMATE"])
def test_create_rejects_unknown_kind_with_exact_validation_contract(kind):
    with pytest.raises(HTTPException) as failure:
        diagrams._check_create_kind(diagrams.DiagramCreate(name="Diagram", kind=kind))
    assert (failure.value.status_code, failure.value.detail) == (
        422,
        "kind must be 'drawio' or 'archimate'",
    )


@pytest.mark.parametrize("viewpoint", [None, ""])
def test_archimate_create_requires_viewpoint(viewpoint):
    with pytest.raises(HTTPException) as failure:
        diagrams._check_create_kind(
            diagrams.DiagramCreate(name="Diagram", kind="archimate", viewpoint_key=viewpoint)
        )
    assert (failure.value.status_code, failure.value.detail) == (
        422,
        "viewpoint_key is required for archimate diagrams",
    )


@pytest.mark.parametrize("kind,viewpoint", [("drawio", None), ("archimate", "organization")])
def test_create_accepts_supported_kind_and_its_viewpoint(kind, viewpoint):
    diagrams._check_create_kind(
        diagrams.DiagramCreate(name="Diagram", kind=kind, viewpoint_key=viewpoint)
    )


@pytest.mark.parametrize("stored,new", [("archimate", "drawio"), ("drawio", "archimate")])
def test_update_cannot_convert_diagram_kind(stored, new):
    with pytest.raises(HTTPException) as failure:
        diagrams._check_update_kind(Diagram(kind=stored), diagrams.DiagramUpdate(kind=new))
    assert (failure.value.status_code, failure.value.detail) == (422, "kind cannot be changed")


@pytest.mark.parametrize(
    "stored,new",
    [("drawio", None), ("archimate", None), ("drawio", "drawio"), ("archimate", "archimate")],
)
def test_update_accepts_omitted_or_unchanged_kind(stored, new):
    diagrams._check_update_kind(Diagram(kind=stored), diagrams.DiagramUpdate(kind=new))


async def test_native_gallery_accepts_view_or_manage_on_any_layer(monkeypatch):
    permission = AsyncMock()
    generic_permission = AsyncMock()
    monkeypatch.setattr(diagrams, "require_archimate_permission", permission)
    monkeypatch.setattr(diagrams.PermissionService, "require_permission", generic_permission)
    db, user = object(), object()
    await diagrams._require_gallery_read(db, user, "archimate")
    permission.assert_awaited_once_with(db, user, None, ("view", "manage"))
    generic_permission.assert_not_awaited()


@pytest.mark.parametrize("allowed", [False, True])
async def test_mixed_gallery_checks_fresh_app_permissions(monkeypatch, allowed):
    check = AsyncMock(return_value=allowed)
    monkeypatch.setattr(diagrams.PermissionService, "has_app_permission", check)
    db, user = object(), object()
    if allowed:
        await diagrams._require_gallery_read(db, user, "all")
    else:
        with pytest.raises(HTTPException) as failure:
            await diagrams._require_gallery_read(db, user, "all")
        assert (failure.value.status_code, failure.value.detail) == (
            403,
            "Insufficient permissions",
        )
    check.assert_awaited_once_with(db, user, "diagrams.view", fresh=True)


async def test_standard_gallery_uses_generic_diagram_permission(monkeypatch):
    permission = AsyncMock()
    monkeypatch.setattr(diagrams.PermissionService, "require_permission", permission)
    db, user = object(), object()
    await diagrams._require_gallery_read(db, user, "drawio")
    permission.assert_awaited_once_with(db, user, "diagrams.view")


async def test_gallery_filters_native_views_and_caches_each_viewpoint_decision(monkeypatch):
    db, user = object(), object()

    async def authorize(session, actor, viewpoint, actions):
        assert session is db and actor is user
        assert actions == ("view", "manage")
        if viewpoint == "hidden":
            raise HTTPException(403, "Forbidden")

    permission = AsyncMock(side_effect=authorize)
    monkeypatch.setattr(diagrams, "require_archimate_permission", permission)
    standard = Diagram(name="Standard", kind="drawio")
    hidden = Diagram(name="Hidden", kind="archimate", viewpoint_key="hidden")
    visible = Diagram(name="Visible", kind="archimate", viewpoint_key="visible")
    second_visible = Diagram(name="Also visible", kind="archimate", viewpoint_key="visible")
    second_hidden = Diagram(name="Also hidden", kind="archimate", viewpoint_key="hidden")
    rows = [standard, hidden, visible, second_visible, second_hidden]
    result = await diagrams._viewable_diagrams(db, user, rows)
    assert result == [standard, visible, second_visible]
    assert permission.await_args_list == [
        call(db, user, "hidden", ("view", "manage")),
        call(db, user, "visible", ("view", "manage")),
    ]


@pytest.mark.parametrize("status", [401, 404, 409, 500])
async def test_gallery_propagates_errors_other_than_permission_denial(monkeypatch, status):
    failure = HTTPException(status, "Unable to read viewpoint")
    monkeypatch.setattr(diagrams, "require_archimate_permission", AsyncMock(side_effect=failure))
    row = Diagram(name="Native", kind="archimate", viewpoint_key="broken")
    with pytest.raises(HTTPException) as caught:
        await diagrams._viewable_diagrams(object(), object(), [row])
    assert caught.value is failure
