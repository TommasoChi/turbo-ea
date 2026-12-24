import pytest

from app.services import survey_apply as sa
from tests.api.survey_yearly_support import COST_FIELD, LICENSE_FIELD
from tests.conftest import create_card_type

CASES = [
    pytest.param(COST_FIELD, "cost_items", id="costs"),
    pytest.param(LICENSE_FIELD, "licenses", id="licenses"),
]


def test_predicates():
    assert sa.is_cost_items_field(COST_FIELD)
    assert sa.is_licenses_field(LICENSE_FIELD)
    assert not sa.is_cost_items_field(LICENSE_FIELD)
    assert not sa.is_licenses_field(COST_FIELD)
    assert not sa.is_cost_items_field({**COST_FIELD, "key": "other"})
    assert not sa.is_licenses_field({**LICENSE_FIELD, "key": "other"})
    assert not sa.is_cost_items_field({"key": "costs:items"})
    assert not sa.is_licenses_field("licenses:items")
    assert sa.COST_ITEMS_KEY == "costs:items" and sa.LICENSES_KEY == "licenses:items"


@pytest.mark.parametrize(("field", "kind"), CASES)
async def test_validate_accepts_the_kind_on_application(db, field, kind):
    await create_card_type(db, key="Application")
    await sa.validate_field_rows(db, "Application", [field])


@pytest.mark.parametrize(("field", "kind"), CASES)
async def test_validate_refuses_the_kind_on_other_type(db, field, kind):
    await create_card_type(db, key="Process", label="Process")
    with pytest.raises(sa.SurveyFieldError) as error:
        await sa.validate_field_rows(db, "Process", [field])
    assert str(error.value) == f"Process cards have no {kind} to ask for"


@pytest.mark.parametrize(("field", "kind"), CASES)
async def test_validate_refuses_the_kind_with_wrong_key(db, field, kind):
    await create_card_type(db, key="Application")
    with pytest.raises(sa.SurveyFieldError) as error:
        await sa.validate_field_rows(db, "Application", [{**field, "key": "x:items"}])
    assert str(error.value) == f"A {kind} field must use the key {field['key']}"


@pytest.mark.parametrize(("field", "kind"), CASES)
async def test_validate_refuses_the_kind_twice(db, field, kind):
    await create_card_type(db, key="Application")
    with pytest.raises(sa.SurveyFieldError) as error:
        await sa.validate_field_rows(db, "Application", [field, dict(field)])
    assert str(error.value) == f"A survey may ask for {kind} only once"
