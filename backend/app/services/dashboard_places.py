"""The map chart's data: cards placed by a text field (``GET /dashboards/places``).

A map chart draws one dot per PLACE, not per card: every card of
``card_type`` whose location text (``location_field``, a ``text`` field)
lands on the same city — or country — shares that place's dot. The text is
read by the bundled gazetteer (``geo_gazetteer.place_for``); nothing goes to
a geocoding service. Stored config, keys only:
``{chart: "map", query: {card_type, group_by: "card", …filters},
location_field, size_field?, beneath?}``.

Rules every result obeys:

- The cards are the ones ``/dashboards/query`` would count for the same
  query — read by the charts' own per-card reader
  (``dashboard_query.card_values``): read scope (module mode), filters,
  flags, hidden types. ``size_field`` is a second measure read the same way
  (``metric="sum"``), so a cost needs ``costs.view`` and counts only in the
  fiscal year, exactly as in a bubble.
- ``beneath`` names ONE card of ``card_type`` by name or ``Root / Child``
  path (never an id: a widget config stores no id — the dashboards rule) and
  keeps that card and every card beneath it (``match_beneath``). A card's
  path uses only active ancestors available to the caller. The editor and
  saved maps require the same unique encoded path. Ad hoc requests can
  also use a bare name. A parent the caller cannot read
  answers exactly as one that does not exist (``places_parent_not_found``);
  several readable matches answer ``places_parent_ambiguous`` with no
  candidate named. An exact path wins over a bare name, so a root named
  "Sales" is not ambiguous with a "Europe / Sales" beneath another root.
- A dot's ``value`` is the number of cards there, or — with ``size_field``
  — the sum of the size of the cards there that have NO other SIZED placed
  card beneath them (``leaf_ids``): an organization's head count usually
  already includes its units', so summing a parent with its children would
  count the same people twice; but a unit with no head count (or, for a
  cost, none in the fiscal year) carries nothing, so it does not cancel its
  parent's. ``count`` is always the number of cards there.
- A card whose text the gazetteer cannot read is ``unplaced`` (counted, up to
  ``SAMPLE_LIMIT`` distinct texts named); one with no text at all is
  ``no_location``. Neither is drawn.
- Card ids appear in the response only, every one through the caller's read
  scope; each place names at most ``CARDS_PER_PLACE`` cards.

Everything that decides a figure is a plain function (``places_problem``,
``leaf_ids``, ``aggregate_places``…) so it carries a mutation score;
``resolve_places`` and ``run_places`` only read the database and hand values
to them.
"""

from __future__ import annotations

import asyncio
import uuid
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import UUID, any_, literal, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.card_type import CardType
from app.models.user import User
from app.services.card_read_scope import CardReadScope
from app.services.card_resolver import decode_ref, unescape_whole
from app.services.dashboard_query import (
    CARD_DIMENSION,
    DashboardQuery,
    DashboardQueryError,
    ResolvedQuery,
    card_values,
    find_field,
    fiscal_year_keys,
    numeric_value,
    query_problem,
    resolve_query,
    tidy_number,
)
from app.services.geo_gazetteer import Place, default_gazetteer
from app.services.lifecycle import is_live_in_fiscal_year
from app.services.permission_service import PermissionService

# A location is read from a one-line text field; a long text is a description.
LOCATION_FIELD_TYPES: frozenset[str] = frozenset({"text"})
CARDS_PER_PLACE = 10
SAMPLE_LIMIT = 10
# A sample is shown in a tooltip: a text the list would not read is named by
# its start, never returned whole (a text field holds up to 50 000 characters).
SAMPLE_MAX = 80
BENEATH_MAX = 300
BRANCH_LIMIT = 50


def places_problem(
    query: DashboardQuery, location: str | None, size: str | None, beneath: str | None = None
) -> str | None:
    """The first rule a map query breaks, as a 400 code, or ``None``: cards
    of one ``card_type`` (``group_by="card"``, counted), no second dimension
    and no ``relation_type``, a non-empty ``location`` field key, a
    ``size`` that — when given — is a non-empty measure the query can sum
    (``query_problem``'s codes), and a ``beneath`` of 1–``BENEATH_MAX``
    characters when given."""
    if query.relation_type is not None:
        return "places_relation_type"
    if not query.card_type:
        return "places_need_card_type"
    if query.group_by != CARD_DIMENSION:
        return "places_need_card_dimension"
    if query.group_by_2 is not None:
        return "places_second_dimension"
    if query.metric != "count" or query.metric_field is not None:
        return "places_need_count"
    if not location:
        return "places_need_location"
    if beneath is not None and not 0 < len(beneath.strip()) <= BENEATH_MAX:
        return "places_invalid_beneath"
    if size is None:
        return None
    if not size:
        return "invalid_size_field"
    return query_problem(size_query(query, size))


def size_query(query: DashboardQuery, field_key: str) -> DashboardQuery:
    """The map query summing ``field_key`` card by card."""
    return query.model_copy(update={"metric": "sum", "metric_field": field_key})


def location_field_problem(fields_schema: Any, location: str) -> str | None:
    """``unknown_location_field`` unless the card type has ``location`` as a
    one-line text field."""
    fdef = find_field(fields_schema, location)
    if fdef is None or fdef.get("type") not in LOCATION_FIELD_TYPES:
        return "unknown_location_field"
    return None


def location_text(raw: Any) -> str | None:
    """A stored location value as text to place, or ``None`` when it holds
    nothing (absent, blank, or not a string)."""
    if not isinstance(raw, str):
        return None
    return raw.strip() or None


def sample_text(text: str) -> str:
    """``text`` as an unplaced sample: whole up to ``SAMPLE_MAX`` characters,
    else its start and an ellipsis, ``SAMPLE_MAX`` characters in all."""
    if len(text) <= SAMPLE_MAX:
        return text
    return text[: SAMPLE_MAX - 1].rstrip() + "…"


def ancestors(card: str, parent_of: Mapping[str, str | None]) -> Iterable[str]:
    """Every card above ``card`` (nearest first), stopping at a cycle."""
    seen = {card}
    current = parent_of.get(card)
    # A walk is never longer than the mapping. The bound is what ends one if
    # the cycle check below is ever broken, instead of a loop without end.
    for _ in range(len(parent_of)):
        if current is None or current in seen:
            return
        seen.add(current)
        yield current
        current = parent_of.get(current)


def leaf_ids(cards: Iterable[str], parent_of: Mapping[str, str | None]) -> set[str]:
    """The cards of ``cards`` with no other card of ``cards`` beneath them,
    at any depth. ``parent_of`` may hold cards outside ``cards`` (a hidden
    or unplaced middle card): a card above one of those still has the
    grandchild beneath it."""
    members = set(cards)
    above = {a for card in members for a in ancestors(card, parent_of) if a in members}
    return members - above


@dataclass(frozen=True)
class PlacedCard:
    """One card on the map: where it lands and its size (``None`` without
    one, or with no size measure)."""

    card: str
    place: Place
    size: float | int | None


def aggregate_places(
    placed: Iterable[PlacedCard],
    leaves: set[str],
    labels: Mapping[str, str],
    *,
    sized: bool,
) -> list[dict[str, Any]]:
    """One row per place, the largest first (``value``, then ``count``, then
    by name, then key): ``value`` is the place's card count, or with ``sized`` the sum
    of its LEAF cards' sizes; ``count`` its cards; ``cards`` the first
    ``CARDS_PER_PLACE`` of them by name."""
    rows: dict[str, dict[str, Any]] = {}
    for item in placed:
        place = item.place
        row = rows.setdefault(
            place.key,
            {
                "key": place.key,
                "name": place.name,
                "country": place.country,
                "lat": place.lat,
                "lng": place.lng,
                "precision": place.precision,
                "value": 0,
                "count": 0,
                "cards": [],
            },
        )
        row["count"] += 1
        row["cards"].append({"id": item.card, "name": labels.get(item.card, "")})
        if not sized:
            row["value"] += 1
        elif item.card in leaves and item.size is not None:
            row["value"] = tidy_number(row["value"] + item.size)
    for row in rows.values():
        row["cards"] = sorted(row["cards"], key=lambda c: (c["name"].casefold(), c["id"]))[
            :CARDS_PER_PLACE
        ]
    return sorted(
        rows.values(), key=lambda r: (-r["value"], -r["count"], r["name"].casefold(), r["key"])
    )


def place_cards(
    texts: Mapping[str, str | None],
    sizes: Mapping[str, Any] | None,
    place_for: Callable[[str], Place | None],
) -> tuple[list[PlacedCard], dict[str, Any], int]:
    """Read each card's location text once per distinct text: the placed
    cards, ``unplaced`` (``{count, samples}`` — the first ``SAMPLE_LIMIT``
    distinct texts, sorted, each cut to ``SAMPLE_MAX``) and how many cards
    hold no text at all."""
    cache: dict[str, Place | None] = {}
    placed: list[PlacedCard] = []
    unplaced_texts: list[str] = []
    no_location = 0
    for card, raw in texts.items():
        text = location_text(raw)
        if text is None:
            no_location += 1
            continue
        if text not in cache:
            cache[text] = place_for(text)
        place = cache[text]
        if place is None:
            unplaced_texts.append(text)
            continue
        size = numeric_value(sizes.get(card)) if sizes is not None else None
        placed.append(PlacedCard(card, place, size))
    samples = sorted({sample_text(t) for t in unplaced_texts}, key=str.casefold)[:SAMPLE_LIMIT]
    return placed, {"count": len(unplaced_texts), "samples": samples}, no_location


def _fold(name: str) -> str:
    return name.strip().casefold()


def _path_names(
    card: str, names: Mapping[str, str], parent_of: Mapping[str, str | None], visible: set[str]
) -> list[str]:
    above = [a for a in ancestors(card, parent_of) if a in visible]
    return [names[k].strip() for k in (*reversed(above), card)]


def visible_path(
    card: str,
    names: Mapping[str, str],
    parent_of: Mapping[str, str | None],
    visible: set[str],
) -> tuple[str, ...]:
    """The visible path, root first, folded for ad hoc name lookup."""
    return tuple(name.casefold() for name in _path_names(card, names, parent_of, visible))


def match_beneath(
    ref: str,
    candidates: Iterable[str],
    names: Mapping[str, str],
    parent_of: Mapping[str, str | None],
    visible: set[str],
) -> str:
    """The one card of ``candidates`` (the caller's readable, active cards
    of the type) that ``ref`` names: the card whose ``visible_path`` is
    ``ref``'s segments; else, for one segment, the card of that name at any
    depth; else, for several, the card named the whole ``ref`` read as one
    literal name ("R&D / Ops" typed by hand). Raises
    ``places_parent_ambiguous`` for several and ``places_parent_not_found``
    for none."""
    segments = tuple(_fold(s) for s in decode_ref(ref))
    pool = sorted(set(candidates))
    found = [c for c in pool if segments and visible_path(c, names, parent_of, visible) == segments]
    if not found:
        name = segments[0] if len(segments) == 1 else _fold(unescape_whole(ref))
        found = [c for c in pool if _fold(names[c]) == name]
    if len(found) > 1:
        raise DashboardQueryError("places_parent_ambiguous")
    if not found:
        raise DashboardQueryError("places_parent_not_found")
    return found[0]


def subtree(root: str, cards: Iterable[str], parent_of: Mapping[str, str | None]) -> set[str]:
    """``root`` and every card of ``cards`` with ``root`` above it."""
    return {root, *(c for c in cards if root in ancestors(c, parent_of))}


@dataclass
class ResolvedPlaces:
    """A map query checked against the metamodel: the counted cards' query,
    the location field, the size measure (``None`` without one) and the
    parent to keep beneath."""

    cards: ResolvedQuery
    location: str
    size: ResolvedQuery | None = None
    beneath: str | None = None

    @property
    def metric_is_cost(self) -> bool:
        """Whether the size measure is a cost field — the ``costs.view`` gate."""
        return self.size is not None and self.size.metric_is_cost


async def resolve_places(
    db: AsyncSession,
    query: DashboardQuery,
    location: str,
    size: str | None,
    beneath: str | None = None,
) -> ResolvedPlaces:
    """Check a map query and resolve it. Raises ``DashboardQueryError`` with
    ``places_problem``'s, ``location_field_problem``'s or ``resolve_query``'s
    code."""
    problem = places_problem(query, location, size, beneath)
    if problem:
        raise DashboardQueryError(problem)
    cards = await resolve_query(db, query)
    card_type = (
        await db.execute(select(CardType).where(CardType.key == query.card_type))
    ).scalar_one()
    problem = location_field_problem(card_type.fields_schema, location)
    if problem:
        raise DashboardQueryError(problem)
    return ResolvedPlaces(
        cards=cards,
        location=location,
        size=await resolve_query(db, size_query(query, size)) if size else None,
        beneath=beneath.strip() if beneath else None,
    )


@dataclass
class _Tree:
    """The type's cards and every ancestor above them: parent, name, type,
    status and location text by card id."""

    parent_of: dict[str, str | None]
    names: dict[str, str]
    types: dict[str, str]
    active: set[str]
    texts: dict[str, str | None]


async def _load_tree(db: AsyncSession, card_type: str | None, location: str) -> _Tree:
    """Every card of ``card_type``, then — level by level — any ancestor of
    another type, so a path can be read to the root."""
    tree = _Tree({}, {}, {}, set(), {})
    asked: set[str] = set()
    statement = select(
        Card.id,
        Card.parent_id,
        Card.type,
        Card.status,
    )
    rows = (await db.execute(statement.where(Card.type == card_type))).all()
    while rows:
        for card_id, parent_id, type_key, status in rows:
            key = str(card_id)
            tree.parent_of[key] = str(parent_id) if parent_id is not None else None
            tree.types[key] = type_key
            if status == "ACTIVE":
                tree.active.add(key)
        # Each parent is asked for once: the walk ends whatever comes back.
        missing = sorted(
            {p for p in tree.parent_of.values() if p and p not in tree.parent_of} - asked
        )
        if not missing:
            break
        asked.update(missing)
        # ONE uuid[] parameter: asyncpg caps a statement at 32 767 binds.
        parents = literal([uuid.UUID(p) for p in missing], ARRAY(UUID()))
        rows = (await db.execute(statement.where(Card.id == any_(parents)))).all()
    return tree


async def _load_names(db: AsyncSession, tree: _Tree, allowed: set[uuid.UUID]) -> None:
    if allowed:
        tree.names = {
            str(key): name
            for key, name in await db.execute(
                select(Card.id, Card.name).where(
                    Card.id == any_(literal(list(allowed), ARRAY(UUID())))
                )
            )
        }

    allowed.intersection_update(uuid.UUID(key) for key in tree.names)


async def _visible_ids(
    db: AsyncSession,
    tree: _Tree,
    resolved: ResolvedPlaces,
    scope: CardReadScope,
    user: User,
    today: date,
) -> set[uuid.UUID]:
    """Keep the topology across hidden intermediates, but never use their names or values."""
    candidates = (
        uuid.UUID(k) for k in tree.active if tree.types[k] not in resolved.cards.hidden_types
    )
    allowed = await scope.readable_card_ids(db, candidates, mode="module")
    if resolved.size is None or not resolved.metric_is_cost:
        return allowed
    allowed = await PermissionService.card_ids_with_cost_access(db, user, allowed)
    fiscal = await fiscal_year_keys(db, resolved.size, today)
    rows = await db.execute(
        select(Card.id, Card.lifecycle).where(
            Card.id == any_(literal(list(allowed), ARRAY(UUID())))
        )
    )
    return {
        key
        for key, lifecycle in rows
        if is_live_in_fiscal_year(
            lifecycle if isinstance(lifecycle, dict) else None,
            fiscal["fiscal_year"],
            fiscal["fiscal_year_start"],
        )
    }


def _branch(tree: _Tree, card_type: str | None, allowed: set[uuid.UUID], beneath: str) -> str:
    visible = {str(key) for key in allowed}
    candidates = (key for key in visible if tree.types[key] == card_type)
    return match_beneath(beneath, candidates, tree.names, tree.parent_of, visible)


def _canonical_paths(tree: _Tree, card_type: str | None, allowed: set[uuid.UUID]) -> dict[str, str]:
    """Unique saveable paths to readable cards. Check ambiguity before search or paging."""
    # Dashboard validation imports this module.
    from app.services.dashboard_service import contains_uuid
    from app.services.workspace_io.schema import encode_path

    visible = {str(key) for key in allowed}
    paths = {}
    for key in visible:
        if tree.types[key] != card_type:
            continue
        parts = _path_names(key, tree.names, tree.parent_of, visible)
        path = encode_path(parts)
        if all(parts) and len(path) <= BENEATH_MAX and not contains_uuid(path):
            paths[key] = path
    counts = Counter(path.casefold() for path in paths.values())
    return {path: key for key, path in paths.items() if counts[path.casefold()] == 1}


async def run_branches(
    db: AsyncSession,
    resolved: ResolvedPlaces,
    read_scope: CardReadScope,
    *,
    user: User,
    search: str,
) -> list[dict[str, str]]:
    card_type = resolved.cards.query.card_type
    tree = await _load_tree(db, card_type, "")
    allowed = await _visible_ids(db, tree, resolved, read_scope, user, datetime.now(UTC).date())
    await _load_names(db, tree, allowed)
    paths = _canonical_paths(tree, card_type, allowed)
    needle = _fold(search)
    matches = []
    for path in sorted(paths, key=str.casefold):
        key = paths[path]
        name = tree.names[key]
        if needle in name.casefold() or needle in path.casefold():
            matches.append({"id": key, "name": name, "type": tree.types[key], "path": path})
            if len(matches) == BRANCH_LIMIT:
                break
    return matches


async def run_places(
    db: AsyncSession,
    resolved: ResolvedPlaces,
    read_scope: CardReadScope,
    *,
    user: User,
    exact_path: bool = False,
) -> dict[str, Any]:
    """Use one dashboard measure. A missing size still counts a placed card."""
    today = datetime.now(UTC).date()
    card_type = resolved.cards.query.card_type
    tree = await _load_tree(db, card_type, resolved.location)
    allowed = await _visible_ids(db, tree, resolved, read_scope, user, today)
    if exact_path and not resolved.beneath:
        raise DashboardQueryError("places_invalid_beneath")
    if resolved.beneath is not None:
        await _load_names(db, tree, allowed)
        if exact_path:
            root = _canonical_paths(tree, card_type, allowed).get(resolved.beneath)
            if root is None:
                raise DashboardQueryError("places_parent_not_found")
        else:
            root = _branch(tree, card_type, allowed, resolved.beneath)
        kept = subtree(root, (str(key) for key in allowed), tree.parent_of)
        allowed = {uuid.UUID(key) for key in kept}
    values = await card_values(
        db, resolved.size or resolved.cards, read_scope, today=today, card_ids=allowed
    )
    selected = [uuid.UUID(key) for key in values.values]
    if selected:
        tree.texts = {
            str(key): text
            for key, text in await db.execute(
                select(Card.id, Card.attributes[resolved.location]).where(
                    Card.id == any_(literal(selected, ARRAY(UUID())))
                )
            )
        }
    gazetteer = await asyncio.to_thread(default_gazetteer)
    sized = resolved.size is not None
    placed, unplaced, no_location = place_cards(
        {card: tree.texts.get(card) for card in values.values},
        values.values if sized else None,
        gazetteer.place_for,
    )
    leaves = (
        leaf_ids((p.card for p in placed if p.size is not None), tree.parent_of) if sized else set()
    )
    return {
        "places": aggregate_places(placed, leaves, values.labels, sized=sized),
        "unplaced": unplaced,
        "no_location": no_location,
        "total": len(values.values),
        **values.fiscal,
    }


class MapAccess:
    """A dashboard response can contain several maps of the same hierarchy."""

    def __init__(self, db: AsyncSession, user: User):
        self.db = db
        self.user = user
        self.scope: CardReadScope | None = None
        self.paths: dict[tuple[str | None, bool], dict[str, str]] = {}

    async def available(self, config: Mapping[str, Any]) -> bool:
        if not await PermissionService.check_permission(self.db, self.user, "reports.ea_dashboard"):
            return False
        try:
            query = DashboardQuery.model_validate(config.get("query"))
            resolved = await resolve_places(
                self.db,
                query,
                config["location_field"],
                config.get("size_field"),
                config["beneath"],
            )
            if resolved.metric_is_cost and not await PermissionService.check_permission(
                self.db, self.user, "costs.view"
            ):
                return False
            if self.scope is None:
                self.scope = await CardReadScope.load(self.db, self.user)
            key = (query.card_type, resolved.metric_is_cost)
            if key not in self.paths:
                tree = await _load_tree(self.db, query.card_type, "")
                allowed = await _visible_ids(
                    self.db, tree, resolved, self.scope, self.user, datetime.now(UTC).date()
                )
                await _load_names(self.db, tree, allowed)
                self.paths[key] = _canonical_paths(tree, query.card_type, allowed)
            return config["beneath"] in self.paths[key]
        except (DashboardQueryError, ValidationError, KeyError):
            return False
