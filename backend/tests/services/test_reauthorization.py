"""Post-lock identity and permission refresh is shared by administrative writers."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.services import reauthorization


@pytest.mark.parametrize(
    "permissions", [(), ("admin.dashboards",), ("admin.metamodel", "diagrams.manage")]
)
async def test_reauthorize_checks_fresh_permissions_for_current_user(monkeypatch, permissions):
    db, request, old, current = object(), object(), object(), SimpleNamespace(id="current")
    authenticate = AsyncMock(return_value=current)
    permission = AsyncMock(return_value=True)
    monkeypatch.setattr(reauthorization, "reauthenticate_native", authenticate)
    monkeypatch.setattr(reauthorization.PermissionService, "has_app_permission", permission)
    assert await reauthorization.reauthorize_after_lock(db, request, old, *permissions) is current
    authenticate.assert_awaited_once_with(db, request, old)
    assert permission.await_count == len(permissions)
    assert [call.args[2] for call in permission.await_args_list] == list(permissions)
    assert all(
        call.args[:2] == (db, current) and call.kwargs == {"fresh": True}
        for call in permission.await_args_list
    )


async def test_reauthorize_denies_any_revoked_permission(monkeypatch):
    monkeypatch.setattr(reauthorization, "reauthenticate_native", AsyncMock(return_value=object()))
    permission = AsyncMock(side_effect=[True, False])
    monkeypatch.setattr(reauthorization.PermissionService, "has_app_permission", permission)
    with pytest.raises(HTTPException) as exc:
        await reauthorization.reauthorize_after_lock(
            object(), object(), object(), "first", "revoked"
        )
    assert exc.value.status_code == 403
