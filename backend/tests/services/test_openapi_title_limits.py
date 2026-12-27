"""PPM and promotion requests cap new titles while old PPM rows remain readable."""

import pytest
from pydantic import ValidationError

from app.schemas import ppm
from app.schemas.risk import RiskPromoteRequest

_CREATE = (ppm.PpmRiskCreate, ppm.PpmTaskCreate, ppm.PpmWbsCreate)
_OPTIONAL = (ppm.PpmRiskUpdate, ppm.PpmTaskUpdate, ppm.PpmWbsUpdate, RiskPromoteRequest)


@pytest.mark.parametrize("model", _CREATE + _OPTIONAL)
def test_input_title_character_limit(model):
    title = "\u00e8" * 500
    assert model(title=title).title == title
    assert model(title="").title == ""
    with pytest.raises(ValidationError) as error:
        model(title=title + "x")
    (issue,) = error.value.errors()
    assert issue["loc"] == ("title",)
    assert issue["type"] == "string_too_long"
    schema = model.model_json_schema()["properties"]["title"]
    text = next(s for s in schema.get("anyOf", [schema]) if s["type"] == "string")
    assert text["maxLength"] == 500


@pytest.mark.parametrize("model", _CREATE)
@pytest.mark.parametrize("payload", [{}, {"title": None}])
def test_ppm_create_still_requires_a_string_title(model, payload):
    with pytest.raises(ValidationError) as error:
        model(**payload)
    assert error.value.errors()[0]["loc"] == ("title",)


@pytest.mark.parametrize("model", _OPTIONAL)
def test_optional_title_distinguishes_omission_from_null(model):
    assert model().model_dump(exclude_unset=True) == {}
    assert model(title=None).model_dump(exclude_unset=True) == {"title": None}


@pytest.mark.parametrize(
    ("model", "fields"),
    (
        (
            ppm.PpmRiskOut,
            dict(
                probability=3, impact=3, risk_score=9, mitigation=None, owner_id=None, status="open"
            ),
        ),
        (
            ppm.PpmTaskOut,
            dict(
                status="todo",
                priority="medium",
                assignee_id=None,
                due_date=None,
                sort_order=0,
                tags=[],
            ),
        ),
        (ppm.PpmWbsOut, dict(parent_id=None, start_date=None, end_date=None, sort_order=0)),
    ),
)
def test_ppm_output_preserves_legacy_titles(model, fields):
    title = "x" * 501
    row = model(
        id="item",
        initiative_id="initiative",
        title=title,
        description=None,
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
        **fields,
    )
    assert row.model_dump()["title"] == title
    assert "maxLength" not in model.model_json_schema()["properties"]["title"]
