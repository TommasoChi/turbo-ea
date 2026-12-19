"""Version native mappings before seeding Draw.io notation from 44ad51e20.

Revision ID: 226
Revises: 225

Run with all writers stopped. On failure roll back the transaction or restore
the verified pre-upgrade backup and matching application before reopening.
"""

from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "226"
down_revision = "225"
branch_labels = None
depends_on = None

OBJECTS = "enterprise_objects"
VIEWS = "archimate_viewpoints"
MAPPINGS = "enterprise_object_card_mappings"
MEMBERS = "archimate_viewpoint_objects"
EXAMPLES = "archimate_viewpoint_examples"
TABS = "archimate_viewpoint_tab_cards"
RELATIONS = "archimate_relation_mappings"
VERSION = "archimate_version"

LINKS = (
    (MAPPINGS, "enterprise_object_key", OBJECTS, "fk_eo_card_enterprise_objects"),
    (MEMBERS, "enterprise_object_key", OBJECTS, "fk_vp_object_enterprise_objects"),
    (MEMBERS, "viewpoint_key", VIEWS, "fk_vp_object_archimate_viewpoints"),
    (EXAMPLES, "viewpoint_key", VIEWS, "fk_vp_example_archimate_viewpoints"),
    (TABS, "viewpoint_key", VIEWS, "fk_vp_tab_archimate_viewpoints"),
    ("diagrams", "viewpoint_key", VIEWS, "fk_diagrams_archimate_viewpoints"),
)
KEYS = (
    (
        MAPPINGS,
        "uq_enterprise_object_card_mappings_eo_type_subtype",
        ["enterprise_object_key", "card_type_key", "card_subtype_key"],
    ),
    (
        MEMBERS,
        "uq_archimate_viewpoint_objects_viewpoint_eo",
        ["viewpoint_key", "enterprise_object_key"],
    ),
    (
        TABS,
        "uq_archimate_viewpoint_tab_cards_viewpoint_tab_type",
        ["viewpoint_key", "tab_key", "card_type_key"],
    ),
)

ELEMENTS: frozenset[str] = frozenset(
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


def preflight(version):
    if not version or version < (15,):
        raise RuntimeError("PostgreSQL 15 or later is required for NULLS NOT DISTINCT")


def _native_relations(conn):
    target = op.create_table(
        RELATIONS,
        sa.Column("id", sa.UUID, primary_key=True),
        sa.Column(
            "relation_type_id",
            sa.UUID,
            sa.ForeignKey("relation_types.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(VERSION, sa.String(10), nullable=False),
        sa.Column("relationship", sa.String(64)),
        sa.Column("access_mode", sa.String(16)),
        sa.Column("inverse", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("relation_type_id", VERSION, name="uq_archimate_relation_version"),
    )
    old = sa.table(
        "relation_types",
        sa.column("id"),
        sa.column("archimate_type"),
        sa.column("archimate_reversed"),
        sa.column("archimate_access"),
    )
    conn.execute(
        target.insert().from_select(
            ["id", "relation_type_id", VERSION, "relationship", "inverse", "access_mode"],
            sa.select(
                sa.func.gen_random_uuid(),
                old.c.id,
                sa.literal("3.2"),
                old.c.archimate_type,
                old.c.archimate_reversed,
                old.c.archimate_access,
            ),
        )
    )


def _switch_constraints(conn):
    inspector = sa.inspect(conn)
    for table in (OBJECTS, VIEWS):
        op.create_unique_constraint(f"uq_{table}_version_key", table, [VERSION, "key"])
    for table, name, columns in KEYS:
        # Building the versioned unique indexes validates existing scopes, including NULL.
        op.drop_constraint(name, table, type_="unique")
        options = {"postgresql_nulls_not_distinct": True} if table == MAPPINGS else {}
        op.create_unique_constraint(name, table, [VERSION, *columns], **options)
    op.drop_index("uq_enterprise_object_ldv_default", table_name=MAPPINGS)
    op.create_index(
        "uq_enterprise_object_ldv_default",
        MAPPINGS,
        [VERSION, "card_type_key", "card_subtype_key"],
        unique=True,
        postgresql_where=sa.column("is_ldv_default").is_(True),
        postgresql_nulls_not_distinct=True,
    )
    for table, key, parent, name in LINKS:
        op.create_foreign_key(
            name,
            table,
            parent,
            [VERSION, key],
            [VERSION, "key"],
            ondelete="RESTRICT" if table == "diagrams" else None,
        )
    op.drop_constraint("ck_diagrams_archimate_version", "diagrams", type_="check")
    op.create_check_constraint(
        "ck_diagrams_archimate_version",
        "diagrams",
        "(kind = 'archimate' AND archimate_version IS NOT NULL AND archimate_version = '3.2') "
        "OR (kind <> 'archimate' AND archimate_version IS NULL AND viewpoint_key IS NULL)",
    )
    # Older installs and create_all installs may name legacy constraints differently.
    for table, key, parent, _ in LINKS:
        for fk in inspector.get_foreign_keys(table):
            if fk["constrained_columns"] == [key] and fk["referred_table"] == parent:
                op.drop_constraint(fk["name"], table, type_="foreignkey")
    for table in (OBJECTS, VIEWS):
        for constraint in inspector.get_unique_constraints(table):
            if constraint["column_names"] == ["key"]:
                op.drop_constraint(constraint["name"], table, type_="unique")


def _type_defaults(conn, tables):
    cards = tables["card_types"]
    mappings = tables[MAPPINGS]
    existing = set(
        conn.execute(
            sa.select(mappings.c.card_type_key, mappings.c.card_subtype_key).where(
                mappings.c.archimate_version == "4.0"
            )
        )
    )
    for key, subtypes in conn.execute(
        sa.select(cards.c.key, cards.c.subtypes).where(cards.c.built_in.is_(True))
    ):
        defaults = {}
        if key in TYPE_ELEMENTS:
            defaults[None] = TYPE_ELEMENTS[key]
        overrides = SUBTYPE_ELEMENTS.get(key, {})
        for sub in subtypes if isinstance(subtypes, list) else []:
            if (
                isinstance(sub, dict)
                and not sub.get("ext")
                and "archimate_element" not in sub
                and isinstance(subkey := sub.get("key"), str)
                and subkey in overrides
            ):
                defaults[subkey] = overrides[subkey]
        for subtype, element in defaults.items():
            if (key, subtype) not in existing:
                yield dict(
                    id=uuid4(),
                    archimate_version="4.0",
                    card_type_key=key,
                    card_subtype_key=subtype,
                    enterprise_object_key=element,
                    is_ldv_default=True,
                )


def _relation_defaults(conn, tables):
    kinds = tables["relation_types"]
    mapped = tables[RELATIONS]
    existing = sa.select(mapped.c.relation_type_id).where(mapped.c.archimate_version == "4.0")
    for row in conn.execute(sa.select(kinds).where(kinds.c.id.not_in(existing))):
        if row.key.endswith("Successor"):
            if row.source_type_key != row.target_type_key:
                continue
            relationship, inverse = "triggering", True
        elif row.built_in and row.key in RELATION_MAPPING:
            relationship, inverse = RELATION_MAPPING[row.key]
        else:
            continue
        yield dict(
            id=uuid4(),
            archimate_version="4.0",
            relation_type_id=row.id,
            relationship=relationship,
            inverse=inverse,
            access_mode="Access" if relationship == "access" else None,
        )


def backfill(conn, *, initial=False):
    # A cleared subtype override has no row, so absence cannot identify a first run.
    settings = sa.table("app_settings", sa.column("id"), sa.column("general_settings", JSONB))
    marker = {"archimate4DefaultsApplied": True}
    current = conn.execute(
        sa.select(settings.c.general_settings).where(settings.c.id == "default").with_for_update()
    ).first()
    # SQL NULL and JSON null both deserialize to None. JSON null || object
    # would produce an array and invalidate the settings singleton.
    general = current.general_settings if current is not None else None
    if general is not None and not isinstance(general, dict):
        raise RuntimeError("app_settings.general_settings must be an object or null")
    if not initial and (general or {}).get("archimate4DefaultsApplied") is True:
        return
    metadata = sa.MetaData()
    metadata.reflect(conn, only=(OBJECTS, MAPPINGS, RELATIONS, "card_types", "relation_types"))
    tables = metadata.tables
    objects = tables[OBJECTS]
    existing = set(
        conn.scalars(sa.select(objects.c.key).where(objects.c.archimate_version == "4.0"))
    )
    items = [
        dict(
            id=uuid4(),
            archimate_version="4.0",
            key=key,
            name=key.replace("-", " ").title(),
            icon="category",
            color="#1976d2",
            is_standard=True,
            is_locked=False,
            is_hidden=False,
            sort_order=order,
        )
        for order, key in enumerate(sorted(ELEMENTS))
        if key not in existing
    ]
    if items:
        conn.execute(objects.insert(), items)
    for table, values in (
        (MAPPINGS, list(_type_defaults(conn, tables))),
        (RELATIONS, list(_relation_defaults(conn, tables))),
    ):
        if values:
            conn.execute(tables[table].insert(), values)
    if current is None:
        conn.execute(settings.insert().values(id="default", general_settings=marker))
    else:
        value = sa.literal(marker, type_=JSONB)
        if general is not None:
            value = settings.c.general_settings.op("||")(value)
        conn.execute(
            settings.update().where(settings.c.id == "default").values(general_settings=value)
        )


def upgrade():
    conn = op.get_bind()
    preflight(conn.dialect.server_version_info)
    for table in (OBJECTS, VIEWS, MAPPINGS, MEMBERS, EXAMPLES, TABS):
        op.add_column(table, sa.Column(VERSION, sa.String(10)))
        target = sa.table(table, sa.column(VERSION))
        conn.execute(target.update().values(archimate_version="3.2"))
        op.alter_column(table, VERSION, nullable=False)
    _native_relations(conn)
    _switch_constraints(conn)
    # An untrusted pre-226 settings bundle cannot have initialized these new tables.
    backfill(conn, initial=True)


def downgrade():
    raise RuntimeError(
        "An in-place downgrade would discard mappings. Restore the pre-226 backup and application."
    )
