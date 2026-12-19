"""Current inventory visibility of historical Draw.io canvases."""

from collections.abc import Awaitable, Callable
from uuid import UUID
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.models.diagram import Diagram
from app.models.diagram_version import DiagramVersion
from app.models.user import User
from app.services import diagram_versions as versions
from app.services.card_read_scope import CardReadScope
from app.services.permission_service import PermissionService


def revision_card_refs(data: dict) -> set[UUID]:
    refs = list(data.get("card_refs") or []) if isinstance(data.get("card_refs"), list) else []
    xml = data.get("xml")
    if xml not in (None, ""):
        try:
            root = fromstring(xml, forbid_dtd=True)
        except (DefusedXmlException, ParseError, ValueError, TypeError) as exc:
            raise ValueError("Uninspectable revision") from exc
        for cell in root.iter():
            if cell.tag.rsplit("}", 1)[-1] == "diagram" and (
                (cell.text or "").strip() or any((child.tail or "").strip() for child in cell)
            ):
                raise ValueError("Uninspectable revision")
            if (reference := cell.get("cardId")) is not None:
                refs.append(reference)
    ids = set()
    for value in refs:
        if isinstance(value, str):
            try:
                ids.add(UUID(value))
            except ValueError:
                pass
    return ids


async def accessible_version(
    db: AsyncSession,
    user: User,
    diagram_id: UUID,
    version_id: UUID,
    *,
    for_write: bool,
    release: Callable[[], Awaitable[None]],
    reauthenticate: Callable[[], Awaitable[User]],
) -> tuple[Diagram, DiagramVersion, User]:
    scope = await CardReadScope.load(db, user, fresh=True, include_subtype_denials=True)
    unrestricted = scope.is_unrestricted(mode="module")
    diagram = await versions.get_drawio(db, diagram_id, for_write=for_write and unrestricted)
    if diagram is None:
        raise HTTPException(404, "Diagram not found")
    if for_write and unrestricted:
        user = await reauthenticate()
        if not await PermissionService.has_app_permission(db, user, "diagrams.manage", fresh=True):
            raise HTTPException(403, "Insufficient permissions")
        scope = await CardReadScope.load(db, user, fresh=True, include_subtype_denials=True)
        unrestricted = scope.is_unrestricted(mode="module")
    revision = await versions.get_version(db, diagram_id, version_id)
    if revision is None:
        raise HTTPException(404, "Version not found")
    if not unrestricted:
        data = dict(revision.data)
        await release()
        try:
            refs = await run_in_threadpool(revision_card_refs, data)
        except ValueError as exc:
            raise HTTPException(404, "Version not found") from exc
        user = await reauthenticate()
        diagram = await versions.get_drawio(db, diagram_id, for_write=for_write)
        if for_write:
            user = await reauthenticate()
        if not await PermissionService.has_app_permission(db, user, "diagrams.manage", fresh=True):
            raise HTTPException(403, "Insufficient permissions")
        scope = await CardReadScope.load(db, user, fresh=True, include_subtype_denials=True)
        revision = await versions.get_version(db, diagram_id, version_id)
        if diagram is None or revision is None or revision.data != data:
            raise HTTPException(404, "Version not found")
        if await scope.hidden_card_ids(db, refs, mode="module"):
            raise HTTPException(404, "Version not found")
    return diagram, revision, user
