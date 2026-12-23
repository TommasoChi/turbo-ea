"""Whether a text is a usable webhook host. Pure and standard library only."""

from __future__ import annotations

import re

_LABEL = re.compile(r"[a-z0-9-]{1,63}")


def normalise_host(raw: str) -> str | None:
    """The host name as it is stored and compared (trimmed, lower case, no trailing dot), or
    ``None`` for anything else: a scheme, port, path, wildcard or IP address."""
    host = raw.strip()
    # Checked before lower(), which turns some non-ASCII letters into ASCII ones.
    if not host.isascii():
        return None
    host = host.lower().removesuffix(".")
    if len(host) > 253:
        return None
    labels = host.split(".")
    if not all(_LABEL.fullmatch(p) and p[0] != "-" and p[-1] != "-" for p in labels):
        return None
    # No top-level name is a number: such a host is an IPv4 address (127.1, 0x7f000001).
    if labels[-1].isdigit() or labels[-1].startswith("0x"):
        return None
    return host
