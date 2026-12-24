"""Automation rules travel in a workspace transfer: paused, with their ids translated."""

from __future__ import annotations

import copy
import io
import json
import uuid
import zipfile
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, select

from app.models.automation_rule import AutomationRule
from app.models.card import Card
from app.models.tag import CardTag, Tag, TagGroup
from app.models.user import User
from app.services.automations import webhook_secrets
from app.services.automations.rule_transfer import transfer_problem
from app.services.automations.settings import save as save_settings
from app.services.workspace_io import apply_bundle, build_bundle, diff_bundle, parse_bundle
from tests.api.automations_support import (  # noqa: F401 - fixtures
    RULE,
    automation_rule_sessions,
    automation_world,
)
from tests.conftest import create_card, create_user

URL = "/api/v1/automations"
SHEET = "AutomationRules"


def _definition(**changes) -> dict:
    keys = ("trigger", "conditions", "actions", "options")
    return {**{k: copy.deepcopy(RULE[k]) for k in keys}, **changes}


def _linked_definition(*, card, tag, first, second) -> dict:
    """Every place a rule keeps an id."""
    person = {"kind": "user", "user_id": str(first)}
    return _definition(
        conditions={
            "mode": "all",
            "members": [
                {"field": "parent_id", "op": "is_one_of", "value": [str(card)]},
                {
                    "mode": "any",
                    "members": [{"field": "tags", "op": "has_any", "value": [str(tag)]}],
                },
                {"field": "stakeholders.owner", "op": "has_user", "value": str(first)},
            ],
        },
        actions=[
            {"kind": "set_parent", "target": {"kind": "card", "card_id": str(card)}},
            {"kind": "set_tags", "tag_ids": [str(tag)], "mode": "add"},
            {"kind": "create_todo", "description_template": "Look", "assignee": person},
            {
                "kind": "notify",
                "title_template": "Hi",
                "recipients": [person, {"kind": "user", "user_id": str(second)}],
            },
        ],
    )


async def _add_rule(db, definition=None, *, name="Mine", **columns) -> AutomationRule:
    rule = AutomationRule(
        name=name,
        subject_type="Application",
        definition=definition or _definition(),
        **columns,
    )
    db.add(rule)
    await db.flush()
    return rule


async def _rules(db) -> list[AutomationRule]:
    stmt = select(AutomationRule).order_by(AutomationRule.name)
    return list((await db.execute(stmt.execution_options(populate_existing=True))).scalars())


async def _drop_rules(db) -> None:
    await db.execute(delete(AutomationRule))
    await db.flush()


async def _tag(db) -> Tag:
    group = TagGroup(name="Hosting", mode="multi")
    db.add(group)
    await db.flush()
    tag = Tag(tag_group_id=group.id, name="Cloud")
    db.add(tag)
    await db.flush()
    return tag


async def _wipe_inventory(db) -> None:
    for model in (CardTag, Card, Tag):
        await db.execute(delete(model))
    await db.flush()


def _section(result):
    return next(s for s in result.sections if s.sheet == SHEET)


async def _import(db, raw, actor, edit=None):
    bundle = parse_bundle(raw)
    if edit:
        edit(bundle.sheets)
    return await apply_bundle(db, bundle, actor)


async def test_a_rule_follows_its_cards_tags_and_people(db, world):
    admin = world.users["admin"]
    other = await create_user(db, email="moves@test.com", role="admin")
    other_id = other.id
    card = await create_card(db, name="Parent", user_id=admin.id)
    card_id, tag_id = card.id, (await _tag(db)).id
    definition = _linked_definition(card=card_id, tag=tag_id, first=other_id, second=admin.id)
    await _add_rule(db, definition, created_by=other_id, updated_by=admin.id)
    raw = await build_bundle(db)

    await _drop_rules(db)
    await _wipe_inventory(db)
    await db.execute(delete(User).where(User.id == other_id))
    moved = await create_user(db, email="moves@test.com", role="admin")

    result = await _import(db, raw, admin)

    assert _section(result).created == 1
    new_card = (await db.execute(select(Card).where(Card.name == "Parent"))).scalar_one()
    new_tag = (await db.execute(select(Tag).where(Tag.name == "Cloud"))).scalar_one()
    assert new_card.id != card_id and new_tag.id != tag_id and moved.id != other_id
    (rule,) = await _rules(db)
    assert rule.definition == _linked_definition(
        card=new_card.id, tag=new_tag.id, first=moved.id, second=admin.id
    )
    assert rule.created_by == moved.id and rule.updated_by == admin.id


@pytest.mark.parametrize("edited", [False, True])
async def test_every_rule_arrives_paused(db, world, edited):
    """``edited``: a hand-edited bundle cannot switch a rule on either."""
    await _add_rule(db, enabled=True, last_run_at=datetime.now(UTC), last_outcome="ok")
    raw = await build_bundle(db)
    assert not {"enabled", "last_run_at", "last_outcome"} & set(parse_bundle(raw).rows(SHEET)[0])
    await _drop_rules(db)

    def switch_on(sheets):
        sheets[SHEET][0].update(enabled=True, last_outcome="ok", last_run_at="2026-01-01")

    await _import(db, raw, world.users["admin"], switch_on if edited else None)

    (rule,) = await _rules(db)
    assert (rule.enabled, rule.last_run_at, rule.last_outcome) == (False, None, None)


async def test_a_rule_already_there_is_left_alone(db, world):
    rule = await _add_rule(db)
    raw = await build_bundle(db)
    rule.name, rule.enabled = "Renamed here", True
    await db.flush()

    result = await _import(db, raw, world.users["admin"])

    section = _section(result)
    assert (section.created, section.updated, section.skipped) == (0, 0, 1)
    (kept,) = await _rules(db)
    assert (kept.name, kept.enabled) == ("Renamed here", True)


async def test_the_same_bundle_twice_changes_nothing(db, world):
    await _add_rule(db)
    await _add_rule(db, name="Mine")  # two rules may share a name
    raw = await build_bundle(db)
    await _drop_rules(db)

    first = _section(await _import(db, raw, world.users["admin"]))
    second = _section(await _import(db, raw, world.users["admin"]))

    assert first.created == 2
    assert (second.created, second.updated, second.skipped) == (0, 0, 2)
    assert len(await _rules(db)) == 2


async def test_a_rule_identical_to_the_file_gets_its_ids_corrected_and_stays_on(db, world):
    admin = world.users["admin"]
    card = await create_card(db, name="Parent", user_id=admin.id)
    tag = await _tag(db)
    await _add_rule(
        db,
        _linked_definition(card=card.id, tag=tag.id, first=admin.id, second=admin.id),
        enabled=True,
    )
    raw = await build_bundle(db)
    await _wipe_inventory(db)

    section = _section(await _import(db, raw, admin))

    assert (section.created, section.updated) == (0, 1)
    new_card = (await db.execute(select(Card).where(Card.name == "Parent"))).scalar_one()
    (rule,) = await _rules(db)
    assert rule.definition["actions"][0]["target"]["card_id"] == str(new_card.id)
    assert rule.enabled is True


async def test_the_preview_counts_what_the_apply_does(db, world):
    await _add_rule(db)
    raw = await build_bundle(db)
    await _drop_rules(db)

    preview = _section(await diff_bundle(db, parse_bundle(raw), world.users["admin"]))
    assert await _rules(db) == []
    applied = _section(await _import(db, raw, world.users["admin"]))

    assert (preview.created, preview.skipped, preview.conflict) == (1, 0, 0)
    assert (applied.created, applied.skipped, applied.conflict) == (1, 0, 0)


async def test_an_id_with_no_match_stays_and_blocks_switching_on(client, db, world):
    gone = str(uuid.uuid4())
    action = {"kind": "set_parent", "target": {"kind": "card", "card_id": gone}}
    await _add_rule(db, _definition(actions=[action]))
    raw = await build_bundle(db)
    await _drop_rules(db)

    result = await _import(db, raw, world.users["admin"])

    assert _section(result).references["unresolved"] == 1
    headers = world.headers["admin"]
    (shown,) = (await client.get(f"{URL}/rules", headers=headers)).json()
    assert (await _rules(db))[0].definition["actions"][0]["target"]["card_id"] == gone
    assert "card_ref_unknown" in {p["code"] for p in shown["problems"]}
    resp = await client.post(
        f"{URL}/rules/{shown['id']}/enabled", json={"enabled": True}, headers=headers
    )
    assert resp.status_code == 422
    assert "card_ref_unknown" in {p["code"] for p in resp.json()["detail"]["problems"]}


def _cell(**changes) -> str:
    return json.dumps(_definition(**changes))


_STOP = {"kind": "stop"}
BAD_ROWS = {
    "strings": ({"definition": _cell(actions=["stop"])}, "invalid rule: actions.0"),
    "many": ({"definition": _cell(actions=[_STOP] * 26)}, "invalid rule: too_many_actions"),
    "no-trigger": (
        {"definition": json.dumps({"conditions": None, "actions": [], "options": {}})},
        "invalid rule: trigger",
    ),
    "extra-key": ({"definition": _cell(enabled=True)}, "invalid rule: definition"),
    "a-list": ({"definition": "[1]"}, "invalid rule: definition"),
    "empty": ({"definition": None}, "invalid rule: definition"),
    "not-json": ({"definition": "{not json"}, "invalid value"),
    "bad-id": ({"id": "not-an-id"}, "invalid value"),
    "long-key": ({"template_key": "k" * 101}, "invalid rule: template_key"),
    "long-name": ({"name": "n" * 201}, "invalid rule: name_too_long"),
}


async def test_a_malformed_rule_is_refused_and_the_list_still_loads(client, db, world):
    await _add_rule(db, name="Good", template_key="k" * 100)
    raw = await build_bundle(db)
    await _drop_rules(db)

    def spoil(sheets):
        good = sheets[SHEET][0]
        sheets[SHEET] = [
            {**good, "id": str(uuid.uuid4()), **changes} for changes, _ in BAD_ROWS.values()
        ] + [good]

    result = await _import(db, raw, world.users["admin"], spoil)

    section = _section(result)
    assert (section.created, section.conflict, section.failed) == (1, len(BAD_ROWS), 0)
    assert section.errors == [f"{SHEET}: {reason} — row skipped" for _, reason in BAD_ROWS.values()]
    listed = await client.get(f"{URL}/rules", headers=world.headers["admin"])
    assert listed.status_code == 200
    assert [r["name"] for r in listed.json()] == ["Good"]


@pytest.mark.parametrize(
    ("values", "reason"),
    [
        ({}, None),
        ({"template_key": "k" * 100}, None),
        ({"template_key": 5}, "invalid rule: template_key"),
        ({"name": "  "}, "invalid rule: name_required"),
        ({"subject_type": ""}, "invalid rule: card_type_unknown"),
        ({"name": 5}, "invalid rule: name"),
        ({"description": "d" * 4001}, "invalid rule: description"),
    ],
)
def test_transfer_problem_names_the_code_or_the_field(values, reason):
    row = {"name": "A", "description": "", "subject_type": "Application"}
    assert transfer_problem({**row, "definition": _definition(), **values}) == reason


def test_a_row_without_a_description_is_accepted():
    row = {"name": "A", "subject_type": "Application"}
    assert transfer_problem({**row, "definition": _definition()}) is None


def test_a_reason_never_repeats_the_value():
    row = {"name": "A", "subject_type": "Application"}
    reason = transfer_problem({**row, "definition": _definition(options={"x": "\x00secret"})})
    assert reason == "invalid rule: definition"


_WEBHOOK = {"kind": "webhook", "url": "https://hooks.example.com/t", "secret": "ci"}
_SURVEY = {
    "kind": "send_survey",
    "name_template": "Check",
    "roles": ["owner"],
    "fields": [{"key": "notes", "action": "confirm"}],
}


@pytest.mark.parametrize(
    ("actions", "trigger", "codes"),
    [
        ([_SURVEY], {"kind": "schedule", "cron": "0 3 * * *"}, {"survey_permission_required"}),
        (
            [
                {
                    "kind": "assign_stakeholder",
                    "role": "owner",
                    "assignee": {"kind": "actor"},
                }
            ],
            None,
            {"role_permission_required"},
        ),
        ([_WEBHOOK], None, {"webhook_host_not_allowed", "webhook_secret_unknown"}),
    ],
    ids=["survey", "grant", "webhook"],
)
async def test_a_transferred_rule_is_switched_on_through_the_usual_checks(
    client, db, world, actions, trigger, codes
):
    changes = {"actions": actions, **({"trigger": trigger} if trigger else {})}
    await _add_rule(db, _definition(**changes), enabled=True)
    raw = await build_bundle(db)
    await _drop_rules(db)
    await _import(db, raw, world.users["admin"])
    (rule,) = await _rules(db)

    resp = await client.post(
        f"{URL}/rules/{rule.id}/enabled", json={"enabled": True}, headers=world.headers["manager"]
    )

    assert resp.status_code == 422, resp.text
    assert codes == {p["code"] for p in resp.json()["detail"]["problems"]}
    assert (await _rules(db))[0].enabled is False


async def test_settings_and_secrets_never_travel(db, world):
    host, name, value = "only-here.example.net", "local_key_name", "local-secret-value-0123456789"
    await save_settings({"webhook_allow_hosts": [host]}, db)
    await webhook_secrets.put(db, name, value)
    await _add_rule(db)
    raw = await build_bundle(db)

    with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
        members = [bundle.read(member) for member in bundle.namelist()]
    with zipfile.ZipFile(io.BytesIO(next(m for m in members if m[:2] == b"PK"))) as book:
        members += [book.read(member) for member in book.namelist()]
    for text in (host, name, value, "webhook_secrets", "webhook_allow_hosts"):
        assert not any(text.encode() in member for member in members), text

    def carry(sheets):
        row = next(r for r in sheets["Settings"] if r["key"] == "general_settings")
        general = json.loads(row["value"])
        general["automations.webhook_allow_hosts"] = ["elsewhere.example.org"]
        general["automations.webhook_secrets"] = {}
        row["value"] = json.dumps(general)

    await _import(db, raw, world.users["admin"], carry)

    from app.services.automations.settings import load

    assert (await load(db)).webhook_allow_hosts == (host,)
    assert await webhook_secrets.names(db) == [name]


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"options": {"x": float("nan")}}, "invalid rule: options_not_object"),
        ({"actions": [{**_WEBHOOK, "x": float("inf")}]}, "invalid rule: action_not_object"),
        ({"actions": [{**_WEBHOOK, "headers": "tok-456"}]}, "invalid rule: action_not_object"),
    ],
    ids=["nan", "infinity", "extra-key"],
)
async def test_a_rule_the_database_or_a_reader_must_not_get_is_one_conflict(
    db, world, changes, reason
):
    await _add_rule(db, name="Good")
    raw = await build_bundle(db)
    await _drop_rules(db)

    def spoil(sheets):
        good = sheets[SHEET][0]
        bad = {"id": str(uuid.uuid4()), "name": "Bad", "definition": _cell(**changes)}
        sheets[SHEET] = [{**good, **bad}, good]

    bundle = parse_bundle(raw)
    spoil(bundle.sheets)
    preview = _section(await diff_bundle(db, bundle, world.users["admin"]))
    applied = _section(await _import(db, raw, world.users["admin"], spoil))

    for section in (preview, applied):
        assert (section.created, section.conflict, section.failed) == (1, 1, 0)
        assert section.errors == [f"{SHEET}: {reason} — row skipped"]
    assert [r.name for r in await _rules(db)] == ["Good"]
