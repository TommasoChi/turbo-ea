"""User-supplied log fields must stay on one line even with plain-text logging."""

import httpx

from app.api.v1 import ai_suggest, servicenow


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
