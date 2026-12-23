"""Integration tests for the /events endpoints.

These tests require a PostgreSQL test database and an HTTP test client.
"""

from __future__ import annotations

import asyncio
import json
import uuid

import pytest

from app.core.permissions import VIEWER_PERMISSIONS
from app.core.security import create_access_token
from app.models.event import Event
from app.services import card_watch
from app.services.event_bus import event_bus
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_user,
)


@pytest.fixture
async def events_env(db):
    """Prerequisite data for event tests."""
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(
        db,
        key="viewer",
        label="Viewer",
        permissions=VIEWER_PERMISSIONS,
    )
    await create_card_type(db, key="Application", label="Application")
    admin = await create_user(db, email="admin@test.com", role="admin")
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    card = await create_card(
        db,
        card_type="Application",
        name="Event App",
        user_id=admin.id,
    )
    return {
        "admin": admin,
        "viewer": viewer,
        "card": card,
    }


async def _insert_event(
    db,
    *,
    event_type="card.updated",
    card_id=None,
    user_id=None,
    entity_type=None,
    entity_id=None,
):
    """Insert an event directly into the DB."""
    ev = Event(
        event_type=event_type,
        card_id=card_id,
        user_id=user_id,
        entity_type=entity_type,
        entity_id=entity_id,
        data={"detail": "test event"},
    )
    db.add(ev)
    await db.flush()
    return ev


# ---------------------------------------------------------------
# GET /events  (list — requires admin.events permission)
# ---------------------------------------------------------------


class TestListEvents:
    async def test_admin_can_list_events(self, client, db, events_env):
        admin = events_env["admin"]
        card = events_env["card"]
        await _insert_event(db, card_id=card.id, user_id=admin.id)
        await _insert_event(
            db,
            event_type="card.created",
            card_id=card.id,
            user_id=admin.id,
        )

        resp = await client.get(
            "/api/v1/events",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) >= 2

    async def test_viewer_cannot_list_events(self, client, db, events_env):
        viewer = events_env["viewer"]
        resp = await client.get(
            "/api/v1/events",
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 403

    async def test_filter_by_card_id(self, client, db, events_env):
        admin = events_env["admin"]
        card = events_env["card"]
        await _insert_event(db, card_id=card.id, user_id=admin.id)

        resp = await client.get(
            f"/api/v1/events?card_id={card.id}",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1
        for ev in data:
            assert ev["card_id"] == str(card.id)

    async def test_event_includes_user_info(self, client, db, events_env):
        admin = events_env["admin"]
        card = events_env["card"]
        await _insert_event(db, card_id=card.id, user_id=admin.id)

        resp = await client.get(
            "/api/v1/events",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1
        assert data[0]["user_id"] == str(admin.id)

    async def test_extension_event_includes_generic_entity_reference(self, client, db, events_env):
        admin = events_env["admin"]
        entity_id = uuid.uuid4()
        await _insert_event(
            db,
            event_type="ext.swot-analysis.analysis.updated",
            entity_type="ext.swot-analysis.analysis",
            entity_id=entity_id,
            user_id=admin.id,
        )

        resp = await client.get(
            "/api/v1/events",
            headers=auth_headers(admin),
        )

        assert resp.status_code == 200
        event = next(
            item
            for item in resp.json()
            if item["event_type"] == "ext.swot-analysis.analysis.updated"
        )
        assert event["card_id"] is None
        assert event["entity_type"] == "ext.swot-analysis.analysis"
        assert event["entity_id"] == str(entity_id)

    async def test_unauthenticated_returns_401(self, client, db, events_env):
        resp = await client.get("/api/v1/events")
        assert resp.status_code == 401


# ---------------------------------------------------------------
# GET /events/stream — per-subscriber visibility filter
# ---------------------------------------------------------------


class TestEventStreamVisibility:
    """Unit tests for the pure `_event_visible_to` predicate that gates which
    bus messages each SSE subscriber receives. No live connection needed."""

    def test_admin_sees_everything(self):
        from app.api.v1.events import _event_visible_to

        # An audit / ops-sensitive event (break-glass operator email in payload).
        ops_msg = {
            "event": "ops.rescue_access_granted",
            "data": {"operator_email": "op@vendor.example", "reason": "incident"},
        }
        assert _event_visible_to(True, ops_msg, "any-user-id") is True

    def test_non_admin_does_not_see_ops_event(self):
        from app.api.v1.events import _event_visible_to

        ops_msg = {
            "event": "ops.rescue_access_granted",
            "data": {"operator_email": "op@vendor.example"},
        }
        assert _event_visible_to(False, ops_msg, "user-123") is False

    def test_non_admin_does_not_see_card_event(self):
        from app.api.v1.events import _event_visible_to

        card_msg = {"event": "card.updated", "data": {"detail": "x"}, "card_id": "c1"}
        assert _event_visible_to(False, card_msg, "user-123") is False

    @pytest.mark.parametrize("event", ["stakeholder.added", "stakeholder.removed"])
    def test_only_the_full_audit_stream_sees_stakeholder_events(self, event):
        from app.api.v1.events import _event_visible_to

        msg = {"event": event, "data": {"user_id": "assignee"}}
        assert _event_visible_to(False, msg, "assignee") is False
        assert _event_visible_to(True, msg, "assignee") is True

    def test_non_admin_sees_own_notification(self):
        from app.api.v1.events import _event_visible_to

        msg = {"event": "notification.created", "data": {"user_id": "user-123"}}
        assert _event_visible_to(False, msg, "user-123") is True

    def test_non_admin_does_not_see_others_notification(self):
        from app.api.v1.events import _event_visible_to

        msg = {"event": "notification.created", "data": {"user_id": "someone-else"}}
        assert _event_visible_to(False, msg, "user-123") is False

    def test_non_admin_missing_data_is_withheld(self):
        from app.api.v1.events import _event_visible_to

        assert _event_visible_to(False, {"event": "x"}, "user-123") is False
        assert _event_visible_to(False, {"event": "x", "data": None}, "user-123") is False


# ---------------------------------------------------------------
# GET /events/stream — ``scope`` and the filter applied at publish
# ---------------------------------------------------------------


class _FakeRequest:
    def __init__(self, token: str) -> None:
        self.cookies = {"access_token": token}
        self.headers: dict[str, str] = {}
        self.query_params: dict[str, str] = {}

    async def is_disconnected(self) -> bool:
        return False


async def _open(db, monkeypatch, user, **kwargs):
    """Open the real stream for ``user`` (route called directly — the ASGI test
    transport buffers a response until it ends, and a stream never ends).
    Returns (body iterator, hello)."""
    from app.api.v1 import events
    from tests.seams import session_factory_for

    monkeypatch.setattr(events, "async_session", session_factory_for(db))
    response = await events.event_stream(
        _FakeRequest(create_access_token(user.id, user.role)), **kwargs
    )
    body = response.body_iterator
    hello = await _read(body)
    assert hello["event"] == "event.stream.hello"
    return body, hello


async def _read(body) -> dict:
    chunk = await asyncio.wait_for(body.__anext__(), timeout=5)
    text = chunk if isinstance(chunk, str) else chunk.decode()
    return json.loads(text[len("data: ") : -2])


async def _first_after(body, user) -> dict:
    """Publish a notification addressed to ``user`` and return the first
    message the stream sends: it is the notification unless something
    published before it got through."""
    await event_bus.publish("notification.created", {"user_id": str(user.id), "title": "Hi"})
    return await _read(body)


@pytest.fixture
def _registry():
    card_watch._reset_for_tests()
    yield
    card_watch._reset_for_tests()


@pytest.mark.usefixtures("_registry")
class TestEventStreamScope:
    async def test_scope_self_withholds_card_events_from_an_events_admin(
        self, db, monkeypatch, events_env
    ):
        admin = events_env["admin"]
        body, _hello = await _open(db, monkeypatch, admin, scope="self")
        try:
            await event_bus.publish("card.updated", {"name": "x"}, card_id=events_env["card"].id)
            first = await _first_after(body, admin)
            assert first["event"] == "notification.created"
            assert first["data"]["user_id"] == str(admin.id)
        finally:
            await body.aclose()

    async def test_scope_self_withholds_another_users_notification(
        self, db, monkeypatch, events_env
    ):
        admin = events_env["admin"]
        body, _hello = await _open(db, monkeypatch, admin, scope="self")
        try:
            await event_bus.publish(
                "notification.created", {"user_id": str(events_env["viewer"].id)}
            )
            first = await _first_after(body, admin)
            assert first["data"]["user_id"] == str(admin.id)
        finally:
            await body.aclose()

    async def test_scope_all_is_the_default_and_unchanged_for_an_admin(
        self, db, monkeypatch, events_env
    ):
        admin = events_env["admin"]
        body, _hello = await _open(db, monkeypatch, admin)
        try:
            await event_bus.publish("card.updated", {"name": "x"}, card_id=events_env["card"].id)
            first = await _first_after(body, admin)
            assert first["event"] == "card.updated"
            assert first["card_id"] == str(events_env["card"].id)
        finally:
            await body.aclose()

    @pytest.mark.parametrize("scope", ["all", "self"])
    async def test_a_non_admin_gets_only_their_own_events_either_way(
        self, db, monkeypatch, events_env, scope
    ):
        viewer = events_env["viewer"]
        body, _hello = await _open(db, monkeypatch, viewer, scope=scope)
        try:
            await event_bus.publish("card.updated", {"name": "x"}, card_id=events_env["card"].id)
            await event_bus.publish("ops.rescue_access_granted", {"operator_email": "o@x.example"})
            await event_bus.publish(
                "notification.created", {"user_id": str(events_env["admin"].id)}
            )
            first = await _first_after(body, viewer)
            assert first["event"] == "notification.created"
            assert first["data"]["user_id"] == str(viewer.id)
        finally:
            await body.aclose()

    @pytest.mark.parametrize(
        ("role", "scope", "expected"),
        [
            ("viewer", "self", "notification.created"),
            ("viewer", "all", "notification.created"),
            ("admin", "self", "notification.created"),
            ("admin", "all", "stakeholder.added"),
        ],
    )
    async def test_stakeholder_audit_on_a_watched_card(
        self, db, monkeypatch, events_env, role, scope, expected
    ):
        user = events_env[role]
        card_id = events_env["card"].id
        body, hello = await _open(db, monkeypatch, user, scope=scope)
        try:
            card_watch.set_watch(hello["stream_id"], user.id, [card_id])
            deferred = []
            await event_bus.publish(
                "stakeholder.added",
                {"user_id": str(user.id), "role": "responsible"},
                card_id=card_id,
                deferred_messages=deferred,
            )
            (audit,) = deferred
            event_bus.fanout(audit)

            ping = await _read(body)
            assert ping["event"] == "event.stream.card_changed"
            assert ping["card_id"] == str(card_id)
            assert set(ping) == {"event", "card_id", "timestamp"}
            first = await _first_after(body, user)
            assert first["event"] == expected
            assert first["data"]["user_id"] == str(user.id)
        finally:
            await body.aclose()

    async def test_withheld_events_are_never_queued(self, db, monkeypatch, events_env):
        """More withheld events than the stream's queue holds: filtered at
        publish, they neither wake nor drop the stream."""
        admin = events_env["admin"]
        body, hello = await _open(db, monkeypatch, admin, scope="self")
        try:
            for i in range(300):
                await event_bus.publish("card.updated", {"n": i})
            first = await _first_after(body, admin)
            assert first["event"] == "notification.created"
            assert card_watch.owns_stream(hello["stream_id"], admin.id)
        finally:
            await body.aclose()

    async def test_an_invalid_scope_is_422(self, client, events_env):
        resp = await client.get(
            "/api/v1/events/stream?scope=everything", headers=auth_headers(events_env["admin"])
        )
        assert resp.status_code == 422

    async def test_the_scope_parameter_is_documented(self):
        from app.main import app

        params = app.openapi()["paths"]["/api/v1/events/stream"]["get"]["parameters"]
        (scope,) = [p for p in params if p["name"] == "scope"]
        assert scope["in"] == "query"
        assert scope["schema"]["default"] == "all"
        assert sorted(scope["schema"]["enum"]) == ["all", "self"]

    async def test_a_stream_that_falls_behind_ends(self, db, monkeypatch, events_env):
        admin = events_env["admin"]
        body, hello = await _open(db, monkeypatch, admin, scope="all")
        # Nobody reads: the stream's 256-deep queue fills and the bus drops it.
        for i in range(257):
            await event_bus.publish("card.updated", {"n": i})
        with pytest.raises(StopAsyncIteration):
            await asyncio.wait_for(body.__anext__(), timeout=5)
        # The response ended through the stream's ``finally``: its watch
        # registration is gone, so a reconnect starts clean.
        assert not card_watch.owns_stream(hello["stream_id"], admin.id)


# ---------------------------------------------------------------
# GET /events/stream — a client that stops reading is given up on
# ---------------------------------------------------------------

_SEND_TIMEOUT_LOGGER = "app.api.v1.events"
_START = {"type": "http.response.start", "status": 200}
_FINAL = {"type": "http.response.body", "body": b"", "more_body": False}


def _body_frame(body: bytes) -> dict:
    return {"type": "http.response.body", "body": body, "more_body": True}


class _RecordingSend:
    """An ASGI ``send`` that records every message. ``hang_on_body`` makes every
    body send block forever (a client that stopped reading); ``delay`` makes it
    slow; ``raise_on_body`` makes it raise."""

    def __init__(self, *, hang_on_body=False, delay=0.0, raise_on_body=None) -> None:
        self.messages: list[dict] = []
        self.hang_on_body = hang_on_body
        self.delay = delay
        self.raise_on_body = raise_on_body

    async def __call__(self, message) -> None:
        if message["type"] == "http.response.body" and message["more_body"]:
            if self.hang_on_body:
                await asyncio.Event().wait()
            if self.raise_on_body is not None:
                raise self.raise_on_body
            if self.delay:
                await asyncio.sleep(self.delay)
        self.messages.append(
            {k: v for k, v in message.items() if k != "headers"}
            if message["type"] == "http.response.start"
            else message
        )


def _tracked(chunks, *, then_raise=None):
    """An async generator over ``chunks`` that records whether its ``finally``
    ran (``state["closed"]``)."""
    state = {"closed": False}

    async def gen():
        try:
            for chunk in chunks:
                yield chunk
            if then_raise is not None:
                raise then_raise
        finally:
            state["closed"] = True

    return gen(), state


def _timeout_warnings(caplog) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == _SEND_TIMEOUT_LOGGER and r.levelname == "WARNING"
    ]


class TestEventStreamSendTimeout:
    async def test_the_default_bound_is_sixty_seconds(self):
        from app.api.v1 import events

        assert events.STREAM_SEND_TIMEOUT_SECONDS == 60

    async def test_a_reading_client_gets_every_frame_then_the_end(self, monkeypatch, caplog):
        from app.api.v1 import events

        monkeypatch.setattr(events, "STREAM_SEND_TIMEOUT_SECONDS", 1)
        body, state = _tracked(["data: one\n\n", b"data: two\n\n", "data: é\n\n"])
        response = events.EventStreamResponse(body, media_type="text/event-stream")
        send = _RecordingSend()

        await response.stream_response(send)

        assert send.messages == [
            _START,
            _body_frame(b"data: one\n\n"),
            _body_frame(b"data: two\n\n"),
            _body_frame("data: é\n\n".encode()),
            _FINAL,
        ]
        assert state["closed"] is True
        assert _timeout_warnings(caplog) == []

    async def test_the_start_message_carries_status_and_headers(self):
        from app.api.v1 import events

        body, _state = _tracked([])
        response = events.EventStreamResponse(
            body, status_code=200, media_type="text/event-stream", headers={"X-A": "b"}
        )
        seen: list[dict] = []

        async def send(message):
            seen.append(message)

        await response.stream_response(send)

        assert seen[0] == {
            "type": "http.response.start",
            "status": 200,
            "headers": response.raw_headers,
        }
        assert (b"x-a", b"b") in response.raw_headers
        assert seen[1:] == [_FINAL]

    async def test_a_client_that_stops_reading_is_given_up_on(self, monkeypatch, caplog):
        from app.api.v1 import events

        monkeypatch.setattr(events, "STREAM_SEND_TIMEOUT_SECONDS", 0.05)
        body, state = _tracked(["data: one\n\n", "data: two\n\n"])
        response = events.EventStreamResponse(body, media_type="text/event-stream")
        send = _RecordingSend(hang_on_body=True)

        await asyncio.wait_for(response.stream_response(send), timeout=5)

        # No body frame got through, and no final frame was attempted.
        assert send.messages == [_START]
        assert state["closed"] is True
        assert _timeout_warnings(caplog) == [
            "Event stream closed: the client accepted no data for 0.05 seconds"
        ]

    async def test_a_slow_but_reading_client_is_not_cut(self, monkeypatch, caplog):
        from app.api.v1 import events

        monkeypatch.setattr(events, "STREAM_SEND_TIMEOUT_SECONDS", 1)
        body, state = _tracked(["data: one\n\n", "data: two\n\n"])
        response = events.EventStreamResponse(body, media_type="text/event-stream")
        send = _RecordingSend(delay=0.05)

        await response.stream_response(send)

        assert send.messages == [
            _START,
            _body_frame(b"data: one\n\n"),
            _body_frame(b"data: two\n\n"),
            _FINAL,
        ]
        assert state["closed"] is True
        assert _timeout_warnings(caplog) == []

    async def test_a_timeout_inside_the_body_is_not_a_send_timeout(self, monkeypatch, caplog):
        """The bound wraps ``send`` only: a TimeoutError the generator raises
        propagates like any other error from it."""
        from app.api.v1 import events

        monkeypatch.setattr(events, "STREAM_SEND_TIMEOUT_SECONDS", 1)
        body, state = _tracked(["data: one\n\n"], then_raise=TimeoutError("upstream"))
        response = events.EventStreamResponse(body, media_type="text/event-stream")
        send = _RecordingSend()

        with pytest.raises(TimeoutError, match="^upstream$"):
            await response.stream_response(send)

        assert send.messages == [_START, _body_frame(b"data: one\n\n")]
        assert state["closed"] is True
        assert _timeout_warnings(caplog) == []

    async def test_a_timeout_raised_by_send_itself_propagates(self, monkeypatch, caplog):
        """Only the bound's own expiry is a send timeout."""
        from app.api.v1 import events

        monkeypatch.setattr(events, "STREAM_SEND_TIMEOUT_SECONDS", 1)
        body, state = _tracked(["data: one\n\n", "data: two\n\n"])
        response = events.EventStreamResponse(body, media_type="text/event-stream")
        send = _RecordingSend(raise_on_body=TimeoutError("server"))

        with pytest.raises(TimeoutError, match="^server$"):
            await response.stream_response(send)

        assert send.messages == [_START]
        assert state["closed"] is True
        assert _timeout_warnings(caplog) == []

    async def test_an_iterator_without_aclose_is_streamed(self, monkeypatch):
        from app.api.v1 import events

        monkeypatch.setattr(events, "STREAM_SEND_TIMEOUT_SECONDS", 1)

        class _Plain:
            def __init__(self) -> None:
                self.items = [b"data: one\n\n"]

            def __aiter__(self):
                return self

            async def __anext__(self):
                if not self.items:
                    raise StopAsyncIteration
                return self.items.pop(0)

        response = events.EventStreamResponse(_Plain(), media_type="text/event-stream")
        assert not hasattr(response.body_iterator, "aclose")
        send = _RecordingSend()

        await response.stream_response(send)

        assert send.messages == [_START, _body_frame(b"data: one\n\n"), _FINAL]


@pytest.mark.usefixtures("_registry")
class TestEventStreamRouteSendTimeout:
    async def test_the_route_returns_the_bounded_response(self, db, monkeypatch, events_env):
        from app.api.v1 import events
        from tests.seams import session_factory_for

        monkeypatch.setattr(events, "async_session", session_factory_for(db))
        admin = events_env["admin"]
        response = await events.event_stream(
            _FakeRequest(create_access_token(admin.id, admin.role))
        )
        try:
            assert type(response) is events.EventStreamResponse
            assert response.media_type == "text/event-stream"
            assert response.headers["content-type"] == "text/event-stream; charset=utf-8"
            assert response.headers["cache-control"] == "no-cache"
            assert response.headers["connection"] == "keep-alive"
            assert response.headers["x-accel-buffering"] == "no"
        finally:
            await response.body_iterator.aclose()

    async def test_a_stalled_stream_releases_its_watch_and_its_subscription(
        self, db, monkeypatch, events_env, caplog
    ):
        from app.api.v1 import events
        from tests.seams import session_factory_for

        monkeypatch.setattr(events, "async_session", session_factory_for(db))
        monkeypatch.setattr(events, "STREAM_SEND_TIMEOUT_SECONDS", 0.05)
        admin = events_env["admin"]
        before = len(event_bus._subscribers)
        response = await events.event_stream(
            _FakeRequest(create_access_token(admin.id, admin.role))
        )
        stream_ids: list[str] = []

        async def send(message):
            if message["type"] == "http.response.body" and message["more_body"]:
                # The hello is built: the stream is registered and subscribed.
                hello = json.loads(message["body"].decode()[len("data: ") : -2])
                stream_ids.append(hello["stream_id"])
                assert card_watch.owns_stream(hello["stream_id"], admin.id)
                assert len(event_bus._subscribers) == before + 1
                await asyncio.Event().wait()

        await asyncio.wait_for(response.stream_response(send), timeout=5)

        (stream_id,) = stream_ids
        assert not card_watch.owns_stream(stream_id, admin.id)
        assert len(event_bus._subscribers) == before
        assert _timeout_warnings(caplog) == [
            "Event stream closed: the client accepted no data for 0.05 seconds"
        ]


# ---------------------------------------------------------------
# GET /events/stream — must not hold a pooled DB connection open
# ---------------------------------------------------------------


class TestEventStreamHoldsNoSession:
    """Guard tests for the connection-per-open-tab regression (discussion #901).

    ``get_db`` is a yield-dependency: FastAPI only unwinds it once the response
    completes, and an SSE response completes when the browser tab closes. When
    ``event_stream`` took ``db: AsyncSession = Depends(get_db)`` and queried it,
    the session's pooled connection stayed checked out — ``idle in transaction``
    — for the tab's whole lifetime, so every open tab permanently consumed one
    connection and a few dozen tabs exhausted the pool (and, on a managed
    Postgres with a low ``datconnlimit``, the database's own cap).

    The auth/permission lookups must therefore run in an explicit short-lived
    session that is closed before the ``StreamingResponse`` is returned.
    """

    def test_stream_takes_no_session_dependency(self):
        """No parameter may carry a session — that is what pins the connection."""
        import inspect

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.api.v1.events import event_stream

        params = inspect.signature(event_stream).parameters
        assert not any(p.annotation is AsyncSession for p in params.values()), (
            "event_stream must not receive an AsyncSession — a streaming endpoint "
            "holds its request-scoped session for the life of the stream."
        )
        assert "db" not in params

    def test_stream_does_not_depend_on_get_db(self):
        """Belt and braces: `get_db` must not appear as a dependency default."""
        import inspect

        from app.api.v1.events import event_stream
        from app.database import get_db

        for param in inspect.signature(event_stream).parameters.values():
            dependency = getattr(param.default, "dependency", None)
            assert dependency is not get_db, (
                "event_stream must not use Depends(get_db); open a short-lived "
                "session instead and close it before streaming starts."
            )

    def test_stream_uses_a_short_lived_session(self):
        """The handler opens its own session and closes it before streaming."""
        import inspect

        from app.api.v1.events import event_stream

        source = inspect.getsource(event_stream)
        assert "async with async_session()" in source
        # The stream body itself must stay free of database access.
        generate_body = source.split("async def generate()", 1)[1]
        assert "db" not in generate_body

    @pytest.mark.parametrize(
        ("query", "headers"),
        [
            ("token=synthetic", {}),
            ("token=", {}),
            ("token=synthetic&token=", {"Cookie": "access_token=placeholder"}),
            ("token=synthetic", {"Authorization": "Bearer placeholder"}),
        ],
    )
    async def test_stream_rejects_url_credentials(self, query, headers):
        from fastapi import HTTPException, Request

        from app.api.v1.events import event_stream

        request = Request(
            {
                "type": "http",
                "method": "GET",
                "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
                "query_string": query.encode(),
            }
        )
        with pytest.raises(HTTPException) as exc:
            await event_stream(request)
        assert exc.value.status_code == 400
        assert "synthetic" not in exc.value.detail
        assert "Bearer" in exc.value.detail
        assert "cookie" in exc.value.detail

    async def test_stream_rejects_missing_token(self, client):
        """Auth still rejected before any session is opened."""
        resp = await client.get("/api/v1/events/stream")
        assert resp.status_code == 401

    async def test_stream_rejects_invalid_token(self, client):
        resp = await client.get(
            "/api/v1/events/stream", headers={"Authorization": "Bearer not-a-real-jwt"}
        )
        assert resp.status_code == 401


# ---------------------------------------------------------------
# Connection-pool sizing is operator-tunable
# ---------------------------------------------------------------


class TestPoolSettings:
    """The pool must be configurable so an instance on a capped managed
    Postgres can fit under its connection limit without patching source."""

    def test_pool_settings_exist_with_documented_defaults(self):
        from app.config import settings

        assert settings.DB_POOL_SIZE == 20
        assert settings.DB_MAX_OVERFLOW == 10
        assert settings.DB_POOL_TIMEOUT == 30

    def test_engine_uses_the_configured_pool_size(self):
        from app.config import settings
        from app.database import engine

        assert engine.pool.size() == settings.DB_POOL_SIZE


class TestEventStreamImpersonation:
    @pytest.mark.parametrize("use_bearer", [False, True])
    async def test_stream_keeps_its_impersonation(
        self, client, db, monkeypatch, events_env, use_bearer
    ):
        from fastapi import HTTPException

        from app.services.event_bus import request_impersonation
        from app.services.permission_service import PermissionService

        seen: list = []

        async def spy(*_args, **_kwargs):
            seen.append(request_impersonation.get())
            raise HTTPException(status_code=418)

        from app.api.v1 import events
        from tests.seams import session_factory_for

        monkeypatch.setattr(events, "async_session", session_factory_for(db))
        monkeypatch.setattr(PermissionService, "has_app_permission", spy)
        admin = events_env["admin"]
        token = create_access_token(admin.id, admin.role, impersonated_role="viewer")

        headers = {"Cookie": f"access_token={token}"}
        if use_bearer:
            headers["Authorization"] = f"Bearer {token}"
            headers["Cookie"] = "access_token=invalid"
        resp = await client.get("/api/v1/events/stream", headers=headers)

        assert resp.status_code == 418
        assert seen == [(str(admin.id), "viewer")]


async def _open_token(db, monkeypatch, token, **kwargs):
    from app.api.v1 import events
    from tests.seams import session_factory_for

    monkeypatch.setattr(events, "async_session", session_factory_for(db))
    monkeypatch.setattr(events, "STREAM_RECHECK_SECONDS", 0.05)
    response = await events.event_stream(_FakeRequest(token), **kwargs)
    body = response.body_iterator
    assert (await _read(body))["event"] == "event.stream.hello"
    return body


async def _ends(body) -> None:
    with pytest.raises(StopAsyncIteration):
        await asyncio.wait_for(body.__anext__(), timeout=5)


async def _close_when_idle(body, monkeypatch) -> None:
    """Close a stream once its in-flight re-check is done: cancelling one mid-query breaks the
    test's shared connection."""
    from app.api.v1 import events

    monkeypatch.setattr(events, "STREAM_RECHECK_SECONDS", 3600)
    await asyncio.sleep(0.2)
    await body.aclose()


@pytest.mark.usefixtures("_registry")
class TestEventStreamRecheck:
    async def test_a_deactivated_user_loses_the_open_stream(self, db, monkeypatch, events_env):
        viewer = events_env["viewer"]
        body = await _open_token(db, monkeypatch, create_access_token(viewer.id, viewer.role))
        viewer.is_active = False
        await db.flush()
        await _ends(body)

    async def test_an_ended_mcp_connection_loses_the_open_stream(self, db, monkeypatch, events_env):
        from app.services import mcp_session_service as sessions

        viewer = events_env["viewer"]
        session, _ = await sessions.create(db, viewer.id, client_name="Claude", scope="mcp:read")
        await db.flush()
        token = create_access_token(viewer.id, viewer.role, mcp_session_id=session.id)
        body = await _open_token(db, monkeypatch, token)
        sessions.revoke(session, "revoked")
        await db.flush()
        await _ends(body)

    async def test_an_expired_token_ends_the_open_stream(self, db, monkeypatch, events_env):
        from datetime import timedelta

        viewer = events_env["viewer"]
        token = create_access_token(viewer.id, viewer.role, expires=timedelta(seconds=1))
        body = await _open_token(db, monkeypatch, token)
        await _ends(body)

    async def test_losing_admin_events_ends_the_full_stream(self, db, monkeypatch, events_env):
        extra = await create_user(db, email="admin2@test.com", role="admin")
        body = await _open_token(db, monkeypatch, create_access_token(extra.id, "admin"))
        extra.role = "viewer"
        await db.flush()
        await _ends(body)

    async def test_losing_admin_events_does_not_end_a_self_scoped_stream(
        self, db, monkeypatch, events_env
    ):
        extra = await create_user(db, email="admin2@test.com", role="admin")
        body = await _open_token(
            db, monkeypatch, create_access_token(extra.id, "admin"), scope="self"
        )
        try:
            extra.role = "viewer"
            await db.flush()
            await asyncio.sleep(0.3)
            assert (await _first_after(body, extra))["event"] == "notification.created"
        finally:
            await _close_when_idle(body, monkeypatch)

    async def test_a_recheck_that_keeps_failing_ends_the_stream(self, db, monkeypatch, events_env):
        from app.api.v1 import events

        viewer = events_env["viewer"]
        body = await _open_token(db, monkeypatch, create_access_token(viewer.id, viewer.role))

        attempts = 0

        def broken_session():
            nonlocal attempts
            attempts += 1
            raise ConnectionError("database down")

        monkeypatch.setattr(events, "async_session", broken_session)
        await _ends(body)
        assert attempts == 3  # the documented threshold, not the constant under test

    async def test_failures_separated_by_a_success_do_not_end_the_stream(
        self, db, monkeypatch, events_env
    ):
        from app.api.v1 import events
        from tests.seams import session_factory_for

        viewer = events_env["viewer"]
        body = await _open_token(db, monkeypatch, create_access_token(viewer.id, viewer.role))
        real = session_factory_for(db)
        calls = 0

        def flaky_session():
            nonlocal calls
            calls += 1
            if calls % 3:
                raise ConnectionError("database down")
            return real()

        monkeypatch.setattr(events, "async_session", flaky_session)
        try:
            for _ in range(200):
                if calls >= 9:
                    break
                await asyncio.sleep(0.05)
            assert calls >= 9
            assert (await _first_after(body, viewer))["event"] == "notification.created"
        finally:
            await _close_when_idle(body, monkeypatch)

    async def test_a_reader_who_loses_costs_view_gets_cost_values_redacted(
        self, db, monkeypatch, events_env
    ):
        from app.services.permission_service import PermissionService

        role = await create_role(
            db,
            key="analyst",
            label="Analyst",
            permissions={**VIEWER_PERMISSIONS, "costs.view": True},
            is_system=False,
        )
        analyst = await create_user(db, email="analyst@test.com", role="analyst")
        body = await _open_token(
            db, monkeypatch, create_access_token(analyst.id, analyst.role), scope="self"
        )
        try:
            role.permissions = {**VIEWER_PERMISSIONS, "costs.view": False}
            await db.flush()
            PermissionService.invalidate_role_cache()
            changes: dict = {"costTotalAnnual": {"old": 1, "new": 2}}
            for _ in range(100):  # until a re-check has refreshed the redaction
                await event_bus.publish(
                    "notification.created", {"user_id": str(analyst.id), "changes": changes}
                )
                changes = (await _read(body))["data"]["changes"]
                if not changes:
                    break
                await asyncio.sleep(0.05)
            assert changes == {}
        finally:
            await _close_when_idle(body, monkeypatch)

    async def _events_reader_without_costs(self, db, monkeypatch):
        await create_role(
            db,
            key="auditor",
            label="Auditor",
            permissions={
                **VIEWER_PERMISSIONS,
                "admin.events": True,
                "costs.view": False,
                "licenses.view": False,
            },
            is_system=False,
        )
        auditor = await create_user(db, email="auditor@test.com", role="auditor")
        body = await _open_token(db, monkeypatch, create_access_token(auditor.id, auditor.role))
        return auditor, body

    async def _cost_event_changes(self, body, card) -> dict:
        await event_bus.publish(
            "card.updated",
            {"changes": {"costTotalAnnual": {"old": 1, "new": 2}}},
            card_id=card.id,
        )
        return (await _read(body))["data"]["changes"]

    async def test_redaction_holds_while_a_recheck_is_reading_the_keys(
        self, db, monkeypatch, events_env
    ):
        from app.api.v1 import events

        _, body = await self._events_reader_without_costs(db, monkeypatch)
        real = events.reader_drop_keys
        inside, release = asyncio.Event(), asyncio.Event()

        async def blocked(db_, user):
            inside.set()
            await release.wait()
            return await real(db_, user)

        monkeypatch.setattr(events, "reader_drop_keys", blocked)
        try:
            await asyncio.wait_for(inside.wait(), timeout=5)
            assert await self._cost_event_changes(body, events_env["card"]) == {}
        finally:
            release.set()
            await _close_when_idle(body, monkeypatch)

    async def test_redaction_holds_when_a_recheck_of_the_keys_fails(
        self, db, monkeypatch, events_env
    ):
        from app.api.v1 import events

        _, body = await self._events_reader_without_costs(db, monkeypatch)
        failed = asyncio.Event()

        async def failing(db_, user):
            monkeypatch.setattr(events, "STREAM_RECHECK_SECONDS", 3600)  # one failure only
            failed.set()
            raise ConnectionError("database down")

        monkeypatch.setattr(events, "reader_drop_keys", failing)
        try:
            await asyncio.wait_for(failed.wait(), timeout=5)
            await asyncio.sleep(0.2)
            assert await self._cost_event_changes(body, events_env["card"]) == {}
        finally:
            await _close_when_idle(body, monkeypatch)

    async def test_a_revocation_is_not_lost_when_the_inbox_is_full(
        self, db, monkeypatch, events_env
    ):
        viewer = events_env["viewer"]
        body = await _open_token(db, monkeypatch, create_access_token(viewer.id, viewer.role))
        (stream_id,) = list(card_watch._streams)
        inbox = card_watch._streams[stream_id].inbox
        while not inbox.full():
            inbox.put_nowait(card_watch.hello("filler"))
        viewer.is_active = False
        await db.flush()
        await asyncio.sleep(0.3)  # a re-check runs and finds the user inactive
        with pytest.raises(StopAsyncIteration):
            for _ in range(inbox.maxsize + 2):
                await _read(body)

    async def test_a_watched_card_the_user_can_no_longer_read_is_dropped(
        self, db, monkeypatch, events_env
    ):
        from app.services.permission_service import PermissionService

        viewer = events_env["viewer"]
        vault = await create_card_type(db, key="Vault", label="Vault")
        hidden = await create_card(db, card_type="Vault", name="Soon Hidden")
        body = await _open_token(db, monkeypatch, create_access_token(viewer.id, viewer.role))
        try:
            (stream_id,) = list(card_watch._streams)
            kept = events_env["card"].id
            card_watch.set_watch(stream_id, viewer.id, [kept, hidden.id])
            vault.role_permissions = {"viewer": {"inventory.view": False}}
            await db.flush()
            PermissionService.invalidate_type_permission_cache()
            for _ in range(100):
                if hidden.id not in card_watch._streams[stream_id].watched:
                    break
                await asyncio.sleep(0.05)
            assert set(card_watch._streams[stream_id].watched) == {kept}
        finally:
            await _close_when_idle(body, monkeypatch)
