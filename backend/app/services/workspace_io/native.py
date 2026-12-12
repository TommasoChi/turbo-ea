"""Native diagram transfer preflight and instance-private preview revisions."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.archimate_viewpoint import ArchimateViewpoint, ArchimateViewpointObject
from app.models.diagram import Diagram
from app.models.enterprise_object import EnterpriseObject
from app.models.user import User
from app.services.archimate.sync_access import authorize_snapshot
from app.services.archimate.sync_exchange import SyncSnapshot, parse_sync_snapshot
from app.services.archimate.sync_revision import content_digest
from app.services.archimate.sync_save import native_card_ids
from app.services.workspace_io.bundle import WorkspaceBundle

NATIVE_REVISIONS_KEY = "_native_revisions_v1"
ABSENT = "absent"


def incoming_snapshot(bundle: WorkspaceBundle, row: dict) -> SyncSnapshot:
    path = row.get("data__xml__asset")
    raw = bundle.assets.get(str(path)) if path else None
    if raw is None:
        raise ValueError("Diagrams: native XML asset is missing")
    return parse_sync_snapshot(raw.decode("utf-8"))


async def configuration_errors(db: AsyncSession, bundle: WorkspaceBundle) -> list[str]:
    viewpoints = {v.key: v for v in await db.scalars(select(ArchimateViewpoint))}
    objects = {o.key: o for o in await db.scalars(select(EnterpriseObject))}
    memberships = set(
        (
            await db.execute(
                select(
                    ArchimateViewpointObject.viewpoint_key,
                    ArchimateViewpointObject.enterprise_object_key,
                )
            )
        ).all()
    )
    errors = []
    for row in bundle.rows("Diagrams"):
        if row.get("kind") != "archimate":
            continue
        key = row.get("viewpoint_key")
        viewpoint = viewpoints.get(key) if isinstance(key, str) else None
        if key and (viewpoint is None or viewpoint.is_hidden):
            errors.append(
                f"Diagrams: destination viewpoint configuration {key!r} is missing or incompatible"
            )
            continue
        try:
            snapshot = incoming_snapshot(bundle, row)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        for element_type in sorted({element.type for element in snapshot.elements.values()}):
            obj = objects.get(element_type)
            if obj is None or obj.is_hidden or not obj.is_standard:
                errors.append(
                    f"Diagrams: destination Enterprise Object configuration {element_type!r} "
                    "is missing or incompatible"
                )
            elif key and (key, element_type) not in memberships:
                errors.append(
                    f"Diagrams: destination viewpoint {key!r} does not permit "
                    f"Enterprise Object {element_type!r}"
                )
    return errors


async def destination_revisions(
    db: AsyncSession, bundle: WorkspaceBundle, user: User, *, lock: bool = False
) -> dict[str, str]:
    rows = {UUID(str(row["id"])): row for row in bundle.rows("Diagrams")}
    if not rows:
        return {}
    query = select(Diagram).where(Diagram.id.in_(rows)).order_by(Diagram.id)
    if lock:
        query = query.with_for_update()
    current = {d.id: d for d in await db.scalars(query.execution_options(populate_existing=True))}
    revisions = {}
    for identifier, row in rows.items():
        diagram = current.get(identifier)
        if row.get("kind") != "archimate" and (diagram is None or diagram.kind != "archimate"):
            continue
        if diagram is None:
            revisions[str(identifier)] = ABSENT
            continue
        if diagram.kind == "archimate":
            snapshot = parse_sync_snapshot((diagram.data or {}).get("xml", ""))
            await authorize_snapshot(db, user, snapshot)
        revisions[str(identifier)] = content_digest(diagram, await native_card_ids(db, identifier))
    return revisions


def check_preview(current: dict[str, str], expected: dict[str, str] | None) -> None:
    if (current or expected) and current != expected:
        raise ValueError("Native destination changed or preview is missing; run a new preview")


def public_diff(value: dict | None) -> dict | None:
    return {key: item for key, item in (value or {}).items() if key != NATIVE_REVISIONS_KEY} or None
