"""Input dates keep Pydantic parsing, including midnight timestamps with offsets."""

from datetime import date, datetime
from typing import Annotated

from pydantic import BeforeValidator, Field

MAX_DATE_CHARS = 64


def check_date_length(value: object) -> object:
    if isinstance(value, str) and len(value) > MAX_DATE_CHARS:
        raise ValueError(f"Date must be at most {MAX_DATE_CHARS} characters")
    return value


DateText = Annotated[str, Field(max_length=MAX_DATE_CHARS)]
DateInput = Annotated[
    date, BeforeValidator(check_date_length), Field(json_schema_extra={"maxLength": MAX_DATE_CHARS})
]
DateTimeInput = Annotated[
    datetime,
    BeforeValidator(check_date_length),
    Field(json_schema_extra={"maxLength": MAX_DATE_CHARS}),
]
