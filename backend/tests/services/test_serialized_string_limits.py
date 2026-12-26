"""Confirm bounds for IDs emitted as strings, including nullable and list fields."""

import pytest

from app.main import app


@pytest.mark.parametrize(
    ("model", "key"),
    [
        ("CardResponse", "parent_id"),
        ("CardListResponse", "withheld_ids"),
        ("PpmGanttStakeholder", "user_id"),
        ("RelationCreateResponse", "target_id"),
        ("RiskOut", "owner_id"),
        ("RunOut", "execution_id"),
        ("UserResponse", "id"),
        ("SyncRunOut", "mapping_id"),
    ],
)
def test_serialized_uuid(model: str, key: str) -> None:
    field = app.openapi()["components"]["schemas"][model]["properties"][key]
    value = field.get("anyOf", [field])[0]
    assert value.get("items", value)["maxLength"] == 36


def test_serialized_limits_do_not_leak_into_arbitrary_ids_or_dates() -> None:
    models = app.openapi()["components"]["schemas"]
    assert models["RelationCreate"]["properties"]["source_id"]["maxLength"] == 45
    assert models["RelationCreateResponse"]["properties"]["source_id"]["maxLength"] == 36
    assert "maxLength" not in models["PpmPublicGroup"]["properties"]["id"]
    assert models["UserResponse"]["properties"]["email"]["maxLength"] == 320
    assert models["JobOut"]["properties"]["started_at"]["anyOf"][0]["maxLength"] == 32


def test_card_backed_reports_and_published_processes() -> None:
    from app.models.card import Card
    from app.models.process_element import ProcessElement
    from app.services.ppm_build_cost import ERP_ROW_PREFIX

    models = app.openapi()["components"]["schemas"]
    step = models["BpmPublicStep"]["properties"]
    assert step["bpmn_element_id"]["maxLength"] == ProcessElement.bpmn_element_id.type.length
    assert step["name"]["anyOf"][0]["maxLength"] == ProcessElement.name.type.length
    assert step["data_object_name"]["anyOf"][0]["maxLength"] == Card.name.type.length
    assert models["BpmPublicProcess"]["properties"]["id"]["maxLength"] == 36
    assert models["PpmGroupRef"]["properties"]["name"]["maxLength"] == Card.name.type.length
    assert models["PpmBuildCostRow"]["properties"]["id"]["maxLength"] == 36 + len(ERP_ROW_PREFIX)
    assert models["WorkspaceTransferOut"]["properties"]["id"]["maxLength"] == 36


def test_email_address_and_raw_input_have_different_limits() -> None:
    from pydantic import ValidationError

    from app.schemas.auth import LoginRequest

    local = "a" * 64
    domain = ".".join(("b" * 63, "c" * 63, "d" * 57, "org"))
    address = f"{local}@{domain}"
    assert len(address) == 254
    assert LoginRequest(email=f"Name <{address}>", password="").email == address
    with pytest.raises(ValidationError, match="too long"):
        LoginRequest(email=address + "a", password="")
