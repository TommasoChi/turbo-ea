"""Application Owner is a built-in field, derived from the owning Organization."""

from __future__ import annotations

from sqlalchemy import delete, select

from app.models.calculation import Calculation
from app.services.calculation_engine import _DotDict, _evaluate_formula, base_context_roots
from app.services.default_calculations import APPLICATION_OWNER_FORMULA
from app.services.seed import TYPES, seed_metamodel


def _org(name: str, usage: str) -> _DotDict:
    return _DotDict({"name": name, "rel_attributes": _DotDict({"usageType": usage})})


def _owner_of(*orgs: _DotDict):
    ctx = base_context_roots(data=_DotDict({}))
    ctx["relations"] = _DotDict({"relOrgToApp": list(orgs)})
    return _evaluate_formula(APPLICATION_OWNER_FORMULA, ctx)


def test_formula_is_the_agreed_one():
    assert APPLICATION_OWNER_FORMULA == (
        'owners = PLUCK(FILTER(relations.relOrgToApp, "rel_attributes.usageType", "owner"), '
        '"name")\n'
        "IF(COUNT(owners) > 0, owners[0], None)"
    )


def test_owner_organization_name_is_the_result():
    assert _owner_of(_org("Acme", "user"), _org("Globex", "owner")) == "Globex"


def test_no_owner_gives_none():
    assert _owner_of(_org("Acme", "user")) is None
    assert _owner_of() is None


def test_two_owners_give_the_first():
    assert _owner_of(_org("First", "owner"), _org("Second", "owner")) == "First"


def test_application_seed_has_the_owner_field_in_application_information():
    app = next(t for t in TYPES if t["key"] == "Application")
    section = next(s for s in app["fields_schema"] if s["section"] == "Application Information")
    field = next(f for f in section["fields"] if f["key"] == "applicationOwner")
    assert (field["label"], field["type"], field["weight"]) == ("Application Owner", "text", 0)
    assert set(field["translations"]) == {"de", "fr", "es", "it", "pt", "zh", "ru", "da", "ar"}


async def _owner_calculations(db) -> list[Calculation]:
    return list(
        (
            await db.execute(
                select(Calculation).where(
                    Calculation.target_type_key == "Application",
                    Calculation.target_field_key == "applicationOwner",
                )
            )
        ).scalars()
    )


async def test_seed_creates_the_inactive_calculation_once(db):
    await seed_metamodel(db)
    await seed_metamodel(db)
    (calc,) = await _owner_calculations(db)
    assert calc.is_active is False
    assert calc.formula == APPLICATION_OWNER_FORMULA


async def test_an_admin_who_deleted_the_calculation_does_not_get_it_back(db):
    await seed_metamodel(db)
    await db.execute(delete(Calculation))
    await db.flush()
    await seed_metamodel(db)
    assert await _owner_calculations(db) == []


async def test_seed_leaves_an_existing_calculation_of_that_target_alone(db):
    db.add(
        Calculation(
            name="Mine",
            target_type_key="Application",
            target_field_key="applicationOwner",
            formula="1",
            is_active=False,
        )
    )
    await db.flush()
    await seed_metamodel(db)
    (calc,) = await _owner_calculations(db)
    assert (calc.name, calc.formula, calc.is_active) == ("Mine", "1", False)
