"""Which host names a webhook may be allowed to call."""

from __future__ import annotations

import pytest

from app.services.automations.webhook_url import normalise_host


@pytest.mark.parametrize(
    ("raw", "host"),
    [
        ("Hooks.Example.com.", "hooks.example.com"),
        ("  intranet  ", "intranet"),
        ("a-1.b2.example", "a-1.b2.example"),
        ("a" * 63 + ".example", "a" * 63 + ".example"),
        (".".join(["a" * 63] * 3 + ["a" * 61]), ".".join(["a" * 63] * 3 + ["a" * 61])),
    ],
)
def test_a_host_name_is_normalised(raw, host):
    assert normalise_host(raw) == host


@pytest.mark.parametrize(
    "raw",
    [
        "https://a.b",
        "a.b:8443",
        "a.b/x",
        "*.a.b",
        "10.0.0.1",
        "127.1",
        "2130706433",
        "0x7f000001",
        "[::1]",
        "::1",
        "",
        ".",
        "a..b",
        "a.b..",
        "-a.b",
        "a-.b",
        "a_b.c",
        "a b.c",
        "a.b\nc",
        "münchen.de",
        "\u212a.example",
        "a" * 64 + ".example",
        ".".join(["a" * 63] * 3 + ["a" * 62]),
    ],
)
def test_anything_else_is_not_a_host_name(raw):
    assert normalise_host(raw) is None
