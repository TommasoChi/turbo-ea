"""Application fields retired by migration 209, for importers of older bundles."""

from __future__ import annotations

import copy

RETIRED_FIELDS = ("numberOfUsers", "productName")
_OLD_SECTION = "Cost & Ownership"


def without_retired_fields(type_key: str, schema: list) -> list:
    """The Application schema without the retired fields, and without a "Cost & Ownership"
    section they leave empty. Any other type is returned unchanged."""
    out = copy.deepcopy(schema or [])
    if type_key != "Application":
        return out
    for section in out:
        if isinstance(section, dict) and "fields" in section:
            section["fields"] = [
                f
                for f in section["fields"]
                if not (isinstance(f, dict) and f.get("key") in RETIRED_FIELDS)
            ]
    return [
        s
        for s in out
        if not (isinstance(s, dict) and s.get("section") == _OLD_SECTION and not s.get("fields"))
    ]


def without_retired_attributes(type_key: str, attributes: dict) -> dict:
    if type_key != "Application":
        return attributes
    return {k: v for k, v in attributes.items() if k not in RETIRED_FIELDS}
