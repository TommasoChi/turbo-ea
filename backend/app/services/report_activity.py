"""Bounded report activity reads with current diagram authorization."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from hashlib import sha256
from typing import Any
from uuid import UUID
from xml.etree.ElementTree import Element

from fastapi import HTTPException
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload, undefer

from app.models.archimate_viewpoint import ArchimateViewpointObject
from app.models.diagram import Diagram
from app.models.enterprise_object import EnterpriseObject
from app.models.event import Event
from app.models.user import User
from app.services.archimate.filtered_view import classify_native_reads
from app.services.archimate.sync_access import load_snapshot_references, snapshot_readable
from app.services.archimate.sync_exchange import SyncSnapshot
from app.services.archimate.taxonomy import TAB_LAYERS
from app.services.card_read_scope import CardReadScope, event_read_filters
from app.services.document_event_scope import document_event_read_filters
from app.services.permission_service import PermissionService

NATIVE_READ_GROUP_SIZE = 32


def project_diagram_summary(value: Any) -> Any:
    """Keep operation descriptors and totals without historical diagram details."""
    if isinstance(value, list):
        return [project_diagram_summary(item) for item in value]
    if not isinstance(value, dict):
        return value
    if "diagram_id" in value or str(value.get("op", "")).endswith("_diagram"):
        descriptors = (
            "op",
            "status",
            "outcome",
            "dry_run",
            "rows",
            "total",
            "event_count",
            "applied",
            "skipped",
            "unsupported",
            "xml_sent",
            "results",
            "operations",
            "unsupported_events",
        )
        return {key: project_diagram_summary(value[key]) for key in descriptors if key in value}
    return {key: project_diagram_summary(item) for key, item in value.items()}


def project_batch_diagrams(out: dict) -> dict:
    out = {**out, "summary": project_diagram_summary(out.get("summary"))}
    tool = out.get("tool_name", "")
    if "/diagrams/" in tool:
        out["tool_name"] = tool.split("/diagrams/", 1)[0] + "/diagrams/{diagram_id}"
    return out


@dataclass
class ActivityRead:
    scope: CardReadScope
    events: list[Event] = field(default_factory=list)
    diagram_payloads: dict[UUID, dict[str, Any]] = field(default_factory=dict)

    def payload(self, event: Event) -> dict | None:
        return self.diagram_payloads.get(event.id, event.data)


def _diagram_id(event: Event) -> UUID | None:
    raw = (event.data or {}).get("id")
    if not isinstance(raw, str):
        return None
    try:
        return UUID(raw)
    except ValueError:
        return None


@dataclass(frozen=True)
class _DiagramMetadata:
    id: UUID
    name: str
    kind: str
    archimate_version: str | None
    viewpoint_key: str | None


async def _permitted_diagrams(
    db: AsyncSession, user: User, diagrams: Sequence[Diagram | _DiagramMetadata]
) -> list[Diagram | _DiagramMetadata]:
    drawio = await PermissionService.has_app_permission(db, user, "diagrams.view", fresh=True)
    native = [d for d in diagrams if d.kind == "archimate" and d.archimate_version == "3.2"]
    if not native:
        return [d for d in diagrams if d.kind == "drawio" and drawio]
    allowed_tabs = {
        tab
        for tab in TAB_LAYERS
        if await PermissionService.has_app_permission(
            db, user, f"archimatediagrams.{tab}.view", fresh=True
        )
    }
    keys = {d.viewpoint_key for d in native if d.viewpoint_key}
    layers: dict[str, set[str]] = {}
    if keys:
        rows = await db.execute(
            select(ArchimateViewpointObject.viewpoint_key, EnterpriseObject.layer)
            .join(EnterpriseObject)
            .where(
                EnterpriseObject.archimate_version == "3.2",
                ArchimateViewpointObject.viewpoint_key.in_(keys),
            )
        )
        for key, layer in rows:
            if layer:
                layers.setdefault(key, set()).add(layer)
    # Match archimate.permissions.viewpoint_tabs, including its legacy fallback.
    tabs = {
        key: {tab for tab, tab_layers in TAB_LAYERS.items() if tab_layers & value}
        for key, value in layers.items()
    }
    return [
        d
        for d in diagrams
        if (d.kind == "drawio" and drawio)
        or (d in native and allowed_tabs & (tabs.get(d.viewpoint_key or "") or set(TAB_LAYERS)))
    ]


def _diagram_payload(event: Event, diagram: Diagram | _DiagramMetadata) -> dict[str, Any]:
    data: dict[str, Any] = {"id": str(diagram.id), "name": diagram.name}
    for key in ("restored_from_version", "version_no"):
        value = (event.data or {}).get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            data[key] = value
    changed = (event.data or {}).get("xml_changed")
    if isinstance(changed, bool):
        data["xml_changed"] = changed
    return data


async def _diagram_rows(
    db: AsyncSession, ids: set[UUID], *, kind: str | None = None
) -> list[Diagram]:
    if not ids:
        return []
    query = (
        select(Diagram)
        .where(Diagram.id.in_(ids))
        .options(
            load_only(
                Diagram.id,
                Diagram.name,
                Diagram.kind,
                Diagram.archimate_version,
                Diagram.viewpoint_key,
            )
        )
    )
    if kind:
        query = query.where(Diagram.kind == kind)
    if kind == "archimate":
        query = query.options(undefer(Diagram.data))
    return list(await db.scalars(query.execution_options(populate_existing=True)))


def _reference_evidence(snapshot: SyncSnapshot) -> SyncSnapshot:
    """Keep authorization references without retaining parsed XML or appearance."""
    empty = Element("evidence")
    return replace(
        snapshot,
        root=empty,
        elements={
            key: replace(value, xml=empty, name="", card_reference=None)
            for key, value in snapshot.elements.items()
        },
        relationships={
            key: replace(value, xml=empty, name="") for key, value in snapshot.relationships.items()
        },
        views={},
        nodes={},
        connections={},
        appearance={},
    )


async def filter_diagram_events(
    db: AsyncSession,
    user: User,
    events: list[Event],
    activity: ActivityRead,
    *,
    before_native_parse: Callable[[], Awaitable[None]],
    after_native_parse: Callable[[], Awaitable[None]],
    refresh_filters: Callable[
        [AsyncSession, User, CardReadScope], Awaitable[Sequence[ColumnElement[bool]]]
    ]
    | None = None,
) -> list[Event]:
    diagram_events = [e for e in events if e.event_type.startswith("diagram.")]
    if not diagram_events:
        return events
    ids = {ident for e in diagram_events if (ident := _diagram_id(e)) is not None}
    diagrams = await _diagram_rows(db, ids)
    permitted = await _permitted_diagrams(db, user, diagrams)
    native = [d for d in permitted if d.kind == "archimate"]
    if native:
        drawio_ids = {d.id for d in diagrams if d.kind == "drawio"}
        permitted_native_ids = {d.id for d in native}
        native_ids = list(
            dict.fromkeys(
                ident
                for event in diagram_events
                if (ident := _diagram_id(event)) in permitted_native_ids
            )
        )
        evidence: dict[UUID, tuple[bytes, SyncSnapshot]] = {}
        for offset in range(0, len(native_ids), NATIVE_READ_GROUP_SIZE):
            group = await _diagram_rows(
                db, set(native_ids[offset : offset + NATIVE_READ_GROUP_SIZE]), kind="archimate"
            )
            group = [
                diagram
                for diagram in group
                if isinstance(diagram.data, dict) and isinstance(diagram.data.get("xml"), str)
            ]
            fingerprints = {
                d.id: sha256((d.data or {}).get("xml", "").encode("utf-8")).digest() for d in group
            }
            # The route owns transaction release and request reauthentication.
            await before_native_parse()
            try:
                access, _, _ = await classify_native_reads(
                    db, user, group, after_parse=after_native_parse
                )
            except HTTPException as exc:
                if exc.status_code != 409:
                    raise
                access = {}
            for ident, read in access.items():
                if read.full and read.snapshot is not None:
                    evidence[ident] = (fingerprints[ident], _reference_evidence(read.snapshot))
            for diagram in group:
                db.expire(diagram, ["data"])
            del access, group
        # No parsing or transaction release follows the final authorization pass.
        await before_native_parse()
        await after_native_parse()
        classified: list[_DiagramMetadata] = []
        for offset in range(0, len(native_ids), NATIVE_READ_GROUP_SIZE):
            keys = [
                key
                for key in native_ids[offset : offset + NATIVE_READ_GROUP_SIZE]
                if key in evidence
            ]
            if not keys:
                continue
            current = (
                await db.execute(
                    select(
                        Diagram.id,
                        Diagram.name,
                        Diagram.kind,
                        Diagram.archimate_version,
                        Diagram.viewpoint_key,
                        func.sha256(
                            func.convert_to(func.coalesce(Diagram.data["xml"].astext, ""), "UTF8")
                        ),
                    ).where(
                        Diagram.id.in_(keys),
                        Diagram.kind == "archimate",
                        Diagram.archimate_version == "3.2",
                    )
                )
            ).all()
            snapshots = [evidence[key][1] for key in keys]
            references = await load_snapshot_references(db, snapshots)
            scope = await CardReadScope.load(db, user, fresh=True)
            scope = await scope.with_candidate_grants(db, references.card_ids, mode="module")
            classified.extend(
                _DiagramMetadata(ident, name, kind, version, viewpoint)
                for ident, name, kind, version, viewpoint, digest in current
                if digest == evidence[ident][0]
                and snapshot_readable(evidence[ident][1], references, scope)
            )
        activity.scope = await CardReadScope.load(
            db, user, fresh=True, include_subtype_denials=True
        )
        filters = (
            await refresh_filters(db, user, activity.scope)
            if refresh_filters
            else (*event_read_filters(activity.scope), *await document_event_read_filters(db, user))
        )
        eligible = set(
            await db.scalars(select(Event.id).where(Event.id.in_([e.id for e in events]), *filters))
        )
        events = [e for e in events if e.id in eligible]
        drawio = await _diagram_rows(db, drawio_ids, kind="drawio")
        permitted = await _permitted_diagrams(db, user, [*drawio, *classified])
    by_id = {d.id: d for d in permitted}
    kept = []
    for event in events:
        if not event.event_type.startswith("diagram."):
            kept.append(event)
        elif (ident := _diagram_id(event)) is not None and (
            visible_diagram := by_id.get(ident)
        ) is not None:
            activity.diagram_payloads[event.id] = _diagram_payload(event, visible_diagram)
            kept.append(event)
    return kept


async def read_report_activity(
    db: AsyncSession,
    user: User,
    scope: CardReadScope,
    *,
    limit: int,
    exclude_ops: bool,
    document_filters: Sequence[ColumnElement[bool]],
    before_native_parse: Callable[[], Awaitable[None]],
    after_native_parse: Callable[[], Awaitable[None]],
) -> ActivityRead:
    activity = ActivityRead(scope)
    cursor = None
    batch_size = limit * 2
    # ponytail: bound reads to 6 * limit candidates; older activity can be omitted.
    for _ in range(3):
        if len(activity.events) >= limit:
            break
        filters = [*event_read_filters(activity.scope), *document_filters]
        if exclude_ops:
            filters.append(~Event.event_type.startswith("ops.", autoescape=True))
        if cursor is not None:
            created_at, ident = cursor
            filters.append(
                or_(
                    Event.created_at < created_at,
                    and_(Event.created_at == created_at, Event.id < ident),
                )
            )
        batch = list(
            await db.scalars(
                select(Event)
                .where(*filters)
                .options(selectinload(Event.user))
                .order_by(Event.created_at.desc(), Event.id.desc())
                .limit(batch_size)
            )
        )
        if not batch:
            break
        cursor = batch[-1].created_at, batch[-1].id
        activity.events = await filter_diagram_events(
            db,
            user,
            [*activity.events, *batch],
            activity,
            before_native_parse=before_native_parse,
            after_native_parse=after_native_parse,
        )
        document_filters = await document_event_read_filters(db, user)
        if len(batch) < batch_size:
            break
    activity.events = activity.events[:limit]
    return activity
