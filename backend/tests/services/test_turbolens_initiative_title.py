"""TurboLens preserves the full initiative name in the card and the draft decision."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.architecture_decision import ArchitectureDecision
from app.models.card import Card
from app.models.turbolens import TurboLensAssessment
from app.schemas.turbolens import TurboLensCommitRequest
from app.services import turbolens_commit


def _request(name):
    return TurboLensCommitRequest.model_validate(
        {
            "assessmentId": str(uuid4()),
            "initiativeName": name,
            "startDate": "2026-01-01",
            "endDate": "2026-12-31",
            "selectedCardIds": [],
            "selectedRelationIndices": [],
        }
    )


def test_initiative_name_schema_matches_card_column():
    schema = TurboLensCommitRequest.model_json_schema()
    assert "initiativeName" in schema["required"]
    assert schema["properties"]["initiativeName"]["maxLength"] == Card.name.type.length == 500


def test_rejects_501_characters_before_commit():
    with pytest.raises(ValidationError) as error:
        _request("x" * 501)
    (issue,) = error.value.errors()
    assert issue["loc"] == ("initiativeName",)
    assert issue["type"] == "string_too_long"


@pytest.mark.parametrize("length", [477, 478, 500])
async def test_commit_preserves_name_and_uses_prefix_only_when_it_fits(monkeypatch, length):
    name = "\u00e8" * (length - 1) + "Z"
    request = _request(name)
    db = AsyncMock(spec=AsyncSession)
    db.get.return_value = TurboLensAssessment(session_data={})
    monkeypatch.setattr(turbolens_commit, "_update_progress", AsyncMock())
    monkeypatch.setattr(turbolens_commit, "lock_new_card_scoring", AsyncMock())
    monkeypatch.setattr(turbolens_commit, "calc_data_quality", AsyncMock(return_value=100))
    monkeypatch.setattr(turbolens_commit, "lock_bo_relation_writes", AsyncMock())
    create = AsyncMock(return_value=SimpleNamespace(id=uuid4(), reference_number="ADR-001"))
    monkeypatch.setattr(turbolens_commit.adr_service, "create_decision", create)

    data = request.model_dump() | {"user_id": str(uuid4())}
    result = await turbolens_commit.execute_commit(db, str(uuid4()), data)

    assert db.add.call_args.args[0].name == name
    assert result["initiative_name"] == name
    assert create.await_args is not None
    title = create.await_args.kwargs["title"]
    assert title == (f"Architecture Decision: {name}" if length == 477 else name)
    assert len(title) <= ArchitectureDecision.title.type.length
