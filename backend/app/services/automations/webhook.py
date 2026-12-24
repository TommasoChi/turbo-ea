"""The one place a rule calls another system from. It knows no card, rule or database.

Only ``https`` to a listed host name whose every address is public; the connection goes to the
address that was checked, so a second DNS answer changes nothing. Nothing here logs, and no error
carries the address, the secret, the body or the text of an answer.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import ipaddress
import socket
import ssl
import time
from collections.abc import Awaitable, Callable, Collection, Sequence
from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.services.automations.webhook_url import host_of

TIMEOUT_SECONDS = 10
MAX_BODY_BYTES = 200_000
PAUSE_AFTER = 3
PAUSE_SECONDS = 300

Resolver = Callable[[str], Awaitable[list[str]]]
Exchange = Callable[[str, httpx.Request], Awaitable[int]]

_NAT64 = ipaddress.IPv6Network("64:ff9b::/96")

# Per process, like the rest of the engine's state: calls in a row without an answer, and until
# when a host is left alone. A host that answers slowly never pauses.
_unanswered: dict[str, int] = {}
_paused_until: dict[str, float] = {}
_now = time.monotonic


class WebhookError(Exception):
    """A refused or failed call. Its text is its code."""

    def __init__(self, code: str, params: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.params = params or {}


def _refused(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return True
    target: ipaddress.IPv4Address | ipaddress.IPv6Address = ip
    # Two IPv6 forms are judged on the IPv4 address inside them, and on nothing else.
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            target = ip.ipv4_mapped
        elif ip in _NAT64:
            target = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    # is_global alone leaves in IPv4 multicast and, for IPv6, anything that is not "private".
    return (
        not target.is_global
        or target.is_multicast
        or target.is_reserved
        or getattr(target, "is_site_local", False)
    )


def vetted(addresses: Sequence[str]) -> str:
    """The address to connect to; refused when there is none or any of them is not public."""
    if not addresses or any(_refused(a) for a in addresses):
        raise WebhookError("webhook_address_refused")
    return addresses[0]


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def check(url: str, body: bytes, allow_hosts: Collection[str]) -> str:
    """The host, after what can be refused without resolving or calling anybody."""
    host = host_of(url)
    if host is None:
        raise WebhookError("webhook_url_invalid")
    if host not in allow_hosts:
        raise WebhookError("webhook_host_not_allowed", {"host": host})
    if len(body) > MAX_BODY_BYTES:
        raise WebhookError("webhook_body_too_large", {"host": host})
    return host


def paused(url: str) -> str | None:
    """The host of the address when it is being left alone now."""
    host = host_of(url)
    return host if host is not None and _paused_until.get(host, 0) > _now() else None


def _count_unanswered(host: str) -> None:
    # The count stays up through a pause, so the first silence after it pauses again.
    _unanswered[host] = _unanswered.get(host, 0) + 1
    if _unanswered[host] >= PAUSE_AFTER:
        _paused_until[host] = _now() + PAUSE_SECONDS


async def resolve_host(host: str) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


@lru_cache(maxsize=1)
def _default_context() -> ssl.SSLContext:
    """Public CAs only, the environment ignored. Built once: it parses the CA bundle."""
    return httpx.create_ssl_context(trust_env=False)


async def exchange(
    address: str, request: httpx.Request, *, context: ssl.SSLContext | None = None
) -> int:
    """Send ``request``, whose URL already holds ``address``, and read the status only."""
    # The transport and not AsyncClient: it follows no redirect, keeps no cookie and logs no
    # request line with the whole address. trust_env=False: HTTPS_PROXY would resolve the name.
    async with httpx.AsyncHTTPTransport(
        verify=context or _default_context(), trust_env=False
    ) as transport:
        response = await transport.handle_async_request(request)
        await response.aclose()
        return response.status_code


def _request(url: str, host: str, address: str, body: bytes, secret: str | None) -> httpx.Request:
    port = urlsplit(url).port or 443
    headers = {
        "Host": host if port == 443 else f"{host}:{port}",
        "Content-Type": "application/json",
        "User-Agent": "Turbo-EA-Automations",
    }
    if secret is not None:
        headers["X-Signature-256"] = sign(secret, body)
    return httpx.Request(
        "POST",
        httpx.URL(url).copy_with(host=address, port=port, fragment=None),
        headers=headers,
        content=body,
        extensions={"sni_hostname": host},  # the certificate is checked against the name
    )


async def send(
    url: str,
    body: bytes,
    *,
    allow_hosts: Collection[str],
    secret: str | None,
    resolve: Resolver = resolve_host,
    exchange: Exchange = exchange,
) -> int:
    """POST ``body`` and return the 2xx status, or raise :class:`WebhookError`."""
    host = check(url, body, allow_hosts)
    params = {"host": host}
    if paused(url):
        raise WebhookError("webhook_host_paused", params)
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            address = vetted(await resolve(host))
            status = await exchange(address, _request(url, host, address, body, secret))
    except WebhookError as error:
        raise WebhookError(error.code, params) from None
    except TimeoutError:
        _count_unanswered(host)
        raise WebhookError("webhook_timeout", params) from None
    except Exception:  # a library's message can name the address
        _count_unanswered(host)
        raise WebhookError("webhook_unreachable", params) from None
    _unanswered.pop(host, None)
    _paused_until.pop(host, None)
    if 300 <= status < 400:
        raise WebhookError("webhook_redirected", params)
    if not 200 <= status < 300:
        raise WebhookError("webhook_rejected", {**params, "status": status})
    return status
