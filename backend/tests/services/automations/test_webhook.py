"""The one place a rule calls another system from. No test leaves loopback."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import ssl

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app.services.automations import webhook

HOST = "hooks.example.com"
URL = f"https://{HOST}/in/tok-123?k=a%2Fb&x=1"
PUBLIC = "93.184.216.34"
SECRET = "s3cret-value-0123456789"


@pytest.fixture(autouse=True)
def _nobody_is_paused():
    webhook._unanswered.clear()
    webhook._paused_until.clear()
    yield
    webhook._unanswered.clear()
    webhook._paused_until.clear()


class Fake:
    """A resolver and an exchange that record what they were given."""

    def __init__(self, *answers: int | BaseException, addresses: list[str] | None = None):
        self.answers = list(answers) or [200]
        self.addresses = addresses or [PUBLIC]
        self.resolved: list[str] = []
        self.sent: list[tuple[str, httpx.Request]] = []

    async def resolve(self, host: str) -> list[str]:
        self.resolved.append(host)
        return self.addresses

    async def exchange(self, address: str, request: httpx.Request) -> int:
        self.sent.append((address, request))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, BaseException):
            raise answer
        return answer


async def _send(fake, url=URL, body=b"{}", allow=(HOST,), secret=None) -> int:
    return await webhook.send(
        url,
        body,
        allow_hosts=allow,
        secret=secret,
        resolve=fake.resolve,
        exchange=fake.exchange,
    )


async def _refusal(fake, **kwargs) -> webhook.WebhookError:
    with pytest.raises(webhook.WebhookError) as caught:
        await _send(fake, **kwargs)
    return caught.value


# -- addresses -----------------------------------------------------------------


@pytest.mark.parametrize(
    "address",
    [
        "10.0.0.1",
        "172.16.0.1",
        "192.168.1.1",
        "127.0.0.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",  # noqa: S104, an address to refuse, nothing binds to it
        "224.0.0.1",
        "240.0.0.1",
        "::1",
        "::",
        "fe80::1",
        "fc00::1",
        "ff02::1",
        "::ffff:10.0.0.1",
        "64:ff9b::7f00:1",
        "2002:7f00:1::",
        "::7f00:1",
        "fec0::1",
        "4000::1",
        "fe80::1%eth0",
        "not-an-address",
    ],
)
async def test_every_non_public_address_is_refused(address):
    fake = Fake(addresses=[address])
    error = await _refusal(fake)
    assert (error.code, error.params) == ("webhook_address_refused", {"host": HOST})
    assert fake.sent == []


async def test_one_bad_address_among_good_ones_refuses_the_call():
    fake = Fake(addresses=[PUBLIC, "10.0.0.1"])
    assert (await _refusal(fake)).code == "webhook_address_refused"
    assert fake.sent == []


async def test_a_host_with_no_address_is_refused():
    with pytest.raises(webhook.WebhookError, match="webhook_address_refused"):
        webhook.vetted([])


@pytest.mark.parametrize(
    "address", [PUBLIC, "2606:4700::1111", "::ffff:8.8.8.8", "64:ff9b::808:808"]
)
async def test_a_public_address_is_called(address):
    fake = Fake(addresses=[address])
    assert await _send(fake) == 200
    assert fake.sent[0][0] == address
    assert fake.sent[0][1].url.host == address


async def test_the_call_goes_to_the_checked_address():
    answers = [[PUBLIC], ["127.0.0.1"]]
    calls: list[str] = []

    async def rebinding(host: str) -> list[str]:
        calls.append(host)
        return answers.pop(0)

    fake = Fake()
    await webhook.send(
        URL + "#frag",
        b"{}",
        allow_hosts=[HOST],
        secret=None,
        resolve=rebinding,
        exchange=fake.exchange,
    )
    (address, request) = fake.sent[0]
    assert calls == [HOST]
    assert address == request.url.host == PUBLIC
    assert request.method == "POST"
    assert request.headers["host"] == HOST
    assert request.extensions["sni_hostname"] == HOST
    assert request.url.raw_path == b"/in/tok-123?k=a%2Fb&x=1"
    assert request.url.fragment == ""
    assert request.headers["content-type"] == "application/json"
    assert request.headers["user-agent"] == "Turbo-EA-Automations"
    assert request.content == b"{}"


@pytest.mark.parametrize(
    ("authority", "port", "header"),
    [(f"{HOST}:8443", 8443, f"{HOST}:8443"), (HOST, None, HOST), (f"{HOST}:443", None, HOST)],
)
async def test_another_port_is_called_on_an_allowed_host(authority, port, header):
    fake = Fake()
    await _send(fake, url=f"https://{authority}/x")
    request = fake.sent[0][1]
    assert (request.url.host, request.url.port) == (PUBLIC, port)  # None is 443
    assert request.headers["host"] == header
    assert request.extensions["sni_hostname"] == HOST


async def test_the_port_does_not_widen_the_list():
    fake = Fake(addresses=["10.0.0.1"])
    other = await _refusal(fake, url="https://other.example.com:8443/")
    assert other.code == "webhook_host_not_allowed"
    assert fake.resolved == []
    private = await _refusal(fake, url=f"https://{HOST}:8443/")
    assert private.code == "webhook_address_refused"
    assert fake.sent == []


# -- what is refused before anything is resolved --------------------------------


@pytest.mark.parametrize("allow", [(), ("other.example.com",)])
async def test_a_host_not_on_the_list_is_never_resolved(allow):
    fake = Fake()
    error = await _refusal(fake, allow=allow)
    assert (error.code, error.params) == ("webhook_host_not_allowed", {"host": HOST})
    assert (fake.resolved, fake.sent) == ([], [])


async def test_a_body_over_the_limit_is_not_sent():
    fake = Fake()
    assert await _send(fake, body=b"x" * 200_000) == 200
    error = await _refusal(fake, body=b"x" * 200_001)
    assert (error.code, error.params) == ("webhook_body_too_large", {"host": HOST})
    assert len(fake.sent) == 1


async def test_check_calls_nobody_and_refuses_what_send_refuses(monkeypatch):
    async def no_resolving(host):
        raise AssertionError("resolved")

    monkeypatch.setattr(webhook, "resolve_host", no_resolving)
    assert webhook.check(URL, b"{}", [HOST]) == HOST
    too_big = b"x" * 200_001
    for url, body, allow, code in [
        ("http://" + HOST, too_big, [], "webhook_url_invalid"),
        (URL, too_big, [], "webhook_host_not_allowed"),
        (URL, too_big, [HOST], "webhook_body_too_large"),
    ]:
        with pytest.raises(webhook.WebhookError) as caught:
            webhook.check(url, body, allow)
        assert caught.value.code == code


# -- the answer ----------------------------------------------------------------


@pytest.mark.parametrize("status", [200, 201, 204])
async def test_200_201_and_204_succeed(status):
    assert await _send(Fake(status)) == status


@pytest.mark.parametrize("status", [301, 302, 307, 308])
async def test_a_redirect_is_a_failure_and_is_not_followed(status):
    fake = Fake(status)
    error = await _refusal(fake)
    assert (error.code, error.params) == ("webhook_redirected", {"host": HOST})
    assert len(fake.sent) == 1


@pytest.mark.parametrize("status", [199, 400, 500])
async def test_a_status_outside_2xx_is_a_failure(status):
    error = await _refusal(Fake(status))
    assert (error.code, error.params) == ("webhook_rejected", {"host": HOST, "status": status})


@pytest.mark.parametrize(
    "failure",
    [httpx.ConnectError("to 93.184.216.34"), ssl.SSLError("bad certificate"), OSError("down")],
)
async def test_a_library_error_is_unreachable_and_says_nothing(failure):
    error = await _refusal(Fake(failure))
    assert (str(error), error.params) == ("webhook_unreachable", {"host": HOST})
    assert error.__suppress_context__


async def test_a_name_that_does_not_resolve_is_unreachable():
    async def unknown(host):
        raise OSError("Name or service not known")

    with pytest.raises(webhook.WebhookError, match="webhook_unreachable"):
        await webhook.send(URL, b"{}", allow_hosts=[HOST], secret=None, resolve=unknown)


async def test_the_ten_seconds_cover_resolution_and_answer(monkeypatch):
    assert webhook.TIMEOUT_SECONDS == 10
    monkeypatch.setattr(webhook, "TIMEOUT_SECONDS", 0.05)

    async def slow(*_args):
        await asyncio.sleep(5)

    fake = Fake()
    for resolve, exchange in [(slow, fake.exchange), (fake.resolve, slow)]:
        with pytest.raises(webhook.WebhookError) as caught:
            await webhook.send(
                URL, b"{}", allow_hosts=[HOST], secret=None, resolve=resolve, exchange=exchange
            )
        assert (caught.value.code, caught.value.params) == ("webhook_timeout", {"host": HOST})


async def test_the_system_resolver_gives_addresses():
    assert "127.0.0.1" in await webhook.resolve_host("localhost")


# -- signature -----------------------------------------------------------------


async def test_the_signature_is_over_the_bytes_sent():
    body = b"The quick brown fox jumps over the lazy dog"
    digest = "sha256=f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8"
    assert webhook.sign("key", body) == digest
    fake = Fake()
    await _send(fake, body=body, secret="key")
    await _send(fake, body=body)
    assert fake.sent[0][1].headers["x-signature-256"] == digest
    assert "x-signature-256" not in fake.sent[1][1].headers


# -- what is never written down ------------------------------------------------


async def test_nothing_about_the_address_is_logged(caplog):
    caplog.set_level(logging.INFO)
    errors = []
    await _send(Fake(), secret=SECRET)
    for fake, kwargs in [
        (Fake(302), {}),
        (Fake(500), {}),
        (Fake(httpx.ConnectError(URL)), {}),
        (Fake(addresses=["10.0.0.1"]), {}),
        (Fake(), {"allow": ()}),
        (Fake(), {"body": b"x" * 200_001}),
        (Fake(), {"url": URL + " "}),
    ]:
        errors.append(await _refusal(fake, secret=SECRET, **kwargs))
    said = caplog.text + "".join(f"{e} {e.params}" for e in errors)
    assert "tok-123" not in said
    assert SECRET not in said


# -- a host that does not answer -------------------------------------------------

DOWN = httpx.ConnectError("down")


async def test_three_failures_in_a_row_pause_the_host(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(webhook, "_now", lambda: clock[0])
    fake = Fake(DOWN, DOWN, 500, DOWN, DOWN, DOWN)

    # A status, even an error, clears the count.
    for _ in range(5):
        await _refusal(fake)
    assert webhook.paused(URL) is None
    await _refusal(fake)
    assert webhook.paused(URL) == HOST
    assert webhook.paused(f"https://{HOST}:8443/y") == HOST

    resolved = len(fake.resolved)
    error = await _refusal(fake)
    assert (error.code, error.params) == ("webhook_host_paused", {"host": HOST})
    assert len(fake.resolved) == resolved
    other = Fake()
    assert await _send(other, url="https://b.example/", allow=("b.example",)) == 200
    assert webhook.paused("https://b.example/") is None

    clock[0] += 299
    assert webhook.paused(URL) == HOST
    clock[0] += 1
    assert webhook.paused(URL) is None
    assert (await _refusal(fake)).code == "webhook_unreachable"
    assert webhook.paused(URL) == HOST

    clock[0] += 300
    assert await _send(Fake()) == 200
    await _refusal(fake)
    assert webhook.paused(URL) is None


async def test_timeouts_count_towards_the_pause_and_refused_addresses_do_not():
    refused = Fake(addresses=["10.0.0.1"])
    for _ in range(5):
        assert (await _refusal(refused)).code == "webhook_address_refused"
    assert webhook.paused(URL) is None
    for _ in range(3):
        await _refusal(Fake(TimeoutError()))
    assert webhook.paused(URL) == HOST


async def test_an_unusable_address_is_not_paused():
    assert webhook.paused("nonsense") is None


# -- the real connection, on loopback ------------------------------------------


def _certificate(tmp_path, name: str) -> tuple[str, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = dt.datetime.now(dt.UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_file, key_file = tmp_path / "cert.pem", tmp_path / "key.pem"
    cert_file.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return str(cert_file), str(key_file)


async def test_the_certificate_is_checked_against_the_name(tmp_path, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    # A proxy that would fail every call, were it read.
    for variable in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY"):
        monkeypatch.setenv(variable, "http://127.0.0.1:9")
    cert_file, key_file = _certificate(tmp_path, "hooks.test")
    server_context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    server_context.load_cert_chain(cert_file, key_file)
    names: list[str | None] = []
    server_context.sni_callback = lambda _socket, name, _context: names.append(name)
    heads: list[bytes] = []

    async def answer(reader, writer):
        heads.append(await reader.readuntil(b"\r\n\r\n"))
        # A body that never comes: a client that read it would hang.
        writer.write(b"HTTP/1.1 201 Created\r\nContent-Length: 1000\r\n\r\n")
        await writer.drain()
        await reader.read()
        writer.close()

    server = await asyncio.start_server(answer, "127.0.0.1", 0, ssl=server_context)
    port = server.sockets[0].getsockname()[1]
    trusted = ssl.create_default_context(cafile=cert_file)

    async def call(name: str, context: ssl.SSLContext | None) -> int:
        # The request is the one ``send`` built; only its destination moves to loopback,
        # which ``send`` itself would refuse.
        async def to_loopback(address: str, built: httpx.Request) -> int:
            built.url = built.url.copy_with(host="127.0.0.1")
            return await webhook.exchange(address, built, context=context)

        return await webhook.send(
            f"https://{name}:{port}/in/tok-123",
            b"{}",
            allow_hosts=[name],
            secret=None,
            resolve=Fake().resolve,
            exchange=to_loopback,
        )

    try:
        assert await asyncio.wait_for(call("hooks.test", trusted), 5) == 201
        assert names == ["hooks.test"]
        assert f"Host: hooks.test:{port}".encode() in heads[0]
        for name, context in [("other.test", trusted), ("hooks.test", None)]:
            with pytest.raises(webhook.WebhookError, match="webhook_unreachable"):
                await asyncio.wait_for(call(name, context), 5)
        assert len(heads) == 1
    finally:
        server.close()
    assert "tok-123" not in caplog.text


def test_the_default_tls_context_is_built_once():
    assert webhook._default_context() is webhook._default_context()
    assert webhook._default_context().verify_mode == ssl.CERT_REQUIRED
    assert webhook._default_context().check_hostname
