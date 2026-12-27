"""Byte caps shared between request contracts and their runtime checks."""

from typing import Annotated

from pydantic import AfterValidator, Field
from pydantic.config import JsonDict

MAX_REPORT_THUMBNAIL_BYTES = 2 * 1024 * 1024
MAX_XML_BYTES = 10 * 1024 * 1024
MAX_SNAPSHOT_BYTES = 40 * 1024 * 1024
XML_LIMITS: JsonDict = {"maxLength": MAX_XML_BYTES, "x-maxBytes": MAX_XML_BYTES}
# Existing parsers report invalid XML after authorization, including validation issues on HTTP 200.
XmlInput = Annotated[str, Field(json_schema_extra=XML_LIMITS)]


def utf8_size(value: str) -> int:
    return len(value.encode("utf-8", "replace"))


def optional_preview(limit: int) -> AfterValidator:
    """A generated preview is expendable. Keep the report or diagram if it is too large."""
    return AfterValidator(lambda value: value if utf8_size(value) <= limit else None)
