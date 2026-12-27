"""Backend RBAC must justify each /admin operation independently of its OpenAPI tags."""

import ast
import inspect
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException, routing

from app.api.deps import get_current_user
from app.config import settings
from app.main import app
from app.services.permission_service import PermissionService

# Keep the operation list explicit. A new method on an existing path needs review too.
REVIEWED = {
    "admin.events": (
        "GET /admin/audit-log",
        "GET /admin/audit-log/actions",
        "GET /admin/audit-log/export",
    ),
    "admin.users": ("GET /reports/admin-dashboard",),
    "admin.export_workspace": ("GET /admin/workspace/export",),
    "admin.import_workspace": (
        "POST /admin/workspace/import",
        "GET /admin/workspace/import/{transfer_id}",
        "DELETE /admin/workspace/import/{transfer_id}",
        "POST /admin/workspace/import/{transfer_id}/apply",
    ),
    "admin.trust_extension_publishers": (
        "POST /admin/extensions/community/publishers",
        "DELETE /admin/extensions/community/publishers/{publisher}",
    ),
    "admin.manage_extensions": (
        "GET /admin/extensions",
        "GET /admin/extensions/community/catalog",
        "POST /admin/extensions/community/install",
        "GET /admin/extensions/community/publishers",
        "GET /admin/extensions/install",
        "POST /admin/extensions/install",
        "GET /admin/extensions/install/{install_id}",
        "DELETE /admin/extensions/install/{install_id}",
        "POST /admin/extensions/install/{install_id}/apply",
        "GET /admin/extensions/instance",
        "GET /admin/extensions/license",
        "PUT /admin/extensions/license",
        "DELETE /admin/extensions/license",
        "POST /admin/extensions/store/billing-portal",
        "GET /admin/extensions/store/catalog",
        "GET /admin/extensions/store/changelog/{key}",
        "POST /admin/extensions/store/claim",
        "POST /admin/extensions/store/install",
        "POST /admin/extensions/store/refresh-license",
        "DELETE /admin/extensions/{key}",
        "PUT /admin/extensions/{key}/enabled",
    ),
}


def _admin_operations():
    for route in getattr(routing, "iter_route_contexts", iter)(app.routes):
        if not isinstance(getattr(route, "original_route", route), routing.APIRoute):
            continue
        path = route.path_format.removeprefix(settings.API_V1_PREFIX)
        if "/admin" in path:
            for method in route.methods:
                yield f"{method} {path}", route


@pytest.fixture(scope="module")
def admin_routes():
    return dict(_admin_operations())


def test_every_admin_operation_has_one_reviewed_permission():
    registered = sorted(key for key, _ in _admin_operations())
    assert registered == sorted(key for group in REVIEWED.values() for key in group)


@pytest.mark.source_scan
def test_admin_checks_permission_first(admin_routes):
    # A 403 alone cannot catch work moved ahead of the check.
    for operation, route in admin_routes.items():
        handler = inspect.unwrap(route.endpoint)
        function = ast.parse(inspect.getsource(handler)).body[0]
        first = function.body[1 if ast.get_docstring(function) is not None else 0]
        assert isinstance(first, ast.Expr) and isinstance(first.value, ast.Await), operation
        call = first.value.value
        assert isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute), operation
        assert call.func.attr == "require_permission", operation


@pytest.mark.parametrize(
    ("operation", "permission"),
    [(key, permission) for permission, group in REVIEWED.items() for key in group],
)
async def test_admin_denies_before_handler_work(monkeypatch, admin_routes, operation, permission):
    route = admin_routes[operation]
    dependencies = {dep.name: dep.call for dep in route.dependant.dependencies}
    assert dependencies["user"] is get_current_user

    # Bypass rate-limit wrappers. Opaque arguments cannot provide DB, upload or request access.
    handler = inspect.unwrap(route.endpoint)
    args = {name: object() for name in inspect.signature(handler).parameters}
    deny = AsyncMock(return_value=False)
    monkeypatch.setattr(PermissionService, "check_permission", deny)
    with pytest.raises(HTTPException) as exc:
        await handler(**args)
    assert exc.value.status_code == 403
    deny.assert_awaited_once()
    assert deny.await_args.args[:3] == (args["db"], args["user"], permission)
