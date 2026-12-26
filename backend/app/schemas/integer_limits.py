"""Integer ranges for stored order values and spreadsheet imports."""

from typing import Annotated

from pydantic import Field

INT32_MIN = -(2**31)
INT32_MAX = 2**31 - 1
JS_SAFE_INTEGER = 2**53 - 1

SortOrder = Annotated[int, Field(ge=INT32_MIN, le=INT32_MAX, json_schema_extra={"format": "int32"})]
# Row keys and numeric revision ranks must remain exact in the JavaScript importer.
ImportInteger = Annotated[
    int, Field(ge=-JS_SAFE_INTEGER, le=JS_SAFE_INTEGER, json_schema_extra={"format": "int64"})
]


def next_sort_order(current: int | None, *, step: int = 1) -> int:
    """These order columns allow ties when the last available position is taken."""
    return min((current or 0) + step, INT32_MAX)
