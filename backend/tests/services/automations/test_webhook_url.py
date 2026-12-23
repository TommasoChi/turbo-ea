"""Which host names a webhook may be allowed to call, and which addresses name one."""

from __future__ import annotations

import pytest

from app.services.automations.webhook_url import host_of, normalise_host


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


@pytest.mark.parametrize(
    "url",
    [
        "https://hooks.example.com/x",
        "https://Hooks.Example.com.:443/x",
        "https://hooks.example.com:8443/x?a=1#frag",
        "https://hooks.example.com",
        "https://hooks.example.com:1/",
        "https://hooks.example.com:65535/",
        "https://hooks.example.com/" + "a" * (2000 - 26),
    ],
)
def test_the_host_of_a_usable_address(url):
    assert host_of(url) == "hooks.example.com"


@pytest.mark.parametrize(
    "url",
    [
        "http://h/",
        "ftp://h/",
        "https://user:pw@h/",
        "https://user@h/",
        "https://@h/",
        "https://h:0/",
        "https://h:70000/",
        "https://h:abc/",
        "https://h:/",
        "https://127.0.0.1/",
        "https://2130706433/",
        "https://[::1]/",
        "https://[/",
        "https:///x",
        "https:/h/x",
        "https://h/{{card.name}}",
        "https://h/a b",
        "https://h/a\tb",
        "https://h/a\nb",
        " https://h/",
        "https://h/\x00",
        "https://\u212a.example/",
        "https://münchen.de/",
        "https://h\\@evil.example/",
        "https://h/" + "a" * 1991,
        "nonsense",
        "",
    ],
)
def test_anything_else_is_not_a_usable_address(url):
    assert host_of(url) is None
