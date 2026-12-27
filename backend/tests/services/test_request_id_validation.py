"""Request models enforce the documented identifier limits without truncation."""

from uuid import UUID

import pytest
from pydantic import ValidationError

from app.api.v1 import (
    capability_catalogue,
    principles_catalogue,
    process_catalogue,
    value_stream_catalogue,
)
from app.schemas.archimate_sync import ArchimateSyncApplyRequest
from app.schemas.card import CardBulkUpdate
from app.schemas.turbolens import TurboLensArchitectRequest, TurboLensCommitRequest


def test_bulk_update_bounds_both_ids_and_parent():
    urn = UUID(int=1).urn
    valid = CardBulkUpdate.model_validate({"ids": [urn], "updates": {"parent_id": urn}})
    assert valid.ids == [urn]
    assert valid.updates.parent_id == str(UUID(urn))
    with pytest.raises(ValidationError) as error:
        CardBulkUpdate.model_validate(
            {"ids": [urn, urn + "-"], "updates": {"parent_id": urn + "-"}}
        )
    assert {e["loc"] for e in error.value.errors()} == {("ids", 1), ("updates", "parent_id")}


@pytest.mark.parametrize(
    "model",
    [
        capability_catalogue.ImportRequest,
        process_catalogue.ImportRequest,
        value_stream_catalogue.ImportRequest,
        principles_catalogue.ImportPrinciplesRequest,
    ],
)
def test_catalogue_ids_count_characters_per_item(model):
    key = "é" * 100
    assert model(catalogue_ids=[key]).catalogue_ids == [key]
    with pytest.raises(ValidationError) as error:
        model(catalogue_ids=[key, key + "x"])
    assert error.value.errors()[0]["loc"] == ("catalogue_ids", 1)


def test_archimate_operation_id_fits_a_digest():
    digest = "a" * 64
    payload = {
        "expected_digest": digest,
        "review_fingerprint": digest,
        "snapshot_xml": "<model/>",
        "choices": [{"subject_id": "x", "action": "refresh_name"}],
        "submission_uuid": UUID(int=1),
        "selected_operation_ids": [digest],
    }
    assert ArchimateSyncApplyRequest.model_validate(payload).selected_operation_ids == [digest]
    with pytest.raises(ValidationError) as error:
        ArchimateSyncApplyRequest.model_validate(
            {**payload, "selected_operation_ids": [digest + "a"]}
        )
    assert error.value.errors()[0]["loc"] == ("selected_operation_ids", 0)


def test_turbolens_preserves_provisional_keys_and_bounds_uuid_aliases():
    urn, key = UUID(int=1).urn, "x" * 500
    payload = {
        "assessmentId": urn,
        "initiativeName": "Initiative",
        "startDate": "2026-01-01",
        "endDate": "2026-12-31",
        "selectedCardIds": [key],
        "selectedRelationIndices": [],
        "objectiveIds": [urn],
    }
    assert TurboLensCommitRequest.model_validate(payload).selected_card_ids == [key]
    assert TurboLensArchitectRequest.model_validate({"objectiveIds": [urn]}).objective_ids == [urn]
    with pytest.raises(ValidationError) as error:
        TurboLensCommitRequest.model_validate(
            {
                **payload,
                "assessmentId": urn + "-",
                "selectedCardIds": [key + "x"],
                "objectiveIds": [urn + "-"],
            }
        )
    assert {e["loc"] for e in error.value.errors()} == {
        ("assessmentId",),
        ("selectedCardIds", 0),
        ("objectiveIds", 0),
    }
    with pytest.raises(ValidationError) as error:
        TurboLensArchitectRequest.model_validate({"objectiveIds": [urn + "-"]})
    assert error.value.errors()[0]["loc"] == ("objectiveIds", 0)
