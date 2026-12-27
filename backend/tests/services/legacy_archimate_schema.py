"""Frozen 224/225 ArchiMate DDL, based on 9bf36cd4c and e93c13b2c.

The 224 schema lacks the native diagram profile. Create the affected tables
directly, without downgrading, copying or stamping the current ORM schema.
"""

from contextlib import asynccontextmanager
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


def legacy_schema(revision):
    assert revision in ("224", "225")
    metadata = sa.MetaData()
    sa.Table("alembic_version", metadata, sa.Column("version_num", sa.String(32), primary_key=True))

    def identity():
        return (
            sa.Column("id", sa.UUID, primary_key=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )

    sa.Table(
        "users",
        metadata,
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("password_hash", sa.String(200)),
        sa.Column("role", sa.String(50), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False),
        sa.Column("auth_provider", sa.String(20), nullable=False),
        sa.Column("sso_subject_id", sa.String(256), unique=True),
        sa.Column("password_setup_token", sa.String(128), unique=True),
        sa.Column("password_reset_token", sa.String(128), unique=True, index=True),
        sa.Column("password_reset_expires_at", sa.DateTime(timezone=True)),
        sa.Column("notification_preferences", JSONB),
        sa.Column("ui_preferences", JSONB),
        sa.Column("locale", sa.String(10), nullable=False, server_default="en"),
        sa.Column("last_login", sa.DateTime(timezone=True)),
        sa.Column("failed_login_attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.Column("access_expires_at", sa.DateTime(timezone=True)),
        *identity(),
    )

    def role_fields():
        return (
            sa.Column("key", sa.String(50), nullable=False),
            sa.Column("label", sa.String(200), nullable=False),
            sa.Column("description", sa.Text),
            sa.Column("color", sa.String(20), nullable=False),
            sa.Column("permissions", JSONB, nullable=False),
            sa.Column("is_archived", sa.Boolean, nullable=False),
            sa.Column("sort_order", sa.Integer, nullable=False),
            sa.Column("archived_at", sa.DateTime(timezone=True)),
            sa.Column("archived_by", sa.UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
            *identity(),
        )

    sa.Table(
        "roles",
        metadata,
        *role_fields(),
        sa.Column("is_system", sa.Boolean, nullable=False),
        sa.Column("is_default", sa.Boolean, nullable=False),
        sa.UniqueConstraint("key"),
    )
    sa.Table(
        "stakeholder_role_definitions",
        metadata,
        *role_fields(),
        sa.Column(
            "card_type_key",
            sa.String(100),
            sa.ForeignKey("card_types.key", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("is_required", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("is_position_role", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("counts_for_quality", sa.Boolean, nullable=False),
        sa.Column("translations", JSONB, nullable=False, server_default="{}"),
        sa.UniqueConstraint("card_type_key", "key", name="uq_srd_type_key"),
    )

    sa.Table(
        "cards",
        metadata,
        sa.Column("type", sa.String(100), nullable=False, index=True),
        sa.Column("subtype", sa.String(100)),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("parent_id", sa.UUID, sa.ForeignKey("cards.id"), index=True),
        sa.Column("parent_label", sa.String(100)),
        sa.Column("organization_cone_state", sa.String(30)),
        sa.Column("lifecycle", JSONB),
        sa.Column("lifecycle_stage", sa.String(50)),
        sa.Column("attributes", JSONB),
        sa.Column("lifecycle_maintained", JSONB),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("approval_status", sa.String(20), nullable=False),
        sa.Column("data_quality", sa.Float, nullable=False),
        sa.Column("external_id", sa.String(500)),
        sa.Column("reference", sa.String(64), unique=True, index=True),
        sa.Column("alias", sa.String(500)),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
        sa.Column("created_by", sa.UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_by", sa.UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_via", sa.String(20)),
        sa.Column("updated_via", sa.String(20)),
        *identity(),
    )

    sa.Table(
        "card_types",
        metadata,
        sa.Column("key", sa.String(100), nullable=False, unique=True),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("icon", sa.String(100), nullable=False),
        sa.Column("color", sa.String(20), nullable=False),
        sa.Column("category", sa.String(100)),
        sa.Column("has_hierarchy", sa.Boolean, nullable=False),
        sa.Column("has_successors", sa.Boolean, nullable=False),
        sa.Column("allow_card_logo", sa.Boolean, nullable=False),
        sa.Column("subtypes", JSONB),
        sa.Column("hierarchy_labels", JSONB, server_default="[]"),
        sa.Column("lifecycle_stages", JSONB, nullable=False, server_default="[]"),
        sa.Column("fields_schema", JSONB, nullable=False),
        sa.Column("stakeholder_roles", JSONB),
        sa.Column("section_config", JSONB),
        sa.Column("reference_config", JSONB, nullable=False, server_default="{}"),
        sa.Column("role_permissions", JSONB, nullable=False, server_default="{}"),
        sa.Column("built_in", sa.Boolean, nullable=False),
        sa.Column("is_hidden", sa.Boolean, nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        sa.Column("translations", JSONB, nullable=False, server_default="{}"),
        sa.Column("archimate_type", sa.String(64)),
        *identity(),
    )

    sa.Table(
        "relation_types",
        metadata,
        sa.Column("key", sa.Text, nullable=False, unique=True),
        sa.Column("label", sa.Text, nullable=False),
        sa.Column("reverse_label", sa.Text),
        sa.Column("description", sa.Text),
        sa.Column("source_type_key", sa.String(100), nullable=False),
        sa.Column("target_type_key", sa.String(100), nullable=False),
        sa.Column("cardinality", sa.String(10), nullable=False),
        sa.Column("attributes_schema", JSONB, nullable=False),
        sa.Column("built_in", sa.Boolean, nullable=False),
        sa.Column("is_hidden", sa.Boolean, nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        sa.Column("translations", JSONB, nullable=False, server_default="{}"),
        sa.Column("source_visible", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("source_mandatory", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("target_visible", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("target_mandatory", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("archimate_type", sa.String(64)),
        sa.Column("archimate_access", sa.String(16)),
        sa.Column("archimate_reversed", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("lifecycle_enabled", sa.Boolean, nullable=False, server_default="false"),
        *identity(),
    )

    sa.Table(
        "enterprise_objects",
        metadata,
        sa.Column("key", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("icon", sa.String(100), nullable=False),
        sa.Column("color", sa.String(20), nullable=False),
        sa.Column("layer", sa.String(32)),
        sa.Column("aspect", sa.String(16)),
        sa.Column("is_standard", sa.Boolean, nullable=False),
        sa.Column("is_locked", sa.Boolean, nullable=False),
        sa.Column("is_hidden", sa.Boolean, nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        *identity(),
    )

    sa.Table(
        "enterprise_object_card_mappings",
        metadata,
        sa.Column("is_ldv_default", sa.Boolean, nullable=False, server_default="false"),
        sa.Column(
            "enterprise_object_key",
            sa.String(64),
            sa.ForeignKey("enterprise_objects.key"),
            nullable=False,
        ),
        sa.Column("card_type_key", sa.String(100), sa.ForeignKey("card_types.key"), nullable=False),
        sa.Column("card_subtype_key", sa.String(100)),
        *identity(),
        sa.UniqueConstraint(
            "enterprise_object_key",
            "card_type_key",
            "card_subtype_key",
            name="uq_enterprise_object_card_mappings_eo_type_subtype",
            postgresql_nulls_not_distinct=True,
        ),
    )
    mapping = metadata.tables["enterprise_object_card_mappings"].c
    sa.Index(
        "uq_enterprise_object_ldv_default",
        mapping.card_type_key,
        mapping.card_subtype_key,
        unique=True,
        postgresql_where=mapping.is_ldv_default.is_(True),
        postgresql_nulls_not_distinct=True,
    )

    sa.Table(
        "archimate_viewpoints",
        metadata,
        sa.Column("key", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("icon", sa.String(100), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("layer", sa.String(32), nullable=False),
        sa.Column("is_standard", sa.Boolean, nullable=False),
        sa.Column("is_hidden", sa.Boolean, nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        sa.Column("domains", JSONB),
        *identity(),
    )

    sa.Table(
        "archimate_viewpoint_objects",
        metadata,
        sa.Column(
            "viewpoint_key",
            sa.String(64),
            sa.ForeignKey("archimate_viewpoints.key"),
            nullable=False,
        ),
        sa.Column(
            "enterprise_object_key",
            sa.String(64),
            sa.ForeignKey("enterprise_objects.key"),
            nullable=False,
        ),
        *identity(),
        sa.UniqueConstraint(
            "viewpoint_key",
            "enterprise_object_key",
            name="uq_archimate_viewpoint_objects_viewpoint_eo",
        ),
    )

    sa.Table(
        "archimate_viewpoint_examples",
        metadata,
        sa.Column(
            "viewpoint_key",
            sa.String(64),
            sa.ForeignKey("archimate_viewpoints.key"),
            nullable=False,
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("exchange_xml", sa.Text, nullable=False),
        *identity(),
    )

    sa.Table(
        "archimate_viewpoint_tab_cards",
        metadata,
        sa.Column(
            "viewpoint_key",
            sa.String(64),
            sa.ForeignKey("archimate_viewpoints.key"),
            nullable=False,
        ),
        sa.Column("tab_key", sa.String(32), nullable=False),
        sa.Column("card_type_key", sa.String(100), sa.ForeignKey("card_types.key"), nullable=False),
        *identity(),
        sa.UniqueConstraint(
            "viewpoint_key",
            "tab_key",
            "card_type_key",
            name="uq_archimate_viewpoint_tab_cards_viewpoint_tab_type",
        ),
    )

    sa.Table(
        "diagrams",
        metadata,
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("data", JSONB),
        sa.Column("kind", sa.String(20), nullable=False, index=True, server_default="drawio"),
        sa.Column(
            "viewpoint_key",
            sa.String(64),
            sa.ForeignKey("archimate_viewpoints.key", ondelete="RESTRICT"),
        ),
        sa.Column("archimate_sync_enabled", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("created_by", sa.UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("is_published", sa.Boolean, nullable=False),
        sa.Column("public_slug", sa.String(64), unique=True, index=True),
        sa.Column("access_mode", sa.String(20), nullable=False),
        sa.Column("allowed_email_domains", JSONB),
        sa.Column("created_via", sa.String(20)),
        sa.Column("updated_via", sa.String(20)),
        *identity(),
        *(
            (
                sa.Column("archimate_version", sa.String(10)),
                sa.CheckConstraint(
                    "(kind = 'archimate' AND archimate_version IS NOT NULL "
                    "AND archimate_version = '3.2') "
                    "OR (kind <> 'archimate' AND archimate_version IS NULL)",
                    name="ck_diagrams_archimate_version",
                ),
            )
            if revision == "225"
            else ()
        ),
    )

    sa.Table(
        "diagram_cards",
        metadata,
        sa.Column(
            "diagram_id",
            sa.UUID,
            sa.ForeignKey("diagrams.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "card_id", sa.UUID, sa.ForeignKey("cards.id", ondelete="CASCADE"), primary_key=True
        ),
    )

    sa.Table(
        "app_settings",
        metadata,
        sa.Column("id", sa.String(50), primary_key=True),
        sa.Column("email_settings", JSONB),
        sa.Column("general_settings", JSONB),
        sa.Column(
            "organization_visibility_cones", sa.Boolean, nullable=False, server_default=sa.false()
        ),
        sa.Column("custom_logo", sa.LargeBinary),
        sa.Column("custom_logo_mime", sa.Text),
        sa.Column("custom_favicon", sa.LargeBinary),
        sa.Column("custom_favicon_mime", sa.Text),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    sa.Table(
        "mutation_batches",
        metadata,
        sa.Column("id", sa.UUID, primary_key=True),
        sa.Column("tool_name", sa.String(100), nullable=False),
        sa.Column("actor_user_id", sa.UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("origin", sa.String(20), nullable=False),
        sa.Column("dry_run", sa.Boolean, nullable=False),
        sa.Column("confirm_token", sa.String(64)),
        sa.Column("summary", JSONB),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("committed_at", sa.DateTime(timezone=True)),
    )
    sa.Table(
        "archimate_sync_submissions",
        metadata,
        sa.Column(
            "actor_id", sa.UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "effective_actor_id",
            sa.UUID,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("effective_role_key", sa.String(50), nullable=False),
        sa.Column(
            "diagram_id", sa.UUID, sa.ForeignKey("diagrams.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("submission_uuid", sa.UUID, nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("result_digest", sa.String(64), nullable=False),
        sa.Column("operation_results", JSONB, nullable=False),
        sa.Column(
            "mutation_batch_id", sa.UUID, sa.ForeignKey("mutation_batches.id", ondelete="SET NULL")
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("id", sa.UUID, primary_key=True),
        sa.UniqueConstraint(
            "actor_id",
            "diagram_id",
            "submission_uuid",
            name="uq_archimate_sync_actor_diagram_submission",
        ),
    )

    # Frozen PPM tables before revision 230; existing-startup migration tests
    # must exercise ALTER TABLE rather than create_all's current ORM shape.
    for name in ("ppm_wbs", "ppm_tasks"):
        fields = [
            sa.Column(
                "initiative_id",
                sa.UUID,
                sa.ForeignKey("cards.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("title", sa.Text, nullable=False),
            sa.Column("description", sa.Text),
            sa.Column("start_date", sa.Date),
            sa.Column("sort_order", sa.Integer, nullable=False),
            sa.Column("assignee_id", sa.UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        ]
        if name == "ppm_wbs":
            fields += [
                sa.Column("parent_id", sa.UUID, sa.ForeignKey("ppm_wbs.id", ondelete="CASCADE")),
                sa.Column("end_date", sa.Date),
                sa.Column("is_milestone", sa.Boolean, nullable=False),
                sa.Column("completion", sa.Float, nullable=False),
            ]
        else:
            fields += [
                sa.Column("due_date", sa.Date),
                sa.Column("status", sa.Text, nullable=False),
                sa.Column("priority", sa.Text, nullable=False),
                sa.Column("tags", JSONB),
                sa.Column(
                    "wbs_id", sa.UUID, sa.ForeignKey("ppm_wbs.id", ondelete="SET NULL"), index=True
                ),
            ]
        sa.Table(name, metadata, *fields, *identity())
    # Created by 009: 233 references it and startup reads it.
    sa.Table(
        "surveys",
        metadata,
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("description", sa.Text, server_default=""),
        sa.Column("message", sa.Text, nullable=False, server_default=""),
        sa.Column("status", sa.String(20), server_default="draft"),
        sa.Column("target_type_key", sa.String(100), nullable=False),
        sa.Column("target_filters", JSONB, server_default="{}"),
        sa.Column("target_roles", JSONB, server_default="[]"),
        sa.Column("fields", JSONB, server_default="[]"),
        sa.Column("created_by", sa.UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        *identity(),
    )
    # Created by 025: 234 reads both.
    sa.Table(
        "saved_reports",
        metadata,
        sa.Column(
            "owner_id", sa.UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("report_type", sa.String(50), nullable=False),
        sa.Column("config", JSONB, nullable=False, server_default="{}"),
        sa.Column("thumbnail", sa.Text),
        sa.Column("visibility", sa.String(20), nullable=False, server_default="private"),
        *identity(),
    )
    sa.Table(
        "saved_report_shares",
        metadata,
        sa.Column(
            "saved_report_id",
            sa.UUID,
            sa.ForeignKey("saved_reports.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id", sa.UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
    )
    # 234 reads both; every column, because the workspace export loads the model.
    sa.Table(
        "bookmarks",
        metadata,
        sa.Column(
            "user_id", sa.UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("card_type", sa.String(100)),
        sa.Column("filters", JSONB),
        sa.Column("columns", JSONB),
        sa.Column("column_state", JSONB),
        sa.Column("column_filter_model", JSONB),
        sa.Column("sort", JSONB),
        sa.Column("is_default", sa.Boolean),
        sa.Column("visibility", sa.String(20), nullable=False, server_default="private"),
        sa.Column("odata_enabled", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("query", JSONB),
        sa.Column("created_via", sa.String(20)),
        sa.Column("updated_via", sa.String(20)),
        *identity(),
    )
    sa.Table(
        "bookmark_shares",
        metadata,
        sa.Column(
            "bookmark_id",
            sa.UUID,
            sa.ForeignKey("bookmarks.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id", sa.UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("can_edit", sa.Boolean, nullable=False, server_default="false"),
    )
    return metadata


CATALOGUES = (
    "enterprise_objects",
    "enterprise_object_card_mappings",
    "archimate_viewpoints",
    "archimate_viewpoint_objects",
    "archimate_viewpoint_examples",
    "archimate_viewpoint_tab_cards",
)


def reflect(conn, *names):
    metadata = sa.MetaData()
    metadata.reflect(conn, only=names)
    return metadata.tables


def initialize(conn, revision):
    assert conn.dialect.server_version_info >= (15,)
    schema = legacy_schema(revision)
    schema.create_all(conn)
    conn.execute(schema.tables["alembic_version"].insert().values(version_num=revision))
    tables = reflect(conn, *schema.tables)
    assert conn.scalar(sa.select(tables["alembic_version"].c.version_num)) == revision
    assert "archimate_relation_mappings" not in sa.inspect(conn).get_table_names()
    assert all("archimate_version" not in tables[n].c for n in CATALOGUES)
    assert ("archimate_version" in tables["diagrams"].c) == (revision == "225")
    inspector = sa.inspect(conn)
    assert (
        "ck_diagrams_archimate_version"
        in {x["name"] for x in inspector.get_check_constraints("diagrams")}
    ) == (revision == "225")
    assert ["key"] in [
        c["column_names"] for c in inspector.get_unique_constraints("enterprise_objects")
    ]
    assert ["viewpoint_key"] in [
        c["constrained_columns"] for c in inspector.get_foreign_keys("diagrams")
    ]
    for name in (
        "uq_enterprise_object_card_mappings_eo_type_subtype",
        "uq_enterprise_object_ldv_default",
    ):
        index = next(
            i for i in inspector.get_indexes("enterprise_object_card_mappings") if i["name"] == name
        )
        assert index["dialect_options"]["postgresql_nulls_not_distinct"]
    return tables


@asynccontextmanager
async def isolated_schema(test_engine):
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.schema import CreateSchema, DropSchema

    schema = "profile_" + uuid4().hex
    async with test_engine.begin() as conn:
        await conn.execute(CreateSchema(schema))
    engine = create_async_engine(
        test_engine.url, connect_args={"server_settings": {"search_path": schema}}
    )
    try:
        yield engine
    finally:
        await engine.dispose()
        async with test_engine.begin() as conn:
            await conn.execute(DropSchema(schema, cascade=True))
