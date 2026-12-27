"""OpenAPI metadata for lengths already defined by storage or a serializer."""

from typing import Annotated

from pydantic import Field
from pydantic.fields import FieldInfo


def documented_length(limit: int) -> FieldInfo:
    """Describe the stored string without changing normalization or validation order."""
    metadata: FieldInfo = Field(json_schema_extra={"maxLength": limit})
    return metadata


# Output only. These serializers use str(uuid) and datetime.isoformat()
# with UTC / whole-minute offsets. Neither bound applies to raw request IDs.
SerializedUUID = Annotated[str, documented_length(36)]
SerializedTimestamp = Annotated[str, documented_length(32)]
