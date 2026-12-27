"""API tests for trusting a community publisher on the Extensions page."""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1 import extensions as ext_api
from app.config import settings
from app.core import extension_trust_store
from app.core.extension_signing import publisher_trust_sources, trusted_publishers
from app.models.extension import Extension
from app.schemas.extension_publishers import (
    PublisherPermissionError,
    PublisherRefusalError,
    PublisherWritePermissionError,
)
from app.services import audit_log
from app.services.extensions import community_catalog as cat
from app.services.extensions import publisher_trust
from app.services.extensions.registry import extension_registry
from tests.api import test_extensions_community_api as community
from tests.api.test_extensions_api import _audit_rows, make_admin, make_member
from tests.api.test_extensions_community_api import (
    CATALOG,
    CODE_KEY,
    DATA_KEY,
    INSTALL,
    STAMP,
    URL,
    apply,
    code_bundle,
    community_bundle,
    entry_for,
    install_via_catalogue,
    publish,
    revoke,
)
from tests.conftest import auth_headers, create_role, create_user
from tests.teax_helpers import (
    make_keypair,
    trust_local_key,
    trust_publisher_in_app,
    trust_publisher_key,
    use_trust_store,
)

PUBLISHERS = "/api/v1/admin/extensions/community/publishers"
MANAGE = "admin.manage_extensions"
TRUST = "admin.trust_extension_publishers"

# The fixtures of the community catalogue tests: its signing keys, and the
# fake host that also counts the sessions open at each request.
community_keys = community.keys
server = community.server


@pytest.fixture(autouse=True)
def _reset_registry():
    extension_registry.clear()
    yield
    extension_registry.clear()


@pytest.fixture
def keys(community_keys, monkeypatch, tmp_path):
    """The catalogue's keys, with nobody trusted: no server entry, no record."""
    trust_local_key(monkeypatch)
    monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", True)
    use_trust_store(monkeypatch, tmp_path)
    return {**community_keys, "print": cat.fingerprint(community_keys["bob_pub"])}


def publish_code(server, keys, *, listed_key: str | None = None, **index) -> None:
    raw = code_bundle(keys["bob"])
    entry = entry_for(raw, CODE_KEY, publisher_key=listed_key or keys["bob_pub"])
    publish(server, (raw, entry), **index)


async def post(client, user, fingerprint: str, key: str = CODE_KEY):
    return await client.post(
        PUBLISHERS, json={"key": key, "fingerprint": fingerprint}, headers=auth_headers(user)
    )


async def remove(client, user, publisher: str = "bob"):
    return await client.delete(f"{PUBLISHERS}/{publisher}", headers=auth_headers(user))


async def role_user(db, role: str, *permissions: str):
    await create_role(db, key=role, label=role, permissions=dict.fromkeys(permissions, True))
    return await create_user(db, email=f"{role}@example.com", role=role)


def assert_publisher_error_contract(res):
    from app.main import app as production_app

    method = res.request.method.lower()
    path = PUBLISHERS + ("/{publisher}" if method == "delete" else "")
    documented = production_app.openapi()["paths"][path][method]["responses"][str(res.status_code)]
    schema = documented["content"]["application/json"]["schema"]
    refs = {branch["$ref"] for branch in schema.get("anyOf", [schema])}
    model = PublisherRefusalError
    if isinstance(res.json()["detail"], str):
        model = PublisherPermissionError if method == "get" else PublisherWritePermissionError
    assert f"#/components/schemas/{model.__name__}" in refs
    model.model_validate(res.json())


def refusal(res) -> tuple[int, str]:
    assert_publisher_error_contract(res)
    detail = res.json()["detail"]
    assert set(detail) == {"code", "message"}
    if detail["code"] in publisher_trust.REFUSALS:
        assert detail["message"] == publisher_trust.REFUSALS[detail["code"]][1]
    return res.status_code, detail["code"]


async def assert_refusal_logged(db, user_email: str, code: str, fingerprint: str) -> None:
    (row,) = await _audit_rows(db, "admin.extension.publisher.")
    assert row.action == "admin.extension.publisher.trusted"
    assert (row.category, row.outcome) == ("admin", "failure")
    assert row.actor_email == user_email
    assert (row.target_type, row.target_id, row.target_label) == ("extension", CODE_KEY, CODE_KEY)
    assert row.details == {"context": {"refusal": code, "fingerprint": fingerprint}}


async def assert_nothing_trusted(db, **expected: str) -> None:
    assert publisher_trust_sources() == expected
    assert await _audit_rows(db, "admin.extension.publisher.") == []


async def test_removed_grant_stays_removed(client, db, keys, server, monkeypatch):
    admin = await make_admin(db)
    publish_code(server, keys)
    grant = await post(client, admin, keys["print"])
    assert grant.status_code == 201
    publisher = grant.json()["publisher"]
    trust_publisher_key(monkeypatch, "zoe", make_keypair()[1])
    monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", False)
    listed = await client.get(PUBLISHERS, headers=auth_headers(admin))
    assert [(item["publisher"], item["source"]) for item in listed.json()["items"]] == [
        ("zoe", "server")
    ]
    assert (await remove(client, admin, publisher)).status_code == 204
    monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", True)
    monkeypatch.setattr(extension_trust_store, "_cache", None)
    publisher_trust.prune()
    assert publisher not in trusted_publishers()
    assert publisher_trust_sources() == {"zoe": "server"}


@pytest.mark.parametrize(("store_url", "tab"), [("", "Installed"), (URL, "Store")])
async def test_refusal_names_the_available_tab(
    client, db, keys, server, monkeypatch, store_url, tab
):
    monkeypatch.setattr(settings, "EXTENSION_STORE_URL", store_url)
    admin = await make_admin(db)
    publish_code(server, keys)
    rejected = await client.post(INSTALL, json={"key": CODE_KEY}, headers=auth_headers(admin))
    assert rejected.status_code == 409
    assert f"Community section of the {tab} tab" in rejected.json()["detail"]["message"]


class TestTrust:
    async def test_trust_then_install_with_no_server_entry(self, client, db, keys, server):
        admin = await make_admin(db)
        publish_code(server, keys)
        refused = await client.post(INSTALL, json={"key": CODE_KEY}, headers=auth_headers(admin))
        assert refused.status_code == 409
        assert refused.json()["detail"]["code"] == "publisher_not_trusted"
        listed = await client.get(CATALOG, headers=auth_headers(admin))
        assert listed.json()["in_app_trust"] is True
        (item,) = listed.json()["items"]
        assert (item["publisher_trust"], item["publisher_trust_source"]) == ("untrusted", None)

        before = datetime.now(UTC) - timedelta(seconds=1)
        res = await post(client, admin, item["publisher_key_fingerprint"])
        assert res.status_code == 201, res.text
        body = res.json()
        trusted_at = datetime.fromisoformat(body.pop("trusted_at"))
        assert before <= trusted_at <= datetime.now(UTC)
        assert trusted_at.microsecond == 0
        assert body == {
            "publisher": "bob",
            "fingerprint": keys["print"],
            "source": "app",
            "trusted_by": admin.display_name,
            "extensions": [],
        }
        assert extension_trust_store.load() == {
            "bob": extension_trust_store.TrustedPublisher(
                keys["bob_pub"], admin.display_name, trusted_at.isoformat()
            )
        }
        # No connection was held while the index was downloaded.
        assert set(server.open_at_request) == {0}

        listed = await client.get(CATALOG, headers=auth_headers(admin))
        (item,) = listed.json()["items"]
        assert (item["publisher_trust"], item["publisher_trust_source"]) == ("trusted", "app")

        assert settings.EXTENSION_LOCAL_PUBLIC_KEYS == ""
        install = await install_via_catalogue(client, db, admin, CODE_KEY)
        assert install.status == "previewed", install.error_message
        await apply(client, db, admin, install)
        assert install.status == "installed", install.error_message

    async def test_it_is_logged(self, client, db, keys, server):
        admin = await make_admin(db)
        publish_code(server, keys)
        email = admin.email
        assert (await post(client, admin, keys["print"])).status_code == 201
        (row,) = await _audit_rows(db, "admin.extension.publisher.")
        assert row.action == "admin.extension.publisher.trusted"
        assert (row.category, row.outcome) == ("admin", "success")
        assert row.actor_email == email
        assert (row.target_type, row.target_id, row.target_label) == ("publisher", "bob", "bob")
        assert row.details == {
            "context": {
                "fingerprint": keys["print"],
                "extension": "Jira sync",
                "reference": CODE_KEY,
            }
        }

    async def test_trusting_again_changes_nothing(self, client, db, keys, server):
        admin = await make_admin(db)
        publish_code(server, keys)
        first = await post(client, admin, keys["print"])
        stored = extension_trust_store.load()
        stamp = extension_trust_store.TRUST_STORE_PATH.stat().st_ino
        again = await post(client, admin, keys["print"])
        assert (first.status_code, again.status_code) == (201, 200)
        assert again.json() == first.json()
        assert extension_trust_store.load() == stored
        assert extension_trust_store.TRUST_STORE_PATH.stat().st_ino == stamp
        assert len(await _audit_rows(db, "admin.extension.publisher.")) == 1

    async def test_a_publisher_already_trusted_on_the_server(
        self, client, db, keys, server, monkeypatch
    ):
        admin = await make_admin(db)
        publish_code(server, keys)
        trust_publisher_key(monkeypatch, "bob", keys["bob_pub"])
        res = await post(client, admin, keys["print"])
        assert res.status_code == 200
        assert res.json() == {
            "publisher": "bob",
            "fingerprint": keys["print"],
            "source": "server",
            "trusted_by": None,
            "trusted_at": None,
            "extensions": [],
        }
        assert extension_trust_store.load() == {}
        await assert_nothing_trusted(db, bob="server")

    async def test_other_trusted_publishers_are_kept(self, client, db, keys, server):
        admin = await make_admin(db)
        publish_code(server, keys)
        trust_publisher_in_app("alice", make_keypair()[1])
        assert (await post(client, admin, keys["print"])).status_code == 201
        assert publisher_trust_sources() == {"alice": "app", "bob": "app"}

    async def test_writes_do_not_overwrite_each_other(self, keys, monkeypatch):
        """Two administrators at once: both publishers end up trusted."""
        entries = {
            name: {"publisher": name, "publisher_key": make_keypair()[1], "tier": "code"}
            for name in ("alice", "bob", "carol", "dave")
        }

        async def fresh_entry(url, key):
            return entries[key]

        monkeypatch.setattr(cat, "fresh_entry", fresh_entry)

        async def grant(name, entry):
            fingerprint = cat.fingerprint(entry["publisher_key"])
            assert fingerprint is not None
            await publisher_trust.trust(URL, name, fingerprint, trusted_by="Ada")

        await asyncio.gather(*(grant(name, entry) for name, entry in entries.items()))
        assert set(publisher_trust_sources()) == set(entries)


class TestTrustRefusals:
    @pytest.mark.parametrize(
        "permissions", [(MANAGE,), ("inventory.view",)], ids=["manages-extensions", "viewer"]
    )
    async def test_needs_its_own_permission(self, client, db, keys, server, permissions):
        user = await role_user(db, "ops", *permissions)
        publish_code(server, keys)
        res = await post(client, user, keys["print"])
        assert res.status_code == 403
        assert "code" not in res.json()["detail"]
        assert server.requested == []
        await assert_nothing_trusted(db)

    async def test_the_permission_is_enough(self, client, db, keys, server):
        user = await role_user(db, "security", TRUST)
        publish_code(server, keys)
        assert (await post(client, user, keys["print"])).status_code == 201
        headers = auth_headers(user)
        assert (await client.get(PUBLISHERS, headers=headers)).status_code == 403
        install = await client.post(INSTALL, json={"key": CODE_KEY}, headers=headers)
        assert install.status_code == 403
        assert (await remove(client, user)).status_code == 204

    async def test_switched_off(self, client, db, keys, server, monkeypatch):
        admin = await make_admin(db)
        publish_code(server, keys)
        monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", False)
        assert refusal(await post(client, admin, keys["print"])) == (403, "in_app_trust_disabled")
        assert server.requested == []
        assert extension_trust_store.load() == {}
        await assert_nothing_trusted(db)

    async def test_the_library_is_switched_off(self, client, db, keys, server, monkeypatch):
        admin = await make_admin(db)
        monkeypatch.setattr(settings, "EXTENSION_COMMUNITY_URL", "")
        assert refusal(await post(client, admin, keys["print"])) == (404, "community_disabled")

    async def test_a_cached_index_is_not_enough(self, client, db, keys, server):
        admin = await make_admin(db)
        publish_code(server, keys)
        listed = await client.get(CATALOG, headers=auth_headers(admin))
        assert len(listed.json()["items"]) == 1
        server.routes[URL] = (500, b"", {})
        assert refusal(await post(client, admin, keys["print"])) == (502, "catalogue_unreachable")
        await assert_nothing_trusted(db)

    async def test_not_listed(self, client, db, keys, server):
        admin = await make_admin(db)
        publish(server)
        assert refusal(await post(client, admin, keys["print"])) == (404, "not_in_catalogue")
        await assert_nothing_trusted(db)

    @pytest.mark.parametrize("what", ["key", "version", "publisher"])
    async def test_revoked_since_the_cached_copy(self, client, db, keys, server, what):
        admin = await make_admin(db)
        publish_code(server, keys)
        await client.get(CATALOG, headers=auth_headers(admin))
        index: dict[str, Any] = {
            "key": {"revoked": [revoke(CODE_KEY)]},
            "version": {"revoked": [revoke(CODE_KEY, ["1.0.0"])]},
            "publisher": {
                "revoked_publishers": [
                    {"publisher": "bob", "reason": "Key leaked.", "revoked_at": STAMP}
                ]
            },
        }[what]
        publish_code(server, keys, **index)
        assert refusal(await post(client, admin, keys["print"])) == (409, "revoked")
        # The library said no; that is no sign of tampering, so no log row.
        await assert_nothing_trusted(db)

    async def test_a_data_pack(self, client, db, keys, server):
        admin = await make_admin(db)
        raw = community_bundle(keys["community"])
        publish(server, (raw, entry_for(raw, DATA_KEY)))
        res = await post(client, admin, keys["print"], DATA_KEY)
        assert refusal(res) == (400, "not_a_full_extension")
        await assert_nothing_trusted(db)

    async def test_the_key_changed_since_it_was_shown(self, client, db, keys, server):
        admin = await make_admin(db)
        publish_code(server, keys, listed_key=make_keypair()[1])
        email = admin.email
        assert refusal(await post(client, admin, keys["print"])) == (409, "fingerprint_mismatch")
        assert publisher_trust_sources() == {}
        await assert_refusal_logged(db, email, "fingerprint_mismatch", keys["print"])

    @pytest.mark.parametrize("source", ["server", "app"])
    async def test_already_trusted_with_another_key(
        self, client, db, keys, server, monkeypatch, source
    ):
        admin = await make_admin(db)
        publish_code(server, keys)
        other = make_keypair()[1]
        if source == "server":
            trust_publisher_key(monkeypatch, "bob", other)
        else:
            trust_publisher_in_app("bob", other)
        before = extension_trust_store.load()
        email = admin.email
        assert refusal(await post(client, admin, keys["print"])) == (409, "publisher_key_mismatch")
        assert extension_trust_store.load() == before
        assert publisher_trust_sources() == {"bob": source}
        await assert_refusal_logged(db, email, "publisher_key_mismatch", keys["print"])

    async def test_the_server_names_it_with_no_usable_key(
        self, client, db, keys, server, monkeypatch
    ):
        admin = await make_admin(db)
        publish_code(server, keys)
        trust_publisher_key(monkeypatch, "bob", "oops")
        assert refusal(await post(client, admin, keys["print"])) == (409, "publisher_set_on_server")
        assert extension_trust_store.load() == {}
        await assert_nothing_trusted(db)

    @pytest.mark.parametrize("signer", ["unnamed", "publisher"])
    async def test_a_key_another_signer_uses(self, client, db, keys, server, monkeypatch, signer):
        admin = await make_admin(db)
        publish_code(server, keys)
        if signer == "unnamed":
            trust_local_key(monkeypatch, keys["bob_pub"])
        else:
            trust_publisher_key(monkeypatch, "alice", keys["bob_pub"])
        email = admin.email
        assert refusal(await post(client, admin, keys["print"])) == (400, "publisher_key_unusable")
        assert extension_trust_store.load() == {}
        assert publisher_trust_sources() == ({"alice": "server"} if signer == "publisher" else {})
        await assert_refusal_logged(db, email, "publisher_key_unusable", keys["print"])

    async def test_a_posted_key_is_ignored(self, client, db, keys, server):
        """A client cannot steer which key is trusted."""
        admin = await make_admin(db)
        publish_code(server, keys)
        res = await client.post(
            PUBLISHERS,
            json={
                "key": CODE_KEY,
                "fingerprint": keys["print"],
                "publisher": "mallory",
                "publisher_key": make_keypair()[1],
            },
            headers=auth_headers(admin),
        )
        assert res.status_code == 201
        assert {p: r.key for p, r in extension_trust_store.load().items()} == {
            "bob": keys["bob_pub"]
        }

    @pytest.mark.parametrize(
        "body",
        [
            {"key": "../etc", "fingerprint": "ab"},
            {"key": CODE_KEY},
            {"key": CODE_KEY, "fingerprint": ""},
            {"key": CODE_KEY, "fingerprint": "a" * 101},
            {"fingerprint": "ab"},
        ],
        ids=["bad-key", "no-fingerprint", "empty-fingerprint", "long-fingerprint", "no-key"],
    )
    async def test_rejects_a_malformed_body(self, client, db, keys, server, body):
        admin = await make_admin(db)
        res = await client.post(PUBLISHERS, json=body, headers=auth_headers(admin))
        assert res.status_code == 422
        assert server.requested == []


class TestUntrust:
    async def test_removes_the_record_and_logs_it(self, client, db, keys):
        admin = await make_admin(db)
        other = make_keypair()[1]
        trust_publisher_in_app("alice", other)
        trust_publisher_in_app("bob", keys["bob_pub"])
        email = admin.email
        res = await remove(client, admin)
        assert (res.status_code, res.content) == (204, b"")
        assert publisher_trust_sources() == {"alice": "app"}
        assert set(extension_trust_store.load()) == {"alice"}
        (row,) = await _audit_rows(db, "admin.extension.publisher.")
        assert row.action == "admin.extension.publisher.untrusted"
        assert (row.category, row.outcome) == ("admin", "success")
        assert row.actor_email == email
        assert (row.target_type, row.target_id, row.target_label) == ("publisher", "bob", "bob")
        assert row.details == {"context": {"fingerprint": keys["print"]}}

    async def test_allowed_while_switched_off(self, client, db, keys, monkeypatch):
        admin = await make_admin(db)
        trust_publisher_in_app("bob", keys["bob_pub"])
        monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", False)
        assert (await remove(client, admin)).status_code == 204
        assert extension_trust_store.load() == {}

    async def test_needs_its_own_permission(self, client, db, keys):
        user = await role_user(db, "ops", MANAGE)
        trust_publisher_in_app("bob", keys["bob_pub"])
        assert (await remove(client, user)).status_code == 403
        await assert_nothing_trusted(db, bob="app")

    async def test_not_trusted(self, client, db, keys):
        admin = await make_admin(db)
        assert refusal(await remove(client, admin)) == (404, "publisher_not_trusted")
        await assert_nothing_trusted(db)

    async def test_set_on_the_server(self, client, db, keys, monkeypatch):
        admin = await make_admin(db)
        trust_publisher_key(monkeypatch, "bob", keys["bob_pub"])
        assert refusal(await remove(client, admin)) == (409, "publisher_set_on_server")
        await assert_nothing_trusted(db, bob="server")

    @pytest.mark.parametrize(
        "publisher",
        ["Bob", "a--b", "-bob", "bob-", "bo_b", "bob%0A", "b" * 40],
        ids=["upper", "double-hyphen", "leading", "trailing", "underscore", "newline", "long"],
    )
    async def test_rejects_what_is_no_publisher_name(self, client, db, keys, publisher):
        admin = await make_admin(db)
        assert (await remove(client, admin, publisher)).status_code == 422

    @pytest.mark.parametrize("publisher", ["b", "7-of-9", "b" * 39])
    async def test_accepts_every_publisher_name(self, client, db, keys, publisher):
        admin = await make_admin(db)
        trust_publisher_in_app(publisher, keys["bob_pub"])
        assert (await remove(client, admin, publisher)).status_code == 204
        assert extension_trust_store.load() == {}


class TestAChangeThatCannotBeLogged:
    """The trust and its Security-log row are one outcome."""

    @pytest.fixture
    async def failing_client(self, app):
        """Answers an unhandled error with the 500 a browser would get."""
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            yield c

    @pytest.fixture(params=["record", "commit"])
    def break_log(self, request, db, monkeypatch):
        """Make recording the row, or committing it, fail once ``armed``."""

        def arm():
            real_record = audit_log.record

            async def boom(*args, **kwargs):
                raise RuntimeError("no log")

            async def record(*args, **kwargs):
                await real_record(*args, **kwargs)
                monkeypatch.setattr(db, "commit", boom)

            monkeypatch.setattr(audit_log, "record", boom if request.param == "record" else record)

        return arm

    async def test_a_trust_is_undone(self, failing_client, db, keys, server, break_log, caplog):
        admin = await make_admin(db)
        publish_code(server, keys)
        trust_publisher_in_app("alice", make_keypair()[1])
        break_log()
        res = await post(failing_client, admin, keys["print"])
        assert res.status_code == 500
        assert "Not publishing a publisher trust change: it could not be logged" in caplog.messages
        await assert_nothing_trusted(db, alice="app")

    async def test_a_removal_is_undone(self, failing_client, db, keys, break_log, caplog):
        admin = await make_admin(db)
        trust_publisher_in_app("bob", keys["bob_pub"])
        before = extension_trust_store.load()
        break_log()
        res = await remove(failing_client, admin)
        assert res.status_code == 500
        assert "Undoing a publisher trust change: it could not be logged" in caplog.messages
        assert extension_trust_store.load() == before
        await assert_nothing_trusted(db, bob="app")


class TestInstalledExtensions:
    """``publisher_trusted`` on the list of installed extensions."""

    LIST = "/api/v1/admin/extensions"

    @pytest.fixture
    async def installed(self, db):
        for key in ("sample-ext", "local-tool", "community-bob--iso", "local-bob--jira"):
            db.add(Extension(key=key, name=key, version="1.0.0", status="installed", manifest={}))
        await db.flush()

    async def trusted_flags(self, client, admin) -> dict[str, bool | None]:
        res = await client.get(self.LIST, headers=auth_headers(admin))
        assert res.status_code == 200, res.text
        return {row["key"]: row["publisher_trusted"] for row in res.json()}

    OTHERS = {"sample-ext": None, "local-tool": None, "community-bob--iso": None}

    async def test_follows_the_trust(self, client, db, keys, installed, monkeypatch):
        admin = await make_admin(db)
        assert await self.trusted_flags(client, admin) == {**self.OTHERS, "local-bob--jira": False}
        trust_publisher_in_app("bob", keys["bob_pub"])
        assert await self.trusted_flags(client, admin) == {**self.OTHERS, "local-bob--jira": True}
        monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", False)
        assert await self.trusted_flags(client, admin) == {**self.OTHERS, "local-bob--jira": False}
        monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", True)
        assert (await remove(client, admin)).status_code == 204
        assert await self.trusted_flags(client, admin) == {**self.OTHERS, "local-bob--jira": False}
        trust_publisher_key(monkeypatch, "bob", keys["bob_pub"])
        assert await self.trusted_flags(client, admin) == {**self.OTHERS, "local-bob--jira": True}

    async def test_the_trusted_publishers_are_read_once(
        self, client, db, keys, installed, monkeypatch
    ):
        admin = await make_admin(db)
        reads = Mock(return_value={"bob": None})
        monkeypatch.setattr(ext_api, "trusted_publishers", reads)
        flags = await self.trusted_flags(client, admin)
        assert flags["local-bob--jira"] is True
        reads.assert_called_once_with()

    async def test_the_answers_to_a_change_carry_it(self, client, db, keys, installed):
        admin = await make_admin(db)
        trust_publisher_in_app("bob", keys["bob_pub"])
        url = f"{self.LIST}/local-bob--jira"
        res = await client.put(
            f"{url}/enabled", json={"enabled": False}, headers=auth_headers(admin)
        )
        assert (res.status_code, res.json()["publisher_trusted"]) == (200, True)
        assert (await remove(client, admin)).status_code == 204
        res = await client.delete(url, headers=auth_headers(admin))
        assert (res.status_code, res.json()["publisher_trusted"]) == (200, False)


class TestList:
    @pytest.fixture
    async def installed(self, db):
        for key, name, status in (
            ("local-bob--zeta", "Zeta", "failed"),
            ("local-bob--jira", "Jira sync", "installed"),
            ("local-bob--gone", "Gone", "removed"),
            ("local-tool", "Our tool", "installed"),
            ("community-bob--iso", "ISO", "installed"),
            ("local-mallory--x", "X", "failed"),
        ):
            db.add(Extension(key=key, name=name, version="1.2.0", status=status, manifest={}))
        await db.flush()

    async def test_lists_both_sources(self, client, db, keys, installed, monkeypatch):
        user = await role_user(db, "ops", MANAGE)
        alice = make_keypair()[1]
        # Trusted out of order: the list is sorted by name.
        trust_publisher_in_app("bob", keys["bob_pub"])
        trust_publisher_in_app("aaron", alice, trusted_by=None, trusted_at=None)
        zoe = make_keypair()[1]
        trust_publisher_key(monkeypatch, "zoe", zoe)
        # A record shadowed by a server entry shows as the server's.
        trust_publisher_in_app("zoe", make_keypair()[1])
        res = await client.get(PUBLISHERS, headers=auth_headers(user))
        assert res.status_code == 200, res.text
        nobody: dict[str, Any] = {"trusted_by": None, "trusted_at": None, "extensions": []}
        assert res.json() == {
            "in_app_trust": True,
            "items": [
                {
                    "publisher": "aaron",
                    "fingerprint": cat.fingerprint(alice),
                    "source": "app",
                    **nobody,
                },
                {
                    "publisher": "bob",
                    "fingerprint": keys["print"],
                    "source": "app",
                    "trusted_by": "Ada Admin",
                    "trusted_at": "2026-12-24T10:00:00+00:00",
                    "extensions": [
                        {"key": "local-bob--jira", "name": "Jira sync", "version": "1.2.0"},
                        {"key": "local-bob--zeta", "name": "Zeta", "version": "1.2.0"},
                    ],
                },
                {
                    "publisher": "zoe",
                    "fingerprint": cat.fingerprint(zoe),
                    "source": "server",
                    **nobody,
                },
            ],
        }

    async def test_the_answer_to_a_trust_names_what_is_installed(
        self, client, db, keys, server, installed
    ):
        admin = await make_admin(db)
        publish_code(server, keys)
        res = await post(client, admin, keys["print"])
        assert [e["key"] for e in res.json()["extensions"]] == [
            "local-bob--jira",
            "local-bob--zeta",
        ]

    async def test_switched_off_only_server_entries_are_trusted(
        self, client, db, keys, server, monkeypatch
    ):
        admin = await make_admin(db)
        trust_publisher_in_app("bob", keys["bob_pub"])
        trust_publisher_key(monkeypatch, "zoe", make_keypair()[1])
        monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", False)
        body = (await client.get(PUBLISHERS, headers=auth_headers(admin))).json()
        assert body["in_app_trust"] is False
        assert [i["publisher"] for i in body["items"]] == ["zoe"]

        publish_code(server, keys)
        catalogue = (await client.get(CATALOG, headers=auth_headers(admin))).json()
        assert catalogue["in_app_trust"] is False
        (item,) = catalogue["items"]
        assert (item["publisher_trust"], item["publisher_trust_source"]) == ("untrusted", None)

    async def test_member_is_refused(self, client, db, keys):
        member = await make_member(db)
        res = await client.get(PUBLISHERS, headers=auth_headers(member))
        assert res.status_code == 403


async def test_grant_persistence_failure_is_compensated_and_audited(
    client, db, keys, server, monkeypatch
):
    admin = await make_admin(db)
    publish_code(server, keys)
    trust_publisher_in_app("alice", make_keypair()[1])
    original_save = extension_trust_store.save

    def fail_grant(records):
        if "bob" in records:
            raise OSError("synthetic persistence failure")
        original_save(records)

    monkeypatch.setattr(extension_trust_store, "save", fail_grant)
    with pytest.raises(OSError, match="synthetic persistence failure"):
        await post(client, admin, keys["print"])
    assert set(extension_trust_store.load()) == {"alice"}
    rows = await _audit_rows(db, "admin.extension.publisher.trusted")
    assert {row.outcome for row in rows} == {"success", "failure"}
    failed = next(row for row in rows if row.outcome == "failure")
    assert failed.details["context"]["refusal"] == "persistence_failed"


async def test_unreadable_volume_after_prepare_still_audits_failure(
    client, db, keys, server, monkeypatch, caplog
):
    admin = await make_admin(db)
    publish_code(server, keys)
    real_load = extension_trust_store.load_for_update
    original = OSError("private-volume-publication")
    calls = 0

    def unreadable_after_prepare():
        nonlocal calls
        calls += 1
        if calls == 1:
            return real_load()
        if calls == 2:
            raise original
        raise OSError("private-volume-compensation")

    monkeypatch.setattr(extension_trust_store, "load_for_update", unreadable_after_prepare)
    with pytest.raises(OSError) as failed:
        await post(client, admin, keys["print"])
    rows = await _audit_rows(db, "admin.extension.publisher.trusted")
    assert {row.outcome for row in rows} == {"success", "failure"}
    failure = next(row for row in rows if row.outcome == "failure")
    assert failure.details["context"]["refusal"] == "persistence_failed"
    assert failed.value is original
    assert "Publisher trust compensation failed" in caplog.text
    assert "private-volume" not in caplog.text
    assert extension_trust_store.load() == {}


@pytest.mark.parametrize("manage", [False, True], ids=["trust-only", "manage-and-trust"])
@pytest.mark.parametrize("existing", [False, True], ids=["created", "repeated"])
async def test_grant_response_respects_management_permission(
    client, db, keys, server, monkeypatch, manage, existing
):
    user = await role_user(db, "security", TRUST, *([MANAGE] if manage else []))
    publish_code(server, keys)
    db.add(
        Extension(
            key=CODE_KEY,
            name="Private disabled install",
            version="1.0.0",
            status="disabled",
            manifest={},
        )
    )
    await db.flush()
    if existing:
        trust_publisher_in_app(
            "bob", keys["bob_pub"], trusted_by="Other grantor", trusted_at="2026-01-01T00:00:00Z"
        )
    lookup = AsyncMock(wraps=publisher_trust.installed_by_publisher)
    monkeypatch.setattr(publisher_trust, "installed_by_publisher", lookup)
    response = await post(client, user, keys["print"])
    assert response.status_code == (200 if existing else 201)
    result = response.json()
    assert {k: result[k] for k in ("publisher", "fingerprint", "source")} == {
        "publisher": "bob",
        "fingerprint": keys["print"],
        "source": "app",
    }
    if manage:
        lookup.assert_awaited_once()
        assert result["extensions"] == [
            {"key": CODE_KEY, "name": "Private disabled install", "version": "1.0.0"}
        ]
        assert result["trusted_by"] == ("Other grantor" if existing else user.display_name)
        assert result["trusted_at"]
    else:
        lookup.assert_not_called()
        assert result["extensions"] == []
        assert result["trusted_by"] is None and result["trusted_at"] is None


@pytest.mark.parametrize(
    "fingerprint",
    ["private audit text", "0000 " * 15 + "0000", "AAAA " * 15 + "AAAA", "0000 " * 15 + "0000\n"],
)
async def test_refusal_audit_accepts_only_canonical_fingerprints(
    client, db, keys, server, fingerprint
):
    admin = await make_admin(db)
    publish_code(server, keys)
    assert refusal(await post(client, admin, fingerprint)) == (409, "fingerprint_mismatch")
    (row,) = await _audit_rows(db, "admin.extension.publisher.trusted")
    expected = {"refusal": "fingerprint_mismatch"}
    if fingerprint == "0000 " * 15 + "0000":
        expected["fingerprint"] = fingerprint
    assert row.outcome == "failure"
    assert row.details == {"context": expected}


@pytest.mark.parametrize("method", ["get", "post", "delete"])
async def test_publisher_rbac_error_matches_documented_shape(client, db, keys, method):
    user = await role_user(db, "contract-denied")
    if method == "post":
        res = await post(client, user, keys["print"])
    elif method == "delete":
        res = await remove(client, user)
    else:
        res = await client.get(PUBLISHERS, headers=auth_headers(user))
    assert res.status_code == 403
    assert res.json() == {"detail": "Insufficient permissions"}
    assert_publisher_error_contract(res)


def test_publisher_openapi_distinguishes_method_errors_and_proven_output_lengths():
    from app.main import app as production_app

    schema = production_app.openapi()
    operations = schema["paths"]
    get = operations[PUBLISHERS]["get"]["responses"]
    post = operations[PUBLISHERS]["post"]["responses"]
    delete = operations[PUBLISHERS + "/{publisher}"]["delete"]["responses"]
    assert get["403"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/PublisherPermissionError"
    }
    assert {
        node["$ref"] for node in post["403"]["content"]["application/json"]["schema"]["anyOf"]
    } == {
        "#/components/schemas/PublisherWritePermissionError",
        "#/components/schemas/PublisherRefusalError",
    }
    assert {"400", "404", "409", "502"} <= post.keys()
    assert "fingerprint_mismatch" in post["409"]["description"]
    assert "publisher_not_trusted" in delete["404"]["description"]
    assert "publisher_set_on_server" in delete["409"]["description"]
    assert "400" not in get and "502" not in delete
    fields = schema["components"]["schemas"]["TrustedPublisherOut"]["properties"]
    assert fields["publisher"]["maxLength"] == 39
    assert fields["fingerprint"]["minLength"] == fields["fingerprint"]["maxLength"] == 79
    for name in ("trusted_by", "trusted_at"):
        assert all("maxLength" not in branch for branch in fields[name]["anyOf"])
    installed = schema["components"]["schemas"]["PublisherExtensionOut"]["properties"]
    assert {name: installed[name]["maxLength"] for name in ("key", "name", "version")} == {
        "key": 64,
        "name": 255,
        "version": 32,
    }


@pytest.mark.parametrize("method", ["post", "delete"])
async def test_cookie_cross_origin_publisher_write_matches_contract(
    client, db, keys, monkeypatch, method
):
    user = await role_user(db, "cookie-publisher-admin", MANAGE, TRUST)
    token = auth_headers(user)["Authorization"].removeprefix("Bearer ")
    monkeypatch.setattr(settings, "ALLOWED_ORIGINS", [])
    client.cookies.set("access_token", token)
    url = PUBLISHERS + ("/bob" if method == "delete" else "")
    kwargs = {"json": {"key": CODE_KEY, "fingerprint": keys["print"]}} if method == "post" else {}
    response = await client.request(
        method, url, headers={"Origin": "https://foreign.invalid"}, **kwargs
    )
    assert response.status_code == 403
    assert response.json() == {"detail": "Cross-origin request refused"}
    assert_publisher_error_contract(response)
    read = await client.get(PUBLISHERS, headers={"Origin": "https://foreign.invalid"})
    assert read.status_code == 200
    client.cookies.clear()


@pytest.mark.parametrize(
    ("name", "valid"),
    [
        ("a", True),
        ("bob-team", True),
        ("a" * 39, True),
        ("a" * 40, False),
        ("bad--name", False),
        ("-bad", False),
        ("bad-", False),
        ("BOB", False),
        ("bob\n", False),
    ],
)
def test_documented_publisher_pattern_matches_both_trust_sources(name, valid):
    from app.main import app as production_app

    documented = production_app.openapi()["components"]["schemas"]["TrustedPublisherOut"][
        "properties"
    ]["publisher"]
    assert bool(extension_trust_store.PUBLISHER_PATTERN.fullmatch(name)) is valid
    assert bool(re.search(documented["pattern"], name)) is valid


def test_cross_origin_publisher_error_is_documented_only_for_writes():
    assert (
        PublisherPermissionError.model_json_schema()["properties"]["detail"]["const"]
        == "Insufficient permissions"
    )
    assert set(
        PublisherWritePermissionError.model_json_schema()["properties"]["detail"]["enum"]
    ) == {"Insufficient permissions", "Cross-origin request refused"}
    from app.main import app as production_app

    schema = production_app.openapi()
    delete = schema["paths"][PUBLISHERS + "/{publisher}"]["delete"]["responses"]["403"]
    assert delete["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/PublisherWritePermissionError"
    }


async def test_fingerprint_100_characters_reaches_real_refusal(client, db, keys, server):
    admin = await make_admin(db)
    publish_code(server, keys)
    response = await post(client, admin, "a" * 100)
    assert refusal(response) == (409, "fingerprint_mismatch")
    assert server.requested


@pytest.mark.parametrize(("length", "status"), [(64, 404), (65, 422)])
async def test_publisher_request_key_length_boundary(client, db, keys, server, length, status):
    admin = await make_admin(db)
    publish(server)
    response = await post(client, admin, keys["print"], "a" * length)
    assert response.status_code == status
    if length == 64:
        assert refusal(response) == (404, "not_in_catalogue")
        assert server.requested
    else:
        assert any(error["loc"] == ["body", "key"] for error in response.json()["detail"])
        assert server.requested == []
