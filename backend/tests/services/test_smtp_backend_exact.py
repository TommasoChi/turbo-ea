"""The SMTP transport pinned step by step: the MIME message, the port / TLS choice, the order
of the calls, and what each backend authenticates with."""

from __future__ import annotations

import email
import logging

import pytest

from app.services.email_backends import smtp
from app.services.email_backends.base import EmailConfig


def test_message_has_headers_and_a_plain_then_html_alternative():
    raw = smtp._build_message("to@x.com", "Hello there", "<b>hi</b>", "hi", "from@x.com")
    msg = email.message_from_string(raw)
    assert msg["From"] == "from@x.com"
    assert msg["To"] == "to@x.com"
    assert msg["Subject"] == "Hello there"
    assert msg["Content-Type"].startswith("multipart/alternative;")
    parts = msg.get_payload()
    assert [p["Content-Type"].split(";")[0] for p in parts] == ["text/plain", "text/html"]
    assert [p.get_content_type() for p in parts] == ["text/plain", "text/html"]
    assert parts[0].get_payload(decode=True) == b"hi"
    assert parts[1].get_payload(decode=True) == b"<b>hi</b>"


class FakeSMTP:
    instances: list[FakeSMTP] = []

    def __init__(self, host, port):
        self.host, self.port = host, port
        self.calls: list[tuple] = []
        FakeSMTP.instances.append(self)

    def starttls(self):
        self.calls.append(("starttls",))

    def ehlo(self):
        self.calls.append(("ehlo",))

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def auth(self, mech, authobject):
        self.calls.append(("auth", mech, authobject()))

    def sendmail(self, frm, to, msg):
        self.calls.append(("sendmail", frm, to, msg))

    def quit(self):
        self.calls.append(("quit",))


class FakeSMTPSSL(FakeSMTP):
    pass


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch):
    FakeSMTP.instances = []
    monkeypatch.setattr(smtp.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(smtp.smtplib, "SMTP_SSL", FakeSMTPSSL)


def _send(cfg, authenticate=lambda s: s.calls.append(("authenticate",))):
    smtp._send_sync(
        to="to@x.com",
        subject="S",
        body_html="<p>h</p>",
        body_text="t",
        from_addr="from@x.com",
        cfg=cfg,
        key="smtp_basic",
        authenticate=authenticate,
    )
    return FakeSMTP.instances[-1]


def test_plain_port_with_tls_upgrades_then_ehlos_authenticates_and_sends_in_order(caplog):
    caplog.set_level(logging.INFO, logger=smtp.logger.name)
    server = _send(EmailConfig(smtp_host="mail.x", smtp_port=587, smtp_tls=True))
    assert type(server) is FakeSMTP
    assert (server.host, server.port) == ("mail.x", 587)
    names = [c[0] for c in server.calls]
    assert names == ["starttls", "ehlo", "authenticate", "sendmail", "quit"]
    sent = next(c for c in server.calls if c[0] == "sendmail")
    assert sent[1] == "from@x.com" and sent[2] == ["to@x.com"]
    assert email.message_from_string(sent[3])["Subject"] == "S"
    assert "Email sent to to@x.com via smtp_basic: S" in [r.getMessage() for r in caplog.records]


def test_plain_port_without_tls_skips_starttls():
    server = _send(EmailConfig(smtp_host="mail.x", smtp_port=25, smtp_tls=False))
    assert [c[0] for c in server.calls] == ["ehlo", "authenticate", "sendmail", "quit"]


def test_port_465_is_implicit_tls_and_never_starttls_whatever_the_flag():
    for flag in (True, False):
        server = _send(EmailConfig(smtp_host="mail.x", smtp_port=465, smtp_tls=flag))
        assert type(server) is FakeSMTPSSL
        assert (server.host, server.port) == ("mail.x", 465)
        assert "starttls" not in [c[0] for c in server.calls]
        assert [c[0] for c in server.calls][0] == "ehlo"


def test_a_failure_is_logged_with_the_recipient_and_reraised(caplog):
    def boom(server):
        raise RuntimeError("auth refused")

    with pytest.raises(RuntimeError, match="auth refused"):
        _send(EmailConfig(smtp_host="mail.x", smtp_port=587), boom)
    messages = [r.getMessage() for r in caplog.records]
    assert "Failed to send email to to@x.com via smtp_basic" in messages
    assert "quit" not in [c[0] for c in FakeSMTP.instances[-1].calls]


async def _run(backend, cfg):
    await backend.send(
        to="to@x.com",
        subject="S",
        body_html="<p>h</p>",
        body_text="t",
        from_addr="from@x.com",
        cfg=cfg,
    )
    return FakeSMTP.instances[-1]


async def test_basic_backend_logs_in_only_when_a_user_is_set():
    cfg = EmailConfig(smtp_host="mail.x", smtp_port=587, smtp_user="bob", smtp_password="pw")
    server = await _run(smtp.SmtpBasicBackend(), cfg)
    assert ("login", "bob", "pw") in server.calls
    anon = await _run(smtp.SmtpBasicBackend(), EmailConfig(smtp_host="mail.x", smtp_user=""))
    assert "login" not in [c[0] for c in anon.calls]


def test_basic_backend_is_configured_by_the_host_alone():
    backend = smtp.SmtpBasicBackend()
    assert backend.is_configured(EmailConfig(smtp_host="mail.x")) is True
    assert backend.is_configured(EmailConfig(smtp_host="")) is False
    assert backend.key == "smtp_basic"


async def test_xoauth2_backend_authenticates_as_the_mailbox_with_the_acquired_token(monkeypatch):
    seen = {}

    async def fake_token(self, cfg, auth_user):
        seen["user"] = auth_user
        return "tok-123"

    monkeypatch.setattr(smtp.SmtpXOAuth2Backend, "_acquire_token", fake_token)
    cfg = EmailConfig(smtp_host="mail.x", smtp_port=587, smtp_user="box@x.com", smtp_tls=True)
    server = await _run(smtp.SmtpXOAuth2Backend(), cfg)
    assert seen["user"] == "box@x.com"
    auth = next(c for c in server.calls if c[0] == "auth")
    assert auth[1] == "XOAUTH2"
    assert auth[2] == smtp.oauth.build_xoauth2_raw("box@x.com", "tok-123")
    assert [c[0] for c in server.calls] == ["starttls", "ehlo", "auth", "sendmail", "quit"]


def test_xoauth2_is_configured_per_provider():
    backend = smtp.SmtpXOAuth2Backend()
    ms = {"smtp_host": "h", "smtp_user": "u"}
    assert backend.is_configured(EmailConfig(**ms)) is False
    full = EmailConfig(**ms, oauth_tenant_id="t", oauth_client_id="c", oauth_client_secret="s")
    assert backend.is_configured(full) is True
    for missing in ("oauth_tenant_id", "oauth_client_id", "oauth_client_secret"):
        kw = {"oauth_tenant_id": "t", "oauth_client_id": "c", "oauth_client_secret": "s"}
        kw[missing] = ""
        assert backend.is_configured(EmailConfig(**ms, **kw)) is False
    assert backend.is_configured(EmailConfig(**ms, oauth_provider="google")) is False
    google = {"oauth_provider": "google", "service_account_json": "{}"}
    assert backend.is_configured(EmailConfig(**ms, **google)) is True
    assert backend.is_configured(EmailConfig(smtp_host="", smtp_user="u", **google)) is False
    assert backend.is_configured(EmailConfig(smtp_host="h", smtp_user="", **google)) is False


async def test_xoauth2_token_scope_and_endpoint_defaults(monkeypatch):
    calls = {}

    async def ms(**kw):
        calls["ms"] = kw
        return "t"

    async def goog(**kw):
        calls["google"] = kw
        return "t"

    monkeypatch.setattr(smtp.oauth, "get_client_credentials_token", ms)
    monkeypatch.setattr(smtp.oauth, "get_service_account_token", goog)
    backend = smtp.SmtpXOAuth2Backend()
    await backend._acquire_token(
        EmailConfig(oauth_tenant_id="t", oauth_client_id="c", oauth_client_secret="s"), "u"
    )
    assert calls["ms"] == {
        "tenant_id": "t",
        "client_id": "c",
        "client_secret": "s",
        "scope": "https://outlook.office365.com/.default",
        "token_endpoint": "",
    }
    await backend._acquire_token(
        EmailConfig(oauth_tenant_id="t", oauth_scope="custom/.default", oauth_token_endpoint="e"),
        "u",
    )
    assert calls["ms"]["scope"] == "custom/.default" and calls["ms"]["token_endpoint"] == "e"
    await backend._acquire_token(
        EmailConfig(oauth_provider="google", service_account_json="{sa}"), "box@x.com"
    )
    assert calls["google"] == {
        "service_account_json": "{sa}",
        "subject": "box@x.com",
        "scope": "https://mail.google.com/",
    }
    await backend._acquire_token(
        EmailConfig(oauth_provider="google", service_account_json="{sa}", oauth_scope="s2"), "u"
    )
    assert calls["google"]["scope"] == "s2"


def _sent_message(server):
    sent = next(c for c in server.calls if c[0] == "sendmail")
    return sent, email.message_from_string(sent[3])


async def _run_with(backend, cfg, **overrides):
    kwargs = {
        "to": "dest@x.com",
        "subject": "Subj",
        "body_html": "<p>html body</p>",
        "body_text": "text body",
        "from_addr": "sender@x.com",
        "cfg": cfg,
    } | overrides
    await backend.send(**kwargs)
    return FakeSMTP.instances[-1]


def _assert_whole_message_went_out(server):
    sent, msg = _sent_message(server)
    assert sent[1] == "sender@x.com" and sent[2] == ["dest@x.com"]
    assert msg["From"] == "sender@x.com"
    assert msg["To"] == "dest@x.com"
    assert msg["Subject"] == "Subj"
    plain, html = msg.get_payload()
    assert plain.get_payload(decode=True) == b"text body"
    assert html.get_payload(decode=True) == b"<p>html body</p>"


async def test_basic_backend_sends_the_whole_message_over_the_configured_host(caplog):
    caplog.set_level(logging.INFO, logger=smtp.logger.name)
    cfg = EmailConfig(smtp_host="relay.x", smtp_port=2525, smtp_tls=True, smtp_user="u")
    server = await _run_with(smtp.SmtpBasicBackend(), cfg)
    assert (server.host, server.port) == ("relay.x", 2525)
    assert [c[0] for c in server.calls] == ["starttls", "ehlo", "login", "sendmail", "quit"]
    _assert_whole_message_went_out(server)
    assert "Email sent to dest@x.com via smtp_basic: Subj" in caplog.text


async def test_basic_backend_without_tls_flag_never_upgrades():
    cfg = EmailConfig(smtp_host="relay.x", smtp_port=25, smtp_tls=False)
    server = await _run_with(smtp.SmtpBasicBackend(), cfg)
    assert [c[0] for c in server.calls] == ["ehlo", "sendmail", "quit"]


async def test_basic_backend_logs_in_with_the_configured_credentials():
    cfg = EmailConfig(smtp_host="relay.x", smtp_user="bob", smtp_password="s3cret")
    server = await _run_with(smtp.SmtpBasicBackend(), cfg)
    assert [c for c in server.calls if c[0] == "login"] == [("login", "bob", "s3cret")]


async def test_xoauth2_backend_sends_the_whole_message_and_names_itself_in_the_log(
    monkeypatch, caplog
):
    caplog.set_level(logging.INFO, logger=smtp.logger.name)
    seen = {}

    async def fake_token(self, cfg, auth_user):
        seen["cfg"], seen["user"] = cfg, auth_user
        return "tok"

    monkeypatch.setattr(smtp.SmtpXOAuth2Backend, "_acquire_token", fake_token)
    cfg = EmailConfig(smtp_host="relay.x", smtp_port=2525, smtp_tls=False, smtp_user="box@x.com")
    server = await _run_with(smtp.SmtpXOAuth2Backend(), cfg)
    assert seen["cfg"] is cfg and seen["user"] == "box@x.com"
    assert (server.host, server.port) == ("relay.x", 2525)
    assert [c[0] for c in server.calls] == ["ehlo", "auth", "sendmail", "quit"]
    _assert_whole_message_went_out(server)
    assert "Email sent to dest@x.com via smtp_oauth: Subj" in caplog.text


async def test_xoauth2_backend_failure_is_logged_under_its_key_and_reraised(monkeypatch, caplog):
    async def fake_token(self, cfg, auth_user):
        return "tok"

    def refuse(self, mech, authobject):
        raise smtp.smtplib.SMTPAuthenticationError(535, b"bad token")

    monkeypatch.setattr(smtp.SmtpXOAuth2Backend, "_acquire_token", fake_token)
    monkeypatch.setattr(FakeSMTP, "auth", refuse)
    cfg = EmailConfig(smtp_host="relay.x", smtp_user="box@x.com")
    with pytest.raises(smtp.smtplib.SMTPAuthenticationError):
        await _run_with(smtp.SmtpXOAuth2Backend(), cfg)
    assert "Failed to send email to dest@x.com via smtp_oauth" in caplog.text


async def test_xoauth2_backend_does_not_connect_when_no_token_can_be_acquired(monkeypatch):
    async def no_token(self, cfg, auth_user):
        raise RuntimeError("token endpoint down")

    monkeypatch.setattr(smtp.SmtpXOAuth2Backend, "_acquire_token", no_token)
    with pytest.raises(RuntimeError, match="token endpoint down"):
        await _run_with(smtp.SmtpXOAuth2Backend(), EmailConfig(smtp_host="h", smtp_user="u"))
    assert FakeSMTP.instances == []


async def test_xoauth2_answers_the_server_challenge_with_the_raw_bearer_string(monkeypatch):
    backend = smtp.SmtpXOAuth2Backend()
    assert backend.key == "smtp_oauth"
    answers = []
    sent = {}

    class Server:
        def auth(self, mech, authobject):
            answers.append((mech, authobject(b"challenge"), authobject()))

    async def fake_token(cfg, auth_user):
        return "tok"

    def fake_send_sync(**kw):
        kw["authenticate"](Server())
        sent.update(kw)

    monkeypatch.setattr(backend, "_acquire_token", fake_token)
    monkeypatch.setattr(smtp, "_send_sync", fake_send_sync)
    cfg = EmailConfig(smtp_host="h", smtp_user="box@x.com")
    await backend.send(to="t", subject="s", body_html="h", body_text="x", from_addr="f", cfg=cfg)
    raw = smtp.oauth.build_xoauth2_raw("box@x.com", "tok")
    assert answers == [("XOAUTH2", raw, raw)]
    assert {k: v for k, v in sent.items() if k != "authenticate"} == {
        "to": "t",
        "subject": "s",
        "body_html": "h",
        "body_text": "x",
        "from_addr": "f",
        "cfg": cfg,
        "key": "smtp_oauth",
    }


def test_google_provider_is_not_configured_by_microsoft_credentials_alone():
    backend = smtp.SmtpXOAuth2Backend()
    cfg = EmailConfig(
        smtp_host="h",
        smtp_user="u",
        oauth_provider="google",
        oauth_tenant_id="t",
        oauth_client_id="c",
        oauth_client_secret="s",
    )
    assert backend.is_configured(cfg) is False
    other = EmailConfig(
        smtp_host="h", smtp_user="u", oauth_provider="microsoft", service_account_json="{}"
    )
    assert backend.is_configured(other) is False


async def test_acquire_token_returns_what_the_token_helpers_return(monkeypatch):
    async def ms(**kw):
        return "ms-token"

    async def goog(**kw):
        return "google-token"

    monkeypatch.setattr(smtp.oauth, "get_client_credentials_token", ms)
    monkeypatch.setattr(smtp.oauth, "get_service_account_token", goog)
    backend = smtp.SmtpXOAuth2Backend()
    assert await backend._acquire_token(EmailConfig(oauth_provider="microsoft"), "u") == "ms-token"
    assert await backend._acquire_token(EmailConfig(oauth_provider="google"), "u") == "google-token"
