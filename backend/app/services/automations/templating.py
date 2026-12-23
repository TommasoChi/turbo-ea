"""``{{ path }}`` substitution for action text — pure stdlib.

Deliberately not Jinja: an admin-authored template that reaches a
sandbox-capable engine is a needless attack surface, and a governance rule
needs exactly one thing from a template — insert a value. The editor offers
the paths as an **Insert variable** menu, so nobody types braces; this
module only has to resolve them.

Paths resolve against a nested dict (``card.name``, ``card.attributes.cost``,
``change.old``, ``actor.name``, ``today``). A missing path renders as an
empty string, never an error, so a rule keeps running when a card lacks a
value; :func:`variables` lists what a template references so the editor
can flag a path the subject type does not have.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

_VAR = re.compile(r"\{\{\s*([A-Za-z0-9_.\-]+)\s*\}\}")
MAX_TEMPLATE_LENGTH = 4000


def variables(template: str | None) -> list[str]:
    """Every ``{{ path }}`` in the template, in order, deduplicated."""
    seen: list[str] = []
    for m in _VAR.finditer(template or ""):
        if m.group(1) not in seen:
            seen.append(m.group(1))
    return seen


def lookup(path: str, context: dict[str, Any]) -> Any:
    node: Any = context
    for part in path.split("."):
        if isinstance(node, dict):
            node = node.get(part)
        else:
            return None
        if node is None:
            return None
    return node


def _fmt(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (date, datetime)):
        return value.isoformat()[:10]
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (list, tuple, set)):
        return ", ".join(_fmt(v) for v in value)
    if isinstance(value, dict):
        return ", ".join(f"{k}: {_fmt(v)}" for k, v in value.items())
    return str(value)


def render(template: str, context: dict[str, Any]) -> str:
    """Substitute every ``{{ path }}``; unknown paths become ``""``."""
    if not template:
        return ""
    if len(template) > MAX_TEMPLATE_LENGTH:
        raise ValueError(f"template exceeds {MAX_TEMPLATE_LENGTH} characters")
    return _VAR.sub(lambda m: _fmt(lookup(m.group(1), context)), template)
