"""Protect Viewer and update only known factory approval defaults."""

import hashlib
import json
import logging

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "231"
down_revision = "230"
branch_labels = None
depends_on = None

logger = logging.getLogger(__name__)

# Frozen SHA-256 of json.dumps(permissions, sort_keys=True) at 43c67baeb and cb3d8d8f9.
# Future changes to the runtime registry must never change this comparison.
_APP = {
    "member": {
        "01a8a2b960b7a05f5943d3d98e1544a0836008aa734bedcf62df983f24dad4e2",
        "ff0e646eb0d6b01c7d7bf4aa33ffe3928284640a7a3f06aa1fd535e0510f0932",
    },
    "bpm_admin": {
        "a77f0d25943cc4731fcbc524a89073a07897e1106572d33fde91872591c44597",
        "66544d33b1b952880a5b3ae628412d973bf2c60a543399396ef5248c258615c8",
    },
}
_TECHNICAL = "142e724e58378178204a1bf9d3cab3e9d835012c31ed92926c0eda811e4b829e"
_CARD = {
    ("Application", "technicalApplicationOwner"): (_TECHNICAL, True),
    ("ITComponent", "technicalComponentOwner"): (_TECHNICAL, True),
    ("BusinessProcess", "processOwner"): (
        "d75e9f86b9939014352217bf13608a7aa260bc3e762598f0926f2125244ace49",
        False,
    ),
}
_MARKER = "approvalDefaultsApplied231"


def _fingerprint(permissions):
    return hashlib.sha256(json.dumps(permissions, sort_keys=True).encode()).hexdigest()


def _normalized_app(original):
    permissions = dict(original)
    for old, new in (
        ("subscriptions.view", "stakeholders.view"),
        ("subscriptions.manage", "stakeholders.manage"),
        ("inventory.quality_seal", "inventory.approval_status"),
    ):
        if old in permissions:
            permissions.setdefault(new, permissions.pop(old))
    return permissions


def _factory_default(row):
    # The default flag alone does not distinguish an explicit choice of Member.
    return (
        row.is_default
        and not row.is_archived
        and not row.is_system
        and row.label == "Member"
        and row.color == "#1976d2"
        and row.sort_order == 2
        and row.description == "Standard access to create, edit, and manage cards."
        and row.updated_at == row.created_at
    )


def _upgrade_roles(conn, roles):
    rows = {r.key: r for r in conn.execute(sa.select(roles).with_for_update())}
    viewer = rows.get("viewer")
    if viewer and not viewer.is_system:
        conn.execute(roles.update().where(roles.c.id == viewer.id).values(is_system=True))
    for key, templates in _APP.items():
        row = rows.get(key)
        if not row:
            continue
        perms = _normalized_app(row.permissions) if isinstance(row.permissions, dict) else {}
        if _fingerprint(perms) not in templates:
            if perms.get("inventory.approval_status") or row.is_default:
                logger.warning(
                    "Review customized role %s: preserving existing global approval and default settings",
                    key,
                )
            continue
        changes = {"permissions": {**perms, "inventory.approval_status": False}}
        if key == "member" and row.is_default:
            if _factory_default(row) and sum(r.is_default for r in rows.values()) == 1:
                changes["is_default"] = False
                if (
                    viewer
                    and not viewer.is_archived
                    and isinstance(viewer.permissions, dict)
                    and all(isinstance(value, bool) for value in viewer.permissions.values())
                    and not viewer.permissions.get("*")
                ):
                    conn.execute(
                        roles.update().where(roles.c.id == viewer.id).values(is_default=True)
                    )
                else:
                    logger.warning(
                        "Administrator action required: configure an active default role with "
                        "valid permissions and no administrative wildcard. Viewer is unavailable"
                    )
            else:
                logger.warning("Review ambiguous member default: preserving the configured role")
        conn.execute(roles.update().where(roles.c.id == row.id).values(**changes))


def _upgrade_assignments(conn, definitions, types):
    query = (
        sa.select(definitions)
        .join(types, types.c.key == definitions.c.card_type_key)
        .where(
            types.c.built_in.is_(True),
            sa.tuple_(definitions.c.card_type_key, definitions.c.key).in_(list(_CARD)),
        )
    )
    for row in conn.execute(query.with_for_update()):
        digest, allowed = _CARD[row.card_type_key, row.key]
        perms = row.permissions
        if isinstance(perms, dict):
            perms = {
                k: v
                for k, v in perms.items()
                if k not in {"card.quality_seal", "card.manage_subscriptions"}
            }
        if _fingerprint(perms) != digest or row.is_archived:
            logger.warning(
                "Review local stakeholder role %s.%s: preserving permissions",
                row.card_type_key,
                row.key,
            )
            continue
        conn.execute(
            definitions.update()
            .where(definitions.c.id == row.id)
            .values(permissions={**perms, "card.approval_status": allowed})
        )


def upgrade():
    conn = op.get_bind()
    settings = sa.table("app_settings", sa.column("id"), sa.column("general_settings", JSONB))
    row = conn.execute(
        sa.select(settings.c.general_settings).where(settings.c.id == "default").with_for_update()
    ).first()
    general = row.general_settings if row else None
    if general is not None and not isinstance(general, dict):
        raise RuntimeError("app_settings.general_settings must be an object or null")
    # Revoking a new Technical Owner grant recreates the old template exactly.
    if general and general.get(_MARKER) is True:
        return
    metadata = sa.MetaData()
    metadata.reflect(
        conn, only=["roles", "stakeholder_role_definitions", "card_types"], resolve_fks=False
    )
    _upgrade_roles(conn, metadata.tables["roles"])
    _upgrade_assignments(
        conn, metadata.tables["stakeholder_role_definitions"], metadata.tables["card_types"]
    )
    marker = sa.literal({_MARKER: True}, type_=JSONB)
    if row is None:
        conn.execute(settings.insert().values(id="default", general_settings=marker))
    else:
        value = settings.c.general_settings.op("||")(marker) if general is not None else marker
        conn.execute(
            settings.update().where(settings.c.id == "default").values(general_settings=value)
        )


def downgrade():
    # A downgrade cannot distinguish subsequently edited roles from factory defaults.
    pass
