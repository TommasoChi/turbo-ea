"""Application Owner becomes a built-in field with a built-in calculation.

Fresh installs get both from the seed. This adds them to an install that already has an
Application type: the ``applicationOwner`` text field in "Application Information" (kept
untouched where it already exists anywhere in the schema) and the calculation that derives it
from the owning Organization, created inactive, only when the field was added here and no
calculation already targets it. The seed's one-shot marker is set so that an admin who deletes
the calculation does not get it back.

Revision ID: 210
Revises: 209
"""

import copy
import json
import uuid

import sqlalchemy as sa

from alembic import op

revision = "210"
down_revision = "209"
branch_labels = None
depends_on = None

FIELD_KEY = "applicationOwner"
SECTION = "Application Information"
MARKER_KEY = "builtin_calculation_application_owner"
LOCALES = ("de", "fr", "es", "it", "pt", "zh", "ru", "da", "ar")
FORMULA = (
    'owners = PLUCK(FILTER(relations.relOrgToApp, "rel_attributes.usageType", "owner"), "name")\n'
    "IF(COUNT(owners) > 0, owners[0], None)"
)


def with_owner_field(schema: list[dict]) -> list[dict] | None:
    """The schema with the field added, or None when it is already there."""
    if any(f.get("key") == FIELD_KEY for s in schema for f in s.get("fields", [])):
        return None
    out = copy.deepcopy(schema)
    field = {
        "key": FIELD_KEY,
        "label": "Application Owner",
        "type": "text",
        "weight": 0,
        "translations": dict.fromkeys(LOCALES, "Application Owner"),
    }
    section = next((s for s in out if s.get("section") == SECTION), None)
    if section is None:
        out.append(
            {
                "section": SECTION,
                "translations": dict.fromkeys(LOCALES, SECTION),
                "fields": [field],
            }
        )
    else:
        section.setdefault("fields", []).append(field)
    return out


def upgrade() -> None:
    conn = op.get_bind()
    row = conn.execute(
        sa.text("SELECT fields_schema FROM card_types WHERE key = 'Application'")
    ).fetchone()
    if row is None:
        return
    new_schema = with_owner_field(row[0] or [])
    if new_schema is not None:
        conn.execute(
            sa.text(
                "UPDATE card_types SET fields_schema = CAST(:s AS jsonb) WHERE key = 'Application'"
            ),
            {"s": json.dumps(new_schema)},
        )
    exists = conn.execute(
        sa.text(
            "SELECT 1 FROM calculations WHERE target_type_key = 'Application' "
            "AND target_field_key = :f LIMIT 1"
        ),
        {"f": FIELD_KEY},
    ).fetchone()
    # A field that was already there may hold typed values a calculation would overwrite.
    if new_schema is not None and exists is None:
        conn.execute(
            sa.text(
                "INSERT INTO calculations (id, name, description, target_type_key, "
                "target_field_key, formula, is_active, blanks_as_zero, only_when_empty, "
                "execution_order) VALUES (:id, 'Application Owner', :d, 'Application', :f, "
                ":formula, false, false, false, 0)"
            ),
            {
                "id": uuid.uuid4(),
                "d": "The Organization that owns the application, from its usage relations.",
                "f": FIELD_KEY,
                "formula": FORMULA,
            },
        )
    settings = conn.execute(
        sa.text("SELECT general_settings FROM app_settings WHERE id = 'default'")
    ).fetchone()
    if settings is not None:
        general = dict(settings[0] or {})
        markers = dict(general.get("demoSeeded") or {})
        markers[MARKER_KEY] = True
        general["demoSeeded"] = markers
        conn.execute(
            sa.text(
                "UPDATE app_settings SET general_settings = CAST(:g AS jsonb) WHERE id = 'default'"
            ),
            {"g": json.dumps(general)},
        )


def downgrade() -> None:
    # The field and the calculation may hold data and edits by now; leave them.
    pass
