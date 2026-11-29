"""The Build cost report's Radar data: the field catalogue and the per-line values."""

from __future__ import annotations

import uuid
from datetime import date

import pytest

from app.core.permissions import VIEWER_PERMISSIONS
from app.models.card_type import CardType
from app.models.ppm_cost_line import PpmBudgetLine, PpmCostLine
from app.models.ppm_invoice import PpmInvoice
from app.schemas.ppm_fields import PmlSectionConfig
from app.services import ppm_build_cost_radar
from app.services.permission_service import PermissionService
from app.services.ppm_build_cost import aggregate, radar_lines
from app.services.ppm_build_cost_radar import (
    build_catalogue,
    initiative_fields,
    project_line_fields,
)
from app.services.ppm_providers import project_providers
from app.services.ppm_timeline import visible_field_values
from tests.conftest import (
    create_budget_line,
    create_card,
    create_card_type,
    create_cost_line,
    create_invoice,
    create_role,
    create_user,
)


def _select(key, *ids, hidden=()):
    return {
        "key": key,
        "type": "single_select",
        "options": [{"key": i, "label": i.title(), **({"hidden": i in hidden})} for i in ids],
    }


def _initiative(fields_schema, **kw) -> CardType:
    return CardType(
        key="Initiative",
        label="Initiative",
        fields_schema=fields_schema,
        section_config=kw.get("section_config", {}),
        subtypes=kw.get("subtypes", []),
    )


def _cfg(*fields: dict, provider_source=None) -> PmlSectionConfig:
    return PmlSectionConfig.model_validate(
        {
            "fields": [{"label": f["key"].title(), **f} for f in fields],
            "provider_source": provider_source,
        }
    )


def _text_calc(key, expression="x", inputs=None, **kw):
    return {
        "key": key,
        "kind": "calculated",
        "calculation": {
            "result_type": "text",
            "inputs": inputs or {"x": "tier"},
            "expression": expression,
        },
        **kw,
    }


TIER = {
    "key": "tier",
    "kind": "select",
    "options": [{"id": "gold", "label": "Gold"}, {"id": "old", "label": "Old", "active": False}],
}
EMPTY = _cfg()


def _keys(fields):
    return [f.key for f in fields]


def test_catalogue_offers_initiative_single_selects_of_visible_sections():
    schema = [
        {
            "section": "Info",
            "fields": [
                _select("kind", "a", "b", hidden=("b",)),
                {"key": "tags", "type": "multiple_select", "options": [{"key": "t", "label": "T"}]},
                {"key": "flag", "type": "boolean"},
            ],
        },
        {"section": "Secret", "fields": [_select("secret", "z")]},
    ]
    initiative = _initiative(schema, section_config={"custom:1": {"hidden": True}})
    spokes = build_catalogue(
        initiative, EMPTY, EMPTY, organization=False, provider=True
    ).spoke_fields
    assert _keys(spokes) == ["initiative:kind"]
    kind = spokes[0]
    assert kind.source == "initiative"
    assert [(o.id, o.label, o.active) for o in kind.options] == [
        ("a", "A", True),
        ("b", "B", False),
    ]


def test_catalogue_skips_section_layout_hidden_fields():
    schema = [{"section": "Info", "fields": [_select("kind", "a"), _select("area", "x")]}]
    initiative = _initiative(schema, section_config={"custom:0": {"hidden_fields": ["area"]}})
    spokes = build_catalogue(
        initiative, EMPTY, EMPTY, organization=False, provider=True
    ).spoke_fields
    assert _keys(spokes) == ["initiative:kind"]


def test_catalogue_offers_organization_and_provider_only_when_available():
    initiative = _initiative([])
    none = build_catalogue(initiative, EMPTY, EMPTY, organization=False, provider=True)
    assert none.spoke_fields == []
    source = {"budget_field_key": "origin"}
    cfg = _cfg(provider_source=source)
    both = build_catalogue(initiative, EMPTY, cfg, organization=True, provider=True)
    assert _keys(both.spoke_fields) == ["provider", "organization"]
    unreadable = build_catalogue(initiative, EMPTY, cfg, organization=True, provider=False)
    assert _keys(unreadable.spoke_fields) == ["organization"]
    assert [(f.source, f.options) for f in both.spoke_fields] == [
        ("provider", []),
        ("organization", []),
    ]


def test_catalogue_series_select_and_text_calculated_only():
    budget = _cfg(
        TIER,
        _text_calc("label_calc"),
        {"key": "amt", "kind": "number"},
        {"key": "ref", "kind": "card_reference", "card_type": "Provider"},
        {
            "key": "num_calc",
            "kind": "calculated",
            "calculation": {"result_type": "number", "expression": "1"},
        },
        {**TIER, "key": "retired", "active": False},
    )
    cost = _cfg({**TIER, "key": "phase"})
    series = build_catalogue(
        _initiative([]), budget, cost, organization=False, provider=True
    ).series_fields
    assert _keys(series) == ["category", "budget:tier", "budget:label_calc", "cost_item:phase"]
    assert [f.source for f in series] == ["category", "budget", "budget", "cost_item"]
    assert series[2].options == []


def test_catalogue_keeps_inactive_pml_options_flagged():
    series = build_catalogue(
        _initiative([]), _cfg(TIER), EMPTY, organization=False, provider=True
    ).series_fields
    tier = next(f for f in series if f.key == "budget:tier")
    assert [(o.id, o.label, o.active) for o in tier.options] == [
        ("gold", "Gold", True),
        ("old", "Old", False),
    ]


def test_initiative_fields_read_visible_option_keys_only():
    schema = [{"section": "Info", "fields": [_select("kind", "a", "b"), _select("area", "x")]}]
    initiative = _initiative(
        schema,
        section_config={"custom:0": {"hidden_fields": ["area"]}},
        subtypes=[{"key": "prog", "hidden_fields": ["kind"]}],
    )
    catalogue = build_catalogue(initiative, EMPTY, EMPTY, organization=False, provider=True)
    card = create_card_obj({"kind": "b", "area": "x"})
    assert initiative_fields(card, initiative, catalogue) == {"initiative:kind": "b"}
    card.attributes = {"kind": "gone"}
    assert initiative_fields(card, initiative, catalogue) == {"initiative:kind": None}
    card.attributes = {"kind": "a"}
    card.subtype = "prog"
    assert initiative_fields(card, initiative, catalogue) == {"initiative:kind": None}


def test_visible_field_values_filter_by_type():
    from app.models.card import Card

    schema = [{"section": "Info", "fields": [_select("kind", "a"), {"key": "d", "type": "date"}]}]
    card = Card(attributes={"kind": "a", "d": "2025-01-02"}, subtype=None)
    assert visible_field_values(card, _initiative(schema), ["kind", "d"], "single_select") == {
        "kind": "a"
    }


def create_card_obj(attributes):
    from app.models.card import Card

    return Card(attributes=attributes, subtype=None)


# ── per-line values ────────────────────────────────────────────────────────────────


async def _lines(db, *, budget_values=None, cost_values=None, with_budget=True):
    initiative = await create_card(db, card_type="Initiative", name="Alpha")
    budget = await create_budget_line(
        db, initiative_id=initiative.id, fiscal_year=2026, amount=100, field_values=budget_values
    )
    cost = await create_cost_line(
        db,
        initiative_id=initiative.id,
        budget_line_id=budget.id if with_budget else None,
        actual=10,
        date=date(2026, 3, 1),
    )
    cost.field_values = cost_values or {}
    invoice = await create_invoice(
        db,
        initiative_id=initiative.id,
        cost_item_id=cost.id,
        invoice_date=date(2026, 3, 2),
        amount=4,
    )
    await db.flush()
    return initiative, budget, cost, invoice


async def _fields(db, user, initiative, budget, cost, budget_cfg, cost_cfg):
    budget_view: dict = {}
    cost_view = await project_providers(
        db, user, cost_cfg, [budget], [cost], budget_projection=budget_view
    )
    return (
        await project_line_fields(
            db,
            user,
            budget_config=budget_cfg,
            cost_config=cost_cfg,
            budgets=[budget],
            costs=[cost],
            cost_view=cost_view,
            initiatives={initiative.id: initiative},
        ),
        budget_view,
        cost_view,
    )


async def test_cost_inherits_budget_values_and_invoice_inherits_both(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_card_type(db, key="Initiative", label="Initiative")
    user = await create_user(db, role="admin")
    budget_cfg = _cfg(TIER, _text_calc("echo"))
    cost_cfg = _cfg({**TIER, "key": "phase", "options": [{"id": "run", "label": "Run"}]})
    initiative, budget, cost, invoice = await _lines(
        db, budget_values={"tier": "gold"}, cost_values={"phase": "run"}
    )
    fields, budget_view, cost_view = await _fields(
        db, user, initiative, budget, cost, budget_cfg, cost_cfg
    )
    assert fields[budget.id] == {"budget:tier": "gold", "budget:echo": "gold"}
    assert fields[cost.id] == {
        "budget:tier": "gold",
        "budget:echo": "gold",
        "cost_item:phase": "run",
    }
    rows = aggregate(
        [budget],
        [cost],
        [invoice],
        budget_view=budget_view,
        cost_view=cost_view,
        picks=set(),
        fiscal_year=2026,
        current=2026,
        start_month=1,
        line_fields=fields,
    ).rows
    by_kind = {r.kind: r.fields for r in rows}
    assert by_kind["budget"] == fields[budget.id]
    assert by_kind["cost"] == fields[cost.id]
    assert by_kind["invoice"] == fields[cost.id]


async def test_cost_without_budget_line_reads_unspecified_budget_values(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_card_type(db, key="Initiative", label="Initiative")
    user = await create_user(db, role="admin")
    initiative, budget, cost, _ = await _lines(
        db, budget_values={"tier": "gold"}, with_budget=False
    )
    fields, _, _ = await _fields(db, user, initiative, budget, cost, _cfg(TIER), _cfg())
    assert fields[cost.id] == {"budget:tier": None}


async def test_unavailable_calculation_reads_none(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_role(db, key="scoped", permissions={**VIEWER_PERMISSIONS})
    await create_card_type(db, key="Initiative", label="Initiative")
    await create_card_type(
        db,
        key="Organization",
        label="Organization",
        role_permissions={"scoped": {"inventory.view": False}},
    )
    PermissionService.invalidate_type_permission_cache()
    org = await create_card(db, card_type="Organization", name="Hidden org")
    admin = await create_user(db, role="admin", email="a@test.com")
    scoped = await create_user(db, role="scoped", email="s@test.com")
    cfg = _cfg(
        {
            "key": "org",
            "kind": "card_reference",
            "card_type": "Organization",
            "default": str(org.id),
        },
        {
            "key": "verdict",
            "kind": "calculated",
            "calculation": {
                "result_type": "text",
                "inputs": {"o": "org"},
                "rules": [
                    {"when": {"op": "eq", "input": "o", "value": str(org.id)}, "then": "yes"}
                ],
                "fallback": "no",
            },
        },
    )
    initiative, budget, cost, _ = await _lines(db, budget_values={"org": str(org.id)})
    seen_by_admin, _, _ = await _fields(db, admin, initiative, budget, cost, cfg, _cfg())
    seen_by_scoped, _, _ = await _fields(db, scoped, initiative, budget, cost, cfg, _cfg())
    assert seen_by_admin[budget.id] == {"budget:verdict": "yes"}
    assert seen_by_scoped[budget.id] == {"budget:verdict": None}
    assert str(org.id) not in str(seen_by_scoped)


async def test_cost_calculation_sees_budget_initiative_and_effective_provider(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_card_type(db, key="Initiative", label="Initiative")
    await create_card_type(db, key="Provider", label="Provider")
    user = await create_user(db, role="admin")
    provider = await create_card(db, card_type="Provider", name="Vendor")
    cost_cfg = _cfg(
        _text_calc("cat", inputs={"x": "budget.category"}),
        _text_calc("who", inputs={"x": "budget.initiative.name"}),
        _text_calc("vendor", inputs={"x": "provider.effective"}),
        provider_source={"budget_field_key": "origin"},
    )
    initiative, budget, cost, _ = await _lines(db, budget_values={"origin": str(provider.id)})
    fields, _, _ = await _fields(db, user, initiative, budget, cost, _cfg(), cost_cfg)
    assert fields[cost.id] == {
        "cost_item:cat": "capex",
        "cost_item:who": "Alpha",
        "cost_item:vendor": str(provider.id),
    }


def test_radar_lines_keep_only_what_can_feed_a_row_of_the_year():
    def budget(year):
        return PpmBudgetLine(id=uuid.uuid4(), fiscal_year=year)

    def cost(when, budget_line=None):
        return PpmCostLine(id=uuid.uuid4(), date=when, budget_line_id=budget_line)

    parent_other_year, in_year, other_year = budget(2024), budget(2026), budget(2025)
    c_in = cost(date(2026, 3, 1), parent_other_year.id)
    c_out = cost(date(2025, 3, 1), other_year.id)
    c_invoiced = cost(date(2025, 4, 1))
    invoices = [
        PpmInvoice(id=uuid.uuid4(), cost_item_id=c_invoiced.id, invoice_date=date(2026, 5, 1)),
        PpmInvoice(id=uuid.uuid4(), cost_item_id=c_out.id, invoice_date=date(2025, 5, 1)),
    ]
    budgets, costs = radar_lines(
        [parent_other_year, in_year, other_year],
        [c_in, c_out, c_invoiced],
        invoices,
        fiscal_year=2026,
        current=2026,
        start_month=1,
    )
    assert {c.id for c in costs} == {c_in.id, c_invoiced.id}
    assert {b.id for b in budgets} == {parent_other_year.id, in_year.id}
    forecast_budgets, forecast_costs = radar_lines(
        [in_year, budget(2027)], [c_in], invoices, fiscal_year=2027, current=2026, start_month=1
    )
    assert len(forecast_budgets) == 1
    assert forecast_costs == []


async def test_select_only_series_read_stored_values_without_projecting(db, monkeypatch):

    await create_role(db, key="admin", permissions={"*": True})
    await create_card_type(db, key="Initiative", label="Initiative")
    user = await create_user(db, role="admin")
    initiative, budget, cost, _ = await _lines(db, budget_values={"tier": "gold"})

    async def boom(*args, **kwargs):
        raise AssertionError("project_many must not run for select-only series")

    monkeypatch.setattr(ppm_build_cost_radar.ppm_field_values, "project_many", boom)
    fields, _, _ = await _fields(db, user, initiative, budget, cost, _cfg(TIER), _cfg())
    assert fields[budget.id] == {"budget:tier": "gold"}


# ── catalogue labels and option parsing ────────────────────────────────────────────


def test_catalogue_initiative_spoke_labels_fall_back_to_the_key():
    schema = [
        {
            "section": "Info",
            "fields": [
                {
                    "key": "area",
                    "type": "single_select",
                    "label": "Area",
                    "options": [
                        {"key": "n", "label": "North"},
                        {"key": "bare"},
                        "not-a-dict",
                        {"key": 7, "label": "Numeric"},
                        {"label": "No key"},
                    ],
                },
                {"key": "unlabelled", "type": "single_select", "options": [{"key": "a"}]},
            ],
        }
    ]
    spokes = build_catalogue(
        _initiative(schema), EMPTY, EMPTY, organization=False, provider=False
    ).spoke_fields
    area, unlabelled = spokes
    assert area.label == "Area"
    assert [(o.id, o.label, o.active) for o in area.options] == [
        ("n", "North", True),
        ("bare", "bare", True),
    ]
    assert unlabelled.label == "unlabelled"
    assert [(o.id, o.label) for o in unlabelled.options] == [("a", "a")]


def test_catalogue_provider_and_organization_spokes_are_labelled():
    cfg = _cfg(provider_source={"budget_field_key": "origin"})
    spokes = build_catalogue(
        _initiative([]), EMPTY, cfg, organization=True, provider=True
    ).spoke_fields
    assert [(f.key, f.label, f.source) for f in spokes] == [
        ("provider", "Provider", "provider"),
        ("organization", "Organization", "organization"),
    ]


def test_catalogue_without_an_initiative_type_offers_no_initiative_spoke():
    cfg = _cfg(provider_source={"budget_field_key": "origin"})
    spokes = build_catalogue(None, EMPTY, cfg, organization=True, provider=True).spoke_fields
    assert _keys(spokes) == ["provider", "organization"]


def test_a_calculated_series_never_carries_options():
    calc = {
        **_text_calc("echo"),
        "options": [{"id": "stray", "label": "Stray"}],
    }
    series = build_catalogue(
        _initiative([]), _cfg(TIER, calc), EMPTY, organization=False, provider=False
    ).series_fields
    echo = next(f for f in series if f.key == "budget:echo")
    assert echo.options == []


# ── per-line values, standard values reaching the calculations ────────────────────


async def test_budget_and_cost_calculations_read_their_own_standard_values(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_card_type(db, key="Initiative", label="Initiative")
    user = await create_user(db, role="admin")
    budget_cfg = _cfg(_text_calc("cat", inputs={"x": "category"}))
    cost_cfg = _cfg(_text_calc("when", inputs={"x": "date"}))
    initiative, budget, cost, _ = await _lines(db)
    fields, _, _ = await _fields(db, user, initiative, budget, cost, budget_cfg, cost_cfg)
    assert fields[budget.id] == {"budget:cat": "capex"}
    assert fields[cost.id] == {"budget:cat": "capex", "cost_item:when": "2026-03-01"}


async def test_a_section_without_series_fields_adds_no_entry_for_its_lines(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_card_type(db, key="Initiative", label="Initiative")
    user = await create_user(db, role="admin")
    initiative, budget, cost, _ = await _lines(db, budget_values={"tier": "gold"})
    fields, _, _ = await _fields(db, user, initiative, budget, cost, _cfg(), _cfg())
    assert budget.id not in fields
    assert fields[cost.id] == {}


async def test_calculations_are_projected_for_the_caller_with_the_session(db, monkeypatch):

    await create_role(db, key="admin", permissions={"*": True})
    await create_card_type(db, key="Initiative", label="Initiative")
    user = await create_user(db, role="admin")
    initiative, budget, cost, _ = await _lines(db, budget_values={"tier": "gold"})
    seen: list[tuple] = []
    real = ppm_build_cost_radar.ppm_field_values.project_many

    async def spy(db_, user_, config, rows, **kw):
        seen.append((db_, user_))
        return await real(db_, user_, config, rows, **kw)

    monkeypatch.setattr(ppm_build_cost_radar.ppm_field_values, "project_many", spy)
    budget_cfg = _cfg(TIER, _text_calc("echo"))
    cost_cfg = _cfg(_text_calc("echo", inputs={"x": "budget.category"}))
    await _fields(db, user, initiative, budget, cost, budget_cfg, cost_cfg)
    assert len(seen) == 2
    assert all(db_ is db and user_ is user for db_, user_ in seen)


async def test_a_projection_that_loses_a_row_is_an_error(db, monkeypatch):

    await create_role(db, key="admin", permissions={"*": True})
    await create_card_type(db, key="Initiative", label="Initiative")
    user = await create_user(db, role="admin")
    initiative, budget, cost, _ = await _lines(db, budget_values={"tier": "gold"})

    async def lossy(*args, **kwargs):
        return []

    monkeypatch.setattr(ppm_build_cost_radar.ppm_field_values, "project_many", lossy)
    with pytest.raises(ValueError):
        await _fields(db, user, initiative, budget, cost, _cfg(TIER, _text_calc("echo")), _cfg())


def test_radar_lines_in_the_forecast_year_keep_no_cost_line():
    def cost(when):
        return PpmCostLine(id=uuid.uuid4(), date=when, budget_line_id=None)

    in_forecast = cost(date(2027, 3, 1))
    invoiced = cost(date(2026, 3, 1))
    invoice = PpmInvoice(id=uuid.uuid4(), cost_item_id=invoiced.id, invoice_date=date(2027, 5, 1))
    _, costs = radar_lines(
        [], [in_forecast, invoiced], [invoice], fiscal_year=2027, current=2026, start_month=1
    )
    assert costs == []
    _, current_costs = radar_lines(
        [], [in_forecast, invoiced], [invoice], fiscal_year=2027, current=2027, start_month=1
    )
    assert {c.id for c in current_costs} == {in_forecast.id, invoiced.id}
