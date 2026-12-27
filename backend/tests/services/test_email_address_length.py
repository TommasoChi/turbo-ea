"""An address occupies UTF-8 bytes. EmailStr also accepts a separate display name."""

import pytest
from pydantic import ValidationError

from app.api.v1.auth import ForgotPasswordRequest
from app.api.v1.users import UserCreate, UserUpdate
from app.main import app
from app.schemas.auth import LoginRequest, RegisterRequest

_DOMAIN = ".".join(("b" * 62, "c" * 62, "d" * 60, "com"))
_ADDRESS = "\u00e9" + "a" * 61 + "@" + _DOMAIN


@pytest.mark.parametrize("model", [LoginRequest, RegisterRequest, UserCreate, UserUpdate])
def test_account_address_limit_excludes_display_name(model):
    assert len(_ADDRESS.encode()) == 254
    data = {"display_name": "Name", "password": "TestPassword1"}
    assert model.model_validate({**data, "email": f"Name <{_ADDRESS}>"}).email == _ADDRESS
    with pytest.raises(ValidationError) as error:
        model.model_validate({**data, "email": f"Name <x{_ADDRESS}>"})
    assert error.value.errors()[0]["loc"] == ("email",)


@pytest.mark.parametrize("model", ["LoginRequest", "RegisterRequest", "UserCreate", "UserUpdate"])
def test_account_schema_distinguishes_input_characters_from_address_bytes(model):
    email = app.openapi()["components"]["schemas"][model]["properties"]["email"]
    field = next(item for item in email.get("anyOf", [email]) if item["type"] == "string")
    assert field["format"] == "email"
    assert field["maxLength"] == 2048
    assert field["x-maxAddressBytes"] == 254
    assert "UTF-8" in field["description"]


def test_recovery_documents_bytes_and_characters_without_rejecting_the_request():
    field = app.openapi()["components"]["schemas"]["ForgotPasswordRequest"]["properties"]["email"]
    assert field["maxLength"] == field["x-maxAddressBytes"] == 254
    assert "UTF-8" in field["description"]
    assert ForgotPasswordRequest(email=f" {_ADDRESS} ").email == _ADDRESS
    assert ForgotPasswordRequest(email="x" + _ADDRESS).email == ""
    assert ForgotPasswordRequest(email="x" * 255).email == ""


def test_recovery_does_not_lookup_an_overlong_address_after_case_conversion():
    # Capital dotted I expands by one byte when lowercased.
    address = "\u0130" + _ADDRESS[1:]
    assert len(address.encode()) == 254
    assert len(address.lower().encode()) == 255
    assert ForgotPasswordRequest(email=address).email == ""
