"""Which cards may this user read? One answer for every read surface.

A card type can deny (or allow) a role **View** through its per-role override
map (``card_types.role_permissions``, the Permissions tab in Admin → Metamodel).
A card of a type the role may not read does not exist for that user: it is left
out of every list, count, report, relation, graph and linked-card chip. The one
exception is a card for which a direct or inherited stakeholder role grants
``card.view``. A type deny removes the *landscape-wide* grant and specific-card
viewing grants still apply.

Two modes, because two kinds of surface read cards:

``"inventory"``
    Surfaces that were gated on ``inventory.view`` (the inventory lists, card
    search, counts, the OData feed, card detail). A type is readable when its
    View cell allows it, or — with no cell — when the role holds the global
    ``inventory.view``. So a View *allow* lets a role without the global grant
    browse that one type.

``"module"``
    Everything else — surfaces gated by their own module permission
    (``reports.*``, ``bpm.view``, ``ppm.view``, ``risks.view``, ``adr.view``,
    ``diagrams.view``, ``turbolens.view``, ``inventory.export``…) and the few
    ungated ones (``GET /relations``). Only an explicit View *deny* subtracts;
    a role that lacks the global ``inventory.view`` keeps seeing what its
    module permission shows, exactly as before this scope existed.

For a role that holds the global ``inventory.view`` the two modes coincide.
When a role has no deny cell at all (every install until an admin sets one),
``clause`` returns ``None`` in module mode and the queries are unchanged.

Rules for callers:

- ``mode`` is a required keyword so every call site states which rule it
  follows: inventory mode only where the endpoint was gated on
  ``inventory.view``; module mode everywhere else.
- Filter relation edges on **both** ends, and give a paired ``count`` query
  the same clause as its item query.
- Before calling ``readable`` for loaded rows, supply inherited evidence with
  ``with_candidate_grants``. SQL callers get the current grants in the predicate.
- A write that replaces a set of links merges back the existing links the
  caller cannot see. Use ``hidden_card_ids`` for persisted card references.
- System and derived writes (calculations, data-quality rescoring, archive
  cascades, uniqueness checks) never go through a scope: they are not reads on
  anyone's behalf.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import (
    UUID,
    ColumnElement,
    and_,
    any_,
    case,
    cast,
    exists,
    false,
    literal,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql import Select

from app.core.permissions import VIEW_PERMISSION, resolve_cell
from app.models.card import Card
from app.models.event import Event
from app.models.user import User
from app.services.permission_service import PermissionService, effective_role_key

ReadMode = Literal["inventory", "module"]

_EMPTY: frozenset = frozenset()
_CANONICAL_UUID = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"


class _SubtypeUnknown:
    """The caller has the card's type but did not look its subtype up."""


_SUBTYPE_UNKNOWN = _SubtypeUnknown()


@dataclass(frozen=True, slots=True)
class CardReadScope:
    """A user's card read rights, resolved once per request."""

    role_key: str
    wildcard: bool
    base_view: bool
    denied_types: frozenset[str]
    allowed_types: frozenset[str]
    # Cards the user may read through a stakeholder role granting `card.view`,
    # limited to those whose type is not already readable in inventory mode
    # (inventory-readable is a subset of module-readable, so this one set
    # serves both modes). Empty on the fast path.
    stakeholder_card_ids: frozenset[uuid.UUID]
    subtype_denials: tuple[tuple[str, frozenset[str]], ...] = ()
    # SQL uses this identity without materializing a manager's whole cone.
    # Synchronous callers enrich only their bounded candidates explicitly.
    subject_id: uuid.UUID | None = None
    inherited_candidate_ids: frozenset[uuid.UUID] = _EMPTY
    _inherited_card_ids: Select[tuple[uuid.UUID]] | None = field(
        default=None, init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        if self.subject_id is not None and not self.is_unrestricted(mode="inventory"):
            from app.services.organization_cones import inherited_readable_card_ids

            membership = inherited_readable_card_ids(self.subject_id).cte()
            object.__setattr__(self, "_inherited_card_ids", select(membership.c.card_id))

    # ── Construction ──────────────────────────────────────────────────────

    @classmethod
    def everything(cls) -> CardReadScope:
        """A scope that reads every card — system callers, the admin wildcard."""
        return cls(
            role_key="*",
            wildcard=True,
            base_view=True,
            denied_types=_EMPTY,
            allowed_types=_EMPTY,
            stakeholder_card_ids=_EMPTY,
        )

    @classmethod
    async def load(
        cls,
        db: AsyncSession,
        user: User,
        *,
        include_subtype_denials: bool = True,
        include_stakeholders: bool = True,
        fresh: bool = False,
    ) -> CardReadScope:
        """Resolve the user's scope.

        Honours role impersonation (``effective_role_key``) for the role half;
        stakeholder rows stay keyed on ``user.id`` — the same split
        ``PermissionService.check_permission`` makes. Costs no SQL beyond the
        cached role and override maps unless the role actually has a View deny
        or lacks the global grant.
        """
        role_key = effective_role_key(user)
        role_data = await PermissionService.load_role(db, role_key, fresh=fresh)
        perms = (role_data or {}).get("permissions") or {}
        if perms.get("*"):
            return cls.everything()
        base_view = bool(perms.get(VIEW_PERMISSION))

        denied: set[str] = set()
        allowed: set[str] = set()
        subtype_denials: dict[str, frozenset[str]] = {}
        all_overrides = await PermissionService.load_all_type_role_permissions(db, fresh=fresh)
        for type_key, overrides in all_overrides.items():
            cell = ((overrides or {}).get(role_key) or {}).get(VIEW_PERMISSION)
            decision = resolve_cell(cell)
            if decision is False:
                denied.add(type_key)
            elif decision is True:
                allowed.add(type_key)
            elif include_subtype_denials and isinstance(cell, dict) and cell.get("value") is False:
                subtype_denials[type_key] = frozenset(cell["subtypes"])

        stakeholder_ids: frozenset[uuid.UUID] = _EMPTY
        if include_stakeholders and (denied or subtype_denials or not base_view):
            stakeholder_ids = await _stakeholder_readable_ids(
                db,
                user,
                base_view=base_view,
                denied=denied,
                allowed=allowed,
                subtype_denials=subtype_denials,
                fresh=fresh,
            )
        return cls(
            role_key=role_key,
            wildcard=False,
            base_view=base_view,
            denied_types=frozenset(denied),
            allowed_types=frozenset(allowed),
            stakeholder_card_ids=stakeholder_ids,
            subtype_denials=tuple(subtype_denials.items()),
            subject_id=user.id if include_stakeholders else None,
        )

    # ── Questions ─────────────────────────────────────────────────────────

    def is_unrestricted(self, *, mode: ReadMode) -> bool:
        """True when this scope reads every card in ``mode`` — no filter needed."""
        if self.wildcard:
            return True
        if self.denied_types or self.subtype_denials:
            return False
        return mode == "module" or self.base_view

    @property
    def can_browse_inventory(self) -> bool:
        """May the user open the inventory at all (the old global ``inventory.view``)?"""
        return self.wildcard or self.base_view or bool(self.allowed_types)

    def type_readable(self, type_key: str | None, *, mode: ReadMode) -> bool:
        """May the user read cards of this type landscape-wide (no stakeholder role)?"""
        if self.wildcard:
            return True
        if type_key in self.denied_types:
            return False
        if type_key in self.allowed_types:
            return True
        return mode == "module" or self.base_view

    def readable(
        self,
        card_id: uuid.UUID | str | None,
        type_key: str | None,
        *,
        mode: ReadMode,
        subtype: str | None | _SubtypeUnknown = _SUBTYPE_UNKNOWN,
    ) -> bool:
        """Python twin of ``clause`` for rows that are already loaded.

        Pass the card's ``subtype`` whenever the row has it. Without it a type that has a
        subtype View deny cannot be answered, so it reads as denied (fail closed) unless the
        user is a stakeholder of the card.
        """
        if isinstance(subtype, _SubtypeUnknown):
            subtype_denied = any(type_key == key for key, _ in self.subtype_denials)
        else:
            subtype_denied = any(
                type_key == key and subtype in subtypes for key, subtypes in self.subtype_denials
            )
        if self.type_readable(type_key, mode=mode) and not subtype_denied:
            return True
        if isinstance(card_id, str):
            try:
                card_id = uuid.UUID(card_id)
            except ValueError:
                return False
        return card_id in self.stakeholder_card_ids or card_id in self.inherited_candidate_ids

    def _subtype_clause(self, card) -> ColumnElement[bool]:
        return and_(
            *(
                or_(card.type != key, card.subtype.is_(None), card.subtype.not_in(subtypes))
                for key, subtypes in self.subtype_denials
            )
        )

    def clause(self, card, *, mode: ReadMode) -> ColumnElement[bool] | None:
        """SQL predicate over ``card`` (``Card`` or an ``aliased(Card)``).

        ``None`` when the scope is unrestricted in ``mode`` — callers then add
        nothing, so an install without View overrides runs the same SQL as
        before. ``type NOT IN denied`` also admits types created after the
        scope was loaded, matching ``type_readable``.
        """
        if self.is_unrestricted(mode=mode):
            return None
        if mode == "module" or self.base_view:
            type_ok: ColumnElement[bool] = card.type.not_in(self.denied_types)
        elif self.allowed_types:
            type_ok = card.type.in_(self.allowed_types)
        else:
            type_ok = false()
        if self.subtype_denials:
            type_ok = and_(type_ok, self._subtype_clause(card))
        if self.stakeholder_card_ids:
            type_ok = or_(type_ok, card.id.in_(self.stakeholder_card_ids))
        if self._inherited_card_ids is not None:
            type_ok = or_(type_ok, card.id.in_(self._inherited_card_ids))
        return type_ok

    def ref_clause(self, type_expr, id_expr, *, mode: ReadMode) -> ColumnElement[bool] | None:
        """Predicate over a *reference* to a card stored as text, e.g. JSONB.

        For rows that name a card without a foreign key — an event's
        ``data->>'peer_type'`` / ``data->>'peer_id'``. A row whose type is
        NULL (it references no card) is kept: the NULL branch is written out
        explicitly, because ``NULL NOT IN (...)`` is NULL, not TRUE, and would
        silently drop every row that carries no reference at all.
        """
        if self.is_unrestricted(mode=mode):
            return None
        if mode == "module" or self.base_view:
            type_ok: ColumnElement[bool] = type_expr.not_in(self.denied_types)
        elif self.allowed_types:
            type_ok = type_expr.in_(self.allowed_types)
        else:
            type_ok = false()
        if self.subtype_denials:
            # An event stores the peer UUID as text. Check its current
            # subtype, and withhold references that cannot be resolved when
            # the recorded type has a subtype deny.
            peer_id = cast(case((id_expr.op("~*")(_CANONICAL_UUID), id_expr)), UUID)
            peer = aliased(Card)
            # The outer clause checks the type grant. This lookup checks the
            # subtype of that same type, using a parsed UUID for stakeholder IDs.
            subtype_ok = self._subtype_clause(peer)
            if self.stakeholder_card_ids:
                subtype_ok = or_(subtype_ok, peer.id.in_(self.stakeholder_card_ids))
            readable_peer = exists().where(peer.id == peer_id, peer.type == type_expr, subtype_ok)
            type_ok = and_(
                type_ok,
                or_(type_expr.not_in([key for key, _ in self.subtype_denials]), readable_peer),
            )
        branches = [type_expr.is_(None), type_ok]
        if self.stakeholder_card_ids:
            branches.append(id_expr.in_([str(i) for i in self.stakeholder_card_ids]))
        if self._inherited_card_ids is not None:
            # PostgreSQL may reorder boolean predicates: protect the cast itself.
            referenced_id = cast(case((id_expr.op("~*")(_CANONICAL_UUID), id_expr)), UUID)
            referenced_card = aliased(Card)
            branches.append(
                exists().where(
                    referenced_card.id == referenced_id,
                    referenced_card.type == type_expr,
                    referenced_card.id.in_(self._inherited_card_ids),
                )
            )
        return or_(*branches)

    def where(self, card, *, mode: ReadMode) -> tuple[ColumnElement[bool], ...]:
        """``q.where(*read_scope.where(Card, mode=...))`` — empty when unrestricted."""
        c = self.clause(card, mode=mode)
        return () if c is None else (c,)

    async def readable_card_ids(
        self, db: AsyncSession, ids: Iterable[uuid.UUID], *, mode: ReadMode
    ) -> set[uuid.UUID]:
        """The subset of ``ids`` this scope may read.

        An unrestricted scope answers without a query and returns ``ids`` as
        given; only a scope that has to look the cards up drops ids that match
        no card. A caller that needs the cards to exist checks that itself.
        """
        id_set = {i for i in ids if i is not None}
        if not id_set:
            return set()
        if self.is_unrestricted(mode=mode):
            return id_set
        rows = await db.execute(
            select(Card.id).where(
                Card.id == any_(literal(list(id_set), ARRAY(UUID()))),
                *self.where(Card, mode=mode),
            )
        )
        return set(rows.scalars())

    async def with_candidate_grants(
        self, db: AsyncSession, ids: Iterable[uuid.UUID], *, mode: ReadMode
    ) -> CardReadScope:
        """Enrich synchronous checks with only these candidates' inherited grants."""
        if self.subject_id is None or self.is_unrestricted(mode=mode):
            return self
        candidates = {card_id for card_id in ids if card_id is not None}
        if not candidates:
            return replace(self, inherited_candidate_ids=_EMPTY)
        from app.services.organization_cones import inherited_readable_card_ids

        inherited = await db.scalars(inherited_readable_card_ids(self.subject_id, candidates))
        return replace(self, inherited_candidate_ids=frozenset(inherited))

    async def hidden_card_ids(
        self, db: AsyncSession, ids: Iterable[uuid.UUID], *, mode: ReadMode
    ) -> set[uuid.UUID]:
        """The subset of ``ids`` that *exist* but this scope may not read.

        The complement of ``readable_card_ids`` among existing cards — an id of
        a deleted card is neither, which is what a "keep the link the caller
        was never shown" rule needs: a dangling link may still be cleared.
        """
        id_set = {i for i in ids if i is not None}
        if not id_set:
            return set()
        predicate = self.clause(Card, mode=mode)
        if predicate is None:
            return set()
        rows = await db.scalars(
            select(Card.id).where(Card.id == any_(literal(list(id_set), ARRAY(UUID()))), ~predicate)
        )
        return set(rows)

    def keep_hidden(
        self,
        existing: Mapping[uuid.UUID, str],
        desired: Iterable[uuid.UUID],
        *,
        mode: ReadMode,
    ) -> set[uuid.UUID]:
        """Merge the links the caller cannot see back into a replace-set write.

        ``existing`` maps the currently linked card ids to their type. The
        client only ever saw the readable subset, so an id it did not send may
        be one it was never shown — keep those rather than unlinking them.
        """
        out = set(desired)
        for cid, ctype in existing.items():
            if not self.readable(cid, ctype, mode=mode):
                out.add(cid)
        return out


async def _stakeholder_readable_ids(
    db: AsyncSession,
    user: User,
    *,
    base_view: bool,
    denied: set[str],
    allowed: set[str],
    subtype_denials: Mapping[str, frozenset[str]],
    fresh: bool = False,
) -> frozenset[uuid.UUID]:
    """Cards readable through a ``card.view`` stakeholder role.

    Only cards whose type is *not* already readable in inventory mode are
    returned — the rest need no carve-out. Fresh authorization checks join
    the current role definitions instead of reusing cached grants.
    """
    q = (
        PermissionService.direct_stakeholder_grants(user.id)
        if fresh
        else PermissionService.direct_stakeholder_card_roles(user.id)
    )
    if base_view:
        q = q.where(
            or_(
                Card.type.in_(denied),
                *(
                    and_(Card.type == key, Card.subtype.in_(subtypes))
                    for key, subtypes in subtype_denials.items()
                ),
            )
        )
    elif allowed:
        q = q.where(Card.type.not_in(allowed))
    if fresh:
        return frozenset(
            cid
            for cid, _, perms in await db.execute(q)
            if isinstance(perms, dict) and perms.get("card.view") is True
        )
    out: set[uuid.UUID] = set()
    rows = (
        (card_id, type_key, role)
        for card_id, type_key, role in await db.execute(q)
        if card_id not in out
    )
    async for card_id, _, perms in PermissionService.iter_stakeholder_grants(db, rows):
        if perms.get("card.view") is True:
            out.add(card_id)
    return frozenset(out)


def event_read_filters(read_scope: CardReadScope) -> tuple[ColumnElement[bool], ...]:
    """Filters that keep an activity feed to events about readable cards.

    An event is dropped when its card is hidden from the reader, when the card
    it names in its payload (``data->>'type'`` / ``data->>'id'``, set on the
    events of since-deleted cards) is of a hidden type, or when it is a
    relation event whose peer (``peer_type`` / ``peer_id``) is hidden.
    Card-less events are kept. Empty when unrestricted (module mode).
    """
    event_card = aliased(Card)
    card_ok = read_scope.clause(event_card, mode="module")
    if card_ok is None:  # unrestricted in module mode: nothing to filter
        return ()
    filters: list[ColumnElement[bool]] = [
        or_(Event.card_id.is_(None), Event.card_id.in_(select(event_card.id).where(card_ok)))
    ]
    # Deleting an endpoint clears Event.card_id. Its type and identity still
    # appear in the relation payload even when the other endpoint is readable.
    refs = [
        ("type", "id"),
        ("peer_type", "peer_id"),
        ("source_type", "source_id"),
        ("target_type", "target_id"),
    ]
    for type_key, id_key in refs:
        clause = read_scope.ref_clause(
            Event.data[type_key].astext, Event.data[id_key].astext, mode="module"
        )
        if clause is not None:
            filters.append(clause)
    return tuple(filters)


def _id_keys(data: dict) -> list[str]:
    """Payload keys that carry card ids: ``*_card_id`` / ``*_card_ids`` and
    the archive-batch ``affected_*_ids`` lists."""
    return [
        k
        for k in data
        if k.endswith(("card_id", "card_ids")) or (k.startswith("affected_") and k.endswith("_ids"))
    ]


def _event_uuid(value) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError):
        return None


async def scrub_event_payloads(
    db: AsyncSession, read_scope: CardReadScope, payloads: Iterable[dict | None]
) -> list[dict | None]:
    """Copies of event ``data`` payloads with hidden card ids removed.

    An event about a readable card (or about no card) can still *name* other
    cards in its payload — an ADR's ``linked_card_ids``, an archive batch's
    ``affected_related_card_ids``. Ids of cards hidden from the reader are
    dropped from those lists (a single ``*card_id`` value becomes ``None``);
    everything else is returned as stored.
    """
    payloads = list(payloads)
    candidates: set[uuid.UUID] = set()
    for data in payloads:
        if not isinstance(data, dict):
            continue
        changes = data.get("changes")
        parent_change = changes.get("parent_id") if isinstance(changes, dict) else None
        if isinstance(parent_change, dict):
            for value in (parent_change.get("old"), parent_change.get("new")):
                if parent_id := _event_uuid(value):
                    candidates.add(parent_id)
        fields = data.get("fields")
        if data.get("op") == "restore_card_fields" and isinstance(fields, dict):
            if parent_id := _event_uuid(fields.get("parent_id")):
                candidates.add(parent_id)
        for key in _id_keys(data):
            values = data[key] if isinstance(data[key], list) else [data[key]]
            for v in values:
                if card_id := _event_uuid(v):
                    candidates.add(card_id)
    hidden = await read_scope.hidden_card_ids(db, candidates, mode="module")
    if not hidden:
        return payloads
    out: list[dict | None] = []
    for data in payloads:
        if not isinstance(data, dict):
            out.append(data)
            continue
        clean = dict(data)
        changes = data.get("changes")
        parent_change = changes.get("parent_id") if isinstance(changes, dict) else None
        if isinstance(changes, dict) and isinstance(parent_change, dict):
            cleaned_parent = dict(parent_change)
            for key in ("old", "new"):
                if _event_uuid(parent_change.get(key)) in hidden:
                    cleaned_parent[key] = None
            clean["changes"] = {**changes, "parent_id": cleaned_parent}
        fields = data.get("fields")
        if data.get("op") == "restore_card_fields" and isinstance(fields, dict):
            if _event_uuid(fields.get("parent_id")) in hidden:
                clean["fields"] = {**fields, "parent_id": None}
        for key in _id_keys(data):
            value = data[key]
            if isinstance(value, list):
                clean[key] = [v for v in value if _event_uuid(v) not in hidden]
            elif _event_uuid(value) in hidden:
                clean[key] = None
        out.append(clean)
    return out


# ── Route helpers ─────────────────────────────────────────────────────────


async def require_inventory_browse(db: AsyncSession, user: User) -> CardReadScope:
    """403 unless the user may browse the inventory; returns the scope.

    Replaces the old global ``inventory.view`` gate on list endpoints: a role
    without that grant but with a View *allow* on some type may now list those
    cards (and only those).
    """
    read_scope = await CardReadScope.load(db, user)
    if not read_scope.can_browse_inventory:
        raise HTTPException(403, "Insufficient permissions")
    return read_scope


async def is_card_readable(
    db: AsyncSession,
    user: User,
    card_id: uuid.UUID,
    *,
    mode: ReadMode,
    type_key: str | None = None,
    subtype: str | None | _SubtypeUnknown = _SUBTYPE_UNKNOWN,
) -> bool:
    """Single-card twin of the bulk scope, answered without loading it.

    Inventory mode is exactly the long-standing card read check
    (``inventory.view`` OR stakeholder ``card.view``), per-type aware. Module
    mode is "not explicitly View-denied OR stakeholder ``card.view``". An
    unknown card is not readable.
    """
    if type_key is None:
        type_key, subtype = await PermissionService._card_type_and_subtype(db, card_id)
    elif isinstance(subtype, _SubtypeUnknown):
        _, subtype = await PermissionService._card_type_and_subtype(db, card_id)
    if type_key is None:
        return False
    if mode == "inventory":
        return await PermissionService.check_permission(
            db,
            user,
            VIEW_PERMISSION,
            card_id,
            "card.view",
            card_type_key=type_key,
            subtype=subtype,
        )
    if not await PermissionService.is_type_denied(
        db, user, VIEW_PERMISSION, type_key, subtype=subtype
    ):
        return True
    return await PermissionService.has_card_permission(
        db, user, card_id, "card.view", type_key=type_key
    )


CardDetailVerdict = Literal["readable", "missing", "forbidden"]


async def _card_detail_verdict_for_type(
    db: AsyncSession,
    user: User,
    card_id: uuid.UUID,
    type_key: str | None,
    subtype: str | None = None,
    *,
    fresh: bool = False,
) -> CardDetailVerdict:
    if type_key is None:
        return "missing"
    if await PermissionService.check_permission(
        db,
        user,
        VIEW_PERMISSION,
        card_id,
        "card.view",
        card_type_key=type_key,
        subtype=subtype,
        fresh=fresh,
    ):
        return "readable"
    if type_key == "Initiative" and await PermissionService.has_app_permission(
        db, user, "ppm.view", card_type_key=type_key, subtype=subtype, fresh=fresh
    ):
        return "readable"
    if await PermissionService.is_type_denied(db, user, VIEW_PERMISSION, type_key, subtype=subtype):
        return "missing"
    return "forbidden"


async def card_detail_verdict(
    db: AsyncSession, user: User, card_id: uuid.UUID, *, fresh: bool = False
) -> tuple[str | None, CardDetailVerdict]:
    """May this user open this card's detail (``GET /cards/{id}``)?

    The non-raising core of that route's read gate; returns the card's type key
    beside the verdict. Readable = ``inventory.view`` (per-type aware) OR
    stakeholder ``card.view`` OR — when the card is an Initiative — the PPM
    module's ``ppm.view``: the PPM detail page (/ppm/:id, route-gated on
    ppm.view) fronts the Initiative card itself, so ppm.view must be able to
    read it (#1043). An explicit View deny on the card's type wins over that
    fallback (``has_app_permission`` answers False for every permission on a
    View-denied type).

    ``"missing"`` when the card does not exist *or* is hidden from the caller
    by a type deny — a hidden card does not exist for them (the route answers
    404). ``"forbidden"`` otherwise (403). Archived cards are not special: the
    detail route opens them like any other.
    """
    type_key, subtype = await PermissionService._card_type_and_subtype(db, card_id)
    return type_key, await _card_detail_verdict_for_type(
        db, user, card_id, type_key, subtype, fresh=fresh
    )


async def card_detail_readable_ids(
    db: AsyncSession, user: User, card_ids: Iterable[uuid.UUID]
) -> list[uuid.UUID]:
    """The ids, in the order given and without duplicates, for which
    ``card_detail_verdict`` answers ``"readable"`` — one query for the types,
    then the same per-card check. An unknown id is left out."""
    ids = list(dict.fromkeys(card_ids))
    if not ids:
        return []
    rows = await db.execute(select(Card.id, Card.type, Card.subtype).where(Card.id.in_(ids)))
    kind_by_id = {cid: (t, st) for cid, t, st in rows.tuples().all()}
    return [
        cid
        for cid in ids
        if await _card_detail_verdict_for_type(db, user, cid, *kind_by_id.get(cid, (None, None)))
        == "readable"
    ]


async def require_card_readable(
    db: AsyncSession,
    user: User,
    card_id: uuid.UUID,
    *,
    mode: ReadMode,
    type_key: str | None = None,
) -> str:
    """404 unless the card exists and is readable; returns its type key.

    404 rather than 403 on purpose: a card hidden by a type deny does not exist
    for the user, and "forbidden" would confirm that it does.
    """
    subtype: str | None | _SubtypeUnknown = _SUBTYPE_UNKNOWN
    if type_key is None:
        type_key, subtype = await PermissionService._card_type_and_subtype(db, card_id)
    if type_key is None or not await is_card_readable(
        db, user, card_id, mode=mode, type_key=type_key, subtype=subtype
    ):
        raise HTTPException(404, "Card not found")
    return type_key
