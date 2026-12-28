"""The stored list of publishers trusted in the app (no DB): records that
cannot count are dropped for good, two writers never lose a record, and a
change nobody can log is taken back."""

from __future__ import annotations

import asyncio
import base64
import logging
import threading
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core import extension_trust_store as store
from app.core.extension_signing import (
    NAMED_ON_SERVER,
    BundleSigner,
    identify_bundle_signer,
    publisher_trust_sources,
)
from app.models.user import User
from app.schemas.extension_publishers import TrustPublisherIn
from app.services.extensions import community_catalog as cat
from app.services.extensions import publisher_actions as actions
from app.services.extensions import publisher_trust as pt
from tests.teax_helpers import (
    make_keypair,
    trust_community_key,
    trust_local_key,
    trust_publisher_in_app,
    trust_publisher_key,
    trust_test_key,
    use_trust_store,
)

PAYLOAD = b'{"key": "local-bob--jira"}'
VENDOR = make_keypair()[1]
KEY_REUSED = "another publisher already uses this key"


@pytest.fixture(autouse=True)
def path(monkeypatch, tmp_path, caplog):
    # Each test has its own event loop. Contending requests within it share one real lock.
    monkeypatch.setattr(actions, "_mutation_lock", asyncio.Lock())
    trust_test_key(monkeypatch, VENDOR)
    trust_community_key(monkeypatch, make_keypair()[1])
    trust_local_key(monkeypatch)
    monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", True)
    caplog.set_level(logging.WARNING, logger=pt.__name__)
    return use_trust_store(monkeypatch, tmp_path)


def signer(private) -> BundleSigner | None:
    return identify_bundle_signer(PAYLOAD, base64.b64encode(private.sign(PAYLOAD)).decode())


def messages(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == pt.__name__]


def entry(publisher: str, key: str) -> dict:
    return {"publisher": publisher, "publisher_key": key, "tier": "code"}


class TestPrune:
    @pytest.mark.parametrize("server_key", ["same", "different", "unusable"])
    @pytest.mark.parametrize("switched_on", [True, False])
    def test_a_record_hidden_by_a_server_entry_does_not_come_back(
        self, monkeypatch, caplog, server_key, switched_on
    ):
        bob, bob_pub = make_keypair()
        alice, alice_pub = make_keypair()
        trust_publisher_in_app("bob", bob_pub)
        trust_publisher_in_app("alice", alice_pub)
        assert signer(bob) == BundleSigner("publisher", "bob")

        listed = {"same": bob_pub, "different": make_keypair()[1], "unusable": "oops"}[server_key]
        trust_publisher_key(monkeypatch, "bob", listed)
        monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", switched_on)
        assert pt.prune() == [pt.DroppedRecord("bob", bob_pub, pt.SET_ON_SERVER, NAMED_ON_SERVER)]
        assert messages(caplog) == [
            "Dropped the trust in extension publisher 'bob': "
            "EXTENSION_LOCAL_PUBLIC_KEYS has an entry for this publisher"
        ]

        trust_local_key(monkeypatch)
        monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", True)
        assert publisher_trust_sources() == {"alice": "app"}
        assert signer(bob) is None
        assert signer(alice) == BundleSigner("publisher", "alice")

    @pytest.mark.parametrize("claimed_by", ["vendor", "community", "unnamed", "publisher"])
    @pytest.mark.parametrize("switched_on", [True, False])
    def test_a_record_whose_key_another_signer_holds(self, monkeypatch, claimed_by, switched_on):
        bob, bob_pub = make_keypair()
        trust_publisher_in_app("bob", bob_pub)
        monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", switched_on)
        with monkeypatch.context() as claim:
            if claimed_by == "vendor":
                trust_test_key(claim, bob_pub)
            elif claimed_by == "community":
                trust_community_key(claim, bob_pub)
            elif claimed_by == "unnamed":
                trust_local_key(claim, bob_pub)
            else:
                trust_publisher_key(claim, "alice", bob_pub)
            why = {
                "vendor": "it is a vendor key",
                "community": "it is a community key",
                "unnamed": "it is also listed as an unnamed key",
                "publisher": KEY_REUSED,
            }[claimed_by]
            assert pt.prune() == [pt.DroppedRecord("bob", bob_pub, "publisher_key_in_use", why)]
        assert store.load() == {}
        monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", True)
        assert signer(bob) is None

    @pytest.mark.parametrize("switched_on", [True, False])
    def test_nothing_to_drop_writes_nothing(self, monkeypatch, caplog, switched_on):
        trust_publisher_in_app("bob", make_keypair()[1])
        trust_publisher_key(monkeypatch, "alice", make_keypair()[1])
        monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", switched_on)
        before = store.load()
        saved: list[dict[str, store.TrustedPublisher]] = []
        monkeypatch.setattr(store, "save", saved.append)
        assert pt.prune() == []
        assert saved == []
        assert store.load() == before and set(before) == {"bob"}
        assert messages(caplog) == []

    def test_no_file_is_created(self, path):
        assert pt.prune() == []
        assert not path.exists()

    async def test_every_write_saves_the_pruned_list(self, monkeypatch, caplog):
        hidden = make_keypair()[1]
        trust_publisher_in_app("alice", hidden)
        trust_publisher_key(monkeypatch, "alice", make_keypair()[1])
        pt._add(entry("bob", make_keypair()[1]), "Ada")
        assert set(store.load()) == {"bob"}

        trust_publisher_in_app("alice", hidden)
        await pt.untrust("bob")
        assert store.load() == {}
        assert len(messages(caplog)) == 2


class TestTrustAgainstTheServerList:
    def test_a_publisher_the_server_names_with_no_usable_key(self, monkeypatch, path):
        """The record would be dropped at the next start: refused instead."""
        trust_publisher_key(monkeypatch, "bob", "oops")
        with pytest.raises(pt.TrustRefused) as refused:
            pt._add(entry("bob", make_keypair()[1]), "Ada")
        assert refused.value.code == "publisher_set_on_server"
        assert (refused.value.status, refused.value.message) == (
            409,
            "This publisher is set in EXTENSION_LOCAL_PUBLIC_KEYS on the server, so its trust "
            "can only be changed there.",
        )
        assert not path.exists()


class Pause:
    """Stops the first thread that has read the list until it is told to go on."""

    def __init__(self, monkeypatch):
        self.reached, self.go = threading.Event(), threading.Event()
        real = store.load_for_update
        first = threading.Lock()

        def load():
            records = real()
            if first.acquire(blocking=False):
                self.reached.set()
                assert self.go.wait(10)
            return records

        monkeypatch.setattr(store, "load_for_update", load)


def overlap(monkeypatch, first, second) -> None:
    """Run ``second`` while ``first`` sits between reading and saving the list."""
    pause = Pause(monkeypatch)
    one, two = threading.Thread(target=first), threading.Thread(target=second)
    one.start()
    assert pause.reached.wait(10)
    two.start()
    two.join(0.3)  # Only an unlocked writer can finish now.
    pause.go.set()
    for thread in (one, two):
        thread.join(10)
        assert not thread.is_alive()


class TestTwoWriters:
    ALICE, BOB, EVE = (make_keypair()[1] for _ in range(3))

    def test_two_added_at_once(self, monkeypatch):
        overlap(
            monkeypatch,
            lambda: pt._add(entry("alice", self.ALICE), "Ada"),
            lambda: pt._add(entry("bob", self.BOB), "Ada"),
        )
        assert set(store.load()) == {"alice", "bob"}

    def test_one_added_while_another_is_removed(self, monkeypatch):
        trust_publisher_in_app("eve", self.EVE)
        overlap(
            monkeypatch,
            lambda: pt._remove("eve"),
            lambda: pt._add(entry("bob", self.BOB), "Ada"),
        )
        assert set(store.load()) == {"bob"}

    def test_one_added_while_the_list_is_pruned(self, monkeypatch):
        trust_publisher_in_app("eve", VENDOR)
        overlap(monkeypatch, pt.prune, lambda: pt._add(entry("bob", self.BOB), "Ada"))
        assert set(store.load()) == {"bob"}

    def test_one_added_while_a_trust_is_undone(self, monkeypatch):
        added = pt._add(entry("alice", self.ALICE), "Ada")
        overlap(
            monkeypatch,
            lambda: pt.undo_trust(added),
            lambda: pt._add(entry("bob", self.BOB), "Ada"),
        )
        assert set(store.load()) == {"bob"}

    def test_one_added_while_a_removal_is_undone(self, monkeypatch):
        trust_publisher_in_app("eve", self.EVE)
        removed = pt._remove("eve")
        overlap(
            monkeypatch,
            lambda: pt.undo_untrust(removed),
            lambda: pt._add(entry("bob", self.BOB), "Ada"),
        )
        assert set(store.load()) == {"bob", "eve"}


class TestUndo:
    def test_a_trust_that_changed_nothing_has_nothing_to_undo(self):
        bob = make_keypair()[1]
        trust_publisher_in_app("bob", bob)
        again = pt._add(entry("bob", bob), "Ada")
        assert again.created is False
        pt.undo_trust(again)
        assert set(store.load()) == {"bob"}

    def test_a_newer_record_is_left_alone(self):
        added = pt._add(entry("bob", make_keypair()[1]), "Ada")
        newer = make_keypair()[1]
        trust_publisher_in_app("bob", newer)
        pt.undo_trust(added)
        assert store.load()["bob"].key == newer

    def test_undoing_a_trust_already_removed(self):
        added = pt._add(entry("bob", make_keypair()[1]), "Ada")
        store.save({})
        pt.undo_trust(added)
        assert store.load() == {}

    def test_a_removed_record_comes_back_as_it_was_unless_there_is_a_new_one(self):
        trust_publisher_in_app("bob", make_keypair()[1], trusted_by="Bo", trusted_at="then")
        before = store.load()
        removed = pt._remove("bob")
        assert store.load() == {}
        pt.undo_untrust(removed)
        assert store.load() == before

        newer = make_keypair()[1]
        trust_publisher_in_app("bob", newer)
        pt.undo_untrust(removed)
        assert store.load()["bob"].key == newer


@pytest.mark.parametrize("first_removes", [False, True], ids=["both-fail", "late-removal"])
async def test_audit_outcome_serializes_repeated_changes(monkeypatch, first_removes):
    """Neither two failed writes nor a late rollback may bring back a removed key."""
    key = make_keypair()[1]
    if first_removes:
        trust_publisher_in_app("bob", key)
    fingerprint = cat.fingerprint(key)
    assert fingerprint is not None
    payload = TrustPublisherIn(key="local-bob--jira", fingerprint=fingerprint)
    user = User(display_name="Ada")
    first, second = AsyncMock(spec=AsyncSession), AsyncMock(spec=AsyncSession)
    writing, waiting, release, finish = (asyncio.Event() for _ in range(4))
    second.commit.side_effect = waiting.set

    async def record(db, **kwargs):
        if db is first:
            writing.set()
            await release.wait()
            raise RuntimeError("first log unavailable")
        if not first_removes:
            await finish.wait()
            raise RuntimeError("second log unavailable")

    # Run the file work inline so only the two audit barriers and the mutation
    # lock can suspend this sequence after the second request commits.
    async def change_now(change, undo):
        return change()

    monkeypatch.setattr(pt, "_change", change_now)
    monkeypatch.setattr(actions.audit_log, "record", record)
    monkeypatch.setattr(pt, "installed_by_publisher", AsyncMock(return_value={}))
    listed = {**entry("bob", key), "key": payload.key, "name": "Jira"}
    monkeypatch.setattr(cat, "fresh_entry", AsyncMock(return_value=listed))

    async def later():
        if first_removes:
            await actions.grant(second, user, payload)
        await actions.remove(second, user, "bob")

    async with asyncio.timeout(10):
        early = asyncio.create_task(
            actions.remove(first, user, "bob")
            if first_removes
            else actions.grant(first, user, payload)
        )
        await writing.wait()
        late = asyncio.create_task(later())
        await waiting.wait()
        release.set()
        with pytest.raises(RuntimeError, match="first log unavailable"):
            await early
        finish.set()
        if first_removes:
            await late
        else:
            with pytest.raises(pt.TrustRefused) as refused:
                await late
            assert refused.value.code == pt.NOT_TRUSTED
        assert store.load() == {}


@pytest.mark.parametrize("failure", ["read", "secret", "malformed", "bad-record"])
def test_grant_cannot_overwrite_unreadable_store(monkeypatch, path, failure):
    trust_publisher_in_app("alice", make_keypair()[1])
    if failure == "malformed":
        path.write_text(store.seal("not json"))
    if failure == "bad-record":
        path.write_text(store.seal('{"alice": {}}'))
    before = path.read_bytes()
    with monkeypatch.context() as patch:
        if failure == "read":

            def fail_read(*args, **kwargs):
                raise OSError("transient read failure")

            patch.setattr(type(path), "read_text", fail_read)
        elif failure == "secret":
            patch.setattr(settings, "SECRET_KEY", "synthetic-other-instance")
        assert store.load() == {}
        with pytest.raises(OSError if failure == "read" else ValueError):
            pt._add(entry("bob", make_keypair()[1]), "Ada")
    assert path.read_bytes() == before
    if failure in ("read", "secret"):
        assert set(store.load()) == {"alice"}


class TestCancelledRequest:
    """The thread that writes cannot be cancelled; what it did is taken back."""

    async def cancel_during_write(self, monkeypatch, start) -> None:
        writing, go = threading.Event(), threading.Event()
        real = store.save
        saves = []

        def save(records):
            saves.append(set(records))
            if len(saves) == 1:
                writing.set()
                assert go.wait(10)
            real(records)

        monkeypatch.setattr(store, "save", save)
        request = asyncio.create_task(start())
        assert await asyncio.to_thread(writing.wait, 10)
        request.cancel()
        await asyncio.sleep(0)
        still_cleaning_up = not request.done()
        request.cancel()
        go.set()
        with pytest.raises(asyncio.CancelledError):
            await request
        assert still_cleaning_up
        assert len(saves) == 2

    async def test_a_trust_is_undone(self, monkeypatch):
        key = make_keypair()[1]

        async def fresh_entry(url, name):
            return entry("bob", key)

        monkeypatch.setattr(cat, "fresh_entry", fresh_entry)
        fingerprint = cat.fingerprint(key)
        assert fingerprint is not None
        await self.cancel_during_write(
            monkeypatch, lambda: pt.trust("u", "k", fingerprint, trusted_by="Ada")
        )
        assert store.load() == {}

    async def test_a_removal_is_undone(self, monkeypatch):
        trust_publisher_in_app("bob", make_keypair()[1])
        before = store.load()
        await self.cancel_during_write(monkeypatch, lambda: pt.untrust("bob"))
        assert store.load() == before

    async def test_a_refusal_after_the_cancellation_undoes_nothing(self, monkeypatch, caplog):
        started, go = threading.Event(), threading.Event()
        undone: list[object] = []

        def change():
            started.set()
            assert go.wait(10)
            raise pt.TrustRefused(pt.NOT_TRUSTED)

        request = asyncio.create_task(pt._change(change, undone.append))
        assert await asyncio.to_thread(started.wait, 10)
        request.cancel()
        go.set()
        with (
            caplog.at_level(logging.ERROR, logger="asyncio"),
            pytest.raises(asyncio.CancelledError),
        ):
            await request
        assert undone == []
        assert [r for r in caplog.records if r.name == "asyncio"] == []


@pytest.mark.parametrize("outcome", ["success", "failure", "cancel"])
async def test_readers_cannot_use_a_grant_before_audit_commit(monkeypatch, outcome):
    private, key = make_keypair()
    fingerprint = cat.fingerprint(key)
    assert fingerprint is not None
    payload = TrustPublisherIn(key="local-bob--jira", fingerprint=fingerprint)
    listed = {**entry("bob", key), "key": payload.key, "name": "Jira"}
    monkeypatch.setattr(cat, "fresh_entry", AsyncMock(return_value=listed))
    monkeypatch.setattr(pt, "installed_by_publisher", AsyncMock(return_value={}))
    monkeypatch.setattr(actions.audit_log, "record", AsyncMock())
    committing, release = asyncio.Event(), asyncio.Event()
    db = AsyncMock()
    commits = 0

    async def commit():
        nonlocal commits
        commits += 1
        if commits == 2:
            committing.set()
            await release.wait()
            if outcome == "failure":
                raise RuntimeError("audit commit failed")

    db.commit.side_effect = commit
    request = asyncio.create_task(actions.grant(db, User(display_name="Ada"), payload))
    async with asyncio.timeout(10):
        await committing.wait()
        try:
            assert signer(private) is None
            assert (await actions.list_publishers(AsyncMock())).items == []
            assert store.load() == {}
        finally:
            if outcome == "cancel":
                request.cancel()
            release.set()
            if outcome == "success":
                await request
            else:
                with pytest.raises(asyncio.CancelledError if outcome == "cancel" else RuntimeError):
                    await request
    assert signer(private) == (BundleSigner("publisher", "bob") if outcome == "success" else None)


async def test_list_reads_file_in_worker_after_releasing_transaction(monkeypatch):
    loop_thread = threading.get_ident()
    db = AsyncMock()
    released = False

    async def commit():
        nonlocal released
        released = True

    def read():
        assert released
        assert threading.get_ident() != loop_thread
        return []

    db.commit.side_effect = commit
    monkeypatch.setattr(pt, "installed_by_publisher", AsyncMock(return_value={}))
    monkeypatch.setattr(pt, "trusted", read)
    assert (await actions.list_publishers(db)).items == []


async def test_publication_failure_audit_finishes_despite_repeated_cancellation(monkeypatch):
    key = make_keypair()[1]
    fingerprint = cat.fingerprint(key)
    assert fingerprint is not None
    listed = {**entry("bob", key), "key": "local-bob--jira", "name": "Jira"}
    monkeypatch.setattr(cat, "fresh_entry", AsyncMock(return_value=listed))
    monkeypatch.setattr(pt, "installed_by_publisher", AsyncMock(return_value={}))
    real_save = store.save

    def fail_after_replacement(records):
        real_save(records)
        if "bob" in records:
            raise OSError("replacement interrupted")

    monkeypatch.setattr(store, "save", fail_after_replacement)
    logging_failure, release = asyncio.Event(), asyncio.Event()
    outcomes = []

    async def record(db, **kwargs):
        outcomes.append(kwargs.get("outcome", "success"))
        if kwargs.get("outcome") == "failure":
            logging_failure.set()
            await release.wait()

    monkeypatch.setattr(actions.audit_log, "record", record)
    db = AsyncMock()
    request = asyncio.create_task(
        actions.grant(
            db,
            User(display_name="Ada"),
            TrustPublisherIn(key=listed["key"], fingerprint=fingerprint),
        )
    )
    async with asyncio.timeout(10):
        await logging_failure.wait()
        assert store.load() == {}
        request.cancel()
        await asyncio.sleep(0)
        request.cancel()
        await asyncio.sleep(0)
        still_logging = not request.done()
        release.set()
        with pytest.raises((OSError, asyncio.CancelledError)):
            await request
    assert still_logging
    assert outcomes == ["success", "failure"]
    assert db.commit.await_count == 3
