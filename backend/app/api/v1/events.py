from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette.types import Send

from app.api.deps import get_current_user, query_uuid_or_422
from app.core.security import decode_access_token
from app.database import async_session, get_db
from app.models.card import Card
from app.models.event import Event
from app.models.stakeholder import Stakeholder
from app.models.user import User
from app.models.user_favorite import UserFavorite
from app.schemas.integer_limits import output_range
from app.schemas.uuid_path import UUIDQuery
from app.services import card_watch, mcp_session_service
from app.services.bo_relationship import bo_detail_readable_ids
from app.services.card_read_scope import (
    CardReadScope,
    card_detail_readable_ids,
    event_read_filters,
    scrub_event_payloads,
)
from app.services.card_scope import MAX_PAGE
from app.services.cost_event_redaction import reader_drop_keys, redact_cost_events
from app.services.cost_field_filter import strip_change_keys
from app.services.document_event_scope import document_event_read_filters
from app.services.event_bus import event_bus
from app.services.permission_service import PermissionService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/events", tags=["events"])

#: How long the event stream waits for one frame to be accepted before it gives
#: up on the client. Read at call time, so tests can patch it.
STREAM_SEND_TIMEOUT_SECONDS = 60

# card_watch.open_stream uses secrets.token_urlsafe(32).
_MAX_STREAM_ID_CHARS = 43

#: How often an open stream re-checks that its caller may still hold it.
STREAM_RECHECK_SECONDS = 60

#: Consecutive failed re-checks after which the stream ends: a check that cannot run must not
#: leave a revoked caller connected until the token expires.
STREAM_RECHECK_MAX_FAILURES = 3


class EventStreamResponse(StreamingResponse):
    """``StreamingResponse`` whose body sends are bounded in time.

    A client that connects and then stops reading keeps its socket open, so
    ``send`` blocks on backpressure (uvicorn waits for the transport to drain;
    behind a ``BaseHTTPMiddleware`` the route's ``send`` is a zero-buffer
    memory stream that blocks until the outer response task takes the frame).
    The generator then sits suspended at ``yield``: the bus's drop flag is only
    looked at around its queue read, so neither the bus dropping it nor
    anything else ends it, and its card-watch registration and frames stay
    until the client reads again.

    Here each body frame's ``send`` runs under ``STREAM_SEND_TIMEOUT_SECONDS``.
    When it expires the response logs one warning, closes the body iterator
    (its ``finally`` runs: the card-watch registration and the bus
    subscription are released) and returns without the final empty frame,
    which would block the same way. That is a bounded release of this
    application's own state, nothing more: the application cannot force the
    TCP connection shut — uvicorn's ``transport.close()`` waits for the unsent
    buffer, and the frame already handed to the server stays there until the
    client reads or the connection dies. The bundled edge nginx's default
    ``send_timeout`` (60 s) disconnects such a client on its own; this covers
    direct connections to the backend.

    The start message is not bounded: uvicorn only writes the headers to the
    transport without waiting for it to drain, and ``BaseHTTPMiddleware``'s
    ``call_next`` is itself waiting for that message to build its response, so
    it cannot block on a client that stopped reading. The bound wraps the
    ``send`` call only, so a ``TimeoutError`` raised by the body iterator
    propagates like any other error from it.
    """

    async def stream_response(self, send: Send) -> None:
        await send(
            {"type": "http.response.start", "status": self.status_code, "headers": self.raw_headers}
        )
        try:
            async for chunk in self.body_iterator:
                if not isinstance(chunk, bytes | memoryview):
                    chunk = chunk.encode(self.charset)
                try:
                    async with asyncio.timeout(STREAM_SEND_TIMEOUT_SECONDS) as bound:
                        await send({"type": "http.response.body", "body": chunk, "more_body": True})
                except TimeoutError:
                    if not bound.expired():
                        raise
                    logger.warning(
                        "Event stream closed: the client accepted no data for %s seconds",
                        STREAM_SEND_TIMEOUT_SECONDS,
                    )
                    return
        finally:
            # Ends the generator now, whichever way the loop was left, so its
            # ``finally`` runs at once rather than at garbage collection.
            aclose = getattr(self.body_iterator, "aclose", None)
            if aclose is not None:
                await aclose()

        await send({"type": "http.response.body", "body": b"", "more_body": False})


def _event_visible_to(is_events_admin: bool, message: dict[str, Any], user_id: str) -> bool:
    """Decide whether an event-bus message may be sent to a given subscriber.

    The event bus is a single global stream carrying every event, including
    audit-sensitive ones — card/relation writes, and `ops.*` break-glass events
    whose payload holds operator emails. The `GET /events` history read is
    gated by `admin.events`, so the live SSE stream must not be a wider hole:

    - Only callers with admin.events and scope=all get the full audit stream.
    - Personal streams use data.user_id to match the recipient of events such
      as notification.created. On stakeholder.* audit events that field names
      the assignee, so even a matching ID grants no personal delivery.
    """
    if is_events_admin:
        return True
    if str(message.get("event")).startswith("stakeholder."):
        return False
    data = message.get("data")
    if not isinstance(data, dict):
        return False
    return str(data.get("user_id")) == str(user_id)


async def _load_stream_user(db: AsyncSession, payload: dict) -> User:
    """The signed-in user behind a stream token, or 401: inactive and time-boxed
    (rescue) accounts and the token of an ended MCP connection included,
    mirroring ``get_current_user``."""
    try:
        user_uuid = uuid.UUID(str(payload.get("sub")))
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from None
    user = (await db.execute(select(User).where(User.id == user_uuid))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    if user.access_expires_at is not None and user.access_expires_at < datetime.now(UTC):
        raise HTTPException(status_code=401, detail="Account access has expired")
    if not await mcp_session_service.token_session_is_live(db, payload):
        raise HTTPException(status_code=401, detail="MCP connection ended")
    return user


class _StreamRevoked(card_watch.StreamMessage):
    """Queued by the re-check: the caller may no longer hold this stream."""


async def _recheck_stream(
    token: str, full_stream: bool, stream_id: str, inbox: asyncio.Queue, redact_keys: set[str]
) -> None:
    """Re-validate an open stream every ``STREAM_RECHECK_SECONDS``.

    The checks made when it opened (token, account, MCP connection,
    ``admin.events`` for the full stream) are repeated in a short fresh
    session, and the cards it watches are narrowed to those the caller may
    still read. Anything that no longer holds queues a ``_StreamRevoked`` that
    ends the stream, as do ``STREAM_RECHECK_MAX_FAILURES`` failed re-checks in a row.
    ``redact_keys`` is refreshed in place with the caller's current cost / licence access.
    """
    failures = 0
    while True:
        await asyncio.sleep(STREAM_RECHECK_SECONDS)
        try:
            payload = decode_access_token(token)
            revoked = payload is None
            if payload is not None:
                async with async_session() as db:
                    try:
                        user = await _load_stream_user(db, payload)
                    except HTTPException:
                        revoked = True
                    else:
                        if full_stream:
                            revoked = not await PermissionService.has_app_permission(
                                db, user, "admin.events"
                            )
                        if not revoked:
                            await _drop_unreadable_watches(db, user, stream_id)
                            keys = await reader_drop_keys(db, user)
                            redact_keys.clear()  # swapped with no await between: never empty
                            redact_keys.update(keys)
        except Exception:
            failures += 1
            logger.exception("Event stream re-check failed (%d in a row)", failures)
            if failures < STREAM_RECHECK_MAX_FAILURES:
                continue
            revoked = True
        else:
            failures = 0
        if revoked:
            with contextlib.suppress(asyncio.QueueFull):
                inbox.put_nowait(_StreamRevoked())
            return


async def _watchable_ids(db: AsyncSession, user: User, card_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    """The cards ``user`` may watch: those ``GET /cards/{id}`` would open, and,
    since the BO side panel re-reads through the BO detail route whose gate
    differs, those the BO detail would open."""
    readable = set(await card_detail_readable_ids(db, user, card_ids))
    return readable | await bo_detail_readable_ids(
        db, user, [cid for cid in card_ids if cid not in readable]
    )


async def _drop_unreadable_watches(db: AsyncSession, user: User, stream_id: str) -> None:
    """The gate the watch PUT applies, applied again to what is already watched."""
    watched = card_watch.watched_ids(stream_id)
    if not watched:
        return
    readable = await _watchable_ids(db, user, watched)
    card_watch.drop_watch(stream_id, [c for c in watched if c not in readable])


#: ``self``: only events addressed to the caller. ``all``: the full stream for
#: ``admin.events`` holders, the caller's own events for everyone else.
StreamScope = Literal["self", "all"]


def _stream_credentials(request: Request) -> tuple[str, dict[str, Any]]:
    if "token" in request.query_params:
        raise HTTPException(
            status_code=400,
            detail="Tokens in URLs are not accepted. Use a Bearer token or the session cookie.",
        )
    auth = request.headers.get("Authorization", "")
    effective_token = (
        auth[7:] if auth.startswith("Bearer ") else request.cookies.get("access_token", "")
    )
    if not effective_token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    payload = decode_access_token(effective_token)
    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return effective_token, payload


@router.get(
    "/stream",
    responses={
        400: {
            "description": "A token was supplied in the URL. Use Bearer or cookie authentication."
        }
    },
)
async def event_stream(
    request: Request,
    scope: Annotated[StreamScope, Query()] = "all",
):
    """SSE endpoint. Use the HttpOnly session cookie or a Bearer access token.

    A Bearer header takes precedence. A token in the URL is rejected with HTTP 400.

    Events are filtered per subscriber: with ``scope=all`` (the default)
    `admin.events` holders receive the full audit stream, everyone else only
    their own user-directed events (see `_event_visible_to`); with
    ``scope=self`` everyone receives only the events addressed to them — what
    the web app uses. The filter runs when an event is published, so a stream
    is not woken for events it would not send. A stream that falls more than
    256 messages behind is closed, and the server gives up on one whose client
    accepts no data for 60 seconds; the client reconnects.
    """
    # A streaming endpoint must never hold a request-scoped session. This route
    # deliberately does *not* take `Depends(get_db)`: a yield-dependency is only
    # unwound once the response completes, and an SSE response completes when
    # the browser tab closes. Holding the session across the stream leaves its
    # pooled connection checked out — `idle in transaction` — for the tab's
    # lifetime, so every open tab permanently consumed one of the engine's
    # connections and a few dozen tabs exhausted the pool (and, on a managed
    # Postgres with a low connection cap, the database's own limit — see
    # discussion #901). The auth and permission lookups below therefore run in
    # an explicit short-lived session, closed before streaming starts;
    # `generate()` itself touches no database.
    effective_token, payload = _stream_credentials(request)

    async with async_session() as db:
        user = await _load_stream_user(db, payload)
        is_events_admin = await PermissionService.has_app_permission(db, user, "admin.events")
        # A reader without landscape-wide costs.view / licenses.view gets the events minus those
        # values (a stakeholder-only reader is treated as without: no per-card lookup mid-stream).
        redact_keys = set(await reader_drop_keys(db, user))
        user_id = str(user.id)
    # Session closed: its connection is back in the pool before the stream opens.

    # The full stream only when asked for and allowed; ``scope=self`` narrows
    # even an ``admin.events`` holder to their own events.
    full_stream = is_events_admin and scope == "all"

    def accepts(message: dict[str, Any]) -> bool:
        return _event_visible_to(full_stream, message, user_id)

    async def generate():
        # One queue per connection: the bus fans out into it, and the
        # live-update registry writes this stream's hello and card pings into
        # it. The hello goes in first, so the bus subscription is in place
        # before the browser learns its stream id and registers any watch.
        # The bus applies ``accepts`` before queuing, so this loop wakes only
        # for what it may send; it ends when the bus drops a stream that fell
        # behind, which closes the response and makes the browser reconnect.
        inbox: asyncio.Queue = asyncio.Queue(maxsize=256)
        stream_id = card_watch.open_stream(user_id, inbox)
        inbox.put_nowait(card_watch.hello(stream_id))
        recheck = asyncio.create_task(
            _recheck_stream(effective_token, full_stream, stream_id, inbox, redact_keys)
        )
        try:
            # ``aclosing``: the bus subscription is detached the moment the
            # stream ends, by whatever route (disconnect, drop, send timeout).
            async with contextlib.aclosing(
                event_bus.subscribe(inbox=inbox, accepts=accepts)
            ) as messages:
                async for message in messages:
                    # ``recheck.done()``: it returns only after revoking, so a revocation the
                    # full inbox could not take still ends the stream at the next message.
                    if await request.is_disconnected() or recheck.done():
                        break
                    if isinstance(message, card_watch.StreamMessage):
                        # The hello, or a ping already reduced to {event, card_id,
                        # timestamp} and queued only for a card this user could
                        # read when watching it.
                        if isinstance(message, card_watch.CardChangedPing):
                            card_watch.mark_forwarded(stream_id, message["card_id"])
                        yield f"data: {json.dumps(message)}\n\n"
                    elif _event_visible_to(full_stream, message, user_id):
                        # Second line of defence: the bus already applied this.
                        if redact_keys and isinstance(message.get("data"), dict):
                            message = {
                                **message,
                                "data": strip_change_keys(message["data"], frozenset(redact_keys)),
                            }
                        yield f"data: {json.dumps(message, default=str)}\n\n"
        finally:
            recheck.cancel()
            card_watch.close_stream(stream_id)

    return EventStreamResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


class StreamWatchRequest(BaseModel):
    card_ids: list[uuid.UUID] = Field(default_factory=list, max_length=card_watch.MAX_WATCHED_CARDS)


class StreamWatchResponse(BaseModel):
    card_ids: list[str]
    expires_in: Annotated[int, output_range(0, card_watch.WATCH_TTL_SECONDS)]


@router.put("/stream/{stream_id}/watch", response_model=StreamWatchResponse)
async def watch_stream_cards(
    stream_id: Annotated[str, Path(json_schema_extra={"maxLength": _MAX_STREAM_ID_CHARS})],
    body: StreamWatchRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> StreamWatchResponse:
    """Choose the cards whose changes this stream is told about (live updates).

    Replaces the stream's watch set; calling it again refreshes the expiry
    (``expires_in`` seconds). A card is accepted only when the caller may open
    it through ``GET /cards/{id}`` (``card_detail_readable_ids`` — the same
    read gate) or through the BO detail (``bo_detail_readable_ids``); any
    other id, an unknown one included, is simply left out of the answer. The
    stream then receives only
    ``{"event": "event.stream.card_changed", "card_id", "timestamp"}`` — see
    ``app/services/card_watch.py``. 404 for a stream that is not the caller's.
    """
    if len(stream_id) > _MAX_STREAM_ID_CHARS or not card_watch.owns_stream(stream_id, user.id):
        raise HTTPException(404, "Stream not found")
    wanted = list(dict.fromkeys(body.card_ids))
    readable = await _watchable_ids(db, user, wanted)
    accepted = card_watch.set_watch(stream_id, user.id, [cid for cid in wanted if cid in readable])
    if accepted is None:
        # The stream closed while the read checks ran.
        raise HTTPException(404, "Stream not found")
    return StreamWatchResponse(
        card_ids=[str(cid) for cid in accepted],
        expires_in=card_watch.WATCH_TTL_SECONDS,
    )


@router.get("/my-cards")
async def list_my_card_events(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=50),
):
    """Recent events on cards the current user is a stakeholder on or has favorited.

    Used by the Dashboard → My Workspace tab. The shape mirrors
    ``/reports/dashboard``'s ``recent_events`` so the frontend can reuse
    the existing ``RecentActivity`` component verbatim.
    """
    favorite_cards = select(UserFavorite.card_id).where(UserFavorite.user_id == user.id)
    stakeholder_cards = select(Stakeholder.card_id).where(Stakeholder.user_id == user.id).distinct()
    relevant_card_ids = union(favorite_cards, stakeholder_cards).subquery()
    read_scope = await CardReadScope.load(db, user, include_subtype_denials=True)

    q = (
        select(Event)
        .options(selectinload(Event.user))
        .where(Event.card_id.in_(select(relevant_card_ids.c.card_id)))
        # Same activity-feed rule as the dashboard's: no event about a card,
        # or naming a peer, hidden from the reader.
        .where(*event_read_filters(read_scope))
        # A decision linked to the card names the decision: shown only to a
        # reader who may open it.
        .where(*await document_event_read_filters(db, user))
        .order_by(Event.created_at.desc())
        .limit(limit)
    )
    events_list = list((await db.execute(q)).scalars().all())

    referenced_card_ids = {e.card_id for e in events_list if e.card_id is not None}
    name_by_card_id: dict = {}
    if referenced_card_ids:
        card_rows = await db.execute(
            select(Card.id, Card.name).where(Card.id.in_(referenced_card_ids))
        )
        name_by_card_id = {cid: name for cid, name in card_rows.all()}

    def _resolve_name(e: Event) -> str | None:
        data_name = (e.data or {}).get("name") if isinstance(e.data, dict) else None
        if isinstance(data_name, str) and data_name:
            return data_name
        if e.card_id is not None:
            return name_by_card_id.get(e.card_id)
        return None

    payloads = await scrub_event_payloads(db, read_scope, [e.data for e in events_list])
    payloads = await redact_cost_events(db, user, events_list, payloads)
    return [
        {
            "id": str(e.id),
            "card_id": str(e.card_id) if e.card_id else None,
            "card_name": _resolve_name(e),
            "event_type": e.event_type,
            "data": data,
            "user_display_name": e.user.display_name if e.user else None,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e, data in zip(events_list, payloads, strict=True)
    ]


@router.get("")
async def list_events(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    card_id: UUIDQuery | None = Query(None),
    page: int = Query(1, ge=1, le=MAX_PAGE),
    page_size: int = Query(50, ge=1, le=200),
):
    await PermissionService.require_permission(db, user, "admin.events")
    q = select(Event).options(selectinload(Event.user)).order_by(Event.created_at.desc())
    if card_id:
        q = q.where(Event.card_id == query_uuid_or_422(card_id, "card_id"))
    q = q.offset((page - 1) * page_size).limit(page_size)
    rows = list((await db.execute(q)).scalars().all())
    payloads = await redact_cost_events(db, user, rows, [e.data for e in rows])
    return [
        {
            "id": str(e.id),
            "card_id": str(e.card_id) if e.card_id else None,
            "entity_type": e.entity_type,
            "entity_id": str(e.entity_id) if e.entity_id else None,
            "event_type": e.event_type,
            "data": data,
            "user_id": str(e.user_id) if e.user_id else None,
            "user_display_name": e.user.display_name if e.user else None,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e, data in zip(rows, payloads, strict=True)
    ]
