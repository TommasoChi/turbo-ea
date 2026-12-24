"""Contracts for instance settings."""

from typing import Annotated

from pydantic import (
    BaseModel,
    Field,
    ValidationError,
    ValidatorFunctionWrapHandler,
    field_validator,
)

_Tagline = Annotated[str, Field(max_length=200)]
_HelpText = Annotated[str, Field(max_length=500)]
_HelpLink = Annotated[str, Field(max_length=300)]


class LoginBrandingPayload(BaseModel):
    login_tagline: _Tagline = ""
    login_tagline_hidden: bool = False
    login_help_text: _HelpText = ""
    login_help_link: _HelpLink = ""


class LoginBrandingResponse(BaseModel):
    """The subset of instance settings available on the sign-in page."""

    login_tagline: _Tagline
    login_tagline_hidden: bool
    login_help_text: _HelpText
    login_help_link: _HelpLink
    smtp_configured: bool

    @field_validator("login_tagline", "login_help_text", "login_help_link", mode="wrap")
    @classmethod
    def hide_oversized_legacy_values(cls, value: str, handler: ValidatorFunctionWrapHandler) -> str:
        # Never truncate a URL. Admins can still see and correct the original via bootstrap.
        try:
            validated: str = handler(value)
            return validated
        except ValidationError as exc:
            if exc.errors()[0]["type"] == "string_too_long":
                return ""
            raise
