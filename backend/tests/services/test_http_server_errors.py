"""Production exception handlers via ASGI, without lifespan or a live database."""

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.deps import get_current_user
from app.api.v1 import auth, extensions
from app.database import get_db
from app.main import app
from app.models.user import User

_CONFIG = "/api/v1/auth/sso/config"
_SECRET = "private-error-marker"


@pytest.fixture
async def offline_client(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[httpx.AsyncClient]:
    session = MagicMock(spec=AsyncSession)
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: session)
    # ASGITransport does not run lifespan. Starlette sends a response and then
    # re-raises unhandled exceptions to the server, so inspect the wire response.
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


def _assert_safe_error(response: httpx.Response) -> None:
    assert response.status_code == 500
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"detail": "Internal Server Error"}
    assert "x-debug" not in response.headers


@pytest.mark.parametrize(
    "failure",
    [
        RuntimeError(_SECRET),
        HTTPException(500, {"token": _SECRET}, headers={"X-Debug": _SECRET}),
        StarletteHTTPException(500, _SECRET),
    ],
)
async def test_internal_error_hides_headers_and_details(
    offline_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    failure: Exception,
) -> None:
    async def fail() -> None:
        raise failure

    monkeypatch.setitem(app.dependency_overrides, get_db, fail)
    response = await offline_client.get(_CONFIG, params={"secret": _SECRET})
    _assert_safe_error(response)
    records = [r for r in caplog.records if r.name == "app.main"]
    assert any(
        "/auth/sso/config" in r.getMessage() and type(failure).__name__ in r.getMessage()
        for r in records
    )
    assert all(_SECRET not in r.getMessage() and r.exc_info is None for r in records)


@pytest.mark.parametrize(
    ("status", "name", "value"),
    [(401, "WWW-Authenticate", "Bearer"), (503, "Retry-After", "30")],
)
async def test_other_errors_keep_detail_and_headers(
    offline_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    name: str,
    value: str,
) -> None:
    async def fail() -> None:
        raise HTTPException(status, {"reason": "refused"}, headers={name: value})

    monkeypatch.setitem(app.dependency_overrides, get_db, fail)
    response = await offline_client.get(_CONFIG)
    assert response.status_code == status
    assert response.json() == {"detail": {"reason": "refused"}}
    assert response.headers[name] == value


async def test_framework_404_and_422_remain_distinct(offline_client: httpx.AsyncClient) -> None:
    missing = await offline_client.get("/api/v1/unknown-test-route")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Not Found"}
    invalid = await offline_client.post("/api/v1/auth/sso/callback", json={})
    assert invalid.status_code == 422
    assert [error["loc"] for error in invalid.json()["detail"]] == [
        ["body", "code"],
        ["body", "redirect_uri"],
    ]


async def test_sso_configuration_error_still_records_failure(
    offline_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = {"enabled": True, "client_id": "test", "client_secret": "encrypted"}
    monkeypatch.setattr(auth.sso_service, "get_sso_config", AsyncMock(return_value=config))
    monkeypatch.setattr(auth.sso_service, "decrypt_value", lambda _: _SECRET)
    provider = MagicMock(side_effect=ValueError(_SECRET))
    monkeypatch.setattr(auth.sso_service, "get_provider_config", provider)
    record = AsyncMock()
    monkeypatch.setattr(auth.audit_log, "record", record)
    response = await offline_client.post(
        "/api/v1/auth/sso/callback", json={"code": "test", "redirect_uri": "https://test"}
    )
    provider.assert_called_once()
    record.assert_awaited_once()
    assert record.await_args is not None
    assert record.await_args.kwargs["details"] == {"reason": "exchange_failed"}
    _assert_safe_error(response)


async def test_proxy_misconfiguration_hides_environment_names(
    offline_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = auth.proxy_auth_service.settings
    monkeypatch.setattr(config, "PROXY_AUTH_ENABLED", True)
    monkeypatch.setattr(config, "PROXY_AUTH_SHARED_SECRET", "")
    monkeypatch.setattr(config, "PROXY_AUTH_TRUST_PLATFORM_HEADERS", False)
    _assert_safe_error(await offline_client.post("/api/v1/auth/proxy/session"))


async def test_extension_upload_hides_storage_errors(
    offline_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: User(id=UUID(int=1)))
    monkeypatch.setattr(extensions.PermissionService, "require_permission", AsyncMock())
    directory = MagicMock()
    directory.mkdir.side_effect = PermissionError("not writable")
    monkeypatch.setattr(extensions, "_UPLOAD_DIR", directory)
    response = await offline_client.post(
        "/api/v1/admin/extensions/install", files={"file": ("sample.teax", b"sample")}
    )
    directory.mkdir.assert_called_once()
    _assert_safe_error(response)
