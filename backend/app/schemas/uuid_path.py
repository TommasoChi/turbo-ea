"""UUID string limits for request bodies and parameters parsed after access checks."""

import uuid
from typing import Annotated

from fastapi import Path
from pydantic import Field
from pydantic.config import JsonDict

from app.schemas.string_limits import documented_length

# The longest supported form is urn:uuid: followed by a hyphenated UUID.
MAX_UUID_CHARS = 45
_UUID_SCHEMA: JsonDict = {"format": "uuid", "maxLength": MAX_UUID_CHARS}
UUIDString = Annotated[str, Field(max_length=MAX_UUID_CHARS)]
UUIDPath = Annotated[str, Path(json_schema_extra=_UUID_SCHEMA)]
UUIDQuery = Annotated[str, Field(json_schema_extra=_UUID_SCHEMA)]
# Bulk writers report invalid IDs per row instead of rejecting the whole request.
UUIDBulkItem = Annotated[str, documented_length(MAX_UUID_CHARS)]

# Aggregate character budget, large enough for 500 URNs and their separators.
# Each individual UUID still has its own limit.
MAX_UUID_CSV_CHARS = 65_535
UUIDCSV = Annotated[str, documented_length(MAX_UUID_CSV_CHARS)]


def uuid_too_long(value: str | None) -> bool:
    """Enforce the length even when a query filter will be ignored, without parsing it."""
    return value is not None and len(value) > MAX_UUID_CHARS


def parse_path_uuid(value: str) -> uuid.UUID:
    """Bound the input before UUID() strips arbitrary numbers of hyphens."""
    if uuid_too_long(value):
        raise ValueError("UUID path parameter is too long")
    return uuid.UUID(value)
