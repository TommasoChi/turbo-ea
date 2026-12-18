"""Exact-tier mapping resolution and atomic administrator preferences."""

from collections.abc import Sequence
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card_type import CardType
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from app.models.user import User
from app.schemas.archimate_ldv import LdvCandidate, LdvDefaultUpdate, LdvResolution, LdvScope
from app.schemas.metamodel_type import ArchimateShapeChoice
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
    rows = await _mapping_rows(db)
    return _scopes_from_rows(rows, include_ineligible_default=include_ineligible_default)


async def _mapping_rows(
    db: AsyncSession, scope: LdvDefaultUpdate | None = None
) -> Sequence[tuple[EnterpriseObjectCardMapping, EnterpriseObject]]:
    statement = (
        select(EnterpriseObjectCardMapping, EnterpriseObject)
        .where(EnterpriseObjectCardMapping.archimate_version == "3.2")
        .join(EnterpriseObject)
    )
    if scope is not None:
        statement = statement.where(
            EnterpriseObjectCardMapping.card_type_key == scope.card_type_key,
            EnterpriseObjectCardMapping.card_subtype_key == scope.card_subtype_key,
        ).with_for_update(of=EnterpriseObjectCardMapping)
    rows = await db.execute(statement.execution_options(populate_existing=True))
    return [(mapping, obj) for mapping, obj in rows]


def _scopes_from_rows(
    rows: Sequence[tuple[EnterpriseObjectCardMapping, EnterpriseObject]],
    *,
    include_ineligible_default: bool,
) -> list[LdvScope]:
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


async def replace_ldv_default(
    db: AsyncSession, actor: User, body: LdvDefaultUpdate
) -> tuple[LdvScope, dict | None]:
    card_type = await db.scalar(
        select(CardType)
        .where(CardType.key == body.card_type_key)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    if card_type is None:
        raise HTTPException(422, "Unknown card type")
    rows = await _mapping_rows(db, body)
    scopes = _scopes_from_rows(rows, include_ineligible_default=True)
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
    if body.mapping_id is not None:
        obj = await db.scalar(
            select(EnterpriseObject)
            .where(EnterpriseObject.archimate_version == "3.2")
            .join(EnterpriseObjectCardMapping)
            .where(EnterpriseObjectCardMapping.id == body.mapping_id)
            .with_for_update(of=EnterpriseObject, key_share=True)
            .execution_options(populate_existing=True)
        )
        if obj is not None and (
            obj.is_hidden
            or obj.is_locked
            or obj.key not in ALL_ELEMENT_TYPES
            or obj.key in CONNECTOR_TYPES
        ):
            raise HTTPException(422, "Choose an eligible mapping in this scope")
    selected = str(body.mapping_id) if body.mapping_id else None
    if selected is not None and not any(c.mapping_id == selected for c in scope.candidates):
        raise HTTPException(422, "Choose an eligible mapping in this scope")
    mappings = {str(mapping.id): mapping for mapping, _ in rows}
    audit = None
    if selected != expected:
        if expected:
            mappings[expected].is_ldv_default = False
            await db.flush()
        if selected:
            mappings[selected].is_ldv_default = True
        labels = {str(mapping.id): obj.name for mapping, obj in rows}
        subtype_label = next(
            (
                s.get("label") or s["key"]
                for s in card_type.subtypes or []
                if s.get("key") == body.card_subtype_key
            ),
            body.card_subtype_key,
        )
        audit = dict(
            action="admin.metamodel.enterprise_object.ldv_default_changed",
            category="admin",
            actor=actor,
            target=("card_type", card_type.key, card_type.label),
            changes={
                "dependency_view_default": {
                    "old": labels.get(expected or ""),
                    "new": labels.get(selected or ""),
                }
            },
            context={"subtype": subtype_label} if subtype_label else None,
        )
        await db.flush()
    scope.default_mapping_id = selected
    return scope, audit


async def check_shape_default(
    db: AsyncSession, card_type: CardType, choice: ArchimateShapeChoice
) -> tuple[LdvDefaultUpdate, LdvScope]:
    body = LdvDefaultUpdate(
        card_type_key=card_type.key,
        card_subtype_key=choice.subtype_key,
        mapping_id=None,
        expected_mapping_id=choice.expected_default_mapping_id,
    )
    rows = await _mapping_rows(db, body)
    scopes = _scopes_from_rows(rows, include_ineligible_default=True)
    scope = (
        scopes[0]
        if scopes
        else LdvScope(
            card_type_key=card_type.key,
            card_subtype_key=choice.subtype_key,
            candidates=[],
            default_mapping_id=None,
        )
    )
    expected = (
        str(choice.expected_default_mapping_id) if choice.expected_default_mapping_id else None
    )
    if scope.default_mapping_id != expected:
        raise HTTPException(409, scope.model_dump())
    return body, scope


async def apply_type_shape_choice(
    db: AsyncSession, actor: User, card_type: CardType, choice: ArchimateShapeChoice
) -> list[dict]:
    """Apply one exact-tier choice in the caller's transaction; never commit."""
    await db.flush()
    if choice.subtype_key is not None and not any(
        s.get("key") == choice.subtype_key for s in card_type.subtypes or []
    ):
        raise HTTPException(422, "Unknown card subtype")
    body, scope = await check_shape_default(db, card_type, choice)
    audits = []
    if choice.element_key is not None:
        obj = await db.scalar(
            select(EnterpriseObject)
            .where(EnterpriseObject.archimate_version == "3.2")
            .where(EnterpriseObject.key == choice.element_key)
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )
        if (
            obj is None
            or obj.is_hidden
            or obj.is_locked
            or obj.key not in ALL_ELEMENT_TYPES
            or obj.key in CONNECTOR_TYPES
        ):
            raise HTTPException(422, "Choose an eligible ArchiMate shape")
        inserted_id = await db.scalar(
            insert(EnterpriseObjectCardMapping)
            .values(
                archimate_version="3.2",
                enterprise_object_key=obj.key,
                card_type_key=card_type.key,
                card_subtype_key=choice.subtype_key,
            )
            .on_conflict_do_nothing(constraint="uq_enterprise_object_card_mappings_eo_type_subtype")
            .returning(EnterpriseObjectCardMapping.id)
        )
        mapping_id = inserted_id or await db.scalar(
            select(EnterpriseObjectCardMapping.id)
            .where(EnterpriseObjectCardMapping.archimate_version == "3.2")
            .where(
                EnterpriseObjectCardMapping.enterprise_object_key == obj.key,
                EnterpriseObjectCardMapping.card_type_key == card_type.key,
                EnterpriseObjectCardMapping.card_subtype_key == choice.subtype_key,
            )
        )
        if mapping_id is None:
            raise HTTPException(409, scope.model_dump())
        body.mapping_id = UUID(str(mapping_id))
        if inserted_id is not None:
            subtype_label = next(
                (
                    s.get("label") or s["key"]
                    for s in card_type.subtypes or []
                    if s.get("key") == choice.subtype_key
                ),
                None,
            )
            audits.append(
                dict(
                    action="admin.metamodel.enterprise_object.card_mapping_added",
                    category="admin",
                    actor=actor,
                    target=("enterprise_object", obj.key, obj.name),
                    context={"card_type": card_type.label, "subtype": subtype_label},
                )
            )
    _, audit = await replace_ldv_default(db, actor, body)
    if audit:
        audits.append(audit)
    return audits
