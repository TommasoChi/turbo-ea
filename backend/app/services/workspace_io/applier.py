"""Apply a parsed workspace bundle into the live database.

Two entry points share one engine:

* :func:`apply_bundle` writes the bundle flat in the caller's transaction and
  commits once. Sections run in dependency order; per-row failures are recorded
  on the section result (not raised), while an unexpected section error aborts
  the whole import so the job handler can roll back and mark it failed.
* :func:`diff_bundle` runs the *same* engine inside a single savepoint that is
  rolled back at the end, so the returned counts reflect exactly what an apply
  would do (including same-batch parent/endpoint resolution) without persisting
  anything — the dry-run preview.

Running every section in one transaction scope (no per-section savepoint
released mid-run) keeps cards created in the cards pass visible to the
relations/tags passes.

Idempotent upsert-by-natural-key throughout: metamodel/config by key, settings
by merge, users by email, cards by ``external_id``/``(type, parent, name)``,
relations by ``(type, source, target)``. Re-importing the same bundle is a
no-op (all-skip).
"""

from __future__ import annotations

import ast
import copy
import functools
import uuid
from collections.abc import Awaitable, Callable
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import UTC
from typing import Any, cast

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import Select, exists, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import (
    migrate_legacy_app_permissions,
    strip_legacy_card_permissions,
    with_legacy_cost_grant,
    with_legacy_edit_cost_grant,
    with_legacy_license_grant,
)
from app.models.app_settings import AppSettings
from app.models.archimate_relation_mapping import ArchimateRelationMapping
from app.models.architecture_decision import ArchitectureDecision
from app.models.architecture_decision_link import ArchitectureDecisionLink
from app.models.calculation import Calculation
from app.models.card import Card
from app.models.card_type import CardType
from app.models.card_type_category import CardTypeCategory
from app.models.diagram import Diagram, diagram_cards
from app.models.diagram_group import DiagramGroup, diagram_group_members
from app.models.enterprise_object import EnterpriseObjectCardMapping
from app.models.license_metric import LicenseMetric
from app.models.license_type import LicenseType
from app.models.relation import Relation
from app.models.relation_type import RelationType
from app.models.role import Role
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.tag import CardTag, Tag, TagGroup
from app.models.user import User
from app.schemas.cost_history import MAX_COST_HISTORY_KEY_LENGTH, has_invalid_cost_key
from app.schemas.licenses import (
    LicenseMetricCreate,
    LicenseMetricUpdate,
    LicenseTypeCreate,
    LicenseTypeUpdate,
)
from app.services import approval_gate, card_reference, card_type_categories, decision_links_legacy
from app.services.archimate import mapping_profiles
from app.services.attachment_validation import (
    MAX_BRANDING_IMAGE_BYTES,
    SNIFF_BYTES,
    sniff_raster_image,
)
from app.services.bo_relationship_constants import (
    APPLICATION_RELATION,
    APPLICATION_TYPE,
    BO_RELATIONSHIP_KIND,
    BO_TYPE,
    ER_RELATION,
    MASTER,
    OWNERSHIP_KEY,
)
from app.services.calculation_needs import formula_error
from app.services.card_costs import COST_ITEM_TYPES
from app.services.card_resolver import CardResolver
from app.services.card_write_service import lock_bo_relation_writes
from app.services.licensing_migration import LICENSING_TYPES, MODEL_KEY, without_model_field
from app.services.lifecycle import normalize_relation_lifecycle
from app.services.organization_cones import ORGANIZATION_CONES_SETTING
from app.services.permission_service import permissions_allow_automatic_role
from app.services.principle_service import ensure_principle_references
from app.services.relation_orientation import oriented
from app.services.retired_application_fields import (
    without_retired_attributes,
    without_retired_fields,
)
from app.services.workspace_io import append_only as ao
from app.services.workspace_io import exporter as exp
from app.services.workspace_io import license_compat, schema
from app.services.workspace_io import remap as rm
from app.services.workspace_io.bundle import (
    CONTENT_SHEETS,
    INSTANCE_LOCAL_SHEETS,
    PORTABLE_SETTINGS_KEYS,
    WorkspaceBundle,
    from_cell,
)
from app.services.workspace_io.entities import _content_owners, _nullable, apply_entity_section
from app.services.workspace_io.secrets import (
    GENERAL_SECRET_PATHS,
    portable_general_settings,
)
from app.services.workspace_io.sections import (
    ENTITY_SECTIONS,
    SHEET_DIAGRAM_CARDS,
    SHEET_DIAGRAM_GROUP_MEMBERS,
)


@dataclass(frozen=True)
class PendingCardEvent:
    """A ``card.created`` event the Cards pass holds until the run stands."""

    event_type: str
    data: dict[str, Any]
    card_id: uuid.UUID
    user_id: uuid.UUID

    async def publish(self, db: AsyncSession) -> None:
        from app.services.event_bus import event_bus

        await event_bus.publish(
            self.event_type, self.data, db=db, card_id=self.card_id, user_id=self.user_id
        )


@dataclass
class SectionResult:
    sheet: str
    created: int = 0
    updated: int = 0
    skipped: int = 0
    conflict: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)
    # Reason-keyed skip counters (e.g. {"identical": 30}). Keys are stable
    # snake_case identifiers translated client-side; a skip is almost always
    # "already present on this instance — no action needed".
    skip_reasons: dict[str, int] = field(default_factory=dict)
    # What translating the ids inside this section's blobs did (#1246):
    # remapped / relinked_by_name / unresolved / ambiguous / … / healed.
    references: dict[str, int] = field(default_factory=dict)
    # How many of ``errors`` are reference notes (a diagram card the name
    # fallback could not place). Capped so they cannot crowd out a row failure.
    reference_notes: int = field(default=0, repr=False)
    # Things the admin should act on that are neither a skip nor an error,
    # keyed like ``skip_reasons`` (e.g. {"users_deactivated": 3}, #1435).
    notes: dict[str, int] = field(default_factory=dict)

    def note(self, key: str, n: int = 1) -> None:
        self.notes[key] = self.notes.get(key, 0) + n

    def skip(self, reason: str = "already_present") -> None:
        self.skipped += 1
        self.skip_reasons[reason] = self.skip_reasons.get(reason, 0) + 1

    def note_references(self, tally: rm.RewriteTally, *, healed: bool = False) -> None:
        """Fold one row's rewrite into the section. A healed row — an earlier
        import's row whose stale ids were rewritten in place — counts as an
        update and is named as such."""
        for key, n in tally.counts.items():
            self.references[key] = self.references.get(key, 0) + n
        room = rm.MAX_MESSAGES - self.reference_notes
        if room > 0 and tally.messages:
            self.errors.extend(tally.messages[:room])
            self.reference_notes += min(room, len(tally.messages))
        if healed:
            self.updated += 1
            self.references["healed"] = self.references.get("healed", 0) + 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "sheet": self.sheet,
            "created": self.created,
            "updated": self.updated,
            "skipped": self.skipped,
            "conflict": self.conflict,
            "failed": self.failed,
            "errors": self.errors[:50],
            "errors_total": len(self.errors),
            "skip_reasons": dict(self.skip_reasons),
            "references": dict(self.references),
            "notes": dict(self.notes),
        }


@dataclass
class ApplyResult:
    dry_run: bool
    sections: list[SectionResult] = field(default_factory=list)
    missing_extensions: list[str] = field(default_factory=list)
    native_revisions: dict[str, str] = field(default_factory=dict, repr=False)
    # Rows an append-only run (a community content pack) may not create: each
    # would attach to something the run did not create, or sits on a sheet
    # the rule refuses. Filled only under ``append_only``; the caller's
    # ``check`` refuses the run when it is not empty.
    append_only_problems: list[str] = field(default_factory=list)

    @property
    def total_failed(self) -> int:
        return sum(s.failed for s in self.sections)

    @property
    def total_conflict(self) -> int:
        return sum(s.conflict for s in self.sections)

    def as_dict(self) -> dict[str, Any]:
        out = {
            "dry_run": self.dry_run,
            "sections": [s.as_dict() for s in self.sections],
            "missing_extensions": list(self.missing_extensions),
            "totals": {
                "created": sum(s.created for s in self.sections),
                "updated": sum(s.updated for s in self.sections),
                "skipped": sum(s.skipped for s in self.sections),
                "conflict": self.total_conflict,
                "failed": self.total_failed,
            },
        }
        if self.append_only_problems:
            out["append_only_problems"] = list(self.append_only_problems[:50])
        return out


def _coerce(row: dict[str, Any], columns: tuple[str, ...], json_cols: frozenset[str]) -> dict:
    """Coerce one sheet row into column values.

    A column the sheet does not carry is left out of the result entirely,
    rather than coerced to None. "This bundle has nothing to say about the
    column" is not the same statement as "set this column to NULL": a bundle
    written before the column existed, or a hand-authored content pack that
    lists only the columns it cares about, must not blank it — and for a
    NOT NULL column with a default, writing None fails the insert outright.
    An empty *cell* in a column the sheet does declare still clears the value,
    so exports keep their ability to blank a field.
    """
    out: dict[str, Any] = {}
    for col in columns:
        if col not in row:
            continue
        out[col] = from_cell(row[col], is_json=col in json_cols)
    return out


def _update_if_changed(
    current: Any, data: dict[str, Any], cols, sr: SectionResult, *, mapping_changed: bool = False
) -> None:
    """Write only the columns that actually differ. Counts the row as
    ``updated`` when something changed and ``skipped`` when it's identical, so
    re-importing an unchanged export into the same instance is a true no-op."""
    # A column the bundle does not carry is left alone — see _coerce.
    changed = [c for c in cols if c in data and getattr(current, c) != data[c]]
    for col in changed:
        setattr(current, col, data[col])
    if changed or mapping_changed:
        sr.updated += 1
    else:
        sr.skip("identical")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def apply_bundle(
    db: AsyncSession,
    bundle: WorkspaceBundle,
    user: User,
    *,
    commit: bool = True,
    native_revisions: dict[str, str] | None = None,
) -> ApplyResult:
    """Apply every sheet. Changes ``bundle``: its ``CardLicenses`` rows are replaced by the
    rows without the cells of an unknown metric or type (``_apply_license_catalogue``)."""
    return await _run(
        db, bundle, user, dry_run=False, commit=commit, native_revisions=native_revisions
    )


async def diff_bundle(db: AsyncSession, bundle: WorkspaceBundle, user: User) -> ApplyResult:
    return await _run(db, bundle, user, dry_run=True)


async def missing_extensions(db: AsyncSession, bundle: WorkspaceBundle) -> list[str]:
    """The extension keys the bundle's card types are stamped with that have
    no install on this instance (no ``extensions`` row other than
    ``removed``; a disabled or failed install still counts), sorted.

    Only the whole-workspace import asks: a content pack's own stamps name the
    extension being installed, so :func:`apply_selected` never reports them.
    A cell that does not parse names nothing here — the card-types pass
    reports it.
    """
    from app.models.extension import Extension
    from app.services.extensions.contribution_guard import stamps_in

    used: set[str] = set()
    for row in bundle.rows(schema.SHEET_CARD_TYPES):
        try:
            data = _coerce(row, ("fields_schema", "subtypes"), exp.CARD_TYPE_JSON)
        except ValueError:
            continue
        used |= stamps_in(data.get("fields_schema"), data.get("subtypes"))
    if not used:
        return []
    # Every live install, not only the used keys: the table holds a handful of
    # rows, and the set difference below is what keeps the answer to ``used``.
    installed = set(
        (await db.execute(select(Extension.key).where(Extension.status != "removed"))).scalars()
    )
    return sorted(used - installed)


async def apply_selected(
    db: AsyncSession,
    bundle: WorkspaceBundle,
    user: User,
    *,
    sheets: set[str],
    dry_run: bool,
    check: Callable[[ApplyResult], None] | None = None,
    append_only: bool = False,
) -> ApplyResult:
    """Run the apply engine over a subset of sheets.

    Public facade for callers outside workspace transfer (the Extension
    Store's content packs) that reuse the idempotent upsert engine —
    built-in protection, topo-sorted cards, dry-run via savepoint — over an in-memory
    :class:`WorkspaceBundle` carrying only the listed sheets. Changes ``bundle`` like
    :func:`apply_bundle` when ``CardLicenses`` is selected.

    ``check`` sees the result once every section has run and before anything
    commits; raising from it aborts the run. In a dry run the savepoint is
    rolled back as always; in a real apply nothing is committed and the
    caller rolls the transaction back (a community content pack's append-only
    rule uses this, so it holds at the real apply too).

    ``append_only`` holds every row the run creates to what the same run
    created (:mod:`workspace_io.append_only`), refuses every sheet that does
    not report what it attaches to, and clamps the columns whose effect
    reaches beyond the row. What breaks the rule lands in
    ``result.append_only_problems`` for ``check`` to refuse, so it needs one.
    """
    if append_only and check is None:
        raise ValueError("an append-only run needs a check that refuses its problems")
    return await _run(
        db, bundle, user, dry_run=dry_run, sheets=sheets, check=check, append_only=append_only
    )


def _rename_legacy_date_formula(formula: str) -> str:
    """Rewrite only Initiative data references, preserving all other formula text."""
    output = []
    for line in formula.splitlines(keepends=True):
        stripped = line.strip()
        try:
            tree = ast.parse(stripped)
        except SyntaxError:
            output.append(line)
            continue
        encoded = line.encode()
        prefix = len(line[: len(line) - len(line.lstrip())].encode())
        edits = []
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "data"
                and node.attr == "ActualEnd"
                and node.end_col_offset is not None
            ):
                end = prefix + node.end_col_offset
                edits.append((end - len("ActualEnd"), end, b"actualEnd"))
            elif (
                isinstance(node, ast.Subscript)
                and isinstance(node.value, ast.Name)
                and node.value.id == "data"
                and isinstance(node.slice, ast.Constant)
                and node.slice.value == "ActualEnd"
                and node.slice.end_col_offset is not None
            ):
                start = prefix + node.slice.col_offset
                end = prefix + node.slice.end_col_offset
                quote = b'"' if encoded[start:end].startswith(b'"') else b"'"
                edits.append((start, end, quote + b"actualEnd" + quote))
        for start, end, value in sorted(edits, reverse=True):
            encoded = encoded[:start] + value + encoded[end:]
        output.append(encoded.decode())
    return "".join(output)


def _normalize_legacy_initiative_dates(
    bundle: WorkspaceBundle, sheets_selected: set[str] | None, *, protect_existing_legacy=False
) -> WorkspaceBundle:
    """Interpret a pre-201 legacy date without changing the caller's bundle."""
    from datetime import date

    sheets = dict(bundle.sheets)
    # A selected portal may come from a bundle without its card data. Treat that
    # case conservatively because conflicting historical values cannot be ruled out.
    cards_selected = sheets_selected is None or schema.SHEET_CARDS in sheets_selected
    portals_selected = sheets_selected is None or "WebPortals" in sheets_selected
    imported_portals = any(
        row.get("card_type") == "Initiative" for row in bundle.rows("WebPortals")
    )
    protect_legacy = protect_existing_legacy or imported_portals
    portal_date_conflict = protect_legacy or (portals_selected and not cards_selected)
    types_selected = sheets_selected is None or schema.SHEET_CARD_TYPES in sheets_selected
    settings_selected = sheets_selected is None or schema.SHEET_SETTINGS in sheets_selected
    rows = [dict(row) for row in bundle.rows(schema.SHEET_CARD_TYPES)]
    has_legacy_date = False
    source_has_canonical = False
    incompatible = False
    for row in rows:
        if row.get("key") != "Initiative" or "fields_schema" not in row:
            continue
        try:
            fields_schema = copy.deepcopy(from_cell(row["fields_schema"], is_json=True) or [])
        except (ValueError, TypeError):
            if types_selected:
                raise
            continue
        fields = [
            f
            for section in fields_schema
            if isinstance(section, dict)
            for f in (section.get("fields") or [])
            if isinstance(f, dict)
        ]
        legacy = [f for f in fields if f.get("key") == "ActualEnd"]
        canonical = [f for f in fields if f.get("key") == "actualEnd"]
        source_has_canonical = bool(canonical)
        if any(f.get("type") != "date" for f in legacy + canonical):
            incompatible = True
            continue
        if not legacy:
            continue
        has_legacy_date = True
        if portal_date_conflict and canonical:
            pass
        elif portal_date_conflict:
            for section in fields_schema:
                if isinstance(section, dict) and legacy[0] in (section.get("fields") or []):
                    section["fields"].append({**legacy[0], "key": "actualEnd", "built_in": True})
                    break
        elif canonical:
            for section in fields_schema:
                if isinstance(section, dict) and isinstance(section.get("fields"), list):
                    section["fields"] = [
                        f
                        for f in section["fields"]
                        if not isinstance(f, dict) or f.get("key") != "ActualEnd"
                    ]
        else:
            legacy[0]["key"] = "actualEnd"
        row["fields_schema"] = fields_schema
        for column in ("section_config", "subtypes"):
            if column not in row:
                continue
            value = copy.deepcopy(from_cell(row[column], is_json=True))
            containers = (
                value.values()
                if isinstance(value, dict)
                else value
                if isinstance(value, list)
                else []
            )
            for item in containers:
                if isinstance(item, dict):
                    for prop in ("hidden_fields", "field_order"):
                        if isinstance(item.get(prop), list):
                            keys = item[prop]
                            if portal_date_conflict:
                                if "ActualEnd" in keys and "actualEnd" not in keys:
                                    item[prop] = [*keys, "actualEnd"]
                            else:
                                item[prop] = [
                                    "actualEnd" if key == "ActualEnd" else key for key in keys
                                ]
            row[column] = value
    if types_selected:
        sheets[schema.SHEET_CARD_TYPES] = rows
    settings_rows = (
        [dict(row) for row in bundle.rows(schema.SHEET_SETTINGS)] if settings_selected else []
    )
    for row in settings_rows:
        if incompatible or row.get("key") != "general_settings":
            continue
        try:
            general = copy.deepcopy(from_cell(row.get("value"), is_json=True))
        except (ValueError, TypeError):
            break
        if not isinstance(general, dict):
            break
        if isinstance(general.get("pml.timeline"), dict):
            mapping = general["pml.timeline"]
            if mapping.get("actual_end_key") == "ActualEnd":
                if not protect_legacy:
                    mapping["actual_end_key"] = "actualEnd"
                has_legacy_date = True
        row["value"] = general
        break
    if settings_selected:
        sheets[schema.SHEET_SETTINGS] = settings_rows
    card_rows = [dict(row) for row in bundle.rows(schema.SHEET_CARDS)] if cards_selected else []
    for row in card_rows:
        if incompatible or row.get("type") != "Initiative" or "attributes" not in row:
            continue
        attrs = copy.deepcopy(from_cell(row["attributes"], is_json=True))
        if not isinstance(attrs, dict) or "ActualEnd" not in attrs:
            continue
        legacy_value = attrs["ActualEnd"]
        if not has_legacy_date:
            try:
                if legacy_value is not None:
                    date.fromisoformat(str(legacy_value))
            except ValueError:
                continue
        if "actualEnd" not in attrs and not protect_legacy:
            attrs["actualEnd"] = attrs.pop("ActualEnd")
        elif not protect_legacy and attrs.get("actualEnd") == legacy_value and "actualEnd" in attrs:
            attrs.pop("ActualEnd")
        row["attributes"] = attrs
    if cards_selected:
        sheets[schema.SHEET_CARDS] = card_rows

    if has_legacy_date and not incompatible:
        if not protect_legacy and (
            sheets_selected is None or schema.SHEET_CALCULATIONS in sheets_selected
        ):
            calculations = [dict(row) for row in bundle.rows(schema.SHEET_CALCULATIONS)]
            for row in calculations:
                if row.get("target_type_key") != "Initiative":
                    continue
                if row.get("target_field_key") == "ActualEnd":
                    row["target_field_key"] = "actualEnd"
                if isinstance(row.get("formula"), str):
                    row["formula"] = _rename_legacy_date_formula(row["formula"])
            sheets[schema.SHEET_CALCULATIONS] = calculations
        if sheets_selected is None or "WebPortals" in sheets_selected:
            portals = [dict(row) for row in bundle.rows("WebPortals")]
            for row in portals:
                if row.get("card_type") != "Initiative":
                    continue
                display = copy.deepcopy(from_cell(row.get("display_fields"), is_json=True))
                if portal_date_conflict:
                    config = copy.deepcopy(from_cell(row.get("card_config"), is_json=True))
                    if not isinstance(config, dict):
                        config = {}
                    toggles = config.get("toggles")
                    if not isinstance(toggles, dict):
                        toggles = {}
                    if not source_has_canonical and "field:actualEnd" not in toggles:
                        toggles["field:actualEnd"] = {"card": False, "detail": False}
                    config["toggles"] = toggles
                    row["card_config"] = config
                    continue
                if isinstance(display, list):
                    row["display_fields"] = [
                        "actualEnd" if item == "ActualEnd" else item for item in display
                    ]
                config = copy.deepcopy(from_cell(row.get("card_config"), is_json=True))
                if isinstance(config, dict) and isinstance(config.get("toggles"), dict):
                    toggles = config["toggles"]
                    if "field:ActualEnd" in toggles:
                        legacy = toggles.pop("field:ActualEnd")
                        canonical = toggles.get("field:actualEnd")
                        if isinstance(legacy, dict) and isinstance(canonical, dict):
                            toggles["field:actualEnd"] = {
                                **canonical,
                                "card": bool(legacy.get("card")) and bool(canonical.get("card")),
                                "detail": bool(legacy.get("detail"))
                                and bool(canonical.get("detail")),
                            }
                        else:
                            toggles.setdefault("field:actualEnd", legacy)
                    row["card_config"] = config
                filters = copy.deepcopy(from_cell(row.get("filters"), is_json=True))
                if isinstance(filters, dict) and isinstance(filters.get("attributes"), dict):
                    attributes = filters["attributes"]
                    if "ActualEnd" in attributes:
                        legacy = attributes.pop("ActualEnd")
                        attributes.setdefault("actualEnd", legacy)
                    row["filters"] = filters
            sheets["WebPortals"] = portals
    return WorkspaceBundle(
        manifest=bundle.manifest,
        sheets=sheets,
        assets=bundle.assets,
        parse_errors=bundle.parse_errors,
    )


def _workspace_general_settings(bundle: WorkspaceBundle) -> dict[str, Any]:
    for row in bundle.rows(schema.SHEET_SETTINGS):
        if row.get("key") == "general_settings":
            try:
                value = from_cell(row.get("value"), is_json=True)
            except (ValueError, TypeError):
                return {}
            if isinstance(value, dict):
                cleaned = portable_general_settings(value)
                return cleaned
            return {}
    return {}


async def _timeline_import_conflict(
    db, bundle: WorkspaceBundle, general: dict[str, Any], types_selected: bool
) -> str | None:
    from app.schemas.ppm_timeline import PmlTimelineMapping
    from app.services.ppm_timeline import (
        TimelineValidationError,
        load_timeline_mapping,
        validate_timeline_mapping,
    )

    type_row = (
        next(
            (
                row
                for row in bundle.rows(schema.SHEET_CARD_TYPES)
                if row.get("key") == "Initiative" and "fields_schema" in row
            ),
            None,
        )
        if types_selected
        else None
    )
    if type_row is None and "pml.timeline" not in general:
        return None
    existing = await db.scalar(select(CardType).where(CardType.key == "Initiative"))
    raw = general.get("pml.timeline")
    try:
        mapping = (
            PmlTimelineMapping.model_validate(raw)
            if "pml.timeline" in general
            else await load_timeline_mapping(db)
        )
        fields = existing.fields_schema if existing is not None else []
        if type_row is not None:
            candidate = _coerce(type_row, exp.CARD_TYPE_COLUMNS, exp.CARD_TYPE_JSON)
            _preserve_initiative_actual_dates(candidate, existing)
            fields = candidate.get("fields_schema") or []
        temporary = CardType(key="Initiative", label="Initiative", fields_schema=fields)
        validate_timeline_mapping(mapping, temporary)
    except (ValidationError, TimelineValidationError, TypeError, ValueError) as exc:
        return str(exc)
    return None


async def _finalize_pml_settings(
    db,
    incoming: dict[str, Any],
    ctx: rm.RemapContext,
    result: ApplyResult,
    *,
    general_result: SectionResult | None = None,
) -> None:
    from app.api.v1.ppm_field_settings import _reference_pairs, _validate, load_section
    from app.schemas.ppm_fields import PmlRowKind, PmlSectionConfig

    sr = (
        general_result
        if general_result is not None
        else next((part for part in result.sections if part.sheet == schema.SHEET_SETTINGS), None)
    )
    await db.execute(
        insert(AppSettings)
        .values(id="default", general_settings={}, email_settings={})
        .on_conflict_do_nothing(index_elements=["id"])
    )
    settings = await db.scalar(
        select(AppSettings)
        .where(AppSettings.id == "default")
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    kinds: tuple[PmlRowKind, ...] = ("budget", "cost_item", "invoice")
    previous: dict[str, PmlSectionConfig] = {}
    for kind in kinds:
        previous[kind] = await load_section(db, kind)
    candidates = dict(previous)
    failures: dict[str, Exception] = {}
    selected = {kind for kind in kinds if f"pml.financial_fields.{kind}" in incoming}
    for kind in selected:
        try:
            parsed = PmlSectionConfig.model_validate(incoming[f"pml.financial_fields.{kind}"])
            rewritten, _ = rm.rewrite_pml_field_configuration(parsed.model_dump(mode="json"), ctx)
            candidate = PmlSectionConfig.model_validate(rewritten)
            for field_config in candidate.fields:
                for card_id, card_type in _reference_pairs(candidate, field_config):
                    if not await db.scalar(
                        select(Card.id).where(Card.id == card_id, Card.type == card_type)
                    ):
                        raise ValueError(f"Unresolved {card_type} reference")
            candidates[kind] = candidate
        except (ValueError, ValidationError, HTTPException, TypeError) as exc:
            failures[kind] = exc
    # Budget and cost share a Provider definition, so validate their resulting
    # pair and retain both old definitions if either selected member is invalid.
    for kind in kinds:
        if kind not in selected or kind in failures:
            continue
        try:
            await _validate(db, kind, candidates[kind], previous[kind], prospective=candidates)
        except (ValueError, ValidationError, HTTPException, TypeError) as exc:
            failures[kind] = exc
    if failures.keys() & {"budget", "cost_item"}:
        for kind in selected & {"budget", "cost_item"}:
            failures.setdefault(kind, ValueError("Provider settings pair is incompatible"))
    for kind in kinds:
        if kind in failures:
            ctx.pml_rejected_sections.add(kind)
            ctx.pml_configs[kind] = previous[kind].model_dump(mode="json")
            if sr is not None:
                sr.conflict += 1
                sr.errors.append(f"PML {kind} settings: {failures[kind]}")
            continue
        candidate = candidates[kind]
        if kind not in selected:
            ctx.pml_configs[kind] = candidate.model_dump(mode="json")
            continue
        if candidate == previous[kind]:
            ctx.pml_configs[kind] = candidate.model_dump(mode="json")
            if sr is not None:
                sr.skip("identical")
            continue
        if settings is None:
            settings = AppSettings(id="default", general_settings={}, email_settings={})
            db.add(settings)
        updated = dict(settings.general_settings or {})
        key = f"pml.financial_fields.{kind}"
        updated[key] = candidate.model_dump(mode="json")
        settings.general_settings = updated
        await db.flush()
        ctx.pml_configs[kind] = updated[key]
        if sr is not None:
            sr.updated += 1


async def _prepare_native_transfer(
    db: AsyncSession,
    bundle: WorkspaceBundle,
    user: User,
    *,
    dry_run: bool,
    sheets: set[str] | None,
    expected: dict[str, str] | None,
) -> ApplyResult:
    from app.services.workspace_io.native import (
        _local_dependency_errors,
        check_preview,
        configuration_errors,
        destination_conflicts,
        destination_revisions,
        destination_rows,
        duplicate_native_ids,
    )

    result = ApplyResult(dry_run=dry_run)
    if sheets is not None and not {"Diagrams", SHEET_DIAGRAM_CARDS} & sheets:
        return result
    duplicates = duplicate_native_ids(bundle)
    if duplicates:
        if not dry_run:
            raise ValueError("Native import has duplicate destination IDs; run a new preview")
        result.sections.append(
            SectionResult(
                sheet="Diagrams",
                conflict=len(duplicates),
                errors=[
                    f"Diagrams: duplicate destination id {identifier}"
                    for identifier in sorted(duplicates)
                ],
            )
        )
        return result
    current = await destination_rows(db, bundle, user, lock=not dry_run)
    result.native_revisions = await destination_revisions(
        db, bundle, user, lock=not dry_run, current=current
    )
    errors, invalid_ids = await configuration_errors(db, bundle)
    conflicts = destination_conflicts(bundle, current, invalid_ids=invalid_ids)
    errors.extend(_local_dependency_errors(bundle, current, ignored_ids=invalid_ids | conflicts))
    if errors or conflicts:
        if not dry_run:
            if errors:
                raise ValueError(
                    "Native destination configuration is incompatible; run a new preview"
                )
            raise ValueError("Native destination conflicts with profile or kind; run a new preview")
        result.sections.append(
            SectionResult(
                sheet="Diagrams",
                failed=len(errors),
                conflict=len(conflicts),
                errors=errors
                + [
                    f"Diagrams: incompatible destination {identifier}"
                    for identifier in sorted(conflicts)
                ],
            )
        )
    elif not dry_run:
        check_preview(result.native_revisions, expected)
    return result


async def _run(
    db: AsyncSession,
    bundle: WorkspaceBundle,
    user: User,
    *,
    dry_run: bool,
    sheets: set[str] | None = None,
    commit: bool = True,
    native_revisions: dict[str, str] | None = None,
    check: Callable[[ApplyResult], None] | None = None,
    append_only: bool = False,
) -> ApplyResult:
    with ao.append_only_run(append_only) as ledger:
        return await _run_sections(
            db,
            bundle,
            user,
            dry_run=dry_run,
            sheets=sheets,
            check=check,
            ledger=ledger,
            commit=commit,
            native_revisions=native_revisions,
        )


async def _run_sections(
    db: AsyncSession,
    bundle: WorkspaceBundle,
    user: User,
    *,
    dry_run: bool,
    sheets: set[str] | None,
    check: Callable[[ApplyResult], None] | None,
    ledger: ao.AppendOnlyLedger | None,
    commit: bool,
    native_revisions: dict[str, str] | None,
) -> ApplyResult:
    if ledger is not None and sheets is not None:
        for sheet in sorted(sheets - ao.APPEND_ONLY_SECTIONS):
            if bundle.rows(sheet):
                ledger.refuse_sheet(sheet)
        if ledger.problems:
            result = ApplyResult(dry_run=dry_run, append_only_problems=ledger.problems)
            if check is not None:
                check(result)
            return result
    result = await _prepare_native_transfer(
        db, bundle, user, dry_run=dry_run, sheets=sheets, expected=native_revisions
    )
    if sheets is None:
        result.missing_extensions = await missing_extensions(db, bundle)
    if result.total_failed or result.total_conflict:
        return result
    from app.services.permission_service import effective_role_key

    if not dry_run and effective_role_key(user) != "admin":
        await _run(
            db,
            bundle,
            user,
            dry_run=True,
            sheets=sheets,
            commit=False,
            check=check,
            append_only=ledger is not None,
        )
    # Any existing portal can distinguish the two date keys on card, detail,
    # or implicit display paths. Keep both values until that policy is edited.
    from app.models.web_portal import WebPortal

    existing_portals = list(
        (await db.scalars(select(WebPortal).where(WebPortal.card_type == "Initiative"))).all()
    )
    bundle = _normalize_legacy_initiative_dates(
        bundle, sheets, protect_existing_legacy=bool(existing_portals)
    )

    # Mirror the proven bulk-create dry-run pattern: ONE savepoint for the whole
    # preview, rolled back at the end. The real apply runs flat in the caller's
    # transaction and commits once. Either way every section runs in the SAME
    # transaction scope, so cards created in the cards pass are visible to the
    # relations/tags passes (a per-section savepoint that releases mid-run would
    # break that visibility under the test harness's savepoint-restart fixture).
    root = await db.begin_nested() if dry_run else None

    # A new metamodel field is public by default on an existing portal. Mark
    # newly introduced date keys hidden without altering previously live keys.
    if existing_portals and (sheets is None or schema.SHEET_CARD_TYPES in sheets):
        existing_type = await db.scalar(select(CardType).where(CardType.key == "Initiative"))
        existing_keys = (
            {
                field.get("key")
                for section in (existing_type.fields_schema or [])
                if isinstance(section, dict)
                for field in (section.get("fields") or [])
                if isinstance(field, dict)
            }
            if existing_type is not None
            else set()
        )
        source_rows = [
            row for row in bundle.rows(schema.SHEET_CARD_TYPES) if row.get("key") == "Initiative"
        ]
        source_fields = (
            from_cell(source_rows[0].get("fields_schema"), is_json=True) if source_rows else []
        )
        incoming_keys = {
            field.get("key")
            for section in source_fields or []
            if isinstance(section, dict)
            for field in (section.get("fields") or [])
            if isinstance(field, dict)
        }
        for portal in existing_portals:
            config = dict(portal.card_config or {})
            toggles = dict(config.get("toggles") or {})
            for key in {"ActualEnd", "actualEnd"} & incoming_keys - existing_keys:
                toggles.setdefault(f"field:{key}", {"card": False, "detail": False})
            if toggles != (config.get("toggles") or {}):
                config["toggles"] = toggles
                portal.card_config = config

    def _wanted(sheet: str) -> bool:
        if not (sheets is None or sheet in sheets):
            return False
        return ledger is None or sheet in ao.APPEND_ONLY_SECTIONS

    finalize_cards = sheets is None or bool(
        sheets
        & {
            schema.SHEET_CARDS,
            schema.SHEET_CARD_TAGS,
            schema.SHEET_RELATIONS,
            schema.SHEET_CALCULATIONS,
            "CardCosts",
        }
    )
    lock_imported_users = (
        finalize_cards and _wanted("Stakeholders") and bool(bundle.rows("Stakeholders"))
    )
    locked_user_map: dict[str, uuid.UUID] | None = None
    scoring_types = (
        {
            row["card_type_key"]
            for row in bundle.rows(schema.SHEET_STAKEHOLDER_ROLES)
            if isinstance(row.get("card_type_key"), str) and row["card_type_key"]
        }
        if _wanted(schema.SHEET_STAKEHOLDER_ROLES)
        else set()
    )

    # Source-instance id → target id for every card, relation and tag the core
    # passes create or match, so the entity sections can translate the ids
    # their blobs hold (#1246).
    id_map = rm.IdMap()
    # Card events wait until every section has run and ``check`` passed: the
    # event bus hands a message to its live subscribers (browsers, extension
    # handlers) at publish time, so an event published mid-run would announce
    # a card that a refused apply then rolls back.
    pending_events: list[PendingCardEvent] = []

    # Resolve the candidate schema and mapping before either is written.
    incoming_general = _workspace_general_settings(bundle) if _wanted(schema.SHEET_SETTINGS) else {}
    timeline_conflict = await _timeline_import_conflict(
        db, bundle, incoming_general, _wanted(schema.SHEET_CARD_TYPES)
    )
    financial_keys = {f"pml.financial_fields.{kind}" for kind in ("budget", "cost_item", "invoice")}
    excluded_settings = financial_keys | ({"pml.timeline"} if timeline_conflict else set())
    incoming_mapping = incoming_general.get("pml.timeline")
    blocked_keys = (
        {value for value in incoming_mapping.values() if isinstance(value, str)}
        if isinstance(incoming_mapping, dict)
        else set()
    )

    timeline_state = {"type_rejected": False}
    general_result = SectionResult(sheet=schema.SHEET_SETTINGS)
    sections: list[tuple[str, Callable[..., Awaitable[None]]]] = [
        # Categories first: the card types name them, and a built-in one on the
        # target must win over whatever the bundle carries.
        (schema.SHEET_CARD_TYPE_CATEGORIES, _apply_card_type_categories),
        (
            schema.SHEET_CARD_TYPES,
            functools.partial(
                _apply_card_types,
                user=user,
                reject_timeline=timeline_conflict,
                timeline_state=timeline_state,
                scoring_types=scoring_types if ledger is None and not finalize_cards else None,
            ),
        ),
        (schema.SHEET_RELATION_TYPES, _apply_relation_types),
        *(
            (sec.sheet, _make_config_applier(sec, user))
            for sec in schema.CONFIG_SECTIONS
            if sec.sheet not in _BESPOKE_CONFIG_SHEETS
        ),
        (schema.SHEET_TAG_GROUPS, _apply_tag_groups),
        (schema.SHEET_TAGS, functools.partial(_apply_tags, id_map=id_map)),
        (schema.SHEET_USERS, functools.partial(_apply_users, id_map=id_map)),
        (
            schema.SHEET_SETTINGS,
            functools.partial(
                _apply_settings,
                excluded_general_keys=excluded_settings,
                general_result=general_result,
            ),
        ),
        (
            schema.SHEET_CARDS,
            _make_cards_applier(
                user,
                id_map,
                pending_events,
                timeline_blocked=bool(timeline_conflict),
                blocked_keys=blocked_keys,
            ),
        ),
        (schema.SHEET_CARD_TAGS, functools.partial(_apply_card_tags, id_map=id_map, user=user)),
        (schema.SHEET_RELATIONS, functools.partial(_apply_relations, id_map=id_map, user=user)),
    ]

    try:
        configuration_types = set(scoring_types)
        if _wanted(schema.SHEET_CARD_TYPES):
            configuration_types.update(
                row["key"]
                for row in bundle.rows(schema.SHEET_CARD_TYPES)
                if isinstance(row.get("key"), str) and row["key"]
            )
        if _wanted(schema.SHEET_ROLES) and bundle.rows(schema.SHEET_ROLES):
            configuration_types.add("Organization")
        card_types = (
            {
                row["type"]
                for row in bundle.rows(schema.SHEET_CARDS)
                if isinstance(row.get("type"), str) and row["type"]
            }
            if _wanted(schema.SHEET_CARDS)
            else set()
        )
        if configuration_types or card_types:
            from app.services.data_quality import lock_scoring_configuration

            # Acquire the strongest needed mode once, before any card or role write.
            for type_key in sorted(configuration_types | card_types):
                if type_key in configuration_types:
                    await lock_scoring_configuration(db, [type_key])
                else:
                    await lock_scoring_configuration(db, [type_key], shared=True)
        for sheet, applier in sections:
            if not _wanted(sheet):
                continue
            if (
                lock_imported_users
                and locked_user_map is None
                and sheet in {schema.SHEET_CARDS, schema.SHEET_CARD_TAGS, schema.SHEET_RELATIONS}
            ):
                locked_user_map = await _lock_stakeholder_import_users(db, bundle)
            sr = SectionResult(sheet=sheet)
            result.sections.append(sr)
            if sheet == schema.SHEET_CARDS:
                applier = _make_cards_applier(
                    user,
                    id_map,
                    pending_events,
                    timeline_blocked=bool(timeline_conflict),
                    blocked_keys=blocked_keys,
                )
            await applier(db, bundle, sr, dry_run)
            if sheet == schema.SHEET_CARD_TYPES:
                actual_conflict = await _timeline_import_conflict(
                    db, bundle, incoming_general, False
                )
                if timeline_state["type_rejected"] or actual_conflict:
                    timeline_conflict = actual_conflict or "Initiative type was rejected"
                    excluded_settings.add("pml.timeline")
            if (
                timeline_conflict
                and sheet == schema.SHEET_SETTINGS
                and "pml.timeline" in incoming_general
            ):
                general_result.conflict += 1
                general_result.errors.append(f"PML Timeline mapping: {timeline_conflict}")
        if lock_imported_users and locked_user_map is None:
            locked_user_map = await _lock_stakeholder_import_users(db, bundle)
        # The license catalogue also runs for a CardLicenses-only import: it is what drops the
        # cells whose metric or type exists nowhere.
        dropped_license_cells: list[str] = []
        invalid_license_cells: list[str] = []
        if any(_wanted(s) for s in (*_LICENSE_CATALOGUE_SHEETS, SHEET_CARD_LICENSES)):
            dropped_license_cells, invalid_license_cells = await _apply_license_catalogue(
                db, bundle, result, _wanted
            )
        # The Principles sheet does not carry the source's references (each
        # instance numbers its own), so number whatever that section created.
        await ensure_principle_references(db)

        # --- Generic entity sections (module + card-context tables) -----
        # Built after the cards pass so every card FK resolves. Cards never
        # preserve UUIDs; module rows do, so intra-module FKs copy verbatim.
        selective_stakeholders = (
            sheets is not None and not finalize_cards and "Stakeholders" in sheets
        )
        scoring_card_ids: set[uuid.UUID] = set()
        if ledger is None and not finalize_cards and scoring_types:
            ordered_types = sorted(scoring_types)
            for start in range(0, len(ordered_types), 500):
                scoring_card_ids.update(
                    await db.scalars(
                        select(Card.id).where(
                            Card.type.in_(ordered_types[start : start + 500]),
                            Card.status == "ACTIVE",
                        )
                    )
                )
        if selective_stakeholders and bundle.rows("Stakeholders"):
            locked_user_map = await _lock_stakeholder_import_users(db, bundle)
        wanted_entity_sections = [ent for ent in ENTITY_SECTIONS if _wanted(ent.sheet)]
        needs_resolver = (
            bool(wanted_entity_sections)
            or _wanted(SHEET_DIAGRAM_CARDS)
            or bool(financial_keys & incoming_general.keys())
        )
        # Only these sections read the card resolver and the email map, so
        # nothing is loaded for a run that applies none of them.
        if needs_resolver:
            ent_resolver, email_to_id = await _load_entity_context(db)
        remap_ctx = None
        if wanted_entity_sections or (financial_keys & incoming_general.keys()):
            remap_ctx = await _load_remap_context(
                db,
                bundle,
                id_map,
                ent_resolver,
                wanted_entity_sections,
                include_pml_live=bool(financial_keys & incoming_general.keys())
                or any(
                    ent.sheet in {"PpmBudgetLines", "PpmCostLines", "PpmInvoices"}
                    for ent in wanted_entity_sections
                ),
            )
        if remap_ctx is not None:
            await _finalize_pml_settings(
                db, incoming_general, remap_ctx, result, general_result=general_result
            )
        settings_result = next(
            (part for part in result.sections if part.sheet == schema.SHEET_SETTINGS), None
        )
        if settings_result is not None:
            _count_general_settings_row(settings_result, general_result)
        # An older bundle's decisions carry ``related_decisions``: note which
        # decisions exist before the entity pass, so only the ones it creates
        # are given their links and dates afterwards.
        adr_ids_before = await _legacy_adr_baseline(db, bundle) if _wanted(SHEET_ADRS) else None
        scoring_cards_locked = False
        # Rows matched by natural key (and refused rows), by sheet, for the
        # sections below them.
        matched: dict[str, dict] = {}
        content_owner_ids = (
            await _content_owners(db, bundle)
            if any(
                ent.sheet in CONTENT_SHEETS and bundle.rows(ent.sheet)
                for ent in wanted_entity_sections
            )
            else {}
        )
        for ent in wanted_entity_sections:
            sr = SectionResult(sheet=ent.sheet)
            result.sections.append(sr)
            if ent.sheet == SHEET_CARD_LICENSES:
                sr.errors.extend(
                    f"license cell {name}: its metric or type is on neither this instance "
                    "nor in the bundle, skipped"
                    for name in dropped_license_cells
                )
                sr.errors.extend(
                    f"license cell {name}: not a valid license count, skipped"
                    for name in invalid_license_cells
                )
            collect_stakeholders = selective_stakeholders and ent.sheet == "Stakeholders"
            with db.no_autoflush if collect_stakeholders else nullcontext():
                await apply_entity_section(
                    db,
                    ent,
                    bundle,
                    sr,
                    ent_resolver,
                    (
                        locked_user_map
                        if ent.sheet == "Stakeholders" and locked_user_map is not None
                        else email_to_id
                    ),
                    remap_ctx,
                    matched,
                    actor=user,
                    stakeholder_scoring_card_ids=scoring_card_ids if collect_stakeholders else None,
                    content_owner_ids=content_owner_ids,
                    native_revisions=result.native_revisions,
                    dry_run=dry_run,
                )
            if collect_stakeholders and sr.created:
                scoring_cards_locked = True
        if adr_ids_before is not None:
            await _apply_legacy_decisions(db, bundle, result, adr_ids_before)

        if _wanted(SHEET_DIAGRAM_CARDS):
            sr = SectionResult(sheet=SHEET_DIAGRAM_CARDS)
            result.sections.append(sr)
            await _apply_diagram_cards(db, bundle, sr, ent_resolver, id_map, dry_run=dry_run)

        if _wanted(SHEET_DIAGRAM_GROUP_MEMBERS):
            sr = SectionResult(sheet=SHEET_DIAGRAM_GROUP_MEMBERS)
            result.sections.append(sr)
            await _apply_diagram_group_members(db, bundle, sr, dry_run=dry_run)

        for sheet in INSTANCE_LOCAL_SHEETS:
            if sheet not in bundle.sheets or not _wanted(sheet):
                continue
            sr = SectionResult(sheet=sheet)
            result.sections.append(sr)
            for _ in bundle.rows(sheet):
                sr.skip("instance_local")

        # --- Final calculation + data-quality pass --------------------------
        # Re-run calculated fields and rescore every active card, now that
        # tags, relations, stakeholders, and PPM data are all in place.
        # Running during the cards pass would evaluate relation-dependent
        # formulas against an empty landscape (clobbering exported values) and
        # score the relation/tag/stakeholder buckets as unfilled. Covering ALL
        # cards (not just imported ones) also heals rows mis-scored by earlier
        # importer versions. Runs in dry-run too (the savepoint rolls it back)
        # so a preview exercises the same code path as an apply. Skipped for
        # selective runs that touch no card-affecting sheet.
        if finalize_cards:
            from app.services.permission_service import effective_role_key

            await _finalize_cards(db, include_organizations=effective_role_key(user) == "admin")
        elif scoring_card_ids:
            from app.services.data_quality import rescore_cards
            from app.services.derived_writes import derived_maintenance
            from app.services.stakeholder_service import lock_stakeholder_cards

            if not scoring_cards_locked:
                ordered_ids = sorted(scoring_card_ids)
                for start in range(0, len(ordered_ids), 500):
                    await lock_stakeholder_cards(db, ordered_ids[start : start + 500])
            with derived_maintenance(db):
                await rescore_cards(db, scoring_card_ids)
        if ledger is not None:
            result.append_only_problems = list(ledger.problems)
        if check is not None:
            check(result)
        if not dry_run:
            for event in pending_events:
                await event.publish(db)
    finally:
        if root is not None:
            await root.rollback()

    if not dry_run and commit:
        from app.services.permission_service import PermissionService

        await db.commit()
        # An import can rewrite roles and card types, both of which the
        # permission checks read through a per-process cache. Drop them so the
        # imported RBAC takes effect immediately rather than up to a TTL later.
        PermissionService.invalidate_role_cache()
        PermissionService.invalidate_srd_cache()
        PermissionService.invalidate_type_permission_cache()
    return result


SHEET_ADRS = "Adrs"
SHEET_ADR_LINKS = "AdrLinks"


async def _legacy_adr_baseline(db: AsyncSession, bundle: WorkspaceBundle) -> set[uuid.UUID] | None:
    """The decision ids already on this instance, when ``bundle`` is an older
    one whose ``Adrs`` sheet still carries ``related_decisions``; else ``None``."""
    rows = bundle.rows(SHEET_ADRS)
    if not any(decision_links_legacy.LEGACY_COLUMN in row for row in rows):
        return None
    return set((await db.execute(select(ArchitectureDecision.id))).scalars().all())


async def _apply_legacy_decisions(
    db: AsyncSession,
    bundle: WorkspaceBundle,
    result: ApplyResult,
    ids_before: set[uuid.UUID],
) -> None:
    """Bring the decisions an older bundle just created up to the register.

    Each ``related_decisions`` entry that names a decision of the bundle
    becomes a ``relates`` link (``decision_links_legacy.plan_bundle_links``:
    self links, missing targets and pairs already linked are skipped), counted
    as created on the ``AdrLinks`` section; and a signed decision's empty
    ``decided_on`` / ``effective_from`` take the UTC date of ``signed_at``, as
    migration 167 did for the decisions already stored (not counted: those
    rows are counted as created by the ``Adrs`` section). Only decisions this
    import created are touched, so a re-import changes nothing. Runs in the
    dry run too: the preview's savepoint rolls it back.
    """
    present = set((await db.execute(select(ArchitectureDecision.id))).scalars().all())
    created = present - ids_before
    if not created:
        return
    existing = (
        await db.execute(
            select(ArchitectureDecisionLink.source_id, ArchitectureDecisionLink.target_id).where(
                ArchitectureDecisionLink.source_id.in_(created)
            )
        )
    ).all()
    pairs = decision_links_legacy.plan_bundle_links(
        bundle.rows(SHEET_ADRS),
        created_ids=created,
        present_ids=present,
        existing_pairs=[(row[0], row[1]) for row in existing],
    )
    if pairs:
        sr = next((s for s in result.sections if s.sheet == SHEET_ADR_LINKS), None)
        if sr is None:
            sr = SectionResult(sheet=SHEET_ADR_LINKS)
            result.sections.append(sr)
        for source, target in pairs:
            db.add(ArchitectureDecisionLink(source_id=source, target_id=target, kind="relates"))
            sr.created += 1

    signed = (
        (
            await db.execute(
                select(ArchitectureDecision).where(
                    ArchitectureDecision.id.in_(created),
                    ArchitectureDecision.status == "signed",
                    ArchitectureDecision.signed_at.is_not(None),
                )
            )
        )
        .scalars()
        .all()
    )
    for adr in signed:
        signed_on = adr.signed_at.astimezone(UTC).date()
        if adr.decided_on is None:
            adr.decided_on = signed_on
        if adr.effective_from is None:
            adr.effective_from = signed_on
    await db.flush()


async def _load_user_email_map(db: AsyncSession) -> dict[str, uuid.UUID]:
    users = (await db.execute(select(User))).scalars().all()
    return {u.email.lower(): u.id for u in users}


async def _lock_stakeholder_import_users(
    db: AsyncSession, bundle: WorkspaceBundle
) -> dict[str, uuid.UUID]:
    email_to_id = await _load_user_email_map(db)
    user_ids = sorted(
        {
            email_to_id[str(email).lower()]
            for row in bundle.rows("Stakeholders")
            if (email := row.get("user_id__email")) and str(email).lower() in email_to_id
        }
    )
    locked_map: dict[str, uuid.UUID] = {}
    with db.no_autoflush:
        for start in range(0, len(user_ids), 500):
            rows = await db.execute(
                select(User.email, User.id)
                .where(User.id.in_(user_ids[start : start + 500]))
                .order_by(User.id)
                .with_for_update(read=True)
            )
            locked_map.update((email.lower(), user_id) for email, user_id in rows)
    return locked_map


async def _load_entity_context(db) -> tuple[CardResolver, dict[str, uuid.UUID]]:
    """The card resolver and email → user id map the entity sections share."""
    all_types = {str(k) for (k,) in (await db.execute(select(CardType.key))).all()}
    resolver = await CardResolver.load(db, all_types)
    return resolver, await _load_user_email_map(db)


def _card_end(
    ids: rm.IdMap, resolver: CardResolver, ctype: Any, cref: Any, source_card_id: Any
) -> uuid.UUID | None:
    """The card a row names: by its id on the source first — exact, and the only
    way to reach an archived card, which the reference resolver never sees —
    then by reference."""
    mapped = ids.lookup(rm.CARDS, source_card_id)
    if mapped is not None:
        return uuid.UUID(mapped)
    if not ctype or not cref:
        return None
    res = resolver.resolve(str(ctype), str(cref))
    return res.card_id if res.status == "resolved" else None


def _matching_relation(existing: dict, key: tuple):
    """BO ER pairs are unordered; all other relations remain directed."""
    found = existing.get(key)
    if found is None and key[0] == ER_RELATION:
        found = existing.get((key[0], key[2], key[1]))
    return found


def _relation_key(
    row: dict[str, Any], ids: rm.IdMap, resolver: CardResolver, rt_by_key: dict[str, Any]
) -> tuple[str, uuid.UUID, uuid.UUID] | None:
    """``(type, source_id, target_id)`` for a Relations row, in the relation
    type's direction — the one rule both the relations pass and the id-map
    backfill resolve an end by. None when an end cannot be found."""
    rtype = row.get("type")
    source_type, source_ref, target_type, target_ref = (
        row.get(k) for k in ("source_type", "source_ref", "target_type", "target_ref")
    )
    if not rtype or not all((source_type, source_ref, target_type, target_ref)):
        return None
    s_id = _card_end(ids, resolver, source_type, source_ref, row.get("source_card_id"))
    t_id = _card_end(ids, resolver, target_type, target_ref, row.get("target_card_id"))
    if s_id is None or t_id is None:
        return None
    # A bundle from an instance that still held a relation stored the other
    # way round lands in the relation type's direction here (#1140).
    source_id, target_id = oriented(
        rt_by_key.get(str(rtype)), s_id, t_id, str(source_type), str(target_type)
    )
    return str(rtype), source_id, target_id


def _card_row_ref(row: dict[str, Any]) -> str:
    return schema.build_ref_string(
        schema.split_escaped_path(row.get("parent_path") or ""), str(row.get("name") or "")
    )


async def _load_remap_context(
    db,
    bundle: WorkspaceBundle,
    id_map: rm.IdMap,
    resolver: CardResolver,
    wanted_sections,
    *,
    include_pml_live: bool = False,
) -> rm.RemapContext:
    """Everything the entity sections' blob rewriters consult (#1246).

    The core passes already recorded what they created or matched; this fills
    in what a run did not apply (a selective run over module sheets only) by
    resolving each bundle row's natural key, and — for a bundle written before
    ``source_id`` existed — builds the indexes the diagram name fallback reads.
    """
    ctx = rm.RemapContext(ids=id_map)
    provider_ids = await db.scalars(select(Card.id).where(Card.type == "Provider"))
    ctx.provider_card_ids = {str(card_id) for card_id in provider_ids.all()}
    if include_pml_live:
        ctx.live_card_ids = {str(card_id) for card_id in (await db.scalars(select(Card.id))).all()}
    card_rows = bundle.rows(schema.SHEET_CARDS)
    sheets = {sec.sheet for sec in wanted_sections}
    wants_diagrams = "Diagrams" in sheets
    wants_bo = wants_diagrams and any(
        row.get("kind") == BO_RELATIONSHIP_KIND for row in bundle.rows("Diagrams")
    )

    def _resolve(ctype: str, ref: str) -> uuid.UUID | None:
        res = resolver.resolve(ctype, ref)
        return res.card_id if res.status == "resolved" else None

    if wants_bo:
        type_by_id = {
            str(cid): ctype for cid, ctype in (await db.execute(select(Card.id, Card.type))).all()
        }
        ctx.card_types = type_by_id
        bo_card_rows = [row for row in card_rows if row.get("type") in (BO_TYPE, APPLICATION_TYPE)]
        archived_types = {
            str(row.get("type")) for row in bo_card_rows if row.get("status") == "ARCHIVED"
        }
        archived = (
            await CardResolver.load(db, archived_types, status="ARCHIVED")
            if archived_types
            else None
        )
        for row in bo_card_rows:
            source_id = row.get(schema.SOURCE_ID_COLUMN)
            if rm.canonical_uuid(source_id) is None or id_map.lookup(rm.CARDS, source_id):
                continue
            type_key = str(row.get("type") or "")
            match = _card_by_source_id(type_by_id, type_key, source_id)
            if match is None and row.get("external_id"):
                hit = await _card_by_external_id(db, type_key, str(row["external_id"]))
                match = str(hit[0]) if hit else None
            if match is None and archived is not None and row.get("status") == "ARCHIVED":
                found = await _archived_card_match(
                    db,
                    archived,
                    type_key,
                    _card_row_ref(row),
                    row.get("reference"),
                    row.get("external_id"),
                )
                match = str(found) if found else None
            if match is not None:
                id_map.record(rm.CARDS, source_id, match)

    rm.backfill(
        card_rows,
        id_map,
        rm.CARDS,
        lambda row: _resolve(str(row.get("type") or ""), _card_row_ref(row)),
    )

    tag_rows = bundle.rows(schema.SHEET_TAGS)
    if any(rm.canonical_uuid(r.get(schema.SOURCE_ID_COLUMN)) for r in tag_rows):
        group_name = {g.id: g.name for g in (await db.execute(select(TagGroup))).scalars().all()}
        tag_index = {
            (group_name.get(t.tag_group_id), t.name): t.id
            for t in (await db.execute(select(Tag))).scalars().all()
        }
        rm.backfill(
            tag_rows,
            id_map,
            rm.TAGS,
            lambda row: tag_index.get((row.get("group_name"), row.get("name"))),
        )

    # A selective run that did not apply the Users sheet still maps the users
    # the target already has, by e-mail.
    user_ids = {
        email.lower(): uid
        for email, uid in (await db.execute(select(User.email, User.id))).all()
        if email
    }
    rm.backfill(
        bundle.rows(schema.SHEET_USERS),
        id_map,
        rm.USERS,
        lambda row: user_ids.get(str(row.get("email") or "").strip().lower()),
    )

    ctx.legacy = not rm.bundle_carries_source_ids(card_rows)
    if ctx.legacy and "ProcessElements" in sheets:
        rm.harvest_legacy_process_refs(bundle.rows("ProcessElements"), id_map, _resolve)

    # Relation ids only live in diagram XML, so nothing else needs them.
    if not wants_diagrams:
        return ctx
    rt_by_key = {rt.key: rt for rt in (await db.execute(select(RelationType))).scalars().all()}
    rel_rows = (
        await db.execute(select(Relation.type, Relation.source_id, Relation.target_id, Relation.id))
    ).all()
    ctx.relations_by_ends = {
        (rel.type, str(rel.source_id), str(rel.target_id)): str(rel.id) for rel in rel_rows
    }
    if wants_bo:
        ctx.relation_details = {
            str(rel.id): (rel.type, str(rel.source_id), str(rel.target_id)) for rel in rel_rows
        }

    def _resolve_relation(row: dict[str, Any]) -> uuid.UUID | None:
        key = _relation_key(row, id_map, resolver, rt_by_key)
        if key is None:
            return None
        rel_id = _matching_relation(ctx.relations_by_ends, (key[0], str(key[1]), str(key[2])))
        return uuid.UUID(rel_id) if rel_id else None

    source_relations = bundle.rows(schema.SHEET_RELATIONS)
    rm.backfill(source_relations, id_map, rm.RELATIONS, _resolve_relation)
    if wants_bo:
        for row in source_relations:
            source_id = rm.canonical_uuid(row.get(schema.SOURCE_ID_COLUMN))
            if source_id is None or row.get("type") != ER_RELATION:
                continue
            relation_key = _relation_key(row, id_map, resolver, rt_by_key)
            if relation_key is not None:
                ctx.source_er_ends[source_id] = str(relation_key[1]), str(relation_key[2])

    if ctx.legacy:
        cards = (await db.execute(select(Card.id, Card.type, Card.name, Card.status))).all()
        ctx.live_card_ids = {str(c.id) for c in cards}
        for c in cards:
            if c.status == "ACTIVE":
                key = (c.type, (c.name or "").strip().lower())
                ctx.cards_by_type_name.setdefault(key, []).append(str(c.id))
        for row in bundle.rows(SHEET_DIAGRAM_CARDS):
            found = _card_end(
                id_map, resolver, row.get("card_type"), row.get("card_ref"), row.get("card_id")
            )
            if found is not None and row.get("diagram_id"):
                hints = ctx.diagram_card_hints.setdefault(str(row["diagram_id"]).lower(), set())
                hints.add(str(found))
    return ctx


async def _apply_diagram_cards(
    db,
    bundle: WorkspaceBundle,
    sr: SectionResult,
    resolver,
    id_map: rm.IdMap | None = None,
    *,
    dry_run: bool = False,
) -> None:
    """Bespoke Diagram↔Card association (preserved diagram_id + resolved card)."""
    ids = id_map if id_map is not None else rm.IdMap()
    rows = bundle.rows(SHEET_DIAGRAM_CARDS)
    if not rows:
        return
    existing = {(r.diagram_id, r.card_id) for r in (await db.execute(select(diagram_cards))).all()}
    from app.services.workspace_io.native import association_diagram_ids, native_ids

    existing_diagrams = await association_diagram_ids(db, bundle, lock=not dry_run)
    simulated = native_ids(bundle) if dry_run else set()
    existing_diagrams.update(simulated)
    for row in rows:
        diagram_id = row.get("diagram_id")
        ctype = row.get("card_type")
        cref = row.get("card_ref")
        if not diagram_id or not ctype or not cref:
            sr.failed += 1
            continue
        diag_uuid = uuid.UUID(str(diagram_id))
        card_id = _card_end(ids, resolver, ctype, cref, row.get("card_id"))
        if diag_uuid not in existing_diagrams or card_id is None:
            sr.conflict += 1
            continue
        pair = (diag_uuid, card_id)
        if pair in existing:
            sr.skip("already_present")
            continue
        if diag_uuid not in simulated:
            await db.execute(diagram_cards.insert().values(diagram_id=diag_uuid, card_id=card_id))
        existing.add(pair)
        sr.created += 1


async def _apply_diagram_group_members(
    db, bundle: WorkspaceBundle, sr: SectionResult, *, dry_run: bool = False
) -> None:
    """Bespoke Diagram↔Group membership — both PKs are preserved on import."""
    rows = bundle.rows(SHEET_DIAGRAM_GROUP_MEMBERS)
    if not rows:
        return
    existing = {
        (r.diagram_id, r.group_id) for r in (await db.execute(select(diagram_group_members))).all()
    }
    existing_diagrams = set(
        (await db.execute(select(Diagram.id).where(Diagram.kind != BO_RELATIONSHIP_KIND))).scalars()
    )
    from app.services.workspace_io.native import native_ids

    simulated = native_ids(bundle) if dry_run else set()
    existing_diagrams.update(simulated)
    existing_groups = set((await db.execute(select(DiagramGroup.id))).scalars().all())
    for row in rows:
        diagram_id = row.get("diagram_id")
        group_id = row.get("group_id")
        if not diagram_id or not group_id:
            sr.failed += 1
            continue
        diag_uuid = uuid.UUID(str(diagram_id))
        grp_uuid = uuid.UUID(str(group_id))
        if diag_uuid not in existing_diagrams or grp_uuid not in existing_groups:
            sr.conflict += 1
            continue
        pair = (diag_uuid, grp_uuid)
        if pair in existing:
            sr.skip("already_present")
            continue
        if diag_uuid not in simulated:
            await db.execute(
                diagram_group_members.insert().values(diagram_id=diag_uuid, group_id=grp_uuid)
            )
        existing.add(pair)
        sr.created += 1


# ---------------------------------------------------------------------------
# Metamodel
# ---------------------------------------------------------------------------


def _preserve_initiative_actual_dates(data: dict, current: CardType | None) -> None:
    if current is None or current.key != "Initiative" or "fields_schema" not in data:
        return
    incoming = data["fields_schema"]
    if not isinstance(incoming, list):
        incoming = []
        data["fields_schema"] = incoming
    for old_section in current.fields_schema or []:
        if not isinstance(old_section, dict):
            continue
        for original in old_section.get("fields") or []:
            if not isinstance(original, dict) or original.get("key") not in {
                "actualStart",
                "actualEnd",
            }:
                continue
            if not original.get("built_in"):
                continue
            matches = [
                (sec, field)
                for sec in incoming
                if isinstance(sec, dict)
                for field in (sec.get("fields") or [])
                if isinstance(field, dict) and field.get("key") == original["key"]
            ]
            if (
                len(matches) == 1
                and matches[0][1].get("type") == "date"
                and not matches[0][1].get("readonly")
            ):
                matches[0][1]["built_in"] = True
                continue
            for sec, matched in matches:
                sec["fields"].remove(matched)
            section = next(
                (
                    sec
                    for sec in incoming
                    if isinstance(sec, dict) and sec.get("section") == old_section.get("section")
                ),
                None,
            )
            if section is None:
                section = {**old_section, "fields": []}
                incoming.append(section)
            if section.get("fields") is None:
                section["fields"] = []
            section["fields"].append(dict(original))


def _retain_mapped_subtypes(
    key: str, stored: list, incoming: list, mapped: set[tuple[str, str]], sr: SectionResult
) -> None:
    present = {
        subtype["key"]
        for subtype in incoming
        if isinstance(subtype, dict) and isinstance(subtype.get("key"), str)
    }
    for local in stored:
        if not isinstance(local, dict):
            continue
        sub = local.get("key")
        if isinstance(sub, str) and sub not in present and (key, sub) in mapped:
            incoming.append(local)
            present.add(sub)
            sr.errors.append(f"Card type {key!r}: kept mapped local subtype {sub!r}")


async def _prepare_type_mapping(
    db: AsyncSession,
    data: dict,
    current: CardType | None,
    elements: mapping_profiles.Elements,
    mapped: set[tuple[str, str]],
    sr: SectionResult,
) -> dict[str | None, str | None]:
    """Pull 4.0 edits out of subtype JSON before comparing or storing the definition."""
    key = data["key"]
    edits: dict[str, Any] = {}
    if "archimate_element" in data:
        element = data.pop("archimate_element")
        edits["archimate_element"] = None if element == "" else element

    if "subtypes" in data and data["subtypes"] is None:
        data["subtypes"] = []
    incoming = data.get("subtypes")
    stored = (current.subtypes or []) if current else []
    if isinstance(incoming, list):
        overrides = []
        for subtype in incoming:
            if not isinstance(subtype, dict):
                continue
            sub = subtype.get("key")
            # A current sheet represents inheritance with a missing or blank
            # override. Older sheets may still carry an explicit override.
            specified = "archimate_element" in subtype or "archimate_element" in edits
            value = subtype.pop("archimate_element", None)
            if specified and not subtype.get("ext"):
                overrides.append({"key": sub, "archimate_element": None if value == "" else value})
        _retain_mapped_subtypes(key, stored, incoming, mapped, sr)
        if overrides:
            edits["subtypes"] = overrides
    if not edits:
        return {}
    try:
        return await mapping_profiles.prepare_elements(
            db, edits, {"key": key, "subtypes": stored}, elements=elements
        )
    except HTTPException as exc:
        sr.errors.append(f"Card type {key!r}: ignored 4.0 mapping: {exc.detail}")
        return {}


def _reject_card_type(
    key: str, reason: str, sr: SectionResult, timeline_state: dict[str, bool] | None
) -> None:
    if key == "Initiative" and timeline_state is not None:
        timeline_state["type_rejected"] = True
    sr.failed += 1
    sr.errors.append(f"card type {key!r}: {reason}")


async def _apply_card_types(
    db,
    bundle: WorkspaceBundle,
    sr: SectionResult,
    dry_run: bool,
    *,
    user: User | None = None,
    reject_timeline: str | None = None,
    timeline_state: dict[str, bool] | None = None,
    scoring_types: set[str] | None = None,
) -> None:
    if not bundle.rows(schema.SHEET_CARD_TYPES):
        return
    existing = {
        ct.key: ct
        for ct in (
            await db.scalars(select(CardType).execution_options(populate_existing=True))
        ).all()
    }
    # Compare the first stored definition with the final guarded result, including
    # repeated keys and any local extension or mapped subtype retained on import.
    original_signatures: dict[str, dict | None] = {}
    elements: mapping_profiles.Elements = {}
    mapped: set[tuple[str, str]] = set()
    for link in await db.scalars(
        select(EnterpriseObjectCardMapping).execution_options(populate_existing=True)
    ):
        if link.card_subtype_key:
            mapped.add((link.card_type_key, link.card_subtype_key))
        if link.archimate_version == "4.0" and link.is_ldv_default:
            elements[link.card_type_key, link.card_subtype_key] = link.enterprise_object_key
    # A row replaces fields_schema / subtypes / section_config whole. What an
    # active extension contributed to a type on THIS instance is kept, by the
    # same guard a metamodel save runs — before the comparison, so a re-import
    # is a no-op and the preview shows exactly what the apply writes.
    from app.services.extensions import contribution_guard
    from app.services.extensions.registry import extension_registry

    await extension_registry.refresh_from_db(db)
    active_keys = contribution_guard.active_extension_keys()
    for row in bundle.rows(schema.SHEET_CARD_TYPES):
        data = _coerce(row, exp.CARD_TYPE_COLUMNS, exp.CARD_TYPE_JSON)
        # An older bundle still carries ``licensingModel``; license metrics replaced it.
        if data.get("fields_schema") is not None:
            data["fields_schema"] = without_model_field(
                cast(str, data.get("key")), data["fields_schema"]
            )
            data["fields_schema"] = without_retired_fields(
                cast(str, data.get("key")), data["fields_schema"]
            )
        # NOT NULL JSONB columns: a hand-authored content pack may declare the
        # column and leave the cell blank, which `from_cell` reads as None and
        # the insert would reject. An absent column is still left alone (see
        # `_coerce`) — this only normalises a declared-but-empty cell.
        for not_null_json in ("reference_config", "role_permissions", "translations"):
            if not_null_json in data and data[not_null_json] is None:
                data[not_null_json] = {}
        if "lifecycle_stages" in data and data["lifecycle_stages"] is None:
            data["lifecycle_stages"] = []
        key = data.get("key")
        if not key:
            sr.failed += 1
            continue
        current = existing.get(key)
        sr.errors.extend(
            f"card type {key!r}: {message}" for message in approval_gate.clean_policy_row(data)
        )
        if key == "Organization" and "role_permissions" in data:
            from app.core.permissions import normalize_organization_role_permissions
            from app.models.role import Role
            from app.services.organization_chart import require_organization_admin

            role_keys = set((await db.scalars(select(Role.key))).all())
            data["role_permissions"] = normalize_organization_role_permissions(
                data["role_permissions"] or {}, role_keys
            )
            if current is None or data["role_permissions"] != (current.role_permissions or {}):
                if user is None:
                    raise HTTPException(403, "Not enough permissions")
                require_organization_admin(user, "Organization")
        if key == "Initiative" and "fields_schema" in data and reject_timeline:
            sr.conflict += 1
            sr.errors.append(f"Initiative Timeline schema: {reject_timeline}")
            continue
        if "lifecycle_stages" in data:
            from app.schemas.lifecycle_stages import LifecycleStagesUpdate
            from app.services.lifecycle_stages import ensure_stages_available

            try:
                stages = LifecycleStagesUpdate(stages=data["lifecycle_stages"]).stages
                data["lifecycle_stages"] = [stage.model_dump() for stage in stages]
                if current is not None:
                    await ensure_stages_available(db, str(key), data["lifecycle_stages"])
            except (ValidationError, HTTPException) as exc:
                _reject_card_type(key, f"invalid lifecycle stages: {exc}", sr, timeline_state)
                continue
        # A type new here is guarded too, against nothing stored: the same
        # stamp rule as for a type this instance has (no forged stamps of an
        # extension installed here), and no transient read flags written.
        contribution_guard.guard_card_type_row(
            data,
            stored_schema=None if current is None else current.fields_schema,
            stored_subtypes=None if current is None else current.subtypes,
            stored_config=None if current is None else current.section_config,
            active_keys=active_keys,
            mode="import",
            installed=contribution_guard.installed_contributions(str(key)),
        )
        ao.clamp(schema.SHEET_CARD_TYPES, data, created=current is None)
        if key not in COST_ITEM_TYPES and has_invalid_cost_key(
            data.get("fields_schema"), current.fields_schema if current else None
        ):
            reason = f"cost field key exceeds {MAX_COST_HISTORY_KEY_LENGTH} characters"
            _reject_card_type(key, reason, sr, timeline_state)
            continue
        changes = await _prepare_type_mapping(db, data, current, elements, mapped, sr)
        _preserve_initiative_actual_dates(data, current)
        if scoring_types is not None and key not in original_signatures:
            original_signatures[key] = _type_scoring_signature(current) if current else None
        if current is None:
            ct = CardType(**{k: v for k, v in data.items()})
            db.add(ct)
            existing[key] = ct
            sr.created += 1
            if (ledger := ao.ledger()) is not None:
                ledger.record(ao.CARD_TYPE, key)
        else:
            # Never flip a built-in type's identity; merge mutable schema only.
            # (The row was matched by key, so the key itself never differs.)
            cols = [c for c in exp.CARD_TYPE_COLUMNS if c != "built_in"]
            _update_if_changed(current, data, cols, sr, mapping_changed=bool(changes))
        if changes:
            if current is None:
                await db.flush()
            await mapping_profiles.save_elements(db, key, changes)
            for sub, value in changes.items():
                if value is None:
                    elements.pop((key, sub), None)
                else:
                    elements[key, sub] = value
                    if sub:
                        mapped.add((key, sub))
    await db.flush()
    # A bundle older than the category registry (or a content pack that ships
    # no CardTypeCategories sheet) still names its layers: adopt any the
    # registry lacks, so the type editor never refuses to save such a type.
    await card_type_categories.ensure_categories(db, (ct.category for ct in existing.values()))
    if not dry_run:
        # Fallback only: the guard above already kept every active
        # contribution of the types this instance had, so this finds nothing
        # to do unless a contribution was missing before the import.
        from app.services.extensions.field_contributions import heal_contributions

        await heal_contributions(db)
    if scoring_types is not None:
        scoring_types.update(
            key
            for key, before in original_signatures.items()
            if before != _type_scoring_signature(existing[key])
        )


def _type_scoring_signature(ct: CardType) -> dict:
    from app.services.data_quality import scoring_signature

    return scoring_signature(ct.fields_schema, ct.section_config, ct.subtypes)


# The one column of a built-in category a bundle may change: its place in the
# layer order. Label, colour and translations stay locked.
_BUILT_IN_CATEGORY_MOVABLE = frozenset({"sort_order"})
# Columns a bundle never changes on a category it matched: the key is what it
# was matched by, and ``built_in`` is the target instance's own verdict.
_CATEGORY_IMMUTABLE_COLUMNS = frozenset({"key", "built_in"})


async def _apply_card_type_categories(
    db, bundle: WorkspaceBundle, sr: SectionResult, dry_run: bool
) -> None:
    """Create the categories the target lacks and update its custom ones.

    On a target row that is ``built_in`` only ``sort_order`` is applied: the
    four default layers' label, colour and translations are locked on every
    instance, so a bundle carrying a recoloured default cannot repaint the
    target's, but their place in the layer order is the admin's (a custom
    layer may sit between two defaults) and must survive a transfer. Such a
    row counts as updated when it moved, and is skipped ``built_in_locked``
    only when the bundle wanted to change a locked column and nothing moved.
    ``built_in`` is never flipped either way. A target row the bundle does not
    carry is left alone."""
    sec = next(s for s in schema.CONFIG_SECTIONS if s.sheet == schema.SHEET_CARD_TYPE_CATEGORIES)
    existing = {c.key: c for c in (await db.execute(select(CardTypeCategory))).scalars().all()}
    for row in bundle.rows(schema.SHEET_CARD_TYPE_CATEGORIES):
        data = _coerce(row, sec.columns, sec.json_columns)
        key = data.get("key")
        if not isinstance(key, str) or not key.strip():
            sr.failed += 1
            continue
        key = key.strip()
        data["key"] = key
        if data.get("translations") is None and "translations" in data:
            data["translations"] = {}
        current = existing.get(key)
        ao.clamp(schema.SHEET_CARD_TYPE_CATEGORIES, data, created=current is None)
        if current is None:
            fresh = _not_none(data)
            fresh.setdefault("label", key)
            if "sort_order" not in fresh:
                fresh["sort_order"] = await card_type_categories.next_sort_order(db)
            # A built-in layer exists on every instance; one arriving here is a
            # bundle's own invention and lands as an ordinary custom row — the
            # model's default, like the colour a row does not carry.
            fresh.pop("built_in", None)
            obj = CardTypeCategory(**fresh)
            db.add(obj)
            existing[key] = obj
            await db.flush()
            sr.created += 1
        else:
            cols = [c for c in sec.columns if c not in _CATEGORY_IMMUTABLE_COLUMNS]
            if not current.built_in:
                _update_if_changed(current, data, cols, sr)
                continue
            differs = [c for c in cols if c in data and getattr(current, c) != data[c]]
            moved = [c for c in differs if c in _BUILT_IN_CATEGORY_MOVABLE]
            for col in moved:
                setattr(current, col, data[col])
            if moved:
                sr.updated += 1
            elif differs:
                sr.skip("built_in_locked")
            else:
                sr.skip("identical")
    await db.flush()


def _apply_relation_mapping(
    db: AsyncSession,
    relation: RelationType,
    body: dict,
    mappings: dict[uuid.UUID, ArchimateRelationMapping],
    sr: SectionResult,
) -> bool:
    """Apply the 4.0 cells as one edit. Invalid combinations leave the old mapping intact."""
    from fastapi.exceptions import RequestValidationError

    from app.schemas.metamodel_type import MetamodelRelationCreateRequest

    if body.get("archimate_inverse") in (None, ""):
        body.pop("archimate_inverse", None)
    if not body:
        return False
    if body.get("archimate_relationship") == "":
        body["archimate_relationship"] = None
    if body.get("archimate_access_mode") == "":
        body["archimate_access_mode"] = None
    current = mappings.get(relation.id)
    previous = mapping_profiles.relation_values(current)
    try:
        edit = MetamodelRelationCreateRequest.model_validate(body).validated_body()
        if "archimate_relationship" in edit and edit["archimate_relationship"] is None:
            edit["archimate_access_mode"] = None
            edit["archimate_inverse"] = False
        if all(previous[k] == v for k, v in edit.items()):
            return False
        result = mapping_profiles.apply_relation(db, relation, edit, current)
    except (HTTPException, RequestValidationError) as exc:
        reason = exc.detail if isinstance(exc, HTTPException) else exc.errors()[0]["loc"][-1]
        sr.errors.append(f"Relation type {relation.key!r}: ignored 4.0 mapping: {reason}")
        return False
    if result is not None:
        mappings[relation.id] = result
    return previous != mapping_profiles.relation_values(result)


async def _apply_relation_types(
    db, bundle: WorkspaceBundle, sr: SectionResult, dry_run: bool
) -> None:
    from app.schemas.metamodel_type import DrawioRelation

    keys = [r["key"] for r in bundle.rows(schema.SHEET_RELATION_TYPES) if r.get("key")]
    if not bundle.rows(schema.SHEET_RELATION_TYPES):
        return
    query = select(RelationType).where(RelationType.key.in_(keys)).order_by(RelationType.key)
    if not dry_run:
        query = query.with_for_update()
    existing = {
        rt.key: rt for rt in await db.scalars(query.execution_options(populate_existing=True))
    }
    mappings = await mapping_profiles.relation_rows(db)
    # Relation types are keyed by ``key`` alone. Any number of them may share an
    # ordered (source, target) pair — the bundle is applied as authored, matching
    # what the API (metamodel.py) and the platform-migration importer accept.
    for row in bundle.rows(schema.SHEET_RELATION_TYPES):
        data = _coerce(row, exp.RELATION_TYPE_COLUMNS, exp.RELATION_TYPE_JSON)
        # An empty ``lifecycle_enabled`` cell (a hand-built sheet) says nothing
        # about the switch: it must not write NULL into a NOT NULL column.
        if data.get("lifecycle_enabled") is None:
            data.pop("lifecycle_enabled", None)
        key = data.get("key")
        if not key:
            sr.failed += 1
            continue
        current = existing.get(key)
        ao.clamp(schema.SHEET_RELATION_TYPES, data, created=current is None)
        body = {k: data.pop(k) for k in DrawioRelation.model_fields if k in data}
        if current is None:
            rt = RelationType(id=uuid.uuid4(), **data)
            db.add(rt)
            existing[key] = rt
            sr.created += 1
            _apply_relation_mapping(db, rt, body, mappings, sr)
        else:
            changed = _apply_relation_mapping(db, current, body, mappings, sr)
            cols = [c for c in exp.RELATION_TYPE_COLUMNS if c != "built_in"]
            _update_if_changed(current, data, cols, sr, mapping_changed=changed)
    await db.flush()


# ---------------------------------------------------------------------------
# Declarative config sections
# ---------------------------------------------------------------------------


# The permission shipped at different versions in upstream and this fork.
VIEW_COSTS_SINCE = (2, 208, 0)
UPSTREAM_VIEW_COSTS_SINCE = (2, 206, 0)


def _predates_view_costs(bundle: WorkspaceBundle) -> bool:
    """Use the source's first release with per-role cost access."""
    version = bundle.app_version
    # shortcut: CostItemTypes identifies fork bundles; add a source marker if upstream adds it.
    first_release = (
        VIEW_COSTS_SINCE
        if schema.SHEET_COST_ITEM_TYPES in bundle.sheets
        else UPSTREAM_VIEW_COSTS_SINCE
    )
    return version is not None and version < first_release


def _predates_edit_costs(bundle: WorkspaceBundle) -> bool:
    """A bundle predates ``card.edit_costs`` when no stakeholder-role row carries it.

    Every row exported since migration 202 has the key. A bundle naming no usable version
    (a content pack, ``0.0.0-dev``) is taken at its word.
    """
    if bundle.app_version is None:
        return False
    return not any(
        isinstance(perms := from_cell(row.get("permissions"), is_json=True), dict)
        and "card.edit_costs" in perms
        for row in bundle.rows(schema.SHEET_STAKEHOLDER_ROLES)
    )


def _switch_off_refused_formula(
    data: dict[str, Any], current: Calculation | None, sr: SectionResult
) -> None:
    """A calculation that would run with a formula the engine refuses is stored switched off."""
    active = data.get("is_active", current is not None and current.is_active)
    formula = data.get("formula", current.formula if current else None)
    if not active or not isinstance(formula, str) or (error := formula_error(formula)) is None:
        return
    data["is_active"] = False
    sr.errors.append(f"Calculation '{data.get('name')}' was imported switched off: {error}")


def _approval_template(
    key: str, card_type: str | None, built_in_types: set[str]
) -> tuple[str, dict]:
    from app.core.permissions import (
        BPM_ADMIN_PERMISSIONS,
        MEMBER_PERMISSIONS,
        PPM_MANAGER_APP_PERMISSIONS,
        default_stakeholder_permissions,
    )

    if card_type:
        permission = "card.approval_status"
        template = default_stakeholder_permissions(
            card_type, key, built_in=card_type in built_in_types
        )
    else:
        permission = "inventory.approval_status"
        template = {
            "member": MEMBER_PERMISSIONS,
            "bpm_admin": BPM_ADMIN_PERMISSIONS,
            "ppm_manager": PPM_MANAGER_APP_PERMISSIONS,
        }.get(key, {})
    return permission, template


def _transfer_approval(
    data: dict,
    current: Role | StakeholderRoleDefinition | None,
    built_in_types: set[str],
    sr: SectionResult,
) -> None:
    """Compare normalized templates, retaining local decisions, including revoked grants."""
    if "permissions" not in data:
        return
    key = data["key"]
    incoming = data["permissions"]
    if not isinstance(incoming, dict) or not all(isinstance(v, bool) for v in incoming.values()):
        data.pop("permissions")
        sr.errors.append(f"Role {key!r}: invalid permissions ignored")
        return
    card_type = data.get("card_type_key")
    permission, template = _approval_template(key, card_type, built_in_types)
    incoming = data["permissions"] = dict(incoming)
    local = current.permissions if current and isinstance(current.permissions, dict) else {}
    if not card_type:
        if local.get("*"):
            incoming["*"] = True
        elif incoming.get("*"):
            sr.errors.append(f"Role {key!r}: review wildcard grant; ignored")
            incoming.pop("*")

    # Legacy Member, BPM Admin and Process Owner templates differ in this one
    # cell. A Technical Owner's previous factory value was false.
    historical = key in {
        "member",
        "bpm_admin",
        "processOwner",
        "technicalApplicationOwner",
        "technicalComponentOwner",
    }
    if (
        historical
        and template
        and incoming == {**template, permission: not template.get(permission)}
    ):
        incoming[permission] = template.get(permission, False)
    elif template and incoming.get(permission) and incoming != template:
        sr.errors.append(f"Role {key!r}: review ambiguous {permission} grant")
        incoming.pop(permission)
    if permission in local:
        incoming[permission] = local[permission]
    elif current is not None and template:
        incoming.pop(permission, None)


def _make_config_applier(sec: schema.ConfigSection, user: User | None = None):
    async def _apply(db, bundle: WorkspaceBundle, sr: SectionResult, dry_run: bool) -> None:
        query: Select = select(sec.model)
        built_in_types: set[str] = set()
        if sec.model in (Role, StakeholderRoleDefinition) and bundle.rows(sec.sheet):
            query = query.order_by(sec.model.id).execution_options(populate_existing=True)
            if not dry_run:
                query = query.with_for_update()
            if sec.model is StakeholderRoleDefinition:
                built_in_types = set(
                    await db.scalars(select(CardType.key).where(CardType.built_in))
                )
        existing_rows = (await db.execute(query)).scalars().all()
        index: dict[tuple, Any] = {
            tuple(getattr(r, k) for k in sec.natural_key): r for r in existing_rows
        }
        if sec.model is Role and bundle.rows(sec.sheet):
            viewer = index.get(("viewer",))
            if (
                viewer
                and not viewer.is_archived
                and permissions_allow_automatic_role(viewer.permissions)
                and not any(role.is_default and not role.is_archived for role in existing_rows)
            ):
                viewer.is_default = True
                sr.updated += 1
        predates_edit_costs = sec.model is StakeholderRoleDefinition and _predates_edit_costs(
            bundle
        )
        ledger = ao.ledger()
        references = ao.CONFIG_REFERENCES.get(sec.sheet, {})
        for row_no, row in enumerate(bundle.rows(sec.sheet)):
            data = _coerce(row, sec.columns, sec.json_columns)
            # An empty cell cannot clear a NOT NULL column (a calculation's
            # ``blanks_as_zero`` / ``recalculate_daily`` switches in a
            # hand-written content pack): it says nothing, like a column the
            # sheet does not carry, so the row keeps its value — or takes the
            # column's default when it is created.
            data = {k: v for k, v in data.items() if v is not None or _nullable(sec.model, k)}
            if sec.model is StakeholderRoleDefinition and ledger is None:
                from pydantic import TypeAdapter

                if "is_required" not in row:
                    data.pop("is_required", None)
                else:
                    try:
                        data["is_required"] = TypeAdapter(bool).validate_python(
                            data.get("is_required")
                        )
                    except ValidationError as exc:
                        raise HTTPException(422, "Invalid required role flag") from exc
                value = data.get("is_position_role")
                try:
                    data["is_position_role"] = (
                        False if value is None else TypeAdapter(bool).validate_python(value)
                    )
                except ValidationError as exc:
                    raise HTTPException(422, "Invalid position role flag") from exc
                if data["is_position_role"] and (
                    data.get("card_type_key") != "Organization" or data.get("key") == "observer"
                ):
                    raise HTTPException(422, "Invalid position role")
            if sec.model is Calculation:
                from pydantic import TypeAdapter

                for flag in ("blanks_as_zero", "only_when_empty", "recalculate_daily"):
                    if flag not in data:
                        continue
                    try:
                        data[flag] = (
                            False
                            if data[flag] in (None, "")
                            else TypeAdapter(bool).validate_python(data[flag])
                        )
                    except ValidationError as exc:
                        raise HTTPException(
                            422, f"Invalid {flag} flag on calculation '{data.get('name')}'"
                        ) from exc
            # A bundle exported from an install that predates the permission
            # renames carries keys the validators would reject. This path writes
            # straight onto the model, bypassing Pydantic entirely, so without
            # this an old bundle would silently re-poison a repaired instance
            # and break its role editor — the very bug 140 exists to fix, only
            # reintroduced through the back door and with no migration watching.
            #
            # The two tiers are normalised differently on purpose: dead
            # card-level keys are dropped (they grant nothing), while app-level
            # keys are renamed onto the permissions they still mean, so an
            # import never silently revokes access a role actually had.
            #
            # ``card.view_costs`` is the same promise the other way round: a
            # bundle exported before the key existed describes roles that all
            # showed costs, so they keep doing so (Observer excepted) — the rule
            # migration 195 applies to an upgraded install. A bundle that names
            # no older version is taken at its word: no key, no cost access.
            if "permissions" in data:
                if sec.model is StakeholderRoleDefinition:
                    perms = strip_legacy_card_permissions(data["permissions"])
                    if _predates_view_costs(bundle):
                        perms = with_legacy_cost_grant(str(data.get("key")), perms)
                    # The fork first shipped explicit license visibility in 2.208.0.
                    if (
                        schema.SHEET_COST_ITEM_TYPES in bundle.sheets
                        and bundle.app_version is not None
                        and bundle.app_version < VIEW_COSTS_SINCE
                    ):
                        perms = with_legacy_license_grant(str(data.get("key")), perms)
                    if predates_edit_costs:
                        perms = with_legacy_edit_cost_grant(perms)
                    data["permissions"] = perms
                elif sec.model is Role:
                    data["permissions"] = migrate_legacy_app_permissions(data["permissions"])
            nk = tuple(data.get(k) for k in sec.natural_key)
            if any(part is None for part in nk):
                sr.failed += 1
                continue
            current = index.get(nk)
            ao.clamp(sec.sheet, data, created=current is None)
            if sec.model is Role:
                if data["key"] == "viewer":
                    sr.skip("instance_local")
                    continue
                # Registration and role lifecycle are controlled by this installation.
                data.pop("is_default", None)
                data.pop("is_system", None)
                if current is not None:
                    data.pop("is_archived", None)
            if sec.model in (Role, StakeholderRoleDefinition):
                _transfer_approval(data, current, built_in_types, sr)
            if (
                sec.model is StakeholderRoleDefinition
                and data.get("card_type_key") == "Organization"
            ):
                changed = current is None or any(
                    getattr(current, col) != value
                    for col, value in data.items()
                    if col not in sec.natural_key
                )
                if changed:
                    from app.services.organization_chart import require_organization_admin

                    if user is None:
                        raise HTTPException(403, "Not enough permissions")
                    require_organization_admin(user, "Organization")
            if sec.model is Calculation:
                _switch_off_refused_formula(data, current, sr)
            if current is None:
                if ledger is not None and not all(
                    ledger.require(
                        kind,
                        data.get(col),
                        row=ao.row_label(sec.sheet, row_no),
                        label=data.get(col),
                    )
                    for col, kind in references.items()
                ):
                    continue
                obj = sec.model(**{k: v for k, v in data.items()})
                db.add(obj)
                index[nk] = obj
                sr.created += 1
            else:
                cols = [c for c in sec.columns if c not in sec.natural_key]
                _update_if_changed(current, data, cols, sr)
        await db.flush()
        if sec.model is Role:
            from app.core.permissions import normalize_organization_role_permissions
            from app.services.organization_chart import require_organization_admin

            organization = await db.scalar(
                select(CardType)
                .where(CardType.key == "Organization")
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if organization is not None:
                role_keys = set((await db.scalars(select(Role.key))).all())
                matrix = normalize_organization_role_permissions(
                    organization.role_permissions or {}, role_keys
                )
                if matrix != (organization.role_permissions or {}):
                    if user is None:
                        raise HTTPException(403, "Not enough permissions")
                    require_organization_admin(user, "Organization")
                    organization.role_permissions = matrix
                    await db.flush()

    return _apply


# ---------------------------------------------------------------------------
# License catalogue (metrics, then the types of each metric)
# ---------------------------------------------------------------------------

SHEET_CARD_LICENSES = "CardLicenses"
_LICENSE_CATALOGUE_SHEETS = (schema.SHEET_LICENSE_METRICS, schema.SHEET_LICENSE_TYPES)
# Config sheets applied by their own applier, not by the generic loop.
_BESPOKE_CONFIG_SHEETS = frozenset({schema.SHEET_CARD_TYPE_CATEGORIES, *_LICENSE_CATALOGUE_SHEETS})
# What a type row derived from an old bundle never changes on a row the target already has.
_DERIVED_TYPE_KEEPS = ("archived", "sort_order")


def _config_section(sheet: str) -> schema.ConfigSection:
    return next(s for s in schema.CONFIG_SECTIONS if s.sheet == sheet)


def _not_none(data: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in data.items() if v is not None}


def _fresh(data: dict[str, Any], key: str) -> dict[str, Any]:
    """A new catalogue row's values: an empty cell takes the model default, the label the key."""
    fresh = _not_none(data)
    fresh.setdefault("label", key)
    return fresh


async def _apply_license_catalogue(
    db, bundle: WorkspaceBundle, result: ApplyResult, wanted: Callable[[str], bool]
) -> tuple[list[str], list[str]]:
    """Upsert the license metrics and the types of each metric, and drop from the bundle's
    ``CardLicenses`` the cells whose metric or type is on neither the target nor in the bundle.
    Returns the dropped ``metric:type`` names and the names of the cells the API's cell rules
    refuse, for the ``CardLicenses`` section's report. A metric or type row that breaks the
    API's key / label rules is counted ``failed``, reported and skipped, so its cells drop too.

    A bundle written before license metrics (no ``LicenseMetrics`` sheet — absent, never merely
    empty — or a type row without a ``metric_key`` column) has its catalogue derived as
    migration 192 does (``license_compat.derive_catalogue``). Its metrics are only inserted,
    never changed, and a type row it yields never changes ``archived`` or ``sort_order`` of a
    target row; it is written only when one of the two catalogue sheets is selected, and with
    ``CardLicenses`` alone it only builds the set of known cells. A new-format bundle follows
    the config merge.
    A type whose metric is on neither side is reported and skipped (its cells then drop); one
    whose metric is only in the bundle, its sheet not written, is reported and not created.
    When ``CardLicenses`` is wanted, ``bundle.sheets`` gets the filtered rows in place: the
    caller's bundle object is changed."""
    metric_sec = _config_section(schema.SHEET_LICENSE_METRICS)
    type_sec = _config_section(schema.SHEET_LICENSE_TYPES)
    metric_rows = bundle.rows(metric_sec.sheet)
    type_rows = bundle.rows(type_sec.sheet)
    card_rows = bundle.rows(SHEET_CARD_LICENSES)
    # The column missing, not an empty cell: a new bundle's blank row fails on its own.
    old = metric_sec.sheet not in bundle.sheets or any("metric_key" not in r for r in type_rows)
    if old:
        metric_rows, type_rows = license_compat.derive_catalogue(metric_rows, type_rows, card_rows)
    # An old bundle's types need their derived metrics, so either sheet writes both.
    write_metrics = wanted(metric_sec.sheet) or (old and wanted(type_sec.sheet))
    write_types = wanted(type_sec.sheet) or (old and wanted(metric_sec.sheet))

    metrics = {m.key: m for m in (await db.execute(select(LicenseMetric))).scalars()}
    metric_keys = set(metrics)
    msr = SectionResult(sheet=metric_sec.sheet) if write_metrics else None
    if msr is not None:
        result.sections.append(msr)
    for row in metric_rows:
        data = _coerce(row, metric_sec.columns, metric_sec.json_columns)
        key = data.get("key")
        if not key:
            if msr is not None:
                msr.failed += 1
            continue
        error = license_compat.check_catalogue_row(data, LicenseMetricCreate, LicenseMetricUpdate)
        if error:
            if msr is not None:
                msr.failed += 1
                msr.errors.append(
                    f"license metric {license_compat.clip(repr(key))}: {error}, skipped"
                )
            continue
        metric_keys.add(key)
        if msr is None:
            continue
        current = metrics.get(key)
        if current is None:
            metrics[key] = LicenseMetric(**_fresh(data, key))
            db.add(metrics[key])
            msr.created += 1
        elif old:  # the bundle said nothing about metrics: the target's row stays as it is
            msr.skip("already_present")
        else:
            cols = [c for c in metric_sec.columns if c not in metric_sec.natural_key]
            # An empty cell on a row the target has says nothing: the NOT NULL column stays.
            _update_if_changed(current, _not_none(data), cols, msr)

    types = {(t.metric_key, t.key): t for t in (await db.execute(select(LicenseType))).scalars()}
    known: set[tuple[str, str]] = set(types)
    tsr = SectionResult(sheet=type_sec.sheet) if write_types else None
    if tsr is not None:
        result.sections.append(tsr)
    keeps = type_sec.natural_key + (_DERIVED_TYPE_KEEPS if old else ())
    for row in type_rows:
        data = _coerce(row, type_sec.columns, type_sec.json_columns)
        metric_key, key = data.get("metric_key"), data.get("key")
        if not metric_key or not key:
            if tsr is not None:
                tsr.failed += 1
            continue
        error = license_compat.check_catalogue_row(data, LicenseTypeCreate, LicenseTypeUpdate)
        if error:
            if tsr is not None:
                tsr.failed += 1
                name = license_compat.clip(f"{metric_key}:{key!r}")
                tsr.errors.append(f"license type {name}: {error}, skipped")
            continue
        if metric_key not in metric_keys:
            if tsr is not None:
                tsr.skip("unknown_metric")
                tsr.errors.append(
                    f"license type {license_compat.clip(f'{metric_key}:{key}')}: its metric is "
                    "on neither this instance nor in the bundle, skipped"
                )
            continue
        known.add((metric_key, key))
        if tsr is None:
            continue
        if metric_key not in metrics:  # only in the bundle, and its sheet is not written
            tsr.skip("unknown_metric")
            tsr.errors.append(
                f"license type {license_compat.clip(f'{metric_key}:{key}')}: its metric is not "
                "on this instance and the metrics sheet is not imported, skipped"
            )
            continue
        current = types.get((metric_key, key))
        if current is None:
            types[(metric_key, key)] = LicenseType(**_fresh(data, key))
            db.add(types[(metric_key, key)])
            tsr.created += 1
        else:
            cols = [c for c in type_sec.columns if c not in keeps]
            _update_if_changed(current, _not_none(data), cols, tsr)
    await db.flush()

    if not wanted(SHEET_CARD_LICENSES):
        return [], []
    dropped: set[str] = set()
    invalid: set[str] = set()
    kept_rows: list[dict[str, Any]] = []
    gone: list[str]
    for row in card_rows:
        items = license_compat.items_of(row)
        if items is None:  # bad JSON, or not an object: nothing the entity pass can store
            items, gone, bad = {}, [], ["items"]
        else:  # the known cells first, so a bundle's long key never reaches the cell check
            items, gone = license_compat.keep_known_cells(items, known)
            items, bad = license_compat.drop_invalid_cells(items)
        dropped.update(gone)
        invalid.update(bad)
        # Always the validated items: a cell is stored as the API stores it, extra keys gone.
        kept_rows.append({**row, "items": items})
    # The entity pass reads the sheet from the bundle: hand it the filtered rows.
    bundle.sheets[SHEET_CARD_LICENSES] = kept_rows
    return sorted(dropped), sorted(invalid)


# ---------------------------------------------------------------------------
# Tags
# ---------------------------------------------------------------------------


async def _apply_tag_groups(db, bundle: WorkspaceBundle, sr: SectionResult, dry_run: bool) -> None:
    existing = {g.name: g for g in (await db.execute(select(TagGroup))).scalars().all()}
    created: list[TagGroup] = []
    for row in bundle.rows(schema.SHEET_TAG_GROUPS):
        data = _coerce(row, exp.TAG_GROUP_COLUMNS, exp.TAG_GROUP_JSON)
        name = data.get("name")
        if not name:
            sr.failed += 1
            continue
        current = existing.get(name)
        ao.clamp(schema.SHEET_TAG_GROUPS, data, created=current is None)
        if current is None:
            g = TagGroup(**{k: v for k, v in data.items()})
            db.add(g)
            existing[name] = g
            sr.created += 1
            created.append(g)
        else:
            # Matched by name, so the name itself never differs.
            _update_if_changed(current, data, exp.TAG_GROUP_COLUMNS, sr)
    await db.flush()
    if (ledger := ao.ledger()) is not None:
        for g in created:
            ledger.record(ao.TAG_GROUP, g.id)


async def _apply_tags(
    db,
    bundle: WorkspaceBundle,
    sr: SectionResult,
    dry_run: bool,
    *,
    id_map: rm.IdMap | None = None,
) -> None:
    ids = id_map if id_map is not None else rm.IdMap()
    groups = {g.name: g for g in (await db.execute(select(TagGroup))).scalars().all()}
    existing = {
        (t.tag_group_id, t.name): t for t in (await db.execute(select(Tag))).scalars().all()
    }
    ledger = ao.ledger()
    for index, row in enumerate(bundle.rows(schema.SHEET_TAGS)):
        group_name = row.get("group_name")
        name = row.get("name")
        group = groups.get(group_name)
        if group is None or not name:
            sr.conflict += 1
            sr.errors.append(f"tag {name!r}: group {group_name!r} not found — skipped")
            continue
        nk = (group.id, name)
        current = existing.get(nk)
        source_id = row.get(schema.SOURCE_ID_COLUMN)
        if current is None:
            if ledger is not None and not ledger.require(
                ao.TAG_GROUP,
                group.id,
                row=ao.row_label(schema.SHEET_TAGS, index),
                label=group.name,
            ):
                continue
            tag = Tag(
                id=uuid.uuid4(),
                tag_group_id=group.id,
                name=name,
                description=row.get("description"),
                color=row.get("color"),
                sort_order=row.get("sort_order") or 0,
            )
            db.add(tag)
            existing[nk] = tag
            ids.record(rm.TAGS, source_id, tag.id)
            sr.created += 1
            if ledger is not None:
                ledger.record(ao.TAG, tag.id)
        else:
            ids.record(rm.TAGS, source_id, current.id)
            new_desc = row.get("description")
            new_color = row.get("color")
            new_order = row.get("sort_order") or 0
            if (
                current.color != new_color
                or current.sort_order != new_order
                or current.description != new_desc
            ):
                current.description = new_desc
                current.color = new_color
                current.sort_order = new_order
                sr.updated += 1
            else:
                sr.skip("identical")
    await db.flush()


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


async def _apply_users(
    db,
    bundle: WorkspaceBundle,
    sr: SectionResult,
    dry_run: bool,
    *,
    id_map: rm.IdMap | None = None,
) -> None:
    """Create the users the target lacks (matched by e-mail) and record where
    every bundle user's id landed — created or matched, in a dry run too — so
    the user ids inside rich text and signatory lists can follow (2.200.0).
    A bundle without ``source_id`` records nothing."""
    ids = id_map if id_map is not None else rm.IdMap()
    if not bundle.rows(schema.SHEET_USERS):
        return
    active = (
        select(Role.key, Role.permissions).where(Role.is_archived.is_(False)).order_by(Role.key)
    )
    if not dry_run:
        active = active.with_for_update(read=True)
    valid_roles = dict((await db.execute(active)).all())
    existing = {u.email.lower(): u.id for u in (await db.execute(select(User))).scalars().all()}
    for row in bundle.rows(schema.SHEET_USERS):
        email = (row.get("email") or "").strip()
        if not email:
            sr.failed += 1
            continue
        if email.lower() in existing:
            ids.record(rm.USERS, row.get(schema.SOURCE_ID_COLUMN), existing[email.lower()])
            sr.skip("user_exists")
            continue
        role = row.get("role")
        if role not in valid_roles:
            if "viewer" not in valid_roles or not permissions_allow_automatic_role(
                valid_roles["viewer"]
            ):
                sr.conflict += 1
                sr.errors.append(
                    f"Users: {email!r} has no active requested role and Viewer is unavailable"
                )
                continue
            role = "viewer"
        user = User(
            id=uuid.uuid4(),
            email=email,
            display_name=row.get("display_name") or email,
            role=role,
            is_active=False,  # synthetic users land deactivated; admin enables them
            auth_provider=row.get("auth_provider") or "local",
            locale=row.get("locale") or "en",
        )
        db.add(user)
        existing[email.lower()] = user.id
        ids.record(rm.USERS, row.get(schema.SOURCE_ID_COLUMN), user.id)
        sr.created += 1
        # No password travels, so a created user cannot sign in until an admin
        # activates them: the preview and the result say how many (#1435).
        sr.note("users_deactivated")
    await db.flush()


# ---------------------------------------------------------------------------
# Settings (secrets never written; target's existing secrets preserved)
# ---------------------------------------------------------------------------


def _count_general_settings_row(target: SectionResult, outcome: SectionResult) -> None:
    """PML validates separate keys, but they belong to one workbook row."""
    target.errors.extend(outcome.errors)
    if outcome.conflict:
        target.conflict += 1
    elif outcome.failed:
        target.failed += 1
    elif outcome.updated:
        target.updated += 1
    elif outcome.skipped:
        target.skip("identical" if "identical" in outcome.skip_reasons else "instance_local")


def _apply_general_setting(
    settings: AppSettings, value: dict[str, Any], sr: SectionResult, excluded: set[str]
) -> None:
    portable = portable_general_settings(value)
    clean = {k: v for k, v in portable.items() if k not in excluded}
    merged = _merge_settings(dict(settings.general_settings or {}), clean, GENERAL_SECRET_PATHS)
    if "pml.timeline" in clean:
        merged["pml.timeline"] = clean["pml.timeline"]
    if merged != (settings.general_settings or {}):
        settings.general_settings = merged
        sr.updated += 1
    else:
        sr.skip("identical" if clean or not value else "instance_local")


async def _apply_settings(
    db,
    bundle: WorkspaceBundle,
    sr: SectionResult,
    dry_run: bool,
    *,
    excluded_general_keys: set[str] | None = None,
    general_result: SectionResult | None = None,
) -> None:
    await db.execute(
        insert(AppSettings)
        .values(id="default", general_settings={}, email_settings={})
        .on_conflict_do_nothing(index_elements=["id"])
    )
    row_obj = (
        await db.execute(
            select(AppSettings)
            .where(AppSettings.id == "default")
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if row_obj is None:
        row_obj = AppSettings()
        db.add(row_obj)
    branding = {
        "custom_logo_mime": ("custom_logo", _find_asset(bundle, "branding/logo")),
        "custom_favicon_mime": ("custom_favicon", _find_asset(bundle, "branding/favicon")),
    }
    stored_assets = {}
    if any(asset is not None for _, asset in branding.values()) or any(
        row.get("key") in branding for row in bundle.rows(schema.SHEET_SETTINGS)
    ):
        stored_assets = dict(
            (
                await db.execute(
                    select(AppSettings.custom_logo, AppSettings.custom_favicon).where(
                        AppSettings.id == "default"
                    )
                )
            )
            .mappings()
            .one()
        )
    seen: set[str] = set()
    for row in bundle.rows(schema.SHEET_SETTINGS):
        key = row.get("key")
        if key not in PORTABLE_SETTINGS_KEYS:
            sr.skip("instance_local")
            continue
        if key in seen:
            sr.skip("duplicate_in_bundle")
            continue
        seen.add(key)
        outcome = general_result if key == "general_settings" and general_result is not None else sr
        try:
            value = from_cell(row.get("value"), is_json=True)
            if key == "general_settings":
                if not isinstance(value, dict):
                    raise ValueError("general_settings must be an object")
                excluded = {ORGANIZATION_CONES_SETTING, *(excluded_general_keys or set())}
                _apply_general_setting(row_obj, value, outcome, excluded)
            else:
                _apply_branding_setting(row_obj, key, value, branding[key], stored_assets, outcome)
        except (ValueError, TypeError):
            outcome.conflict += 1
            outcome.errors.append(f"Settings {key}: invalid value")
    for key, (column, asset) in branding.items():
        if key not in seen and asset is not None:
            try:
                _apply_branding_setting(row_obj, key, None, (column, asset), stored_assets, sr)
            except (ValueError, TypeError):
                sr.conflict += 1
                sr.errors.append(f"Settings {key}: invalid value")
    await db.flush()


def _apply_branding_setting(
    settings: AppSettings,
    key: str,
    value: Any,
    branding: tuple[str, bytes | None],
    stored_assets: dict[str, Any],
    sr: SectionResult,
) -> None:
    if value is not None and not isinstance(value, str):
        raise ValueError("Branding MIME must be a string")
    column, asset = branding
    if asset is None and not value:
        sr.skip("identical")
        return
    image = asset if asset is not None else stored_assets.get(column)
    if image is None or len(image) > MAX_BRANDING_IMAGE_BYTES:
        raise ValueError("Branding image is missing or exceeds the size limit")
    mime = sniff_raster_image(image[:SNIFF_BYTES])
    if mime is None or (value and value != mime):
        raise ValueError("Branding image must match a supported raster MIME")
    changed = mime != getattr(settings, key)
    setattr(settings, key, mime)
    if asset is not None:
        changed = changed or asset != stored_assets.get(column)
        setattr(settings, column, asset)
    if changed:
        sr.updated += 1
    else:
        sr.skip("identical")


def _find_asset(bundle: WorkspaceBundle, prefix: str) -> bytes | None:
    """Return the first asset whose path matches ``prefix`` (any extension).

    Iterates names and reads the one match — the store may be lazy, so asking
    for every value here would inflate the whole assets tree.
    """
    for path in bundle.assets.keys():
        if path == prefix or path.startswith(prefix + "."):
            return bundle.assets.get(path)
    return None


def _merge_settings(
    target: dict[str, Any], incoming: dict[str, Any], secret_paths: tuple[tuple[str, ...], ...]
) -> dict[str, Any]:
    """Merge ``incoming`` into ``target``, block by block, never writing a secret path.

    The exporter strips secrets, so a bundle carrying one is hand-edited or
    malicious — an incoming secret leaf is ignored entirely (it would land
    unencrypted), and the target's own value is always preserved. An incoming
    block is merged into the target's, or into an empty one when the target
    has none: copying it whole is how a secret inside it used to get through.
    """
    secret_leaves = {p[0] for p in secret_paths if len(p) == 1}
    merged = dict(target)
    for key, value in incoming.items():
        if key in secret_leaves:
            continue
        if isinstance(value, dict):
            current = merged.get(key)
            sub_secrets = tuple(p[1:] for p in secret_paths if p and p[0] == key)
            merged[key] = _merge_settings(
                current if isinstance(current, dict) else {}, value, sub_secrets
            )
        else:
            merged[key] = value
    return merged


# ---------------------------------------------------------------------------
# Cards (topological create-or-skip)
# ---------------------------------------------------------------------------


async def _finalize_cards(db, *, include_organizations: bool = True) -> None:
    """Re-run calculated fields and rescore data quality for every active card.

    Mirrors the live card routes: calculations run with the same PPM-managed
    field exclusions (``costBudget``/``costActual``/``costErp`` when budget/cost lines
    exist — the PPM entity sections have already been applied at this point),
    then the data-quality score is derived from the final attribute state.
    """
    from app.services.calculation_engine import run_calculations_for_card
    from app.services.card_costs import recompute_derived
    from app.services.card_write_service import _get_ppm_exclusions
    from app.services.data_quality import calc_data_quality
    from app.services.derived_writes import derived_maintenance

    statement = select(Card.id).where(Card.status != "ARCHIVED")
    if (ledger := ao.ledger()) is not None:
        # A contributed card must not trigger writes to the existing inventory.
        created_ids = [uuid.UUID(cid) for cid in ledger.made.get(ao.CARD, ())]
        statement = statement.where(Card.id.in_(created_ids))
    if not include_organizations:
        statement = statement.where(Card.type != "Organization")
    ids = list((await db.execute(statement)).scalars().all())
    # Cards the bundle created carry their own `card.created` event; cards the
    # target already had are only being rescored, so this pass must not re-date
    # the whole inventory to the moment of the import.
    with derived_maintenance(db):
        for i in range(0, len(ids), 500):
            chunk = ids[i : i + 500]
            cards = (await db.execute(select(Card).where(Card.id.in_(chunk)))).scalars().all()
            for card in cards:
                ppm_excl = await _get_ppm_exclusions(db, card)
                await recompute_derived(db, card)  # first: a formula may read costTotalAnnual
                await run_calculations_for_card(db, card, exclude_fields=ppm_excl)
                score = await calc_data_quality(db, card)
                if card.data_quality != score:
                    card.data_quality = score
        await db.flush()


def _make_cards_applier(
    user: User,
    id_map: rm.IdMap | None = None,
    pending_events: list[PendingCardEvent] | None = None,
    *,
    timeline_blocked: bool = False,
    blocked_keys: set[str] | None = None,
):
    """The Cards pass. ``pending_events`` collects the ``card.created`` events
    for the caller to publish once the run is known to stand; without it each
    is published as its card lands."""
    ids = id_map if id_map is not None else rm.IdMap()

    async def _apply(db, bundle: WorkspaceBundle, sr: SectionResult, dry_run: bool) -> None:
        from app.services.card_write_service import (
            _check_hierarchy_depth,
            _sync_hierarchy_levels,
            _validate_url_attributes,
        )

        rows = bundle.rows(schema.SHEET_CARDS)
        type_keys: set[str] = {str(r["type"]) for r in rows if r.get("type")}
        resolver = await CardResolver.load(db, type_keys)
        # Archived rows match the archived card they already landed as — the
        # ACTIVE-only resolver above cannot see one — by the same path rule.
        archived: CardResolver | None = None
        if any(r.get("status") == "ARCHIVED" for r in rows):
            archived = await CardResolver.load(db, type_keys, status="ARCHIVED")

        # Parents (shorter parent_path) before children — a valid topo order
        # for trees because a child's parent has exactly one fewer segment.
        def depth(r: dict) -> int:
            return len(schema.split_escaped_path(r.get("parent_path") or ""))

        created_refs: dict[tuple[str, str], Any] = {}
        # Every card already here, any status, by id — one query rather than
        # one per row for the source-id match below.
        type_by_id: dict[str, str] = {
            str(cid): ctype for cid, ctype in (await db.execute(select(Card.id, Card.type))).all()
        }

        async def preserve_orphan(card_id: Any, data: dict[str, Any]) -> bool:
            if (
                data.get("type") != "Organization"
                or data.get("organization_cone_state") != "orphaned"
            ):
                return False
            card = await db.get(Card, uuid.UUID(str(card_id)))
            if card is None or card.organization_cone_state == "orphaned":
                return False
            from app.services.organization_chart import require_organization_admin

            require_organization_admin(user, "Organization")
            old = card.organization_cone_state
            card.organization_cone_state = "orphaned"
            card.updated_by = user.id
            if not dry_run:
                from app.services.event_bus import event_bus

                await event_bus.publish(
                    "card.updated",
                    {
                        "id": str(card.id),
                        "changes": {"organization_cone_state": {"old": old, "new": "orphaned"}},
                    },
                    db=db,
                    card_id=card.id,
                    user_id=user.id,
                )
            sr.updated += 1
            return True

        ledger = ao.ledger()
        for index, row in sorted(enumerate(rows), key=lambda pair: depth(pair[1])):
            data = _coerce(row, exp.CARD_COLUMNS, exp.CARD_JSON)
            ao.clamp(schema.SHEET_CARDS, data, created=True)
            type_key = data.get("type")
            name = data.get("name")
            # An older bundle's value of the retired field, dropped as migration 192 does.
            if type_key in LICENSING_TYPES and isinstance(data.get("attributes"), dict):
                data["attributes"] = {k: v for k, v in data["attributes"].items() if k != MODEL_KEY}
            if isinstance(data.get("attributes"), dict):
                data["attributes"] = without_retired_attributes(str(type_key), data["attributes"])
            if not type_key or not name:
                sr.failed += 1
                continue
            parent_path = data.get("parent_path") or ""
            own_ref = _card_row_ref(data)
            external_id = data.get("external_id")
            source_id = row.get(schema.SOURCE_ID_COLUMN)

            # Skip if already present (idempotency): by created this batch, by
            # the card's own id (a re-import into the instance it came from),
            # by external_id, resolvable in the live DB, or — for an archived
            # row, which neither of the last two can see — by the archived card
            # it already landed as. Every match records where the row's id went.
            if (type_key, own_ref) in created_refs:
                ids.record(rm.CARDS, source_id, created_refs[(type_key, own_ref)])
                sr.skip("duplicate_in_bundle")
                continue
            same = _card_by_source_id(type_by_id, type_key, source_id)
            if same is not None:
                ids.record(rm.CARDS, source_id, same)
                if not await preserve_orphan(same, data):
                    sr.skip("already_present")
                continue
            if external_id:
                hit = await _card_by_external_id(db, type_key, external_id)
                if hit:
                    ids.record(rm.CARDS, source_id, hit[0])
                    if not await preserve_orphan(hit[0], data):
                        sr.skip("already_present")
                    continue
            if archived is not None and data.get("status") == "ARCHIVED":
                gone = await _archived_card_match(
                    db, archived, type_key, own_ref, data.get("reference"), external_id
                )
                if gone is not None:
                    ids.record(rm.CARDS, source_id, gone)
                    if not await preserve_orphan(gone, data):
                        sr.skip("already_present")
                    continue
            existing = resolver.resolve(type_key, own_ref)
            if existing.status == "resolved":
                ids.record(rm.CARDS, source_id, existing.card_id)
                if not await preserve_orphan(existing.card_id, data):
                    sr.skip("already_present")
                continue
            if existing.status == "ambiguous":
                sr.skip("ambiguous_match")
                continue

            if type_key == "Initiative":
                from app.services.ppm_timeline import (
                    TimelineValidationError,
                    load_timeline_mapping,
                    validate_actual_date_pair,
                )

                attrs = data.get("attributes") or {}
                mapping = await load_timeline_mapping(db)
                if timeline_blocked and any(
                    key in attrs
                    for key in (
                        mapping.actual_start_key,
                        mapping.actual_end_key,
                        *(blocked_keys or set()),
                        "actualStart",
                        "actualEnd",
                    )
                    if key
                ):
                    sr.conflict += 1
                    sr.errors.append(f"card {name!r}: PML Timeline mapping conflict")
                    continue
                try:
                    validate_actual_date_pair(mapping, attrs)
                except TimelineValidationError as exc:
                    sr.conflict += 1
                    sr.errors.append(f"card {name!r}: {exc}")
                    continue

            # Resolve parent.
            resolved_parent = None
            if parent_path.strip():
                if (type_key, parent_path) in created_refs:
                    resolved_parent = created_refs[(type_key, parent_path)]
                elif ledger is not None:
                    # Append-only: a parent is a card this run created, never
                    # one resolved among the cards already here.
                    ledger.problems.append(
                        f"{ao.row_label(schema.SHEET_CARDS, index)}: would attach to the "
                        f"existing card {parent_path!r} as its parent, which this pack "
                        "did not create"
                    )
                    continue
                else:
                    pres = resolver.resolve(type_key, parent_path)
                    if pres.status == "resolved":
                        resolved_parent = pres.card_id
                    else:
                        sr.conflict += 1
                        sr.errors.append(f"card {name!r}: parent {parent_path!r} not found")
                        continue

            if type_key == "Organization":
                from app.services.organization_chart import require_organization_admin

                require_organization_admin(user, type_key)
                state = data.get("organization_cone_state")
                if state not in (None, "connected", "orphaned", "unconfirmed_root"):
                    raise HTTPException(422, "Invalid Organization chart state")
                if state is None:
                    state = "connected" if resolved_parent else "unconfirmed_root"
                data["organization_cone_state"] = state
            elif data.get("organization_cone_state") is not None:
                raise HTTPException(422, "Chart state is only valid for Organization")

            # One savepoint per row, as bulk create does: a row refused after
            # it was added — the depth check reads the flushed card, a value too
            # long for its column fails at flush — must leave nothing behind and
            # must not take the rows after it down with it.
            row_sp = await db.begin_nested()
            try:
                await _validate_url_attributes(db, type_key, data.get("attributes") or {})
                from app.services.lifecycle_stages import validate_stage

                await validate_stage(db, type_key, data.get("lifecycle_stage"))
                # Carry the human-readable reference verbatim so IDs stay stable
                # across a move/restore. On a unique-index collision, regenerate
                # from the type config (auto/custom) else drop it, keeping the card
                # importable.
                resolved_reference = data.get("reference") or None
                if resolved_reference:
                    clash = (
                        await db.execute(
                            select(exists().where(Card.reference == resolved_reference))
                        )
                    ).scalar()
                    if clash:
                        ct = (
                            await db.execute(select(CardType).where(CardType.key == type_key))
                        ).scalar_one_or_none()
                        mode = card_reference.get_mode(ct) if ct is not None else "off"
                        if mode != "off":
                            cfg = ct.reference_config or {}
                            resolved_reference = await card_reference.next_reference_for_prefix(
                                db,
                                str(cfg.get("prefix") or ""),
                                int(cfg.get("start", card_reference.DEFAULT_START)),
                                int(cfg.get("padding", card_reference.DEFAULT_PADDING)),
                            )
                        else:
                            resolved_reference = None
                card = Card(
                    type=type_key,
                    subtype=data.get("subtype"),
                    name=name,
                    description=data.get("description"),
                    parent_id=resolved_parent,
                    parent_label=(
                        data.get("parent_label") if resolved_parent is not None else None
                    ),
                    lifecycle=data.get("lifecycle") or {},
                    lifecycle_stage=data.get("lifecycle_stage"),
                    attributes=data.get("attributes") or {},
                    external_id=external_id,
                    reference=resolved_reference,
                    alias=data.get("alias"),
                    status=data.get("status") or "ACTIVE",
                    organization_cone_state=data.get("organization_cone_state"),
                    approval_status=data.get("approval_status") or "DRAFT",
                    # The exported channel, verbatim. A pre-157 bundle carries
                    # none: None lets ``ProvenanceMixin`` stamp the importing
                    # request's channel instead.
                    created_via=data.get("created_via"),
                    created_by=user.id,
                    updated_by=user.id,
                )
                db.add(card)
                await db.flush()
                if card.parent_id:
                    await _check_hierarchy_depth(db, card, card.parent_id)
                await _sync_hierarchy_levels(db, card)
                # Calculations and data_quality run in the final pass, once the
                # card's relations/tags/stakeholders/PPM data have landed too —
                # running them here would evaluate relation-dependent formulas
                # against an empty landscape and clobber the exported values.
                if not dry_run:
                    event = PendingCardEvent(
                        event_type="card.created",
                        data={"id": str(card.id), "type": card.type, "name": card.name},
                        card_id=card.id,
                        user_id=user.id,
                    )
                    if pending_events is None:
                        await event.publish(db)
                    else:
                        pending_events.append(event)
            except Exception as exc:  # noqa: BLE001
                await row_sp.rollback()
                sr.failed += 1
                sr.errors.append(f"card {name!r}: {exc}")
            else:
                await row_sp.commit()
                created_refs[(type_key, own_ref)] = card.id
                ids.record(rm.CARDS, source_id, card.id)
                sr.created += 1
                if ledger is not None:
                    ledger.record(ao.CARD, card.id)
        await db.flush()

    return _apply


def _card_by_source_id(type_by_id: dict[str, str], type_key: str, source_id: Any) -> str | None:
    """The card that still carries the row's own id, in any status.

    Card ids are random, so this only ever hits when a bundle is re-imported
    into the instance it was exported from — where it is literally the same
    card. It is what keeps such a re-import a no-op for archived cards, which
    every other matcher deliberately ignores.
    """
    key = rm.canonical_uuid(source_id)
    if key is None or type_by_id.get(key) != type_key:
        return None
    return key


async def _archived_card_match(
    db,
    archived: CardResolver,
    type_key: str,
    own_ref: str,
    reference: Any,
    external_id: Any,
) -> uuid.UUID | None:
    """The archived card an archived row already landed as on this instance.

    Resolved by type + hierarchy path exactly like an active row; several
    archived cards on the same path are told apart by the row's reference or
    external id. Without it every re-import of a bundle that includes archived
    cards created each of them again. Only an archived row reaches this, so an
    archived card never absorbs an active row — that rule stays with
    ``_card_by_external_id``.
    """
    res = archived.resolve(type_key, own_ref)
    if res.status == "resolved":
        return res.card_id
    if res.status != "ambiguous" or not res.candidates:
        return None
    candidate_ids = [c.id for c in res.candidates]
    keys = []
    if reference:
        keys.append(Card.reference == str(reference))
    if external_id:
        keys.append(Card.external_id == str(external_id))
    if not keys:
        return None
    found = (
        await db.execute(
            select(Card.id)
            .where(Card.id.in_(candidate_ids), or_(*keys))
            .order_by(Card.created_at, Card.id)
        )
    ).first()
    return uuid.UUID(str(found[0])) if found else None


async def _card_by_external_id(db, type_key: str, external_id: str):
    return (
        await db.execute(
            select(Card.id).where(
                Card.type == type_key,
                Card.external_id == external_id,
                Card.status != "ARCHIVED",
            )
        )
    ).first()


# ---------------------------------------------------------------------------
# Card tags + relations (resolved against cards created in the cards pass)
# ---------------------------------------------------------------------------


async def _apply_card_tags(
    db,
    bundle: WorkspaceBundle,
    sr: SectionResult,
    dry_run: bool,
    *,
    id_map: rm.IdMap | None = None,
    user: User | None = None,
) -> None:
    ids = id_map if id_map is not None else rm.IdMap()
    rows = bundle.rows(schema.SHEET_CARD_TAGS)
    type_keys: set[str] = {str(r["card_type"]) for r in rows if r.get("card_type")}
    resolver = await CardResolver.load(db, type_keys)
    groups = {g.name: g for g in (await db.execute(select(TagGroup))).scalars().all()}
    tags = (await db.execute(select(Tag))).scalars().all()
    tag_index = {(t.tag_group_id, t.name): t for t in tags}
    existing_links = {
        (ct.card_id, ct.tag_id) for ct in (await db.execute(select(CardTag))).scalars().all()
    }
    organization_ids = None
    from app.services.permission_service import effective_role_key

    is_admin = user is not None and effective_role_key(user) == "admin"
    ledger = ao.ledger()
    for index, row in enumerate(rows):
        ctype = row.get("card_type")
        cref = row.get("card_ref")
        group = groups.get(row.get("group_name"))
        if not ctype or not cref or group is None:
            sr.conflict += 1
            sr.errors.append(
                f"card tag {row.get('tag_name')!r}: group {row.get('group_name')!r} "
                f"or card ref missing — skipped"
            )
            continue
        tag = tag_index.get((group.id, row.get("tag_name")))
        card_id = _card_end(ids, resolver, ctype, cref, row.get("card_id"))
        if tag is None or card_id is None:
            sr.conflict += 1
            sr.errors.append(
                f"card tag {row.get('tag_name')!r}: tag or card {cref!r} unresolved — skipped"
            )
            continue
        link = (card_id, tag.id)
        if link in existing_links:
            sr.skip("already_present")
            continue
        if ledger is not None:
            where = ao.row_label(schema.SHEET_CARD_TAGS, index)
            card_ok = ledger.require(ao.CARD, card_id, row=where, label=cref)
            tag_ok = ledger.require(ao.TAG, tag.id, row=where, label=tag.name)
            if not (card_ok and tag_ok):
                continue
        if not is_admin:
            if organization_ids is None:
                organization_ids = set(
                    (await db.scalars(select(Card.id).where(Card.type == "Organization"))).all()
                )
            if card_id in organization_ids:
                from app.services.card_read_scope import require_card_readable
                from app.services.organization_chart import require_organization_admin

                if user is None:
                    raise HTTPException(403, "Not enough permissions")
                await require_card_readable(
                    db, user, card_id, mode="module", type_key="Organization"
                )
                require_organization_admin(user, "Organization")
        db.add(CardTag(card_id=card_id, tag_id=tag.id))
        existing_links.add(link)
        sr.created += 1
    await db.flush()


def _bundle_relation_lifecycle(data: dict[str, Any], sr: SectionResult) -> dict[str, str]:
    """The lifecycle a bundle's relation row carries, validated as every other
    relation write is (``normalize_relation_lifecycle``: an object of the five
    phases, each a zero-padded ``YYYY-MM-DD``, which is what keeps the Python
    and SQL "in effect" twins agreeing).

    A bundle written before relations carried dates has no lifecycle column:
    always in effect, as the row was there. A value the validator refuses — a
    hand-edited bundle or a content pack that got it wrong — is dropped and
    named in the section's errors, without failing the relation: the dates are
    an addition to the link, not the link (the platform migration's
    ``_staged_relation_lifecycle`` makes the same call).
    """
    try:
        return normalize_relation_lifecycle(data.get("lifecycle") or None)
    except ValueError as exc:
        sr.errors.append(
            f"relation {data.get('type')!r} ({data.get('source_ref')!r} -> "
            f"{data.get('target_ref')!r}): lifecycle dropped — {exc}"
        )
        return {}


async def _apply_relations(
    db,
    bundle: WorkspaceBundle,
    sr: SectionResult,
    dry_run: bool,
    *,
    id_map: rm.IdMap | None = None,
    user: User | None = None,
) -> None:
    ids = id_map if id_map is not None else rm.IdMap()
    rows = bundle.rows(schema.SHEET_RELATIONS)
    type_keys: set[str] = set()
    for r in rows:
        if r.get("source_type"):
            type_keys.add(r["source_type"])
        if r.get("target_type"):
            type_keys.add(r["target_type"])
    resolver = await CardResolver.load(db, type_keys)
    rt_by_key = {rt.key: rt for rt in (await db.execute(select(RelationType))).scalars().all()}
    resolved_rows = []
    ledger = ao.ledger()
    for index, row in enumerate(rows):
        data = _coerce(row, exp.RELATION_COLUMNS, exp.RELATION_JSON)
        resolved = _relation_key({**row, **data}, ids, resolver, rt_by_key)
        if resolved is None:
            sr.conflict += 1
            sr.errors.append(
                f"relation {data.get('type')!r}: endpoint(s) unresolved "
                f"({data.get('source_ref')!r} -> {data.get('target_ref')!r})"
            )
            continue
        resolved_rows.append((index, row, data, resolved))

    await lock_bo_relation_writes(db, (key for _, _, _, key in resolved_rows))
    existing = {
        (rel.type, rel.source_id, rel.target_id): rel.id
        for rel in (await db.execute(select(Relation))).scalars().all()
    }
    organization_ids = None
    from app.services.permission_service import effective_role_key

    is_admin = user is not None and effective_role_key(user) == "admin"
    for index, row, data, resolved in resolved_rows:
        rtype, source_id, target_id = resolved
        key = (rtype, source_id, target_id)
        existing_id = _matching_relation(existing, key)
        if existing_id is not None:
            ids.record(rm.RELATIONS, row.get(schema.SOURCE_ID_COLUMN), existing_id)
            sr.skip("already_present")
            continue
        if ledger is not None:
            where = ao.row_label(schema.SHEET_RELATIONS, index)
            source_ok = ledger.require(ao.CARD, source_id, row=where, label=data.get("source_ref"))
            target_ok = ledger.require(ao.CARD, target_id, row=where, label=data.get("target_ref"))
            if not (source_ok and target_ok):
                continue
        if not is_admin:
            if organization_ids is None:
                organization_ids = set(
                    (await db.scalars(select(Card.id).where(Card.type == "Organization"))).all()
                )
            org_ids = organization_ids & {source_id, target_id}
            if org_ids:
                from app.services.card_read_scope import require_card_readable
                from app.services.organization_chart import require_organization_admin

                if user is None:
                    raise HTTPException(403, "Not enough permissions")
                for card_id in org_ids:
                    await require_card_readable(
                        db, user, card_id, mode="module", type_key="Organization"
                    )
                require_organization_admin(user, "Organization")
        attributes = data.get("attributes") or {}
        values = dict(
            id=uuid.uuid4(),
            type=rtype,
            source_id=source_id,
            target_id=target_id,
            description=data.get("description"),
            attributes=attributes,
            lifecycle=_bundle_relation_lifecycle(data, sr),
        )
        if rtype == APPLICATION_RELATION and attributes.get(OWNERSHIP_KEY) == MASTER:
            # Keep the target's existing Master and import the incoming CRUD.
            inserted = await db.scalar(
                insert(Relation).values(**values).on_conflict_do_nothing().returning(Relation.id)
            )
            if inserted is None:
                values["attributes"] = {
                    key: value for key, value in attributes.items() if key != OWNERSHIP_KEY
                }
                db.add(Relation(**values))
                tally = rm.RewriteTally()
                tally.bump("bo_master_conflict")
                tally.note("Imported the Application link and kept the target's existing Master")
                sr.note_references(tally)
        else:
            db.add(Relation(**values))
        existing[key] = values["id"]
        ids.record(rm.RELATIONS, row.get(schema.SOURCE_ID_COLUMN), values["id"])
        sr.created += 1
    await db.flush()
