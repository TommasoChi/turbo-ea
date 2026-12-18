"""ArchiMate 4.0 notation for Draw.io and Dependencies only.

Both vocabularies were derived from the ArchiMate 4 library of the DrawIO
release Turbo EA self-hosts (v32.7.10,
``src/main/webapp/js/diagramly/sidebar/Sidebar-ArchiMate4.js``), never written
from memory:

- **Elements**: the titles of every labelled element entry of that library's
  palettes (Common, Motivation, Strategy, Business, Application, Technology,
  Implementation and Migration), kebab-cased. Junctions and the icon-only
  variants of the same elements are not elements of their own. The same DrawIO
  release also ships an ArchiMate 3.2 library (``Sidebar-ArchiMate3.js``); ids
  that exist only there (``interaction``, ``contract``, ``gap``, …) are
  deliberately not accepted.
- **Relationships**: every relationship of the "Relationships and Junctions"
  palette, kebab-cased — the ``createEdgeTemplateEntry`` entries and
  *Influence*, which that palette builds with ``addEntry`` instead. Its three
  *Access* drawings are one id; *Association with Multiplicity* (also an
  ``addEntry``) is a labelled *association*; *Association (Directed)*
  (``endArrow=openAsync``) says something the undirected line does not — a
  direction — so it is its own id, ``association-directed``, and
  ``association`` stays undirected. Junctions are not relationships.

When the pinned DrawIO version changes, re-derive both lists from the new
sidebar file; ``frontend/src/lib/archimate.ts`` pins the same sets.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.archimate_relation_mapping import ArchimateRelationMapping
from app.models.card_type import CardType
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from app.models.relation_type import RelationType

ARCHIMATE_ELEMENTS: frozenset[str] = frozenset(
    {
        # Common
        "role",
        "collaboration",
        "path",
        "service",
        "process",
        "function",
        "event",
        "grouping",
        "location",
        # Motivation
        "stakeholder",
        "driver",
        "assessment",
        "goal",
        "outcome",
        "principle",
        "requirement",
        "meaning",
        "value",
        # Strategy
        "resource",
        "capability",
        "value-stream",
        "course-of-action",
        # Business
        "business-actor",
        "business-role",
        "business-collaboration",
        "business-interface",
        "business-service",
        "business-process",
        "business-function",
        "business-event",
        "business-object",
        "product",
        # Application
        "application-component",
        "application-collaboration",
        "application-interface",
        "application-service",
        "application-process",
        "application-function",
        "application-event",
        "data-object",
        # Technology
        "node",
        "technology-interface",
        "device",
        "system-software",
        "technology-collaboration",
        "technology-service",
        "technology-process",
        "technology-function",
        "technology-event",
        "equipment",
        "facility",
        "communication-network",
        "distribution-network",
        "artifact",
        "material",
        # Implementation and Migration
        "work-package",
        "deliverable",
        "plateau",
    }
)

ARCHIMATE_RELATIONSHIPS: frozenset[str] = frozenset(
    {
        "aggregation",
        "composition",
        "assignment",
        "realization",
        "serving",
        "access",
        "influence",
        "association",
        "association-directed",
        "triggering",
        "flow",
        "specialization",
    }
)


class ArchimateMappingError(ValueError):
    """An ArchiMate mapping value that is not in the vocabulary."""


def validate_element(value: object, *, where: str = "archimate_element") -> str | None:
    """``value`` when it is ``None`` (no mapping) or a known element id.

    Raises :class:`ArchimateMappingError` naming ``where`` otherwise."""
    if value is None:
        return None
    if isinstance(value, str) and value in ARCHIMATE_ELEMENTS:
        return value
    raise ArchimateMappingError(f"{where}: unknown ArchiMate element {value!r}")


def validate_relationship(value: object) -> str | None:
    """``value`` when it is ``None`` (no mapping) or a known relationship id."""
    if value is None:
        return None
    if isinstance(value, str) and value in ARCHIMATE_RELATIONSHIPS:
        return value
    raise ArchimateMappingError(f"archimate_relationship: unknown ArchiMate relationship {value!r}")


def _same(a: object, b: object) -> bool:
    """The same stored value: equal, with a boolean never equal to a number
    (``True`` is not ``1``), while ``1`` and ``1.0`` — one number after a JSON
    round trip — are."""
    return isinstance(a, bool) == isinstance(b, bool) and a == b


def validate_subtypes(subtypes: object, stored: object = None) -> None:
    """Check the ``archimate_element`` of every subtype object that carries one.

    An absent key inherits the type's element; an explicit ``None`` is the same
    as absent. Anything else must be a known element id, or
    :class:`ArchimateMappingError` is raised — that is all this rejects. A
    subtype that re-sends exactly a ``(key, archimate_element)`` pair ``stored``
    holds is exempt, whatever its key (pairs are compared with ``==``, a
    boolean never matching a number, never hashed, and every stored entry
    counts), so a value that arrived another way (a workspace bundle) cannot
    block an unrelated edit. Subtype keys
    themselves are not validated here, nor anywhere else, as on main."""
    if not isinstance(subtypes, list):
        return
    current = [
        (st.get("key"), st.get("archimate_element"))
        for st in (stored if isinstance(stored, list) else [])
        if isinstance(st, dict) and "archimate_element" in st
    ]
    for st in subtypes:
        if not (isinstance(st, dict) and "archimate_element" in st):
            continue
        value = st["archimate_element"]
        key = st.get("key")
        if any(_same(key, k) and _same(value, v) for k, v in current):
            continue
        validate_element(value, where=f"subtype {key!r} archimate_element")


TYPE_ELEMENTS: dict[str, str] = {
    "Objective": "goal",
    "Platform": "grouping",
    "Initiative": "work-package",
    "Organization": "business-actor",
    "BusinessCapability": "capability",
    "BusinessContext": "business-function",
    "BusinessProcess": "business-process",
    "Application": "application-component",
    "Interface": "application-interface",
    "DataObject": "data-object",
    "ITComponent": "node",
    "TechCategory": "grouping",
    "Provider": "business-actor",
}

SUBTYPE_ELEMENTS: dict[str, dict[str, str]] = {
    "Organization": {"region": "location"},
    "BusinessContext": {
        "process": "business-process",
        "valueStream": "value-stream",
        "customerJourney": "value-stream",
        "businessProduct": "product",
        "esgCapability": "capability",
    },
    "ITComponent": {
        "software": "system-software",
        "hardware": "device",
        "saas": "technology-service",
        "paas": "technology-service",
        "service": "technology-service",
        "aiModel": "artifact",
    },
}

# key -> (relationship, inverse)
RELATION_MAPPING: dict[str, tuple[str, bool]] = {
    # realization
    "relInitiativeToObjective": ("realization", False),
    "relInitiativeToBC": ("realization", False),
    "relAppToBC": ("realization", False),
    "relITCToPlatform": ("realization", False),
    "relProcessToBC": ("realization", False),
    "relProcessToBizCtx": ("realization", False),
    "relObjectiveToBC": ("realization", True),
    # serving
    "relAppToBizCtx": ("serving", False),
    "relOrgToApp": ("serving", True),
    "relAppToITC": ("serving", True),
    "relInterfaceToITC": ("serving", True),
    "relProcessToApp": ("serving", True),
    "relProcessToITC": ("serving", True),
    "relProcessDependency": ("serving", True),
    # access
    "relAppToDataObj": ("access", False),
    "relInterfaceToDataObj": ("access", False),
    "relProcessToDataObj": ("access", False),
    # assignment
    "relOrgToInitiative": ("assignment", False),
    "relOrgToBizCtx": ("assignment", False),
    "relProcessToOrg": ("assignment", True),
    # aggregation
    "relPlatformToApp": ("aggregation", False),
    "relPlatformToITC": ("aggregation", False),
    "relITCToTechCat": ("aggregation", True),
    # flow (the drawn direction follows the relation's flowDirection)
    "relAppToInterface": ("flow", False),
    # triggering
    "relProcessCalls": ("triggering", False),
    "relAppSuccessor": ("triggering", True),
    "relITCSuccessor": ("triggering", True),
    "relInitiativeSuccessor": ("triggering", True),
    "relPlatformSuccessor": ("triggering", True),
    "relProcessSuccessor": ("triggering", True),
    "relInterfaceSuccessor": ("triggering", True),
    "relDataObjectSuccessor": ("triggering", True),
    # influence
    "relPlatformToObjective": ("influence", False),
    "relProcessToObjective": ("influence", False),
    # association: every other built-in relation type
    "relInitiativeToPlatform": ("association", False),
    "relInitiativeToApp": ("association", False),
    "relInitiativeToInterface": ("association", False),
    "relInitiativeToDataObj": ("association", False),
    "relInitiativeToITC": ("association", False),
    "relOrgToObjective": ("association", False),
    "relOrgToITC": ("association", False),
    "relProviderToInitiative": ("association", False),
    "relProviderToApp": ("association", False),
    "relProviderToITC": ("association", False),
    "relBizCtxToBC": ("association", False),
    "relProcessToInitiative": ("association", False),
}


async def load_element_mappings(
    db: AsyncSession, *, type_key: str | None = None
) -> dict[tuple[str, str | None], str]:
    """The preferred Draw.io choice per exact scope; callers inherit only within 4.0."""
    query = (
        select(
            EnterpriseObjectCardMapping.card_type_key,
            EnterpriseObjectCardMapping.card_subtype_key,
            EnterpriseObject.key,
        )
        .join_from(EnterpriseObjectCardMapping, EnterpriseObject)
        .where(
            EnterpriseObjectCardMapping.archimate_version == "4.0",
            EnterpriseObjectCardMapping.is_ldv_default.is_(True),
            EnterpriseObject.is_hidden.is_(False),
        )
    )
    if type_key is not None:
        query = query.where(EnterpriseObjectCardMapping.card_type_key == type_key)
    rows = await db.execute(query)
    return {(key, subtype): element for key, subtype, element in rows}


def initial_relation_mapping(rt: RelationType) -> ArchimateRelationMapping | None:
    """Only for initial creation of a built-in or Supports Lineage relation."""
    if rt.key.endswith("Successor"):
        if rt.source_type_key != rt.target_type_key:
            return None
        value = ("triggering", True)
    elif rt.built_in and rt.key in RELATION_MAPPING:
        value = RELATION_MAPPING[rt.key]
    else:
        return None
    relationship, inverse = value
    return ArchimateRelationMapping(
        relation_type_id=rt.id,
        archimate_version="4.0",
        relationship=relationship,
        inverse=inverse,
        access_mode="Access" if relationship == "access" else None,
    )


def _initial_choices(item: CardType) -> dict[str | None, str]:
    choices: dict[str | None, str] = {}
    if item.key in TYPE_ELEMENTS:
        choices[None] = TYPE_ELEMENTS[item.key]
    overrides = SUBTYPE_ELEMENTS.get(item.key, {})
    for sub in item.subtypes or []:
        if (
            isinstance(sub, dict)
            and not sub.get("ext")
            and "archimate_element" not in sub
            and isinstance(key := sub.get("key"), str)
            and key in overrides
        ):
            choices[key] = overrides[key]
    return choices


async def seed_notation(
    db: AsyncSession, new_types: Iterable[CardType], new_relations: Iterable[RelationType]
) -> None:
    """Migration 226 handles existing installations. Only initialize new built-ins here."""
    existing = set(
        await db.scalars(
            select(EnterpriseObject.key).where(EnterpriseObject.archimate_version == "4.0")
        )
    )
    for order, key in enumerate(sorted(ARCHIMATE_ELEMENTS)):
        if key not in existing:
            db.add(
                EnterpriseObject(
                    archimate_version="4.0",
                    key=key,
                    name=key.replace("-", " ").title(),
                    is_standard=True,
                    sort_order=order,
                )
            )
    await db.flush()
    for item in new_types:
        if not item.built_in:
            continue
        for subtype, element in _initial_choices(item).items():
            db.add(
                EnterpriseObjectCardMapping(
                    archimate_version="4.0",
                    card_type_key=item.key,
                    card_subtype_key=subtype,
                    enterprise_object_key=element,
                    is_ldv_default=True,
                )
            )
    for rt in new_relations:
        if mapping := initial_relation_mapping(rt):
            db.add(mapping)
