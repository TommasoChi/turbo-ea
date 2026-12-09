"""Exact-tier mapping resolution and atomic administrator preferences."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card_type import CardType
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from app.models.user import User
from app.schemas.archimate_ldv import LdvCandidate, LdvDefaultUpdate, LdvResolution, LdvScope
from app.services import audit_log
from app.services.archimate.taxonomy import ALL_ELEMENT_TYPES, CONNECTOR_TYPES


def resolve_ldv_shape(
    type_key: str, subtype_key: str | None, scopes: list[LdvScope]
) -> LdvResolution:
    matching = [s for s in scopes if s.card_type_key == type_key]
    scope = next((s for s in matching if s.card_subtype_key == subtype_key), None)
    if scope is None:
        scope = next((s for s in matching if s.card_subtype_key is None), None)
    if scope is None:
        return LdvResolution(candidates=[], element_type=None, reason="unmapped")
    candidates = sorted(scope.candidates, key=lambda c: c.mapping_id)
    chosen = next((c for c in candidates if c.mapping_id == scope.default_mapping_id), None)
    if len(candidates) == 1:
        chosen = candidates[0]
    return LdvResolution(
        candidates=candidates,
        element_type=chosen.element_type if chosen else None,
        reason=None if chosen else "ambiguous" if candidates else "no_eligible_shape",
    )


async def load_ldv_scopes(
    db: AsyncSession, *, include_ineligible_default: bool = False
) -> list[LdvScope]:
    rows = (
        await db.execute(
            select(EnterpriseObjectCardMapping, EnterpriseObject)
            .join(
                EnterpriseObject,
                EnterpriseObject.key == EnterpriseObjectCardMapping.enterprise_object_key,
            )
            .execution_options(populate_existing=True)
        )
    ).all()
    scopes: dict[tuple[str, str | None], LdvScope] = {}
    for mapping, obj in rows:
        key = (mapping.card_type_key, mapping.card_subtype_key)
        scope = scopes.setdefault(
            key,
            LdvScope(
                card_type_key=key[0],
                card_subtype_key=key[1],
                candidates=[],
                default_mapping_id=None,
            ),
        )
        eligible = (
            not obj.is_hidden and obj.key in ALL_ELEMENT_TYPES and obj.key not in CONNECTOR_TYPES
        )
        if eligible:
            scope.candidates.append(LdvCandidate(mapping_id=str(mapping.id), element_type=obj.key))
        if mapping.is_ldv_default and (eligible or include_ineligible_default):
            scope.default_mapping_id = str(mapping.id)
    for scope in scopes.values():
        scope.candidates.sort(key=lambda c: c.mapping_id)
    return sorted(scopes.values(), key=lambda s: (s.card_type_key, s.card_subtype_key or ""))


async def replace_ldv_default(db: AsyncSession, actor: User, body: LdvDefaultUpdate) -> LdvScope:
    card_type = await db.scalar(
        select(CardType).where(CardType.key == body.card_type_key).with_for_update()
    )
    if card_type is None:
        raise HTTPException(422, "Unknown card type")
    scopes = await load_ldv_scopes(db, include_ineligible_default=True)
    scope = next(
        (
            s
            for s in scopes
            if s.card_type_key == body.card_type_key and s.card_subtype_key == body.card_subtype_key
        ),
        LdvScope(
            card_type_key=body.card_type_key,
            card_subtype_key=body.card_subtype_key,
            candidates=[],
            default_mapping_id=None,
        ),
    )
    expected = str(body.expected_mapping_id) if body.expected_mapping_id else None
    if scope.default_mapping_id != expected:
        raise HTTPException(409, scope.model_dump())
    selected = str(body.mapping_id) if body.mapping_id else None
    if selected is not None and not any(c.mapping_id == selected for c in scope.candidates):
        raise HTTPException(422, "Choose an eligible mapping in this scope")
    if selected != expected:
        if expected:
            old = await db.get(EnterpriseObjectCardMapping, UUID(expected))
            if old:
                old.is_ldv_default = False
                await db.flush()
        if body.mapping_id:
            new = await db.get(EnterpriseObjectCardMapping, body.mapping_id)
            if new:
                new.is_ldv_default = True
        labels = {c.mapping_id: c.element_type for c in scope.candidates}
        await audit_log.record(
            db,
            action="admin.metamodel.enterprise_object.ldv_default_changed",
            category="admin",
            actor=actor,
            target=("card_type", card_type.key, card_type.label),
            changes={
                "Dependency view default": {
                    "old": labels.get(expected or "", "None"),
                    "new": labels.get(selected or "", "None"),
                }
            },
        )
        await db.flush()
    scope.default_mapping_id = selected
    return scope
