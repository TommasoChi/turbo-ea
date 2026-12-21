"""Native diagram transfer preflight and instance-private preview revisions."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from typing import TYPE_CHECKING, Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.archimate_viewpoint import ArchimateViewpoint, ArchimateViewpointObject
from app.models.diagram import Diagram, diagram_cards
from app.models.enterprise_object import EnterpriseObject
from app.models.user import User
from app.services.archimate.sync_access import load_snapshot_references, snapshot_readable
from app.services.archimate.sync_exchange import (
    SyncSnapshot,
    check_rewrite_depth,
    parse_sync_snapshot,
)
from app.services.archimate.sync_revision import content_digest
from app.services.bo_relationship_constants import BO_RELATIONSHIP_DIAGRAM_ID, BO_RELATIONSHIP_KIND
from app.services.card_read_scope import CardReadScope
from app.services.workspace_io.bundle import WorkspaceBundle

if TYPE_CHECKING:
    from app.services.workspace_io.entities import EntitySection
    from app.services.workspace_io.remap import RemapContext

NATIVE_REVISIONS_KEY = "_native_revisions_v1"
ABSENT = "absent"


def transfer_version(row: dict) -> str | None:
    value = row.get("archimate_version")
    if row.get("kind") == "archimate":
        if value is None or value == "" or value == "3.2":
            return "3.2"
    elif value is None or value == "":
        return None
    raise ValueError("Diagrams: archimate_version is invalid or unavailable")


def _native_metadata(row: dict) -> dict:
    raw = row.get("data__meta")
    data = json.loads(raw) if isinstance(raw, str) and raw else {}
    if not isinstance(data, dict):
        raise ValueError("Diagrams: native metadata must be an object")
    if "archimate_version" in data:
        raise ValueError("Diagrams: archimate_version is not allowed in native metadata")
    return data


def destination_conflicts(
    bundle: WorkspaceBundle, current: dict[UUID, Diagram], *, invalid_ids: set[UUID]
) -> set[UUID]:
    incoming = {
        UUID(str(row["id"])): row
        for row in bundle.rows("Diagrams")
        if UUID(str(row["id"])) not in invalid_ids
    }
    conflicts = set()
    for identifier, row in incoming.items():
        diagram = current.get(identifier)
        if diagram is None:
            continue
        if (row.get("kind") == "archimate") != (diagram.kind == "archimate"):
            conflicts.add(identifier)
        elif diagram.kind == "archimate" and diagram.archimate_version != transfer_version(row):
            conflicts.add(identifier)
    return conflicts


def incoming_snapshot(bundle: WorkspaceBundle, row: dict) -> SyncSnapshot:
    path = row.get("data__xml__asset")
    raw = bundle.assets.get(str(path)) if path else None
    if raw is None:
        raise ValueError("Diagrams: native XML asset is missing")
    snapshot = parse_sync_snapshot(raw.decode("utf-8"))
    try:
        check_rewrite_depth(snapshot.root)
    except ValueError as exc:
        raise ValueError(f"Diagrams: {exc}") from exc
    return snapshot


async def configuration_errors(
    db: AsyncSession, bundle: WorkspaceBundle
) -> tuple[list[str], set[UUID]]:
    viewpoints = {
        v.key: v
        for v in await db.scalars(
            select(ArchimateViewpoint).where(ArchimateViewpoint.archimate_version == "3.2")
        )
    }
    objects = {
        o.key: o
        for o in await db.scalars(
            select(EnterpriseObject).where(EnterpriseObject.archimate_version == "3.2")
        )
    }
    memberships = set(
        (
            await db.execute(
                select(
                    ArchimateViewpointObject.viewpoint_key,
                    ArchimateViewpointObject.enterprise_object_key,
                ).where(ArchimateViewpointObject.archimate_version == "3.2")
            )
        ).all()
    )
    errors = (
        ["Diagrams: reserved BO diagram id"]
        if BO_RELATIONSHIP_DIAGRAM_ID in native_ids(bundle)
        else []
    )
    invalid_ids = {BO_RELATIONSHIP_DIAGRAM_ID} if errors else set()
    for row in bundle.rows("Diagrams"):
        identifier = UUID(str(row["id"]))
        try:
            transfer_version(row)
            if row.get("kind") == "archimate":
                _native_metadata(row)
        except ValueError as exc:
            errors.append(str(exc))
            invalid_ids.add(identifier)
            continue
        if row.get("kind") != "archimate":
            continue
        key = row.get("viewpoint_key")
        viewpoint = viewpoints.get(key) if isinstance(key, str) else None
        if key and (viewpoint is None or viewpoint.is_hidden):
            errors.append(
                f"Diagrams: destination viewpoint configuration {key!r} is missing or incompatible"
            )
            invalid_ids.add(identifier)
            continue
        try:
            snapshot = incoming_snapshot(bundle, row)
        except ValueError as exc:
            errors.append(str(exc))
            invalid_ids.add(identifier)
            continue
        for element_type in sorted({element.type for element in snapshot.elements.values()}):
            obj = objects.get(element_type)
            if obj is None or obj.is_hidden or not obj.is_standard:
                invalid_ids.add(identifier)
                errors.append(
                    f"Diagrams: destination Enterprise Object configuration {element_type!r} "
                    "is missing or incompatible"
                )
            elif key and (key, element_type) not in memberships:
                invalid_ids.add(identifier)
                errors.append(
                    f"Diagrams: destination viewpoint {key!r} does not permit "
                    f"Enterprise Object {element_type!r}"
                )
    return errors, invalid_ids


def native_ids(bundle: WorkspaceBundle) -> set[UUID]:
    return {
        UUID(str(row["id"])) for row in bundle.rows("Diagrams") if row.get("kind") == "archimate"
    }


def duplicate_native_ids(bundle: WorkspaceBundle) -> set[UUID]:
    counts = Counter(UUID(str(row["id"])) for row in bundle.rows("Diagrams"))
    return {identifier for identifier in native_ids(bundle) if counts[identifier] > 1}


def _local_dependency_errors(
    bundle: WorkspaceBundle, current: dict[UUID, Diagram], *, ignored_ids: set[UUID]
) -> list[str]:
    incoming = {UUID(str(row["id"])): row for row in bundle.rows("Diagrams")}
    errors = []
    for identifier, diagram in current.items():
        if identifier in ignored_ids:
            continue
        row = incoming.get(diagram.id)
        if diagram.kind == "archimate" and (row is None or row.get("kind") != "archimate"):
            errors.append("Diagrams: a native association requires its verified Diagrams row")
        elif (
            row is not None
            and row.get("kind") == "archimate"
            and diagram.viewpoint_key
            and not row.get("viewpoint_key")
        ):
            errors.append(
                f"Diagrams: destination viewpoint configuration {diagram.viewpoint_key!r} "
                "cannot be removed"
            )
    return errors


async def destination_rows(
    db: AsyncSession, bundle: WorkspaceBundle, user: User, *, lock: bool = False
) -> dict[UUID, Diagram]:
    rows = {UUID(str(row["id"])): row for row in bundle.rows("Diagrams")}
    for row in bundle.rows("DiagramCards"):
        if row.get("diagram_id"):
            rows.setdefault(UUID(str(row["diagram_id"])), {})
    if not rows:
        return {}
    query = select(Diagram).where(Diagram.id.in_(rows)).order_by(Diagram.id)
    if lock:
        query = query.with_for_update()
    current = {d.id: d for d in await db.scalars(query.execution_options(populate_existing=True))}
    await _authorize_destinations(db, user, list(current.values()))
    return current


async def destination_revisions(
    db: AsyncSession,
    bundle: WorkspaceBundle,
    user: User,
    *,
    lock: bool = False,
    current: dict[UUID, Diagram] | None = None,
) -> dict[str, str]:
    rows = {UUID(str(row["id"])): row for row in bundle.rows("Diagrams")}
    for row in bundle.rows("DiagramCards"):
        if row.get("diagram_id"):
            rows.setdefault(UUID(str(row["diagram_id"])), {})
    if not rows:
        return {}
    if current is None:
        current = await destination_rows(db, bundle, user, lock=lock)
    cards: dict[UUID, set[UUID]] = defaultdict(set)
    for diagram_id, card_id in await db.execute(
        select(diagram_cards).where(diagram_cards.c.diagram_id.in_(current))
    ):
        cards[diagram_id].add(card_id)
    revisions = {}
    for identifier, row in rows.items():
        diagram = current.get(identifier)
        if row.get("kind") != "archimate" and (diagram is None or diagram.kind != "archimate"):
            continue
        if diagram is None:
            revisions[str(identifier)] = ABSENT
            continue
        revisions[str(identifier)] = content_digest(diagram, cards[identifier])
    return revisions


async def association_diagram_ids(
    db: AsyncSession, bundle: WorkspaceBundle, *, lock: bool
) -> set[UUID]:
    requested = {
        UUID(str(row["diagram_id"])) for row in bundle.rows("DiagramCards") if row.get("diagram_id")
    }
    query = (
        select(Diagram.id, Diagram.kind)
        .where(Diagram.id.in_(requested), Diagram.kind != BO_RELATIONSHIP_KIND)
        .order_by(Diagram.id)
    )
    if lock:
        query = query.with_for_update()
    rows = (await db.execute(query)).all()
    if {identifier for identifier, kind in rows if kind == "archimate"} - native_ids(bundle):
        raise ValueError("Native destination appeared after preview; run a new preview")
    return {identifier for identifier, _kind in rows}


async def _authorize_destinations(db: AsyncSession, user: User, diagrams: list[Diagram]) -> None:
    snapshots = [
        parse_sync_snapshot((d.data or {}).get("xml", ""))
        for d in diagrams
        if d.kind == "archimate"
    ]
    if not snapshots:
        return
    references = await load_snapshot_references(db, snapshots)
    scope = await CardReadScope.load(db, user, fresh=True)
    scope = await scope.with_candidate_grants(db, references.card_ids, mode="module")
    if any(not snapshot_readable(snapshot, references, scope) for snapshot in snapshots):
        raise HTTPException(404, "Diagram not found")


async def apply_native_diagrams(
    db: AsyncSession,
    section: EntitySection,
    bundle: WorkspaceBundle,
    sr: Any,
    email_to_id: dict[str, Any],
    remap: RemapContext | None,
    revisions: dict[str, str] | None,
    *,
    dry_run: bool,
) -> None:
    from app.services.workspace_io.remap import rewrite_native_diagram

    if section.sheet != "Diagrams":
        return
    rows = [row for row in bundle.rows("Diagrams") if row.get("kind") == "archimate"]
    if not rows:
        return
    if remap is None:
        raise ValueError("Native import requires inventory remapping")
    identifiers = [UUID(str(row["id"])) for row in rows]
    current = {
        d.id: d
        for d in await db.scalars(
            select(Diagram)
            .where(Diagram.id.in_(identifiers))
            .execution_options(populate_existing=True)
        )
    }
    for row in rows:
        values = _native_values(section, bundle, row, email_to_id)
        sr.note_references(rewrite_native_diagram(values, remap))
        _apply_native_row(
            db,
            current.get(values["id"]),
            values,
            section.value_columns(),
            sr,
            revisions,
            dry_run=dry_run,
        )
    if not dry_run:
        await _flush_native_diagrams(db)


async def _flush_native_diagrams(db: AsyncSession) -> None:
    try:
        await db.flush()
    except IntegrityError as exc:
        constraint = getattr(getattr(exc.orig, "__cause__", None), "constraint_name", None)
        if constraint == "diagrams_pkey":
            raise ValueError(
                "Native destination conflicts with preview; run a new preview"
            ) from None
        if constraint and constraint.endswith("_fkey"):
            raise ValueError("Native diagram import has an invalid reference") from None
        raise ValueError("Native diagram import has invalid data") from None


def _native_values(
    section: EntitySection, bundle: WorkspaceBundle, row: dict, emails: dict
) -> dict:
    from app.services.workspace_io.entities import import_value

    values = {
        col: import_value(Diagram, col, row.get(col), section.empty_text_columns())
        for col in section.value_columns()
    }
    email = row.get("created_by__email")
    values["created_by"] = emails.get(str(email).lower()) if email else None
    values["archimate_version"] = transfer_version(row)
    data = _native_metadata(row)
    xml = bundle.assets.get(str(row.get("data__xml__asset")))
    if xml is None:
        raise ValueError("Diagrams: native XML asset is missing")
    values["data"] = {**data, "xml": xml.decode("utf-8")}
    return values


def _apply_native_row(
    db: AsyncSession,
    current: Diagram | None,
    values: dict,
    columns: list[str],
    sr: Any,
    revisions: dict[str, str] | None,
    *,
    dry_run: bool,
) -> None:
    if current is None:
        if not dry_run:
            db.add(Diagram(**values))
        sr.created += 1
        return
    if revisions is None or revisions.get(str(current.id)) in (None, ABSENT):
        raise ValueError("Native destination appeared after preview; run a new preview")
    changes = {
        col: values[col]
        for col in (*columns, "data")
        if col in values and getattr(current, col) != values[col]
    }
    if not changes:
        sr.skip("identical")
        return
    if not dry_run:
        for col, value in changes.items():
            setattr(current, col, value)
    sr.updated += 1


def check_preview(current: dict[str, str], expected: dict[str, str] | None) -> None:
    if (current or expected) and current != expected:
        raise ValueError("Native destination changed or preview is missing; run a new preview")


def public_diff(value: dict | None) -> dict | None:
    return {key: item for key, item in (value or {}).items() if key != NATIVE_REVISIONS_KEY} or None
