"""Drop Application's "Cost & Ownership" section and its two data fields.

The seed used to define a section "Cost & Ownership" (costTotalAnnual, numberOfUsers, productName)
that migration 168 renamed to "Cost" on existing installs, so every startup re-added the old
name. The seed now defines "Cost" with costTotalAnnual only; this removes the leftovers:
``numberOfUsers`` / ``productName`` from the Application schema (a section that empties is
dropped; one still holding other fields is renamed "Cost", or merged into an existing "Cost")
and from every Application card's attributes. ``costTotalAnnual`` is never touched.

Revision ID: 209
Revises: 208
"""

import copy
import json

import sqlalchemy as sa

from alembic import op

revision = "209"
down_revision = "208"
branch_labels = None
depends_on = None

REMOVED_FIELDS = ("numberOfUsers", "productName")
OLD_SECTION = "Cost & Ownership"
NEW_SECTION = "Cost"


COST_SECTION_TRANSLATIONS = {
    "en": "Cost",
    "de": "Kosten",
    "fr": "Coûts",
    "es": "Costes",
    "it": "Costi",
    "pt": "Custos",
    "zh": "成本",
    "ru": "Стоимость",
    "da": "Omkostninger",
    "ar": "التكلفة",
}


def _names(schema: list[dict]) -> list[str]:
    return [s.get("section") for s in schema if s.get("section") != "__description"]


def clean_schema(schema: list[dict]) -> list[dict]:
    out = copy.deepcopy(schema)
    for section in out:
        if "fields" in section:
            section["fields"] = [f for f in section["fields"] if f.get("key") not in REMOVED_FIELDS]
    cost = next((s for s in out if s.get("section") == NEW_SECTION), None)
    kept = []
    for section in out:
        if section.get("section") != OLD_SECTION:
            kept.append(section)
        elif not section.get("fields"):
            continue
        elif cost is None:
            section["section"] = NEW_SECTION
            section["translations"] = dict(COST_SECTION_TRANSLATIONS)
            cost = section
            kept.append(section)
        else:
            present = {f.get("key") for f in cost.get("fields", [])}
            cost.setdefault("fields", []).extend(
                f for f in section["fields"] if f.get("key") not in present
            )
    return kept


def clean_config(
    old_names: list[str], new_names: list[str], config: dict[str, object]
) -> dict[str, object]:
    """Re-key ``custom:N`` flags by section name after sections were dropped or renamed."""
    new_key = {n: f"custom:{i}" for i, n in enumerate(new_names)}
    rename = {} if NEW_SECTION in old_names else {OLD_SECTION: NEW_SECTION}

    def moved(key: object) -> object | None:
        if not (isinstance(key, str) and key.startswith("custom:")):
            return key
        try:
            name = old_names[int(key.split(":")[1])]
        except (ValueError, IndexError):
            return None
        return new_key.get(name) or new_key.get(rename.get(name))

    out = {}
    for key, value in config.items():
        if key == "__order" and isinstance(value, list):
            order = [moved(t) for t in value]
            out[key] = list(dict.fromkeys(t for t in order if t is not None))
        elif (target := moved(key)) is not None:
            out[target] = value
    return out


def upgrade() -> None:
    conn = op.get_bind()
    row = conn.execute(
        sa.text("SELECT fields_schema, section_config FROM card_types WHERE key = 'Application'")
    ).fetchone()
    if row is not None and row[0]:
        schema, config = row[0], row[1] or {}
        new_schema = clean_schema(schema)
        if new_schema != schema:
            new_config = clean_config(_names(schema), _names(new_schema), config)
            conn.execute(
                sa.text(
                    "UPDATE card_types SET fields_schema = CAST(:s AS jsonb), "
                    "section_config = CAST(:c AS jsonb) WHERE key = 'Application'"
                ),
                {"s": json.dumps(new_schema), "c": json.dumps(new_config)},
            )
    conn.execute(
        sa.text(
            "UPDATE cards SET attributes = attributes - CAST(:keys AS text[]) "
            "WHERE type = 'Application' AND jsonb_exists_any(attributes, CAST(:keys AS text[]))"
        ),
        {"keys": list(REMOVED_FIELDS)},
    )
    _clean_surveys(conn)


def _clean_surveys(conn: sa.Connection) -> None:
    surveys = conn.execute(
        sa.text("SELECT id, fields FROM surveys WHERE target_type_key = 'Application'")
    ).fetchall()
    for survey_id, fields in surveys:
        if not isinstance(fields, list):
            continue
        kept = [f for f in fields if not (isinstance(f, dict) and f.get("key") in REMOVED_FIELDS)]
        if kept != fields:
            conn.execute(
                sa.text("UPDATE surveys SET fields = CAST(:f AS jsonb) WHERE id = :id"),
                {"f": json.dumps(kept), "id": survey_id},
            )
    conn.execute(
        sa.text(
            "UPDATE survey_responses SET responses = responses - CAST(:keys AS text[]) "
            "WHERE survey_id IN (SELECT id FROM surveys WHERE target_type_key = 'Application') "
            "AND jsonb_exists_any(responses, CAST(:keys AS text[]))"
        ),
        {"keys": list(REMOVED_FIELDS)},
    )


def downgrade() -> None:
    # The data is gone, and re-adding the fields would only be re-removed by the seed.
    pass
