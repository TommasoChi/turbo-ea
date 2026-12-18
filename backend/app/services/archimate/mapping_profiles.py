"""Metamodel mapping drafts. The caller locks the parent and owns the transaction."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.archimate_relation_mapping import ArchimateRelationMapping
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from app.models.relation_type import RelationType
from app.schemas.metamodel_type import ArchimateShapeChoice, DrawioRelation, NativeRelation
from app.services.archimate import drawio4

Elements = dict[tuple[str, str | None], str]


def _parent_values(values: dict) -> dict:
    # A subtype's override has its own precondition, independent of the list.
    if isinstance(values.get("subtypes"), list):
        values = {
            **values,
            "subtypes": [
                {k: v for k, v in sub.items() if k != "archimate_element"}
                if isinstance(sub, dict)
                else sub
                for sub in values["subtypes"]
            ],
        }
    return values


def _guarded(body: dict) -> bool:
    # Old clients echo unchanged fields. Integrated edits must still detect a
    # concurrent change that happens to match the newly submitted value.
    return "expected_fields" in body or "expected_mappings" in body


def _check_originals(body: dict, parent: dict, originals: dict) -> None:
    if len(originals) < 2 and not _guarded(body):
        return
    expected = body.get("expected_mappings", {})
    fields = body.get("expected_fields", {})
    if expected is None or fields is None or expected.keys() != originals.keys():
        raise HTTPException(422, "Provide original values for each edited mapping profile")
    _check_fields(body, parent, fields)
    _check_scopes(expected, originals)


def _check_fields(body: dict, parent: dict, fields: dict) -> None:
    edited = {key for key in body if key in parent and not key.startswith("archimate_")}
    if fields.keys() != edited:
        raise HTTPException(422, "expected_fields must match the edited parent fields")
    current = _parent_values(parent)
    for field, value in _parent_values(fields).items():
        if type(current[field]) is not type(value) or current[field] != value:
            raise HTTPException(409, f"field_changed: {field}")


def _check_scopes(expected: dict, originals: dict) -> None:
    for version, scopes in originals.items():
        profile = expected[version]
        if profile.keys() != scopes.keys():
            raise HTTPException(422, f"{version}: provide the exact edited mapping scopes")
        for key, original in scopes.items():
            if profile[key].keys() != original.keys():
                raise HTTPException(422, f"{version} {key}: incomplete mapping expectation")
            if profile[key] != original:
                raise HTTPException(409, f"mapping_changed: {version} {key}")


def _scope(subtype: str | None) -> str:
    return "type" if subtype is None else f"subtype:{subtype}"


def _element_edits(body: dict) -> dict[str | None, str | None]:
    edits: dict[str | None, str | None] = {}
    if "archimate_element" in body:
        edits[None] = body["archimate_element"]
    seen: set[str] = set()
    for entry in body.get("subtypes") or []:
        key = entry.get("key")
        if not isinstance(key, str) or not key or len(key) > 100 or key in seen:
            raise HTTPException(422, "Provide a unique stable key for each subtype")
        seen.add(key)
        if "archimate_element" in entry:
            edits[key] = entry.pop("archimate_element")
    return edits


async def prepare_elements(
    db: AsyncSession,
    body: dict,
    parent: dict | None = None,
    shape: ArchimateShapeChoice | None = None,
    elements: Elements | None = None,
) -> dict[str | None, str | None]:
    edits = _element_edits(body)
    current = {
        sub["key"]: sub
        for sub in (parent or {}).get("subtypes", [])
        if isinstance(sub, dict) and isinstance(sub.get("key"), str)
    }
    # A preference can outlive the subtype's entry in the current form.
    previous = {
        sub: value
        for (key, sub), value in (elements or {}).items()
        if parent and key == parent["key"]
    }
    changes = {k: v for k, v in edits.items() if previous.get(k) != v}
    if parent is not None:
        originals = {}
        if shape:
            original = (
                str(shape.expected_default_mapping_id)
                if shape.expected_default_mapping_id
                else None
            )
            originals["3.2"] = {_scope(shape.subtype_key): {"default_mapping_id": original}}
        if edits and (changes or _guarded(body)):
            originals["4.0"] = {_scope(k): {"archimate_element": previous.get(k)} for k in edits}
        _check_originals(body, parent, originals)
    for subtype, value in changes.items():
        if subtype is not None and current.get(subtype, {}).get("ext"):
            raise HTTPException(403, f"4.0 {_scope(subtype)}: extension-owned subtype")
        try:
            drawio4.validate_element(value, where=f"4.0 {_scope(subtype)} archimate_element")
        except drawio4.ArchimateMappingError as exc:
            raise HTTPException(400, str(exc)) from exc
    selected = {v for v in changes.values() if v}
    if selected:
        available = set(
            await db.scalars(
                select(EnterpriseObject.key).where(
                    EnterpriseObject.archimate_version == "4.0",
                    EnterpriseObject.key.in_(selected),
                    EnterpriseObject.is_hidden.is_(False),
                    EnterpriseObject.is_locked.is_(False),
                )
            )
        )
        if available != selected:
            raise HTTPException(422, "4.0 archimate_element: unavailable catalogue element")
    return changes


async def save_elements(db: AsyncSession, key: str, changes: dict[str | None, str | None]) -> None:
    # Retain associations, including any alternatives imported at this scope.
    model = EnterpriseObjectCardMapping
    for subtype, value in changes.items():
        await db.execute(
            update(model)
            .where(
                model.archimate_version == "4.0",
                model.card_type_key == key,
                model.card_subtype_key == subtype,
                model.is_ldv_default.is_(True),
            )
            .values(is_ldv_default=False)
        )
        if value is not None:
            await db.execute(
                insert(model)
                .values(
                    archimate_version="4.0",
                    card_type_key=key,
                    card_subtype_key=subtype,
                    enterprise_object_key=value,
                    is_ldv_default=True,
                )
                .on_conflict_do_update(
                    constraint="uq_enterprise_object_card_mappings_eo_type_subtype",
                    set_={"is_ldv_default": True},
                )
            )


async def relation_rows(
    db: AsyncSession, relation_id: UUID | None = None
) -> dict[UUID, ArchimateRelationMapping]:
    q = select(ArchimateRelationMapping).where(ArchimateRelationMapping.archimate_version == "4.0")
    if relation_id is not None:
        q = q.where(ArchimateRelationMapping.relation_type_id == relation_id)
    rows = await db.scalars(q.execution_options(populate_existing=True))
    return {row.relation_type_id: row for row in rows}


async def relation_row(db: AsyncSession, relation_id: UUID) -> ArchimateRelationMapping | None:
    return (await relation_rows(db, relation_id)).get(relation_id)


def relation_values(row: ArchimateRelationMapping | None) -> dict:
    return {
        "archimate_relationship": row.relationship if row else None,
        "archimate_inverse": row.inverse if row else False,
        "archimate_access_mode": row.access_mode if row else None,
    }


def _check_relation_originals(body: dict, parent: dict) -> None:
    originals = {}
    for profile, model in (("3.2", NativeRelation), ("4.0", DrawioRelation)):
        submitted = body.keys() & model.model_fields.keys()
        if not submitted:
            continue
        if not _guarded(body) and all(body[k] == parent[k] for k in submitted):
            for key in submitted:
                body.pop(key)
            continue
        originals[profile] = {"relation": {k: parent[k] for k in model.model_fields}}
    _check_originals(body, parent, originals)


def _native_transition(body: dict, previous: str | None) -> None:
    if "archimate_type" not in body or body["archimate_type"] == previous:
        return
    if body["archimate_type"] is None:
        body["archimate_reversed"] = False
        body["archimate_access"] = None
    elif previous == "Access":
        body.setdefault("archimate_reversed", False)
        body["archimate_access"] = None


def apply_relation(
    db: AsyncSession,
    relation: RelationType,
    body: dict,
    row: ArchimateRelationMapping | None = None,
    parent: dict | None = None,
) -> ArchimateRelationMapping | None:
    if parent is not None:
        _check_relation_originals(body, parent)
    _native_transition(body, relation.archimate_type)
    if not body.keys() & DrawioRelation.model_fields.keys():
        return row
    relationship, mode = _relationship_and_mode(body, relation_values(row))
    if row is None:
        row = ArchimateRelationMapping(relation_type_id=relation.id, archimate_version="4.0")
        db.add(row)
    row.relationship = relationship
    row.access_mode = mode
    row.inverse = body.get("archimate_inverse", row.inverse or False)
    if "archimate_relationship" in body and relationship is None:
        row.inverse = False
    return row


def _relationship_and_mode(body: dict, old: dict) -> tuple[str | None, str | None]:
    relationship = body.get("archimate_relationship", old["archimate_relationship"])
    if relationship != old["archimate_relationship"]:
        try:
            drawio4.validate_relationship(relationship)
        except drawio4.ArchimateMappingError as exc:
            raise HTTPException(400, str(exc)) from exc
    mode = body.get("archimate_access_mode")
    if relationship == "access":
        if "archimate_access_mode" not in body and old["archimate_relationship"] == "access":
            mode = old["archimate_access_mode"]
        mode = mode or "Access"
    elif mode is not None:
        raise HTTPException(422, "4.0 archimate_access_mode requires access")
    return relationship, mode
