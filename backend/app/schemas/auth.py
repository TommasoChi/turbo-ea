from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.string_limits import SerializedUUID, documented_length

MAX_ADDRESS_BYTES = 254

AccountEmail = Annotated[
    EmailStr,
    Field(
        description=(
            f"The email address is limited to {MAX_ADDRESS_BYTES} UTF-8 bytes. "
            "An optional display name counts only toward the input character limit."
        ),
        json_schema_extra={"x-maxAddressBytes": MAX_ADDRESS_BYTES},
    ),
]


class ForgotPasswordRequest(BaseModel):
    email: str = Field(
        description=(
            f"Addresses longer than {MAX_ADDRESS_BYTES} UTF-8 bytes are treated as empty "
            "and receive the same generic response."
        ),
        json_schema_extra={"maxLength": MAX_ADDRESS_BYTES, "x-maxAddressBytes": MAX_ADDRESS_BYTES},
    )

    @field_validator("email")
    @classmethod
    def normalize_for_lookup(cls, value: str) -> str:
        # A validation error would distinguish this request from an unknown account.
        address = value.strip()
        if len(address) > MAX_ADDRESS_BYTES or len(address.encode()) > MAX_ADDRESS_BYTES:
            return ""
        normalized = address.lower()
        return normalized if len(normalized.encode()) <= MAX_ADDRESS_BYTES else ""


def _validate_password_strength(v: str) -> str:
    if len(v) < 10:
        raise ValueError("Password must be at least 10 characters")
    if not any(c.isupper() for c in v):
        raise ValueError("Password must contain at least one uppercase letter")
    if not any(c.isdigit() for c in v):
        raise ValueError("Password must contain at least one digit")
    return v


class RegisterRequest(BaseModel):
    email: AccountEmail
    display_name: str = Field(..., min_length=1, max_length=200)
    password: str

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return _validate_password_strength(v)


class PasswordLinkRequest(BaseModel):
    token: str


class LoginRequest(BaseModel):
    email: AccountEmail
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 -- the OAuth token type, not a secret


class StakeholderCandidateResponse(BaseModel):
    id: SerializedUUID
    display_name: Annotated[str, documented_length(200)]


class UserResponse(BaseModel):
    id: SerializedUUID
    email: Annotated[str, documented_length(320)]
    display_name: Annotated[str, documented_length(200)]
    role: Annotated[str, documented_length(50)]
    role_label: Annotated[str, documented_length(200)] | None = None
    role_color: Annotated[str, documented_length(20)] | None = None
    is_active: bool
    locale: Annotated[str, documented_length(10)] = "en"
    permissions: dict[str, bool] | None = None
    # Per-card-type overrides of the four type-scoped inventory permissions for
    # the effective role: {type_key: {permission: bool}}. Carries only the cells
    # an admin actually set, so the frontend can answer "may I create this
    # type?" without a round-trip per type. Empty for the admin (wildcard) role.
    type_permissions: dict[str, dict[str, bool]] = {}
    ui_preferences: dict | None = None
    # Set when the JWT carries an ``impersonated_role`` claim — the
    # frontend uses this to render the persistent "viewing as X" banner.
    # The ``role`` / ``role_label`` / ``role_color`` / ``permissions``
    # fields above already reflect the impersonated role so the rest of
    # the UI behaves identically to a fresh login as that role.
    impersonated_role: Annotated[str, documented_length(50)] | None = None
    impersonated_role_label: Annotated[str, documented_length(200)] | None = None

    model_config = {"from_attributes": True}


class ImpersonateRequest(BaseModel):
    role: str = Field(..., min_length=1, max_length=64)
