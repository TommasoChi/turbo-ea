"""ServiceNow field discovery checks permission before validating the table name."""

from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from app.api.v1 import servicenow

_PATH = "/api/v1/servicenow/connections/{conn_id}/tables/{table}/fields"


@pytest.fixture
def api():
    app = FastAPI()
    app.include_router(servicenow.router, prefix="/api/v1")
    return app


def test_table_name_length_in_openapi(api):
    params = api.openapi()["paths"][_PATH]["get"]["parameters"]
    table = next(p for p in params if p["in"] == "path" and p["name"] == "table")
    assert table["schema"]["maxLength"] == 200


@pytest.mark.parametrize(
    ("table", "status"),
    (
        ("u_" + "a" * 198, 200),
        ("a" * 201, 400),
        ("invalid-name", 400),
        ("a" * 201, 403),
        ("invalid-name", 403),
    ),
    ids=("at-limit", "over-limit", "syntax", "denied-over-limit", "denied-syntax"),
)
async def test_table_name_after_permission_check(api, monkeypatch, table, status):
    db = Mock(execute=AsyncMock(return_value=Mock()))
    user = object()
    api.dependency_overrides[servicenow.get_db] = lambda: db
    api.dependency_overrides[servicenow.get_current_user] = lambda: user
    require = AsyncMock(side_effect=HTTPException(403) if status == 403 else None)
    monkeypatch.setattr(servicenow.PermissionService, "require_permission", require)
    snow = AsyncMock()
    snow.list_table_fields.return_value = [{"name": "serial_number"}]
    monkeypatch.setattr(servicenow, "_try_build_client", Mock(return_value=snow))

    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        response = await client.get(_PATH.format(conn_id=uuid4(), table=table))

    require.assert_awaited_once_with(db, user, "servicenow.manage")
    assert response.status_code == status
    if status == 200:
        assert response.json() == snow.list_table_fields.return_value
        snow.list_table_fields.assert_awaited_once_with(table)
    else:
        db.execute.assert_not_awaited()
        snow.list_table_fields.assert_not_awaited()
        if status == 400:
            assert response.json() == {"detail": "Invalid table name"}
