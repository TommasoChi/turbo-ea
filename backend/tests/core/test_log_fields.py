"""User-supplied log fields must stay on one line even with plain-text logging."""

from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import HTTPException

from app.api.v1 import ai_suggest, servicenow
from app.services import ai_service, eol_service, turbolens_architect


async def test_suggestion_error_logs_label_and_exception_type_only(monkeypatch, caplog):
    failure = AsyncMock(side_effect=ValueError("private\nprovider response"))
    monkeypatch.setattr(ai_suggest, "suggest_metadata", failure)

    with pytest.raises(HTTPException) as exc:
        await ai_suggest._suggest_or_502("CRM\r\nsync")

    assert exc.value.status_code == 502
    (record,) = caplog.records
    assert record.getMessage() == r"AI suggestion failed for 'CRM\r\nsync' (ValueError)"
    assert record.exc_info is None


async def test_metadata_search_logs_provider_without_query(monkeypatch, caplog):
    monkeypatch.setattr(ai_service, "web_search", AsyncMock(return_value=[]))
    monkeypatch.setattr(ai_service, "call_llm", AsyncMock(return_value={}))

    with caplog.at_level("INFO", logger=ai_service.logger.name):
        await ai_service.suggest_metadata(
            name="Private CRM",
            type_key="Application",
            type_label="Application",
            subtype=None,
            provider_url="https://example.com",
            model="example",
        )

    assert "[ai] Searching via DuckDuckGo" in caplog.messages
    assert "Private CRM" not in caplog.text


async def test_eol_fetch_failure_escapes_product_without_logging_details(caplog):
    client = AsyncMock(spec=httpx.AsyncClient)
    client.get.side_effect = httpx.ConnectError("private\nhost")

    assert await eol_service.fetch_product_cycles(client, "os\r\nserver") is None
    assert caplog.messages == [r"Failed to fetch EOL data for os\r\nserver"]
    assert caplog.records[0].exc_info is None


def test_turbolens_guardrails_escape_names_and_ids(caplog):
    parsed = {
        "proposedCards": [
            {"id": "app", "name": "CRM\nsync", "cardTypeKey": "Application", "isNew": True}
        ],
        "capabilities": [{"id": "bc\r1", "name": "Customer\ncare", "isNew": True}],
    }

    with caplog.at_level("INFO", logger=turbolens_architect.logger.name):
        turbolens_architect._enforce_mandatory_relations(
            parsed,
            selected_capabilities=[],
            objective_ids=["obj\n2"],
            dep_nodes=[],
            objective_names={"obj\n2": "Improve\r\nservice"},
        )

    assert caplog.messages == [
        r"Guardrail: added relAppToBC from CRM\nsync to capability bc\r1",
        r"Guardrail: added relObjectiveToBC from objective obj\n2 to capability Customer\ncare",
        r"Guardrail: added objective Improve\r\nservice (obj\n2) to proposedCards",
    ]


def test_ai_provider_failure_escapes_label_and_reason(caplog):
    response = httpx.Response(400, json={"error": {"message": "bad\rvalue\nagain"}})
    error = httpx.HTTPStatusError("refused", request=httpx.Request("GET", "/"), response=response)

    ai_suggest._log_provider_failure("CRM\r\nsync", error)
    ai_suggest._log_provider_failure("CRM\nsync", httpx.ConnectError("bad\rhost"))

    assert caplog.messages == [
        r"CRM\r\nsync failed: provider answered 400 — bad\rvalue\nagain",
        r"CRM\nsync failed: bad\rhost",
    ]


def test_servicenow_failure_keeps_label_without_raw_traceback(monkeypatch, caplog):
    def fail(conn):
        raise ValueError("invalid\ncredentials")

    monkeypatch.setattr(servicenow, "_build_client", fail)
    assert servicenow._try_build_client(None, "CRM\r\nsync") is None

    (record,) = caplog.records
    assert record.getMessage() == r"Failed to build ServiceNow client for CRM\r\nsync"
    assert record.exc_info is None
