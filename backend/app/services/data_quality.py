"""Canonical data-quality scorer for cards.

A card's data-quality score is a weighted completeness ratio:
``filled_weight / total_weight * 100``. Two layers of weights feed it:

1. **Per-field weights** from the card type's ``fields_schema`` (default 1;
   ``weight <= 0`` excludes the field).
2. **Built-in contributor weights** from ``section_config.__dataQuality``.
   Subtype defaults to zero, all others to one. Each applicable mandatory
   relation side and tag group contributes separately. The stakeholder
   factor counts once, even when several required roles have no eligible
   direct holder.

Only an empty visible required custom field (except boolean and read-only
fields) pins the score to zero. Missing required built-ins and roles block
approval independently, even at weight zero. A hidden section suspends the
corresponding requirement. Subtype applies only to declared choices.

This is the single source of truth: ``cards.py``, ``ppm.py`` and
``turbolens_commit.py`` all call :func:`calc_data_quality`, and the batched
:func:`rescore_cards` runs the same :func:`score_card` over a
:class:`ScoringContext` loaded once per type and :class:`CardFacts` loaded once
per chunk. ``seed_demo.py``
keeps its own dict-based approximation because it runs before relations/tags
exist and cannot evaluate the mandatory buckets.
"""

from __future__ import annotations

import dataclasses
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.user_eligibility import eligible_stakeholder_user
from app.models.card import Card
from app.models.card_type import CardType
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.user import User
from app.services.card_completeness import (
    NO_LINKS,
    LinkFacts,
    MandatoryConfig,
    load_link_facts,
    load_mandatory_config,
    mandatory_items,
    optional_relation_sides,
)
from app.services.derived_writes import derived_maintenance
from app.services.lifecycle import PHASE_CHRONOLOGICAL, parse_lifecycle_date

# Reserved key on CardType.section_config holding the built-in weights.
DATA_QUALITY_CONFIG_KEY = "__dataQuality"

# Reserved key on CardType.section_config listing the mandatory built-in
# attributes (#1527), and the attributes it may name, in canonical order.
REQUIRED_BUILTINS_KEY = "__required"
REQUIRED_BUILTINS: tuple[str, ...] = ("description", "lifecycle", "subtype")
# The built-ins that are card-detail sections an admin can hide.
_SECTION_BUILTINS = ("description", "lifecycle")
_REQUIRED_BUILTINS_HINT = ", ".join(REQUIRED_BUILTINS)


class RequiredBuiltinsError(ValueError):
    """A ``section_config.__required`` value a save may not store."""


def required_builtins(section_config: object) -> tuple[str, ...]:
    """The mandatory built-ins ``section_config`` lists, in canonical order.

    Tolerant, because an imported workspace bundle must never break scoring: a
    value that is not a list reads as none, and an entry that is not one of
    :data:`REQUIRED_BUILTINS` is ignored.
    """
    raw = section_config.get(REQUIRED_BUILTINS_KEY) if isinstance(section_config, dict) else None
    if not isinstance(raw, list):
        return ()
    listed = {entry for entry in raw if isinstance(entry, str)}
    return tuple(key for key in REQUIRED_BUILTINS if key in listed)


def _js_truthy(value: object) -> bool:
    """JavaScript's ``!!value`` for a JSON value: only null, false, 0 and ""
    are false (an empty list or object is true)."""
    if value is None or value is False or value == "":
        return False
    if isinstance(value, (int, float)):
        return value != 0
    return True


def section_hidden(section_config: object, key: str) -> bool:
    """Whether card detail hides the built-in section ``key``.

    Mirrors ``hidden`` of ``makeSectionConfigReader``
    (``frontend/src/features/cards/sectionConfig.ts``): ``!!sc[key]?.hidden``.
    Its legacy label lookup is for ``custom:N`` sections only, so a built-in
    section is read under its own key alone.
    """
    cfg = section_config.get(key) if isinstance(section_config, dict) else None
    return isinstance(cfg, dict) and _js_truthy(cfg.get("hidden"))


def effective_required_builtins(section_config: object) -> tuple[str, ...]:
    """:func:`required_builtins` less Description / Lifecycle while the type
    hides that section — a requirement nobody could see to meet."""
    return tuple(
        key
        for key in required_builtins(section_config)
        if key not in _SECTION_BUILTINS or not section_hidden(section_config, key)
    )


def validate_required_builtins(value: object) -> list[str]:
    """Check a ``section_config.__required`` value a save carries: a list of
    :data:`REQUIRED_BUILTINS` keys, each at most once. Returns it unchanged;
    raises :class:`RequiredBuiltinsError` otherwise."""
    if not isinstance(value, list):
        raise RequiredBuiltinsError(
            f"section_config.{REQUIRED_BUILTINS_KEY} must be a list of built-in "
            f"attributes ({_REQUIRED_BUILTINS_HINT})"
        )
    seen: set[str] = set()
    for entry in value:
        if not isinstance(entry, str) or entry not in REQUIRED_BUILTINS:
            raise RequiredBuiltinsError(
                f"section_config.{REQUIRED_BUILTINS_KEY}: {entry!r} is not a built-in "
                f"attribute ({_REQUIRED_BUILTINS_HINT})"
            )
        if entry in seen:
            raise RequiredBuiltinsError(
                f"section_config.{REQUIRED_BUILTINS_KEY} lists {entry!r} more than once"
            )
        seen.add(entry)
    return value


def validate_subtype_weight(config: dict, stored: dict) -> None:
    """An unchanged imported value must not prevent unrelated edits."""
    weights = config.get(DATA_QUALITY_CONFIG_KEY)
    if not isinstance(weights, dict) or "subtype" not in weights:
        return
    value = weights["subtype"]
    old = stored.get(DATA_QUALITY_CONFIG_KEY)
    if (
        isinstance(old, dict)
        and "subtype" in old
        and type(value) is type(old["subtype"])
        and value == old["subtype"]
    ):
        return
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not 0 <= value < float("inf")
    ):
        raise RequiredBuiltinsError("Subtype weight must be a non-negative number")


def _bucket_weight(dq_cfg: dict, name: str) -> float:
    """Return the admin-tuned weight for a built-in contributor.

    Malformed imported weights fall back to the same defaults as absent ones.
    """
    default = 0.0 if name == "subtype" else 1.0
    value = dq_cfg.get(name, default)
    if name == "subtype" and isinstance(value, bool):
        return default
    try:
        w = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return max(0.0, w) if isfinite(w) else default


def subtype_keys(subtypes: list | None) -> frozenset[str]:
    """Only nonblank, currently declared keys can earn credit."""
    return frozenset(
        st["key"]
        for st in subtypes or []
        if isinstance(st, dict) and isinstance(st.get("key"), str) and st["key"].strip()
    )


def subtype_weight(section_config: object) -> float:
    cfg = section_config.get(DATA_QUALITY_CONFIG_KEY) if isinstance(section_config, dict) else None
    return _bucket_weight(cfg, "subtype") if isinstance(cfg, dict) else 0.0


def scoring_signature(
    fields_schema: list | None, section_config: dict | None, subtypes: list | None = None
) -> dict:
    """Capture the data-quality-relevant config of a card type.

    Used to detect when an admin edit changes how scores are computed (field
    weights, the required/readonly flags feeding the mandatory-field gate, the
    built-in contributor weights, or what a subtype drops out of the score —
    its ``hidden_fields`` and its ``optional_relations``, or a change to
    credited subtype keys) so existing cards can be re-scored.
    Label/icon/order edits leave this signature unchanged, and so does
    reordering either subtype list.
    """
    field_weights: dict[str, tuple] = {}
    for section in fields_schema or []:
        for field in section.get("fields", []):
            if "key" in field:
                field_weights[field["key"]] = (
                    field.get("weight", 1),
                    bool(field.get("required")),
                    bool(field.get("readonly")),
                    field.get("type") == "boolean" and bool(field.get("required")),
                )
    raw = section_config.get(DATA_QUALITY_CONFIG_KEY) if isinstance(section_config, dict) else None
    weights = raw if isinstance(raw, dict) else {}
    dq_cfg = {
        key: _bucket_weight(weights, key)
        for key in ("description", "lifecycle", "relations", "tags", "stakeholders")
    }
    # The first/last choice activates/suspends the weight, even without overrides.
    keys = subtype_keys(subtypes)
    dq_cfg["subtype"] = subtype_weight(section_config) if keys else 0.0
    subtype_scope: dict[str, tuple] = {}
    for st in subtypes or []:
        if isinstance(st, dict) and isinstance(st.get("key"), str):
            scope = tuple(
                tuple(sorted(k for k in (st.get(prop) or []) if isinstance(k, str)))
                for prop in ("hidden_fields", "optional_relations")
            )
            if any(scope) or (dq_cfg["subtype"] > 0 and st["key"] in keys):
                subtype_scope[st["key"]] = scope
    return {"fields": field_weights, "dq": dq_cfg, "subtypes": subtype_scope}


@dataclass(frozen=True)
class ScoringContext:
    """Everything about a card *type* the scorer reads, loaded once per type.

    ``mandatory`` is ``None`` when both relations and tags are switched off.
    ``counting_role_keys`` is empty when stakeholders are switched off, while
    required roles remain available to explain missing assignments.
    """

    fields_schema: list
    subtypes: list | None
    dq_cfg: dict
    mandatory: MandatoryConfig | None
    counting_role_keys: tuple[str, ...]
    required_roles: tuple[dict, ...] = ()
    required_builtins: tuple[str, ...] = ()


@dataclass(frozen=True)
class CardFacts:
    """What one card holds of the type's mandatory items, counting roles and
    required roles held by an eligible direct assignee."""

    links: LinkFacts = NO_LINKS
    holds_counting_stakeholder: bool = False
    eligible_role_keys: frozenset[str] = frozenset()


async def load_scoring_context(db: AsyncSession, type_key: str) -> ScoringContext | None:
    """Load a type's scoring config; ``None`` when the type does not exist."""
    rows = (
        await db.execute(
            select(
                CardType.fields_schema,
                CardType.subtypes,
                CardType.section_config,
                StakeholderRoleDefinition.key,
                StakeholderRoleDefinition.label,
                StakeholderRoleDefinition.translations,
                StakeholderRoleDefinition.counts_for_quality,
                StakeholderRoleDefinition.is_required,
            )
            .outerjoin(
                StakeholderRoleDefinition,
                and_(
                    StakeholderRoleDefinition.card_type_key == CardType.key,
                    StakeholderRoleDefinition.is_archived.is_(False),
                ),
            )
            .where(CardType.key == type_key)
            .order_by(StakeholderRoleDefinition.sort_order, StakeholderRoleDefinition.key)
        )
    ).all()
    if not rows:
        return None
    schema, subtypes, section_config = rows[0][:3]
    dq_cfg = (section_config or {}).get(DATA_QUALITY_CONFIG_KEY)
    if not isinstance(dq_cfg, dict):
        dq_cfg = {}
    required = effective_required_builtins(section_config)

    mandatory = None
    if _bucket_weight(dq_cfg, "relations") > 0 or _bucket_weight(dq_cfg, "tags") > 0:
        mandatory = await load_mandatory_config(db, type_key)

    role_keys: tuple[str, ...] = ()
    if _bucket_weight(dq_cfg, "stakeholders") > 0:
        role_keys = tuple(row[3] for row in rows if row[3] and row[6])
    # Missing roles remain useful in the breakdown when their numeric weight is zero.
    required_roles = tuple(
        {"key": row[3], "label": row[4] or row[3], "translations": row[5] or {}}
        for row in rows
        if row[3] and row[7]
    )
    return ScoringContext(
        fields_schema=schema,
        subtypes=subtypes,
        dq_cfg=dq_cfg,
        mandatory=mandatory,
        counting_role_keys=role_keys,
        required_roles=required_roles,
        required_builtins=required,
    )


async def load_scoring_facts(
    db: AsyncSession,
    ctx: ScoringContext,
    card_ids: Sequence[uuid.UUID],
    *,
    now: datetime | None = None,
) -> dict[uuid.UUID, CardFacts]:
    """The per-card facts for ``card_ids``, in a fixed number of queries.

    Every id gets an entry. The cards must all be of the type ``ctx`` was
    loaded for.
    """
    ids = list(card_ids)
    if not ids:
        return {}
    links: dict[uuid.UUID, LinkFacts] = {}
    if ctx.mandatory is not None:
        links = await load_link_facts(db, ctx.mandatory, ids)
    holders: set[uuid.UUID] = set()
    eligible_roles: dict[uuid.UUID, set[str]] = {}
    role_keys = {r["key"] for r in ctx.required_roles} | set(ctx.counting_role_keys)
    if role_keys:
        rows = (
            await db.execute(
                select(
                    Stakeholder.card_id,
                    Stakeholder.role,
                    func.bool_or(eligible_stakeholder_user(now or datetime.now(UTC))),
                )
                .join(User, Stakeholder.user_id == User.id)
                .where(Stakeholder.card_id.in_(ids), Stakeholder.role.in_(role_keys))
                .group_by(Stakeholder.card_id, Stakeholder.role)
            )
        ).all()
        for card_id, role_key, eligible in rows:
            if role_key in ctx.counting_role_keys:
                holders.add(card_id)
            if eligible:
                eligible_roles.setdefault(card_id, set()).add(role_key)
    return {
        cid: CardFacts(
            links=links.get(cid, NO_LINKS),
            holds_counting_stakeholder=cid in holders,
            eligible_role_keys=frozenset(eligible_roles.get(cid, ())),
        )
        for cid in ids
    }


@dataclass(slots=True)
class Factor:
    """One slot of a card's score: what it is, what it weighs, whether it counts.

    ``kind`` is ``field``, ``description``, ``lifecycle``, ``subtype``, ``relation``,
    ``tag_group`` or ``stakeholders``. ``key`` is the field key, the relation
    type key, the tag group id, or the bucket name for the single slots.
    The rest is kind-specific and metamodel-only — never another card's id or
    name: ``section`` (field), ``side`` / ``other_type_key`` / ``label``
    (relation), ``name`` (tag group).
    """

    kind: str
    key: str
    weight: float
    filled: bool
    section: str | None = None
    side: str | None = None
    other_type_key: str | None = None
    label: str | None = None
    name: str | None = None
    missing_stakeholder_roles: list[dict] | None = None


@dataclass(slots=True)
class ScoreBreakdown:
    """Why a card scores what it scores (#1334).

    ``score`` is exactly what :func:`score_card` returns. ``ungated_score`` is
    the weighted ratio before the mandatory-field gate; the two differ only
    while ``blocked_by_required`` lists empty custom fields. The other
    two lists explain independent approval requirements.
    """

    score: float
    ungated_score: float
    total_weight: float
    filled_weight: float
    blocked_by_required: list[str]
    factors: list[Factor]
    blocked_by_required_builtins: list[str] = dataclasses.field(default_factory=list)
    blocked_by_required_roles: list[dict] = dataclasses.field(default_factory=list)

    def score_if_filled(self, factor: Factor) -> float:
        """The ungated score the card would reach with ``factor`` filled too."""
        if not self.total_weight:
            return 0.0
        return round((self.filled_weight + factor.weight) / self.total_weight * 100, 1)

    def gain(self, factor: Factor) -> float:
        """How many points filling ``factor`` adds to the (ungated) score."""
        if not self.total_weight:
            return 0.0
        return round(factor.weight / self.total_weight * 100, 1)


def score_breakdown(card: Card, ctx: ScoringContext, facts: CardFacts) -> ScoreBreakdown:
    """A card's data-quality score with every factor that went into it.

    Pure: everything it reads about the database is in ``ctx`` and ``facts``.
    It is the scorer itself — :func:`score_card` returns its ``score`` — so the
    breakdown a user reads and the score stored on the card cannot disagree.
    It runs on the bulk rescore path: no lookups, no labels, plain dataclasses.
    """
    schema, subtypes, dq_cfg = ctx.fields_schema, ctx.subtypes, ctx.dq_cfg

    # Determine hidden fields for the card's subtype
    hidden_keys: set[str] = set()
    if card.subtype and subtypes:
        for st in subtypes:
            if st.get("key") == card.subtype:
                hidden_keys = set(st.get("hidden_fields", []))
                break

    total_weight = 0.0
    filled_weight = 0.0
    attrs = card.attributes or {}
    factors: list[Factor] = []

    # Mandatory-field gate: while any visible required field is empty, the
    # score is pinned to 0 — the regular weighted calculation only applies once
    # every mandatory field is filled. Boolean fields are exempt (Not set is
    # one of a boolean's three states, #1266) and so are readonly (calculated) fields, whose value
    # the user cannot enter by hand. The ratio is still worked out below, so the
    # breakdown can say what the score would be once the gate lifts.
    blocked: list[str] = []
    for section in schema:
        for field in section.get("fields", []):
            if (
                not field.get("required")
                or field["key"] in hidden_keys
                or field.get("type") == "boolean"
                or field.get("readonly")
            ):
                continue
            val = attrs.get(field["key"])
            if val is None or val == "" or val == []:
                blocked.append(field["key"])

    for section in schema:
        for field in section.get("fields", []):
            if field["key"] in hidden_keys:
                continue
            weight = field.get("weight", 1)
            if weight <= 0:
                continue
            total_weight += weight
            val = attrs.get(field["key"])
            # `[]` is an emptied multiple_select — the mandatory gate above and
            # `_is_empty_attr` both read it as empty, so scoring it as filled
            # was a self-contradiction. A boolean has three states since #1266
            # (None / Yes / No): an explicit **No** is a maintained value and
            # counts, exactly like `0`; only None, "" and [] are empty — the
            # same rule as `isEmptyAttrValue` on the client, so the breakdown
            # never promises a gain that setting the field cannot deliver.
            filled = val is not None and val != "" and val != []
            if filled:
                filled_weight += weight
            factors.append(
                Factor("field", field["key"], weight, filled, section=section.get("section"))
            )

    lc = card.lifecycle or {}
    choices = subtype_keys(subtypes)
    builtins = {
        "description": bool(card.description and card.description.strip()),
        "lifecycle": any(lc.get(p) for p in PHASE_CHRONOLOGICAL),
    }
    if choices:
        builtins["subtype"] = card.subtype in choices
    blocked_builtins = []
    for key, filled in builtins.items():
        # Approval needs a real date. Scoring keeps the historical truthiness check.
        if key in ctx.required_builtins and not (
            any(parse_lifecycle_date(lc.get(p)) is not None for p in PHASE_CHRONOLOGICAL)
            if key == "lifecycle"
            else filled
        ):
            blocked_builtins.append(key)
        weight = _bucket_weight(dq_cfg, key)
        if weight > 0:
            total_weight += weight
            if filled:
                filled_weight += weight
            factors.append(Factor(key, key, weight, filled))

    # Mandatory relation sides and mandatory tag groups: each applicable item
    # contributes its bucket weight to total, and to filled only when satisfied.
    # (Summed as count × weight, as before, so the float is unchanged.)
    rel_w = _bucket_weight(dq_cfg, "relations")
    tag_w = _bucket_weight(dq_cfg, "tags")
    # (`mandatory` is loaded exactly when one of the two weights is on.)
    if ctx.mandatory is not None:
        sides, groups = mandatory_items(
            ctx.mandatory, facts.links, optional_relation_sides(subtypes, card.subtype)
        )
        if rel_w > 0:
            total_weight += len(sides) * rel_w
            filled_weight += sum(1 for _, held in sides if held) * rel_w
            factors.extend(
                Factor(
                    "relation",
                    s.key,
                    rel_w,
                    held,
                    side=s.side,
                    other_type_key=s.other_type_key,
                    label=s.label,
                )
                for s, held in sides
            )
        if tag_w > 0:
            total_weight += len(groups) * tag_w
            filled_weight += sum(1 for _, held in groups if held) * tag_w
            factors.extend(
                Factor("tag_group", str(tg.id), tag_w, held, name=tg.name) for tg, held in groups
            )

    # Required roles share one weighted slot. Legacy types keep their counting-role rule.
    stake_w = _bucket_weight(dq_cfg, "stakeholders")
    missing = [r for r in ctx.required_roles if r["key"] not in facts.eligible_role_keys]
    if ctx.required_roles or (stake_w > 0 and ctx.counting_role_keys):
        filled = not missing if ctx.required_roles else facts.holds_counting_stakeholder
        total_weight += stake_w
        if filled:
            filled_weight += stake_w
        factors.append(
            Factor(
                "stakeholders",
                "stakeholders",
                stake_w,
                filled,
                missing_stakeholder_roles=missing or None,
            )
        )

    ungated = round((filled_weight / total_weight) * 100, 1) if total_weight else 0.0
    return ScoreBreakdown(
        score=0.0 if blocked else ungated,
        ungated_score=ungated,
        total_weight=total_weight,
        filled_weight=filled_weight,
        blocked_by_required=blocked,
        factors=factors,
        blocked_by_required_builtins=blocked_builtins,
        blocked_by_required_roles=missing,
    )


def score_card(card: Card, ctx: ScoringContext, facts: CardFacts) -> float:
    """A card's data-quality score (0-100) from weighted completeness.

    Pure: everything it reads about the database is in ``ctx`` and ``facts``.
    """
    return score_breakdown(card, ctx, facts).score


async def calc_data_quality_breakdown(
    db: AsyncSession, card: Card, *, now: datetime | None = None
) -> ScoreBreakdown | None:
    """One card's score with every factor behind it; None when its type is gone.

    The stored score and the live breakdown use this scorer. Time-based user
    expiry is reflected in the breakdown immediately; the stored score follows
    at the next successful hourly account-maintenance tick.
    """
    ctx = await load_scoring_context(db, card.type)
    if ctx is None:
        return None
    facts = await load_scoring_facts(db, ctx, [card.id], now=now)
    return score_breakdown(card, ctx, facts[card.id])


async def calc_data_quality(db: AsyncSession, card: Card, *, now: datetime | None = None) -> float:
    """Calculate a card's data-quality score (0-100) from weighted completeness."""
    breakdown = await calc_data_quality_breakdown(db, card, now=now)
    return breakdown.score if breakdown else 0.0


async def rescore_cards(
    db: AsyncSession,
    card_ids: Iterable[uuid.UUID],
    *,
    chunk_size: int = 500,
    now: datetime | None = None,
) -> int:
    """Rescore the given cards; return how many stored scores changed.

    For the card-context mutations that feed the score but never go through
    ``PATCH /cards`` — stakeholders, relations, tags — and for the config
    changes ``rescore_card_type`` handles. Those all shape a built-in bucket,
    so without this the stored score silently reflects whatever the state was
    at the card's last edit.

    The ids may span several types (rollback, bulk stakeholder changes): each
    type's config is loaded once per call, and each chunk's facts in a fixed
    number of queries per type, so the cost does not grow with the card count.

    Never commits and never flushes: the caller owns the transaction, and in
    the bulk endpoints it owns a dry-run savepoint that must still be able to
    discard everything this wrote.
    """
    ids = list(dict.fromkeys(card_ids))
    now = now or datetime.now(UTC)
    changed = 0
    contexts: dict[str, ScoringContext | None] = {}
    for i in range(0, len(ids), chunk_size):
        chunk = ids[i : i + chunk_size]
        cards = (await db.execute(select(Card).where(Card.id.in_(chunk)))).scalars().all()
        by_type: dict[str, list[Card]] = {}
        for card in cards:
            by_type.setdefault(card.type, []).append(card)
        scores: list[tuple[Card, float]] = []
        for type_key, group in by_type.items():
            if type_key not in contexts:
                contexts[type_key] = await load_scoring_context(db, type_key)
            ctx = contexts[type_key]
            if ctx is None:
                scores.extend((card, 0.0) for card in group)
                continue
            facts = await load_scoring_facts(db, ctx, [card.id for card in group], now=now)
            scores.extend((card, score_card(card, ctx, facts[card.id])) for card in group)
        # Assigned only once every query of the chunk has run, so no autoflush
        # interleaves an UPDATE per card between them.
        for card, score in scores:
            if card.data_quality != score:
                card.data_quality = score
                changed += 1
    return changed


async def lock_stakeholder_user_cards(
    db: AsyncSession, user_ids: Iterable[uuid.UUID]
) -> list[uuid.UUID]:
    """Capture and lock affected cards before an account edit or assignment cascade."""
    from app.services.stakeholder_service import lock_stakeholder_cards, lock_stakeholder_users

    ids = sorted(set(user_ids))
    if not ids:
        return []
    # User-first locking also covers an assignment not yet visible to this transaction.
    with db.no_autoflush:
        await lock_stakeholder_users(db, ids, for_account_change=True)
        affected: set[uuid.UUID] = set()
        for start in range(0, len(ids), 500):
            affected.update(
                await db.scalars(
                    select(Stakeholder.card_id)
                    .where(Stakeholder.user_id.in_(ids[start : start + 500]))
                    .distinct()
                )
            )
        card_ids = sorted(affected)
        await lock_stakeholder_cards(db, card_ids)
    return card_ids


async def rescore_stakeholder_users(
    db: AsyncSession, user_ids: Iterable[uuid.UUID], *, now: datetime | None = None
) -> int:
    """Refresh affected cards under their locks; the caller owns the transaction."""
    card_ids = await lock_stakeholder_user_cards(db, user_ids)
    if not card_ids:
        return 0
    await db.flush()
    with derived_maintenance(db):
        return await rescore_cards(db, card_ids, now=now)


async def lock_new_card_scoring(db: AsyncSession, type_key: str) -> None:
    """Keep scoring configuration stable until a new card is committed."""
    await lock_scoring_configuration(db, [type_key], shared=True)


async def lock_scoring_configuration(
    db: AsyncSession, type_keys: Iterable[str], *, shared: bool = False
) -> None:
    """Lock types in key order, shared for card creation and restoration."""
    keys = sorted(set(type_keys))
    for start in range(0, len(keys), 500):
        statement = (
            select(CardType.key)
            .where(CardType.key.in_(keys[start : start + 500]))
            .order_by(CardType.key)
        )
        await db.execute(
            statement.with_for_update(read=True)
            if shared
            else statement.with_for_update(key_share=True)
        )


async def rescore_card_type(db: AsyncSession, type_key: str) -> int:
    """Rescore every active card of a type after a scoring-config change.

    Changing a card type's weights, or which of its stakeholder roles count,
    moves the denominator for every card of that type at once — so the change
    has to take effect immediately rather than waiting for each card to be
    edited. Does not commit; the caller owns the transaction.
    """
    # Wait for in-flight creations before taking the snapshot of existing cards.
    await lock_scoring_configuration(db, [type_key])
    ids = list(
        (
            await db.execute(
                select(Card.id)
                .where(Card.type == type_key, Card.status == "ACTIVE")
                .order_by(Card.id)
                .with_for_update(key_share=True)
            )
        ).scalars()
    )
    # Config-driven housekeeping: the admin who moved a weight did not review
    # every card of the type, so their Modified dates must not say otherwise.
    with derived_maintenance(db):
        return await rescore_cards(db, ids)


async def recompute_all_data_quality(db: AsyncSession, *, chunk_size: int = 500) -> int:
    """Rescore ``data_quality`` for every non-archived card. Returns the count
    of cards whose stored score changed.

    Used wherever scores may have been produced by something other than the
    canonical scorer above — the demo seed's dict-based approximation, or an
    older workspace importer — so the Dashboard's Average Completion reflects
    the same math everywhere.
    """
    ids = list((await db.execute(select(Card.id).where(Card.status != "ARCHIVED"))).scalars().all())
    with derived_maintenance(db):
        changed = await rescore_cards(db, ids, chunk_size=chunk_size)
        await db.flush()
    return changed
