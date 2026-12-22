"""May this card be approved? The one definition (discussion #1494).

Mandatory links, tag groups, applicable required built-ins and eligible
holders of required stakeholder roles are checked on every new approval.
The optional policy adds required custom fields and a minimum displayed
quality score. Tightening a requirement never changes an existing approval.

Every decision is a plain function here (no route handler logic), so the
approve endpoint, the readiness read, bulk create and the MCP tool share it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.card_type import CardType
from app.services import card_completeness
from app.services.data_quality import (
    ScoreBreakdown,
    load_scoring_context,
    load_scoring_facts,
    score_breakdown,
)

# A mandatory relation or tag group is missing (the code clients knew first).
CODE_MANDATORY_MISSING = "approval_blocked_mandatory_missing"
# Only the per-type policy blocks: a required field or the minimum score.
CODE_POLICY = "approval_blocked_policy"
# Bulk create: a non-DRAFT status was asked for without the approval permission.
CODE_PERMISSION_MISSING = "approval_permission_missing"

# The English name of each mandatory built-in attribute (#1527); clients name
# a ``builtin`` entry in the user's language from its key.
BUILTIN_LABELS: dict[str, str] = {
    "description": "Description",
    "lifecycle": "Lifecycle",
    "subtype": "Subtype",
}

# What a ``missing_required_fields`` entry is.
KIND_FIELD = "field"
KIND_BUILTIN = "builtin"
KIND_STAKEHOLDER_ROLE = "stakeholder_role"

MIN_SCORE_FLOOR = 1
MIN_SCORE_CEILING = 100

REQUIRES_FIELDS_KEY = "approval_requires_fields"
MIN_SCORE_KEY = "approval_min_data_quality"


class ApprovalPolicyError(ValueError):
    """A policy value that is not what the column accepts."""


@dataclass(frozen=True)
class ApprovalPolicy:
    """A card type's approval requirements beyond mandatory relations / tags."""

    requires_fields: bool = False
    min_data_quality: int | None = None

    @property
    def active(self) -> bool:
        """Whether either optional rule is on."""
        return self.requires_fields or self.min_data_quality is not None


NO_POLICY = ApprovalPolicy()


@dataclass(frozen=True)
class ApprovalBlockers:
    """Everything that stops a card being approved right now."""

    missing_relations: list[dict] = field(default_factory=list)
    missing_tag_groups: list[dict] = field(default_factory=list)
    missing_required_fields: list[dict] = field(default_factory=list)
    data_quality: dict | None = None

    @property
    def blocked(self) -> bool:
        return bool(
            self.missing_relations
            or self.missing_tag_groups
            or self.missing_required_fields
            or self.data_quality
        )

    @property
    def code(self) -> str | None:
        """``None`` when nothing blocks. A missing relation or tag group keeps
        the original code, so a client that only knows it keeps working."""
        if self.missing_relations or self.missing_tag_groups:
            return CODE_MANDATORY_MISSING
        if self.blocked:
            return CODE_POLICY
        return None

    def as_dict(self) -> dict:
        """The blockers object: all four keys, always."""
        return {
            "missing_relations": list(self.missing_relations),
            "missing_tag_groups": list(self.missing_tag_groups),
            "missing_required_fields": list(self.missing_required_fields),
            "data_quality": None if self.data_quality is None else dict(self.data_quality),
        }

    def as_detail(self) -> dict:
        """The approve endpoint's 400 ``detail``: the code plus the blockers."""
        return {"code": self.code, **self.as_dict()}


NOTHING_BLOCKS = ApprovalBlockers()


def displayed_score(score: float) -> int:
    """The score as the UI shows it: half up (JS ``Math.round``), never
    Python's half-to-even ``round`` — 70.5 reads 71, 69.5 reads 70."""
    return math.floor(score + 0.5)


def _field_info(fields_schema: object) -> dict[str, dict]:
    """``{field key: {key, label, section, kind}}`` from a type's ``fields_schema``."""
    out: dict[str, dict] = {}
    for section in fields_schema if isinstance(fields_schema, list) else []:
        if not isinstance(section, dict):
            continue
        for f in section.get("fields") or []:
            if isinstance(f, dict) and isinstance(f.get("key"), str):
                out.setdefault(
                    f["key"],
                    {
                        "key": f["key"],
                        "label": f.get("label") or f["key"],
                        "section": section.get("section"),
                        "kind": KIND_FIELD,
                        "translations": None,
                    },
                )
    return out


def _unknown_field(key: str) -> dict:
    """The missing entry of a required field ``fields_schema`` does not name."""
    return {"key": key, "label": key, "section": None, "kind": KIND_FIELD, "translations": None}


def role_entry(key: str, role: dict | None) -> dict:
    """The missing entry of a required stakeholder role nobody holds."""
    role = role or {}
    return {
        "key": key,
        "label": role.get("label") or key,
        "section": None,
        "kind": KIND_STAKEHOLDER_ROLE,
        "translations": dict(role.get("translations") or {}),
    }


def evaluate(
    policy: ApprovalPolicy,
    missing: dict,
    breakdown: ScoreBreakdown | None,
    fields_schema: object = None,
) -> ApprovalBlockers:
    """The verdict for one card. Pure.

    The scorer supplies missing built-ins and roles even at zero weight.
    A custom field pins the score to zero, so list it whenever either optional
    policy is active. Mandatory links and tag groups retain error precedence.
    """
    required: list[dict] = []
    shortfall: dict | None = None
    if breakdown is not None:
        if policy.active and breakdown.blocked_by_required:
            info = _field_info(fields_schema)
            required.extend(
                info.get(key, _unknown_field(key)) for key in breakdown.blocked_by_required
            )
        required.extend(
            {
                "key": key,
                "label": BUILTIN_LABELS[key],
                "section": None,
                "kind": KIND_BUILTIN,
                "translations": None,
            }
            for key in breakdown.blocked_by_required_builtins
        )
        required.extend(
            role_entry(role["key"], role) for role in breakdown.blocked_by_required_roles
        )
        minimum = policy.min_data_quality
        if minimum is not None and breakdown.total_weight > 0:
            score = displayed_score(breakdown.score)
            if score < minimum:
                shortfall = {"score": score, "minimum": minimum}
    return ApprovalBlockers(
        missing_relations=list(missing.get("relations") or []),
        missing_tag_groups=list(missing.get("tag_groups") or []),
        missing_required_fields=required,
        data_quality=shortfall,
    )


# ── Policy values ──────────────────────────────────────────────────────


def _check_requires_fields(value: object) -> bool:
    if not isinstance(value, bool):
        raise ApprovalPolicyError(f"{REQUIRES_FIELDS_KEY} must be a boolean")
    return value


def _check_min_score(value: object) -> int | None:
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not MIN_SCORE_FLOOR <= value <= MIN_SCORE_CEILING
    ):
        raise ApprovalPolicyError(
            f"{MIN_SCORE_KEY} must be null or a whole number from "
            f"{MIN_SCORE_FLOOR} to {MIN_SCORE_CEILING}"
        )
    return value


def validate_policy(body: dict) -> dict:
    """The policy keys ``body`` carries, checked. An absent key is left out
    (unchanged on a PATCH). Raises :class:`ApprovalPolicyError` for anything
    but a JSON boolean, or but ``null`` / a JSON integer 1-100."""
    out: dict = {}
    if REQUIRES_FIELDS_KEY in body:
        out[REQUIRES_FIELDS_KEY] = _check_requires_fields(body[REQUIRES_FIELDS_KEY])
    if MIN_SCORE_KEY in body:
        out[MIN_SCORE_KEY] = _check_min_score(body[MIN_SCORE_KEY])
    return out


_TRUE_TEXT = ("true", "yes", "1")
_FALSE_TEXT = ("false", "no", "0")


def _cell_bool(value: object) -> object:
    """A spreadsheet cell read as a boolean where it plainly is one."""
    if isinstance(value, str):
        text = value.strip().lower()
        if text in _TRUE_TEXT:
            return True
        if text in _FALSE_TEXT:
            return False
    elif isinstance(value, int) and not isinstance(value, bool) and value in (0, 1):
        return bool(value)
    return value


def _cell_int(value: object) -> object:
    """A spreadsheet cell read as a whole number where it plainly is one."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().isdecimal():
        digits = value.strip().lstrip("0")
        if len(digits) <= 3:
            return int(digits or "0")
    return value


def clean_policy_row(data: dict) -> list[str]:
    """Normalise the policy columns of an imported card-type row, in place.

    A workspace bundle comes from a spreadsheet: a whole number may read back
    as ``70.0`` or ``"70"``, a switch as ``"TRUE"``. Those are taken for what
    they say. A blank switch is dropped (the NOT NULL column keeps its stored
    value or default), a blank minimum is no minimum, and anything else the
    column cannot hold is dropped too, with one message per value for the
    import report. A column the row does not carry is left alone.
    """
    errors: list[str] = []
    if REQUIRES_FIELDS_KEY in data:
        raw = data[REQUIRES_FIELDS_KEY]
        if raw is None or raw == "":
            data.pop(REQUIRES_FIELDS_KEY)
        else:
            try:
                data[REQUIRES_FIELDS_KEY] = _check_requires_fields(_cell_bool(raw))
            except ApprovalPolicyError:
                data.pop(REQUIRES_FIELDS_KEY)
                errors.append(f"{REQUIRES_FIELDS_KEY} {raw!r} is not a boolean; ignored")
    if MIN_SCORE_KEY in data:
        raw = data[MIN_SCORE_KEY]
        if raw is None or raw == "":
            data[MIN_SCORE_KEY] = None
        else:
            try:
                data[MIN_SCORE_KEY] = _check_min_score(_cell_int(raw))
            except ApprovalPolicyError:
                data.pop(MIN_SCORE_KEY)
                errors.append(
                    f"{MIN_SCORE_KEY} {raw!r} is not a whole number from "
                    f"{MIN_SCORE_FLOOR} to {MIN_SCORE_CEILING}; ignored"
                )
    return errors


# ── Bulk create ────────────────────────────────────────────────────────


def resolve_created_status(
    requested: str | None,
    has_permission: bool,
    blockers: ApprovalBlockers | None,
) -> tuple[str, dict | None]:
    """The approval status a bulk-created card is stored with, and why it is
    not the one asked for (``None`` when it is).

    DRAFT (or nothing) needs nothing. Any other status needs the type's
    ``inventory.approval_status`` permission; APPROVED must also pass the gate,
    so the caller passes the card's ``blockers`` for it. A refused status lands
    the card as DRAFT, with ``{"requested", "code", ...blockers}``.
    """
    if requested is None or requested == "DRAFT":
        return "DRAFT", None
    if not has_permission:
        return "DRAFT", {
            "requested": requested,
            "code": CODE_PERMISSION_MISSING,
            **NOTHING_BLOCKS.as_dict(),
        }
    if requested == "APPROVED":
        if blockers is None:
            raise ValueError("APPROVED needs the card's approval blockers")
        if blockers.blocked:
            return "DRAFT", {"requested": requested, **blockers.as_detail()}
    return requested, None


# ── Database ───────────────────────────────────────────────────────────


async def load_policy(db: AsyncSession, type_key: str) -> ApprovalPolicy:
    """A type's approval policy; no policy when the type does not exist."""
    row = (
        await db.execute(
            select(CardType.approval_requires_fields, CardType.approval_min_data_quality).where(
                CardType.key == type_key
            )
        )
    ).one_or_none()
    if row is None:
        return NO_POLICY
    requires_fields, minimum = row
    return ApprovalPolicy(requires_fields=bool(requires_fields), min_data_quality=minimum)


async def approval_blockers(
    db: AsyncSession,
    card: Card,
    *,
    policy: ApprovalPolicy | None = None,
    breakdown: ScoreBreakdown | None = None,
    fields_schema: object = None,
) -> ApprovalBlockers:
    """What stops ``card`` being approved now.

    Use the current type configuration and eligible assignments. The stored
    percentage can outlive a holder's account access.
    """
    if policy is None:
        policy = await load_policy(db, card.type)
    if breakdown is None:
        ctx = await load_scoring_context(db, card.type)
        if ctx is not None:
            facts = (await load_scoring_facts(db, ctx, [card.id]))[card.id]
            if policy.active or ctx.required_roles or ctx.required_builtins:
                breakdown = score_breakdown(card, ctx, facts)
                fields_schema = ctx.fields_schema
            # Reuse the same facts for both decisions, including across UTC midnight.
            if ctx.mandatory is not None:
                missing = card_completeness.evaluate(
                    ctx.mandatory,
                    facts.links,
                    card_completeness.optional_relation_sides(ctx.subtypes, card.subtype),
                )
                return evaluate(policy, missing, breakdown, fields_schema)
    missing = await card_completeness.missing_mandatory(db, card)
    return evaluate(policy, missing, breakdown, fields_schema)
