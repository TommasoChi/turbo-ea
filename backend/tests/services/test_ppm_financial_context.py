"""The standard values a PML row exposes to its calculated fields."""

from __future__ import annotations

import uuid
from datetime import date
from types import SimpleNamespace

from app.services.ppm_financial_context import cost_standard, financial_standard

FINANCIAL_KEYS = [
    "fiscal_year",
    "category",
    "description",
    "amount",
    "planned",
    "actual",
    "erp",
    "date",
    "invoice_date",
    "invoice_id",
]
BUDGET_KEYS = [
    "budget.amount",
    "budget.fiscal_year",
    "budget.category",
    "budget.description",
    "budget.provider",
    "budget.initiative.id",
    "budget.initiative.name",
    "budget.initiative.type",
]
VIEW = {"effective_provider_context": "eff", "budget_provider_context": "bud"}


def _budget(initiative_id):
    return SimpleNamespace(
        amount=100, fiscal_year=2026, category="capex", description="B", initiative_id=initiative_id
    )


def _initiative():
    return SimpleNamespace(id=uuid.uuid4(), name="Alpha", type="Initiative")


def test_financial_standard_reads_every_key_and_dates_become_iso_strings():
    row = SimpleNamespace(
        fiscal_year=2026,
        category="opex",
        description="D",
        amount=5,
        planned=6,
        actual=7,
        erp=8,
        date=date(2026, 3, 1),
        invoice_date=date(2026, 3, 2),
        invoice_id="INV-1",
    )
    assert financial_standard(row) == {
        "fiscal_year": 2026,
        "category": "opex",
        "description": "D",
        "amount": 5,
        "planned": 6,
        "actual": 7,
        "erp": 8,
        "date": "2026-03-01",
        "invoice_date": "2026-03-02",
        "invoice_id": "INV-1",
    }


def test_financial_standard_of_nothing_has_every_key_set_to_none():
    assert financial_standard(None) == dict.fromkeys(FINANCIAL_KEYS)
    assert list(financial_standard(None)) == FINANCIAL_KEYS


def test_cost_standard_exposes_the_budget_its_initiative_and_both_providers():
    initiative = _initiative()
    standard = cost_standard(SimpleNamespace(actual=3), _budget(initiative.id), initiative, VIEW)
    assert standard["actual"] == 3
    assert {k: standard[k] for k in BUDGET_KEYS} == {
        "budget.amount": 100,
        "budget.fiscal_year": 2026,
        "budget.category": "capex",
        "budget.description": "B",
        "budget.provider": "bud",
        "budget.initiative.id": str(initiative.id),
        "budget.initiative.name": "Alpha",
        "budget.initiative.type": "Initiative",
    }
    assert standard["provider.effective"] == "eff"
    assert standard["provider.budget"] == "bud"
    assert set(standard) == set(FINANCIAL_KEYS) | set(BUDGET_KEYS) | {
        "provider.effective",
        "provider.budget",
    }


def test_cost_standard_without_a_budget_line_has_every_budget_key_none():
    standard = cost_standard(SimpleNamespace(), None, _initiative(), VIEW)
    assert {k: standard[k] for k in BUDGET_KEYS} == dict.fromkeys(BUDGET_KEYS)
    assert standard["provider.budget"] == "bud"
    assert standard["provider.effective"] == "eff"


def test_cost_standard_hides_an_initiative_that_is_not_the_budgets_own():
    standard = cost_standard(SimpleNamespace(), _budget(uuid.uuid4()), _initiative(), VIEW)
    assert standard["budget.amount"] == 100
    assert standard["budget.provider"] == "bud"
    for key in ("id", "name", "type"):
        assert standard[f"budget.initiative.{key}"] is None


def test_cost_standard_without_an_initiative_has_no_initiative_values():
    standard = cost_standard(SimpleNamespace(), _budget(uuid.uuid4()), None, VIEW)
    for key in ("id", "name", "type"):
        assert standard[f"budget.initiative.{key}"] is None
