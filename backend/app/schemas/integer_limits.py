"""Validated integer inputs and documentation-only ranges for response fields."""

from typing import Annotated

from pydantic import Field, JsonValue
from pydantic.fields import FieldInfo

INT32_MIN = -(2**31)
INT32_MAX = 2**31 - 1
JS_SAFE_INTEGER = 2**53 - 1

SortOrder = Annotated[int, Field(ge=INT32_MIN, le=INT32_MAX, json_schema_extra={"format": "int32"})]
# Row keys and numeric revision ranks must remain exact in the JavaScript importer.
ImportInteger = Annotated[
    int, Field(ge=-JS_SAFE_INTEGER, le=JS_SAFE_INTEGER, json_schema_extra={"format": "int64"})
]


def output_range(minimum: int, maximum: int) -> FieldInfo:
    """Describe an existing response range without adding validation to historical data."""
    if not -(2**63) <= minimum <= maximum < 2**63:
        raise ValueError("Expected ordered signed 64-bit bounds")
    width = "int32" if INT32_MIN <= minimum and maximum <= INT32_MAX else "int64"
    # FastAPI converts schema bounds to floats. Keep exact values until OpenAPI export.
    extra: dict[str, JsonValue] = {"minimum": minimum, "maximum": maximum, "format": width}
    if minimum < -JS_SAFE_INTEGER or maximum > JS_SAFE_INTEGER:
        extra["x-output-bounds"] = [minimum, maximum]
    metadata: FieldInfo = Field(json_schema_extra=extra)
    return metadata


# PostgreSQL COUNT and Python collection lengths are non-negative signed 64-bit values.
OutputCount = Annotated[int, output_range(0, 2**63 - 1)]
OutputInt32 = Annotated[int, output_range(INT32_MIN, INT32_MAX)]
OutputNonNegativeInt32 = Annotated[int, output_range(0, INT32_MAX)]
OutputInt64 = Annotated[int, output_range(-(2**63), 2**63 - 1)]
OutputImportInteger = Annotated[int, output_range(-JS_SAFE_INTEGER, JS_SAFE_INTEGER)]


def next_sort_order(current: int | None, *, step: int = 1) -> int:
    """These order columns allow ties when the last available position is taken."""
    return min((current or 0) + step, INT32_MAX)
