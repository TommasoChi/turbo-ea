"""Webhook metadata reflects the writers without changing reads or access checks."""

from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_current_user
from app.api.v1 import automations
from app.schemas.automations import SettingsOut
from app.services.automations import settings, webhook_secrets

_SECRETS = "/api/v1/automations/webhook-secrets"
_NAME = "n" * 50
_HOST = ("a" * 63 + ".") * 3 + "b" * 61
_BODY = {"value": "test-only" * 4}


@pytest.fixture
def api():
    app = FastAPI()
    app.include_router(automations.router, prefix="/api/v1")
    return app


def test_openapi_documents_only_secret_names_and_normalised_hosts(api):
    spec = api.openapi()
    path = spec["paths"][_SECRETS + "/{name}"]
    for method in ("put", "delete"):
        name = next(p for p in path[method]["parameters"] if p["name"] == "name")
        assert name["in"] == "path"
        assert name["schema"]["maxLength"] == 50
    schemas = spec["components"]["schemas"]
    secrets = schemas["WebhookSecretsOut"]["properties"]
    assert set(secrets) == {"names"}
    assert secrets["names"]["items"]["maxLength"] == 50
    hosts = schemas["SettingsOut"]["properties"]["webhook_allow_hosts"]
    assert hosts["items"]["maxLength"] == 253


def test_normalised_hosts_and_legacy_settings():
    assert settings.clean_hosts(["  " + _HOST.upper() + ".  "]) == ([_HOST], [])
    legacy = _HOST + "x"
    hosts, problems = settings.clean_hosts([legacy])
    assert hosts == []
    assert [problem.code for problem in problems] == ["webhook_host_invalid"]
    result = SettingsOut(
        max_cards_per_scan=100, notify_window_minutes=0, webhook_allow_hosts=[legacy]
    )
    assert result.model_dump()["webhook_allow_hosts"] == [legacy]


@pytest.fixture
async def webhooks(api, monkeypatch):
    db, user = AsyncMock(), object()
    api.dependency_overrides[automations.get_db] = lambda: db
    api.dependency_overrides[get_current_user] = lambda: user
    api.dependency_overrides[automations.get_card_read_scope] = lambda: Mock(
        is_unrestricted=Mock(return_value=True)
    )
    permission = AsyncMock()
    monkeypatch.setattr(automations.PermissionService, "require_permission", permission)
    monkeypatch.setattr(automations, "_record_secret", AsyncMock())
    stored: dict[str, str] = {}
    monkeypatch.setattr(webhook_secrets, "_locked", AsyncMock(return_value=stored))
    monkeypatch.setattr(webhook_secrets, "_stored", AsyncMock(return_value=stored))
    monkeypatch.setattr(webhook_secrets.general_settings, "set_keys", AsyncMock())
    monkeypatch.setattr(webhook_secrets, "encrypt_value", lambda _: "stored-token")
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        yield client, permission, stored


async def test_secret_name_boundaries_and_missing_delete(webhooks):
    client, _, stored = webhooks
    response = await client.put(f"{_SECRETS}/{_NAME}", json=_BODY)
    assert response.status_code == 200
    assert response.json() == {"names": [_NAME]}
    long_url = f"{_SECRETS}/{_NAME}x"
    refused = await client.put(long_url, json=_BODY)
    assert refused.status_code == 422
    (problem,) = refused.json()["detail"]["problems"]
    assert (problem["code"], problem["path"]) == ("webhook_secret_invalid", "name")
    assert _BODY["value"] not in refused.text
    assert (await client.delete(long_url)).status_code == 404
    assert (await client.delete(f"{_SECRETS}/{_NAME}")).status_code == 204
    assert not stored


async def test_legacy_name_can_be_listed_and_removed(webhooks):
    client, _, stored = webhooks
    legacy = _NAME + "x"
    stored[legacy] = "stored-token"
    assert (await client.get(_SECRETS)).json() == {"names": [legacy]}
    assert (await client.delete(f"{_SECRETS}/{legacy}")).status_code == 204
    assert not stored


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
async def test_permission_denial_precedes_name_validation(webhooks, method):
    client, permission, _ = webhooks
    permission.side_effect = HTTPException(403)
    body = _BODY if method == "PUT" else None
    response = await client.request(method, f"{_SECRETS}/{_NAME}x", json=body)
    assert response.status_code == 403
    assert permission.await_args.args[2] == "automations.manage"
