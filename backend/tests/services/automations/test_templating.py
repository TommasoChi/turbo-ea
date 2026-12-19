from __future__ import annotations

from datetime import date

from app.services.automations import templating

CTX = {
    "card": {
        "name": "Billing",
        "attributes": {"cost": 1200.0, "regions": ["eu", "us"], "on": True},
    },
    "change": {"old": 5, "new": 7},
    "actor": {"name": "Uma"},
    "today": date(2026, 9, 5),
}


def test_render_and_missing_paths():
    assert (
        templating.render("{{card.name}} costs {{ card.attributes.cost }}", CTX)
        == "Billing costs 1200"
    )
    assert (
        templating.render("{{card.attributes.regions}} / {{card.attributes.on}}", CTX)
        == "eu, us / yes"
    )
    assert templating.render(
        "{{change.old}} → {{change.new}} by {{actor.name}} on {{today}}", CTX
    ) == ("5 → 7 by Uma on 2026-09-05")
    assert (
        templating.render("missing: [{{card.attributes.nope}}] [{{nope.deeper}}]", CTX)
        == "missing: [] []"
    )
    assert templating.render("", CTX) == ""
    assert templating.render("no vars", CTX) == "no vars"


def test_variables_lists_paths_once():
    assert templating.variables("{{a}} {{ b.c }} {{a}}") == ["a", "b.c"]
    assert templating.variables("") == []


def test_no_expression_evaluation():
    # Braces around anything that is not a plain path are left alone.
    assert templating.render("{{ 1 + 1 }} {{card['name']}}", CTX) == "{{ 1 + 1 }} {{card['name']}}"


def test_length_cap():
    try:
        templating.render("x" * 4001, CTX)
    except ValueError:
        pass
    else:
        raise AssertionError("expected the template length cap")
