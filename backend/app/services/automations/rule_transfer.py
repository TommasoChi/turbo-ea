"""Whether a rule coming in a workspace transfer may be stored."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from . import model

#: The width of ``automations_rules.template_key``.
MAX_TEMPLATE_KEY_LENGTH = 100


def transfer_problem(values: dict[str, Any]) -> str | None:
    """Why the row is not a rule the editor could have saved, or ``None``. The reason names a
    problem code or a field, never a value from the file."""
    # Imported here: ``audit_log`` imports ``workspace_io``, which imports this module.
    from app.schemas.automations import RuleIn

    from .rule_service import DEFINITION_KEYS

    key = values.get("template_key")
    if key is not None and not (isinstance(key, str) and len(key) <= MAX_TEMPLATE_KEY_LENGTH):
        return "invalid rule: template_key"
    definition = values.get("definition")
    if not isinstance(definition, dict):
        return "invalid rule: definition"
    try:
        RuleIn.model_validate(
            {
                **definition,
                "name": values.get("name"),
                "description": values.get("description", ""),
                "subject_type": values.get("subject_type"),
            }
        )
    except ValidationError as e:
        where = ".".join(str(part) for part in e.errors()[0]["loc"])
        return f"invalid rule: {where or 'definition'}"
    # The raw name, not the one the schema trimmed: the column takes what the file holds.
    if problems := [*model.identity_problems(values), *model.structure_problems(definition)]:
        return f"invalid rule: {problems[0].code}"
    if set(definition) != set(DEFINITION_KEYS):
        return "invalid rule: definition"
    return None
