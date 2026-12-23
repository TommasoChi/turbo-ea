"""The action executors: one success and one refusal each, on the real database."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models.architecture_decision import ArchitectureDecision
from app.models.automation_rule import AutomationRule
from app.models.card import Card
from app.models.relation import Relation
from app.models.risk import Risk
from app.models.stakeholder import Stakeholder
from app.models.todo import Todo
from app.services.automations import (
    actions,
    gateway,
    model,
    notices,
    subjects,
    webhook,
    webhook_secrets,
)
from app.services.automations import settings as automation_settings
from app.services.cost_event_redaction import LICENSE_KEYS
from app.services.cost_field_filter import COST_ITEMS_KEY
from tests.conftest import create_card, create_relation
from tests.services.automations.conftest import COST_FIELD

RULE = {
    "id": "6d0b2f64-9f3c-4a63-8d33-0c1f1b4f0e11",
    "name": "Rule",
    "subject_type": "Application",
    "definition": {},
}
NEED = {"tags", "stakeholders", "relations"}


async def _ctx(card, *, dry_run=False, event=None, fire_key=None) -> actions.RunContext:
    data = await gateway.get_card(str(card.id))
    subject = await subjects.build_subject(data, need=NEED)
    return actions.RunContext(
        rule=RULE,
        subject=subject,
        mm=await subjects.metamodel(),
        event=event or {},
        dry_run=dry_run,
        fire_key=fire_key or f"{RULE['id']}:{card.id}:episode1",
    )


async def _run(action, ctx):
    async with gateway.batch(RULE, label="test"):
        return await actions.execute(action, ctx)


async def _refusal(action, ctx) -> actions.ActionError:
    with pytest.raises(actions.ActionError) as caught:
        await _run(action, ctx)
    return caught.value


def _user(uid) -> dict:
    return {"kind": "user", "user_id": str(uid)}


async def test_set_field_writes_the_attribute_and_names_the_field_only(db, world):
    card = await create_card(db, attributes={"notes": "old"})
    ctx = await _ctx(card)
    result = await _run({"kind": "set_field", "field": "notes", "value": "new"}, ctx)
    await db.refresh(card)
    assert card.attributes["notes"] == "new"
    assert (result.code, result.params) == ("field_set", {"field": "notes"})
    assert ctx.counters == {"cards_updated": 1}


async def test_set_field_renders_a_template_and_skips_an_unchanged_value(db, world):
    card = await create_card(db, name="Billing", attributes={"notes": "Billing!"})
    ctx = await _ctx(card)
    result = await _run({"kind": "set_field", "field": "notes", "value": "{{card.name}}!"}, ctx)
    assert result.code == "field_unchanged"
    assert ctx.counters == {}


async def test_set_field_refuses_a_value_that_is_not_a_number(db, world):
    card = await create_card(db)
    error = await _refusal(
        {"kind": "set_field", "field": "users", "value": "many"}, await _ctx(card)
    )
    assert (error.code, error.params) == ("value_not_a_number", {"field": "users"})


@pytest.mark.parametrize("value", [["a", "b"], {"a": 1}], ids=["list", "object"])
async def test_set_field_refuses_a_list_or_object_for_a_text_field(db, world, value):
    card = await create_card(db, attributes={"notes": "old"})
    error = await _refusal(
        {"kind": "set_field", "field": "notes", "value": value}, await _ctx(card)
    )
    assert (error.code, error.params) == ("value_invalid", {"field": "notes"})
    await db.refresh(card)
    assert card.attributes["notes"] == "old"


async def test_set_field_dry_run_changes_nothing(db, world):
    card = await create_card(db, attributes={"notes": "old"})
    cid = str(card.id)
    ctx = await _ctx(card, dry_run=True)
    result = await actions.execute({"kind": "set_field", "field": "notes", "value": "new"}, ctx)
    assert result.code == "field_set"
    stored = (await db.execute(select(Card.attributes).where(Card.id == uuid.UUID(cid)))).scalar()
    assert stored["notes"] == "old"


async def test_clear_field_removes_the_attribute(db, world):
    card = await create_card(db, attributes={"notes": "old", "must_have": "x"})
    result = await _run({"kind": "clear_field", "field": "notes"}, await _ctx(card))
    await db.refresh(card)
    assert "notes" not in card.attributes
    assert (result.code, result.params) == ("field_cleared", {"field": "notes"})


async def test_clear_field_on_an_empty_field_is_a_no_op(db, world):
    card = await create_card(db)
    result = await _run({"kind": "clear_field", "field": "notes"}, await _ctx(card))
    assert result.code == "field_already_empty"


async def test_clear_field_refuses_to_empty_a_required_field(db, world):
    card = await create_card(db, attributes={"must_have": "x"})
    error = await _refusal({"kind": "clear_field", "field": "must_have"}, await _ctx(card))
    assert error.code == "required_field_empty"


async def test_set_lifecycle_date_sets_the_phase(db, world):
    card = await create_card(db)
    action = {"kind": "set_lifecycle_date", "phase": "endOfLife", "date": "2031-05-01"}
    result = await _run(action, await _ctx(card))
    await db.refresh(card)
    assert card.lifecycle["endOfLife"] == "2031-05-01"
    assert (result.code, result.params) == (
        "lifecycle_set",
        {"phase": "endOfLife", "date": "2031-05-01"},
    )


async def test_set_lifecycle_date_refuses_a_date_it_cannot_read(db, world):
    card = await create_card(db)
    action = {"kind": "set_lifecycle_date", "phase": "active", "date": "someday"}
    assert (await _refusal(action, await _ctx(card))).code == "date_missing"


async def test_set_subtype_sets_the_subtype(db, world):
    card = await create_card(db)
    result = await _run({"kind": "set_subtype", "subtype": "web"}, await _ctx(card))
    await db.refresh(card)
    assert card.subtype == "web"
    assert (result.code, result.params) == ("subtype_set", {"subtype": "web"})


async def test_set_subtype_refuses_a_card_that_is_gone(db, world):
    card = await create_card(db)
    ctx = await _ctx(card)
    ctx.subject.card["id"] = str(uuid.uuid4())
    assert (await _refusal({"kind": "set_subtype", "subtype": "web"}, ctx)).code == "not_found"


async def test_set_parent_moves_the_card_and_names_the_parent(db, world):
    parent = await create_card(db, name="Suite")
    card = await create_card(db, name="Module")
    target = {"kind": "card", "card_id": str(parent.id)}
    result = await _run({"kind": "set_parent", "target": target}, await _ctx(card))
    await db.refresh(card)
    assert card.parent_id == parent.id
    assert result.refs == [{"id": str(parent.id), "name": "Suite", "type": "Application"}]


async def test_set_parent_refuses_a_reference_that_resolves_to_nothing(db, world):
    card = await create_card(db)
    error = await _refusal({"kind": "set_parent", "target": {"kind": "parent"}}, await _ctx(card))
    assert error.code == "card_ref_unresolved"


async def test_set_parent_refuses_the_card_itself(db, world):
    card = await create_card(db)
    error = await _refusal({"kind": "set_parent", "target": {"kind": "subject"}}, await _ctx(card))
    assert error.code == "card_is_its_own_parent"


async def test_set_name_prefixes_and_renders(db, world):
    card = await create_card(db, name="Billing")
    action = {"kind": "set_name", "template": "[{{card.type}}] ", "mode": "prefix"}
    result = await _run(action, await _ctx(card))
    await db.refresh(card)
    assert card.name == "[Application] Billing"
    assert result.code == "name_set"


async def test_set_name_refuses_an_empty_name(db, world):
    card = await create_card(db)
    error = await _refusal({"kind": "set_name", "template": "  "}, await _ctx(card))
    assert error.code == "name_empty"


async def test_set_description_appends(db, world):
    card = await create_card(db, description="First")
    action = {"kind": "set_description", "template": "Second", "mode": "append"}
    result = await _run(action, await _ctx(card))
    await db.refresh(card)
    assert card.description == "First\nSecond"
    assert result.code == "description_set"


async def test_set_description_refuses_a_card_that_is_gone(db, world):
    card = await create_card(db)
    ctx = await _ctx(card)
    ctx.subject.card["id"] = str(uuid.uuid4())
    error = await _refusal({"kind": "set_description", "template": "x"}, ctx)
    assert error.code == "not_found"


async def test_set_tags_adds_a_tag(db, world):
    card = await create_card(db)
    action = {"kind": "set_tags", "tag_ids": [str(world.tag.id)], "mode": "add"}
    result = await _run(action, await _ctx(card))
    assert (result.code, result.params) == ("tags_set", {"mode": "add", "count": 1})


async def test_set_tags_refuses_a_tag_the_type_may_not_carry(db, world):
    card = await create_card(db)
    action = {"kind": "set_tags", "tag_ids": [str(world.wrong_tag.id)], "mode": "add"}
    error = await _refusal(action, await _ctx(card))
    assert error.code == "invalid"


async def test_create_related_card_creates_and_links(db, world):
    card = await create_card(db, name="Billing")
    action = {
        "kind": "create_related_card",
        "card_type": "ITComponent",
        "name_template": "{{card.name}} server",
        "relation_type": "app_to_itc",
    }
    ctx = await _ctx(card)
    result = await _run(action, ctx)
    created = (await db.execute(select(Card).where(Card.name == "Billing server"))).scalar_one()
    link = (await db.execute(select(Relation))).scalar_one()
    assert (link.source_id, link.target_id) == (card.id, created.id)
    assert result.refs == [{"id": str(created.id), "name": "Billing server", "type": "ITComponent"}]
    assert ctx.counters == {"cards_created": 1, "relations_created": 1}


async def test_create_related_card_dry_run_names_the_card_without_an_id(db, world):
    card = await create_card(db, name="Billing")
    action = {
        "kind": "create_related_card",
        "card_type": "ITComponent",
        "name_template": "Server",
        "relation_type": "app_to_itc",
    }
    result = await actions.execute(action, await _ctx(card, dry_run=True))
    assert result.refs == [{"id": "", "name": "Server", "type": "ITComponent"}]
    assert (await db.execute(select(Card).where(Card.name == "Server"))).first() is None


def _related(name="Server", card_type="ITComponent", relation="app_to_itc") -> dict:
    return {
        "kind": "create_related_card",
        "card_type": card_type,
        "name_template": name,
        "relation_type": relation,
    }


async def test_a_refused_relation_leaves_no_orphan_card(db, world):
    card = await create_card(db, name="Billing")
    error = await _refusal(_related("Orphan", "ITComponent", "app_to_app"), await _ctx(card))
    assert error.code == "invalid_relation_endpoints"
    assert (await db.execute(select(Card).where(Card.name == "Orphan"))).first() is None
    assert (await db.execute(select(Relation))).first() is None


async def test_a_dry_run_refuses_a_relation_the_real_run_would_refuse(db, world):
    card = await create_card(db, name="Billing")
    ctx = await _ctx(card, dry_run=True)
    with pytest.raises(actions.ActionError) as caught:
        await actions.execute(_related("Orphan", "ITComponent", "app_to_app"), ctx)
    assert caught.value.code == "invalid_relation_endpoints"


async def test_a_second_run_does_not_create_the_related_card_again(db, world):
    card = await create_card(db, name="Billing")
    first_ctx = await _ctx(card)
    await _run(_related(), first_ctx)
    again_ctx = await _ctx(card)
    result = await _run(_related(), again_ctx)
    cards = (await db.execute(select(Card).where(Card.name == "Server"))).scalars().all()
    assert len(cards) == 1 and len((await db.execute(select(Relation))).scalars().all()) == 1
    assert result.code == "related_card_exists"
    assert result.refs == [{"id": str(cards[0].id), "name": "Server", "type": "ITComponent"}]
    assert again_ctx.counters == {}


async def test_a_dry_run_says_the_related_card_exists_already(db, world):
    card = await create_card(db, name="Billing")
    await _run(_related(), await _ctx(card))
    result = await actions.execute(_related(), await _ctx(card, dry_run=True))
    assert result.code == "related_card_exists"
    assert len((await db.execute(select(Card).where(Card.name == "Server"))).scalars().all()) == 1


async def test_a_card_of_that_name_linked_to_another_card_is_not_the_subjects(db, world):
    card = await create_card(db, name="Billing")
    other = await create_card(db, name="Other")
    stray = await create_card(db, card_type="ITComponent", name="Server")
    await create_relation(db, type_key="app_to_itc", source_id=other.id, target_id=stray.id)
    error = await _refusal(_related(), await _ctx(card))
    assert error.code == "sibling_name_conflict"  # not mistaken for the subject's own


async def test_an_archived_related_card_does_not_count_as_existing(db, world):
    card = await create_card(db, name="Billing")
    await _run(_related(), await _ctx(card))
    made = (await db.execute(select(Card).where(Card.name == "Server"))).scalar_one()
    made.status = "ARCHIVED"
    await db.flush()
    again = await _run(_related(), await _ctx(card))
    assert again.code == "related_card_created"


async def test_create_related_card_refuses_an_empty_name(db, world):
    card = await create_card(db)
    action = {
        "kind": "create_related_card",
        "card_type": "ITComponent",
        "name_template": "{{card.alias}}",
        "relation_type": "app_to_itc",
    }
    assert (await _refusal(action, await _ctx(card))).code == "name_empty"


async def test_link_relation_links_the_card_to_the_target(db, world):
    card = await create_card(db, name="Billing")
    server = await create_card(db, card_type="ITComponent", name="Server")
    action = {
        "kind": "link_relation",
        "relation_type": "app_to_itc",
        "target": {"kind": "card", "card_id": str(server.id)},
    }
    result = await _run(action, await _ctx(card))
    link = (await db.execute(select(Relation))).scalar_one()
    assert (link.source_id, link.target_id) == (card.id, server.id)
    assert result.refs == [{"id": str(server.id), "name": "Server", "type": "ITComponent"}]


async def test_link_relation_refuses_a_target_that_does_not_exist(db, world):
    card = await create_card(db)
    action = {
        "kind": "link_relation",
        "relation_type": "app_to_itc",
        "target": {"kind": "card", "card_id": str(uuid.uuid4())},
    }
    assert (await _refusal(action, await _ctx(card))).code == "card_ref_unresolved"


async def test_link_relation_reads_the_far_end_through_the_card_read_path(db, world):
    from tests.conftest import create_card_type

    await create_card_type(db, key="Secret", label="Secret", is_hidden=True)
    card = await create_card(db)
    hidden = await create_card(db, card_type="Secret", name="Hidden")
    await create_relation(db, type_key="app_to_itc", source_id=card.id, target_id=hidden.id)
    ctx = await _ctx(card)
    action = {
        "kind": "link_relation",
        "relation_type": "app_to_itc",
        "target": {"kind": "related", "relation_type": "app_to_itc"},
    }
    assert (await _refusal(action, ctx)).code == "card_ref_unresolved"


async def test_archive_card_archives_the_subject(db, world):
    card = await create_card(db, name="Old")
    result = await _run({"kind": "archive_card", "confirm": True}, await _ctx(card))
    await db.refresh(card)
    assert card.status == "ARCHIVED"
    assert result.refs == [{"id": str(card.id), "name": "Old", "type": "Application"}]


async def test_archive_card_refuses_a_card_with_children_unless_told_to_cascade(db, world):
    parent = await create_card(db, name="Suite")
    await create_card(db, name="Module", parent_id=parent.id)
    error = await _refusal({"kind": "archive_card", "confirm": True}, await _ctx(parent))
    assert error.code == "has_children"


async def test_archive_card_needs_the_confirmation(db, world):
    card = await create_card(db)
    error = await _refusal({"kind": "archive_card", "confirm": False}, await _ctx(card))
    assert error.code == "archive_not_confirmed"


async def test_assign_stakeholder_assigns_the_role(db, world):
    card = await create_card(db)
    action = {"kind": "assign_stakeholder", "role": "owner", "assignee": _user(world.user.id)}
    result = await _run(action, await _ctx(card))
    row = (await db.execute(select(Stakeholder))).scalar_one()
    assert (row.card_id, row.user_id, row.role) == (card.id, world.user.id, "owner")
    assert (result.code, result.params) == ("stakeholder_assigned", {"role": "owner", "count": 1})


async def test_assign_stakeholder_refuses_a_role_the_type_does_not_have(db, world):
    card = await create_card(db)
    action = {"kind": "assign_stakeholder", "role": "nobody", "assignee": _user(world.user.id)}
    assert (await _refusal(action, await _ctx(card))).code == "invalid"


async def test_assign_stakeholder_says_so_when_nobody_resolves(db, world):
    card = await create_card(db)
    action = {
        "kind": "assign_stakeholder",
        "role": "owner",
        "assignee": {"kind": "role_holder", "role": "owner"},
    }
    result = await _run(action, await _ctx(card))
    assert result.code == "nobody_to_assign"


async def test_remove_stakeholder_removes_the_holder(db, world):
    card = await create_card(db)
    db.add(Stakeholder(card_id=card.id, user_id=world.user.id, role="owner"))
    await db.flush()
    action = {"kind": "remove_stakeholder", "role": "owner", "assignee": _user(world.user.id)}
    result = await _run(action, await _ctx(card))
    assert (await db.execute(select(Stakeholder))).first() is None
    assert (result.code, result.params) == ("stakeholder_removed", {"role": "owner", "count": 1})


async def test_remove_stakeholder_refuses_an_organization_card(db, world):
    org = await create_card(db, card_type="Organization", name="Org")
    db.add(Stakeholder(card_id=org.id, user_id=world.user.id, role="responsible"))
    await db.flush()
    action = {
        "kind": "remove_stakeholder",
        "role": "responsible",
        "assignee": _user(world.user.id),
    }
    error = await _refusal(action, await _ctx(org, dry_run=True))
    assert error.code == "http_403"


async def test_create_todo_creates_one_for_the_assignee_and_not_a_second_time(db, world):
    card = await create_card(db, name="Billing")
    action = {
        "kind": "create_todo",
        "description_template": "Review {{card.name}}",
        "assignee": _user(world.user.id),
        "due": {"kind": "today_plus", "days": 7},
    }
    first = await _run(action, await _ctx(card))
    second = await _run(action, await _ctx(card))
    todo = (await db.execute(select(Todo))).scalar_one()
    assert (todo.description, todo.assigned_to, todo.card_id) == (
        "Review Billing",
        world.user.id,
        card.id,
    )
    assert (first.code, first.params) == ("todos_created", {"count": 1})
    assert (second.code, second.params) == ("todos_created", {"count": 0})
    assert "episode1" not in (todo.external_ref or "")


async def test_create_todo_refuses_an_empty_description(db, world):
    card = await create_card(db)
    action = {
        "kind": "create_todo",
        "description_template": "{{card.alias}}",
        "assignee": _user(world.user.id),
    }
    assert (await _refusal(action, await _ctx(card))).code == "description_empty"


async def test_create_todo_falls_back_to_the_fallback_user(db, world):
    await automation_settings.save({"fallback_user_id": str(world.other.id)})
    card = await create_card(db)
    action = {
        "kind": "create_todo",
        "description_template": "Look",
        "assignee": {"kind": "role_holder", "role": "owner"},
    }
    await _run(action, await _ctx(card))
    assert (await db.execute(select(Todo.assigned_to))).scalar_one() == world.other.id


RISK = {
    "kind": "create_risk",
    "title_template": "Unowned {{card.name}}",
    "category": "operational",
    "probability": "high",
    "impact": "medium",
}


async def test_create_risk_raises_one_risk_linked_to_the_card(db, world):
    card = await create_card(db, name="Billing")
    first = await _run(RISK, await _ctx(card))
    second = await _run(RISK, await _ctx(card))
    risk = (await db.execute(select(Risk))).scalar_one()
    assert risk.title == "Unowned Billing"
    assert (first.code, second.code) == ("risk_raised", "risk_exists")
    assert first.params == {"reference": risk.reference}


async def test_create_risk_refuses_an_empty_title(db, world):
    card = await create_card(db)
    error = await _refusal({**RISK, "title_template": "{{card.alias}}"}, await _ctx(card))
    assert error.code == "title_empty"


async def test_update_risk_edits_the_risk_this_rule_raised(db, world):
    card = await create_card(db, name="Billing")
    await _run(RISK, await _ctx(card))
    update = {"kind": "update_risk", "source_ref_template": "", "title_template": "Still open"}
    result = await _run(update, await _ctx(card))
    assert (await db.execute(select(Risk.title))).scalar_one() == "Still open"
    assert result.code == "risk_updated"


async def test_update_risk_says_so_when_there_is_no_risk_to_update(db, world):
    card = await create_card(db)
    update = {"kind": "update_risk", "source_ref_template": "", "title_template": "x"}
    assert (await _run(update, await _ctx(card))).code == "risk_not_found"


async def test_update_risk_refuses_an_owner_who_is_deactivated(db, world):
    card = await create_card(db)
    await _run(RISK, await _ctx(card))
    world.other.is_active = False
    await db.flush()
    update = {
        "kind": "update_risk",
        "source_ref_template": "",
        "owner": _user(world.other.id),
    }
    assert (await _refusal(update, await _ctx(card))).code == "inactive_user"


DECISION = {
    "kind": "create_decision",
    "title_template": "Retire {{card.name}}",
    "context_template": "It is old.",
}


async def test_create_decision_files_one_draft_linked_to_the_card(db, world):
    card = await create_card(db, name="Billing")
    first = await _run(DECISION, await _ctx(card))
    second = await _run(DECISION, await _ctx(card))
    adr = (await db.execute(select(ArchitectureDecision))).scalar_one()
    assert (adr.title, adr.status) == ("Retire Billing", "draft")
    assert (first.code, second.code) == ("decision_filed", "decision_exists")
    assert first.params == {"reference": adr.reference_number}


async def test_create_decision_dry_run_files_nothing(db, world):
    card = await create_card(db, name="Billing")
    result = await actions.execute(DECISION, await _ctx(card, dry_run=True))
    assert result.code == "decision_filed"
    assert (await db.execute(select(ArchitectureDecision))).first() is None


async def test_create_decision_refuses_an_empty_title(db, world):
    card = await create_card(db)
    error = await _refusal({**DECISION, "title_template": "{{card.alias}}"}, await _ctx(card))
    assert error.code == "title_empty"


async def test_stop_is_a_released_action_that_only_says_so(db, world):
    card = await create_card(db)
    assert (await actions.execute({"kind": "stop"}, await _ctx(card))).code == "stopped"


@pytest.mark.parametrize("kind", ["inherit_lifecycle", "nope"])
async def test_an_action_this_release_does_not_offer_is_refused_not_a_key_error(db, world, kind):
    card = await create_card(db)
    error = await _refusal({"kind": kind}, await _ctx(card))
    assert (error.code, error.params) == ("action_not_available", {"kind": kind})


async def test_a_summary_names_the_field_and_never_a_cost_value(db, world):
    card = await create_card(db, attributes={COST_FIELD: 111.0})
    ctx = await _ctx(card)
    results = [
        await _run({"kind": "set_field", "field": COST_FIELD, "value": 987654321}, ctx),
        await _run({"kind": "clear_field", "field": COST_FIELD}, ctx),
    ]
    blob = json.dumps([r.as_dict() for r in results])
    assert "987654321" not in blob and "111" not in blob
    assert COST_FIELD in blob


async def test_a_result_reference_has_exactly_id_name_and_type(db, world):
    parent = await create_card(db, name="Suite")
    card = await create_card(db, name="Module")
    target = {"kind": "card", "card_id": str(parent.id)}
    result = await _run({"kind": "set_parent", "target": target}, await _ctx(card))
    assert all(set(ref) == {"id", "name", "type"} for ref in result.refs)
    assert result.as_dict()["refs"] == result.refs


async def test_a_template_reads_the_actor_by_name_without_the_email(db, world):
    card = await create_card(db)
    ctx = await _ctx(card, event={"user_id": str(world.user.id)})
    template = "{{actor.name}}|{{actor.email}}"
    result = await _run({"kind": "set_description", "template": template}, ctx)
    await db.refresh(card)
    assert result.code == "description_set"
    assert card.description == "Ada|"


async def _contract_card(db, **attributes):
    from tests.conftest import create_card_type

    await create_card_type(
        db,
        key="Contract",
        label="Contract",
        fields_schema=[
            {
                "section": "General",
                "fields": [{"key": "goLive", "type": "date", "label": "Go live"}],
            }
        ],
    )
    subjects.invalidate_snapshot()
    return await create_card(db, card_type="Contract", attributes=attributes)


async def test_set_field_with_a_fixed_date_without_a_day_fails_and_writes_nothing(db, world):
    card = await _contract_card(db, goLive="2030-01-01")
    ctx = await _ctx(card)
    action = {"kind": "set_field", "field": "goLive", "value": {"kind": "fixed", "date": ""}}
    assert (await _refusal(action, ctx)).code == "date_missing"
    await db.refresh(card)
    assert card.attributes["goLive"] == "2030-01-01"
    assert ctx.counters == {}


async def test_set_field_with_an_explicit_null_still_empties_a_date_field(db, world):
    card = await _contract_card(db, goLive="2030-01-01")
    result = await _run({"kind": "set_field", "field": "goLive", "value": None}, await _ctx(card))
    await db.refresh(card)
    assert "goLive" not in card.attributes
    assert result.code == "field_set"


async def test_set_field_with_a_relative_date_still_sets_it(db, world):
    card = await _contract_card(db)
    ctx = await _ctx(card)
    action = {"kind": "set_field", "field": "goLive", "value": {"kind": "today_plus", "days": 3}}
    await _run(action, ctx)
    await db.refresh(card)
    assert card.attributes["goLive"] == (ctx.subject.today + timedelta(days=3)).isoformat()


# --- a text a rule writes never carries a cost value ----------------------------------

COST_NUMBER = 987654


async def _asset(db, **attributes):
    from tests.conftest import create_card_type

    await create_card_type(
        db,
        key="Asset",
        label="Asset",
        fields_schema=[
            {
                "section": "General",
                "fields": [
                    {"key": "notes", "type": "text", "label": "Notes"},
                    {"key": "budget", "type": "cost", "label": "Budget"},
                    {"key": COST_FIELD, "type": "cost", "label": "Annual cost"},
                ],
            }
        ],
    )
    subjects.invalidate_snapshot()
    return await create_card(db, card_type="Asset", attributes=attributes)


async def _ctx_with_changes(card, changes) -> actions.RunContext:
    data = await gateway.get_card(str(card.id))
    subject = await subjects.build_subject(data, need=NEED, changes=changes)
    return actions.RunContext(
        rule=RULE,
        subject=subject,
        mm=await subjects.metamodel(),
        event={},
        dry_run=False,
        fire_key=f"{RULE['id']}:{card.id}:episode1",
    )


async def _todo_text(world, ctx, template) -> str:
    action = {
        "kind": "create_todo",
        "description_template": template,
        "assignee": _user(world.user.id),
    }
    await _run(action, ctx)
    return (await world.db.execute(select(Todo.description))).scalar_one()


async def test_a_template_renders_a_normal_attribute_and_no_cost_one(db, world):
    card = await _asset(db, notes="visible", budget=COST_NUMBER, **{COST_FIELD: COST_NUMBER})
    template = (
        "{{card.attributes.notes}}|{{card.attributes.budget}}|"
        f"{{{{card.attributes.{COST_FIELD}}}}}"
    )
    assert await _todo_text(world, await _ctx(card), template) == "visible||"


async def test_a_change_to_a_cost_field_keeps_its_name_and_loses_its_values(db, world):
    card = await _asset(db, budget=COST_NUMBER)
    changes = {"budget": {"old": 111, "new": COST_NUMBER}}
    ctx = await _ctx_with_changes(card, changes)
    template = (
        "{{change.field}}|{{change.old}}|{{change.new}}|"
        "{{changes.budget.old}}|{{changes.budget.new}}"
    )
    assert await _todo_text(world, ctx, template) == "budget||||"


async def test_a_change_of_attributes_drops_the_cost_keys_from_old_and_new(db, world):
    card = await _asset(db, notes="b", budget=COST_NUMBER)
    changes = {
        "attributes": {
            "old": {"notes": "a", "budget": 111},
            "new": {"notes": "b", "budget": COST_NUMBER, COST_FIELD: COST_NUMBER},
        }
    }
    ctx = await _ctx_with_changes(card, changes)
    template = (
        "{{change.old.notes}}|{{change.old.budget}}|{{change.new.budget}}|"
        f"{{{{changes.attributes.new.{COST_FIELD}}}}}|{{{{change.new.notes}}}}"
    )
    assert await _todo_text(world, ctx, template) == "a||||b"


async def test_a_change_to_a_normal_field_still_renders_its_values(db, world):
    card = await _asset(db, notes="b")
    ctx = await _ctx_with_changes(card, {"notes": {"old": "a", "new": "b"}})
    template = "{{change.field}} {{change.old}}>{{change.new}}"
    assert await _todo_text(world, ctx, template) == "notes a>b"


async def test_a_type_with_no_cost_field_is_untouched(db, world):
    card = await create_card(db, card_type="ITComponent", attributes={"x": 5})
    ctx = await _ctx_with_changes(card, {"x": {"old": 4, "new": 5}})
    template = "{{card.attributes.x}}|{{change.old}}>{{change.new}}"
    assert await _todo_text(world, ctx, template) == "5|4>5"


async def test_the_derived_total_is_never_rendered_for_a_type_the_snapshot_does_not_know(db, world):
    import dataclasses

    card = await _asset(db, notes="b", **{COST_FIELD: COST_NUMBER})
    changes = {"attributes": {"old": {COST_FIELD: 111}, "new": {COST_FIELD: COST_NUMBER}}}
    ctx = await _ctx_with_changes(card, changes)
    ctx.mm = dataclasses.replace(ctx.mm, card_types={})
    template = (
        f"{{{{card.attributes.{COST_FIELD}}}}}|{{{{change.old.{COST_FIELD}}}}}|"
        f"{{{{change.new.{COST_FIELD}}}}}|{{{{card.attributes.notes}}}}"
    )
    assert await _todo_text(world, ctx, template) == "|||b"


async def test_the_gateway_lists_the_derived_total_as_a_cost_field_of_every_type(db, world):
    types = {t["key"]: t for t in await gateway.card_types()}
    assert types["ITComponent"]["cost_fields"] == [COST_FIELD]


# ── notify ──────────────────────────────────────────────────────────────


@pytest.fixture
async def stored(db, bell):
    """``bell``, with the rule stored so its queue has a parent."""
    db.add(
        AutomationRule(
            id=uuid.UUID(RULE["id"]), name="Rule", subject_type="Application", definition={}
        )
    )
    await db.flush()
    return bell


def _notify(*recipients, **params) -> dict:
    return {
        "kind": "notify",
        "recipients": list(recipients),
        "title_template": "{{card.name}} changed",
        **params,
    }


OWNER = {"kind": "role_holder", "role": "owner"}
ARCHITECT = {"kind": "role_holder", "role": "architect"}


async def _hold(db, card, user, role="owner"):
    db.add(Stakeholder(card_id=card.id, user_id=user.id, role=role))
    await db.flush()


async def test_notify_sends_then_queues_then_does_both(db, world, stored):
    first, second = await create_card(db, name="One"), await create_card(db, name="Two")
    ctx = await _ctx(first)
    result = await _run(_notify(_user(world.user.id)), ctx)
    assert (result.code, result.params) == ("notified", {"count": 1, "queued": 0})
    assert ctx.counters == {"notified": 1}
    assert [r["title"] for r in stored] == ["One changed"]
    ctx = await _ctx(second)
    result = await _run(_notify(_user(world.user.id)), ctx)
    assert (result.code, result.params) == ("notice_queued", {"count": 1})
    assert ctx.counters == {"queued": 1}
    ctx = await _ctx(second)
    result = await _run(_notify(_user(world.user.id), _user(world.other.id)), ctx)
    assert (result.code, result.params) == ("notified", {"count": 1, "queued": 1})
    assert ctx.counters == {"notified": 1, "queued": 1}


async def test_notify_says_so_when_nobody_resolves(db, world, stored):
    card = await create_card(db)
    result = await _run(_notify(OWNER), await _ctx(card))
    assert (result.code, result.params) == ("nobody_to_notify", {})
    assert stored == []


async def test_notify_falls_back_only_when_no_recipient_resolves(db, world, stored):
    card = await create_card(db)
    await automation_settings.save({"fallback_user_id": str(world.other.id)})
    await _hold(db, card, world.user)
    await _run(_notify(ARCHITECT, OWNER), await _ctx(card))
    assert [r["user_id"] for r in stored] == [world.user.id]
    stored.clear()
    await _run(_notify(ARCHITECT), await _ctx(card))
    assert [r["user_id"] for r in stored] == [world.other.id]


async def test_notify_tells_one_person_once(db, world, stored):
    card = await create_card(db)
    await _hold(db, card, world.user)
    await _hold(db, card, world.user, "architect")
    result = await _run(_notify(OWNER, ARCHITECT, _user(world.user.id)), await _ctx(card))
    assert result.params == {"count": 1, "queued": 0} and len(stored) == 1


async def test_a_test_run_of_notify_queues_nothing_and_sends_nothing(db, world, stored):
    card = await create_card(db)
    ctx = await _ctx(card, dry_run=True)
    result = await actions.execute(_notify(_user(world.user.id)), ctx)
    assert (result.code, result.params) == ("notice_queued", {"count": 1})
    assert stored == []


async def test_a_notify_text_has_no_cost_value_and_names_no_other_card(db, world, stored):
    parent = await create_card(db, name="Suite")
    card = await create_card(
        db, name="Billing", parent_id=parent.id, attributes={COST_FIELD: 987654.0}
    )
    changes = {
        "parent_id": {"old": "OLDPARENT", "new": str(parent.id)},
        "attributes": {"old": {COST_FIELD: 111222}, "new": {COST_FIELD: 987654}},
    }
    ctx = await _ctx(
        card,
        event={"data": {"source_name": "Source card", "target_name": "Target card"}},
    )
    ctx.subject.changes = changes
    other_names = (
        "{{card.parent_id}}|{{trigger.source_name}}|{{trigger.target_name}}|"
        "{{change.old}}|{{change.new}}|{{changes.parent_id.old}}|{{changes.parent_id.new}}"
    )
    cost = f"{{{{card.attributes.{COST_FIELD}}}}}{{{{changes.attributes}}}}{{{{card}}}}"
    await _run(_notify(_user(world.user.id), message_template=f"[{other_names}] {cost}"), ctx)
    (row,) = stored
    message = row["message"]
    assert message.startswith("[||||||] ")
    for secret in ("987654", "111222", "OLDPARENT", str(parent.id), "Source card", "Target card"):
        assert secret not in message
    # the other actions of the same run read the context unchanged
    assert await ctx.render(other_names) == (
        f"{parent.id}|Source card|Target card|OLDPARENT|{parent.id}|OLDPARENT|{parent.id}"
    )


async def test_notify_tells_one_person_once_however_the_id_is_spelled(db, world, stored):
    card = await create_card(db)
    uid = world.user.id
    spellings = (str(uid), str(uid).upper(), f"{{{uid}}}", uid.urn, uid.hex)
    result = await _run(_notify(*[_user(s) for s in spellings]), await _ctx(card))
    assert [r["user_id"] for r in stored] == [uid]
    assert result.params == {"count": 1, "queued": 0}


SEND_SURVEY = {"kind": "send_survey", "name_template": "Check", "roles": ["owner"], "fields": []}


async def test_send_survey_only_counts_the_card_during_a_scan(db, world):
    card = await create_card(db)
    ctx = await _ctx(card)
    ctx.collector = notices.Collector()
    result = await actions.execute(SEND_SURVEY, ctx)
    assert (result.code, ctx.counters) == ("survey_card_added", {"survey_cards": 1})


async def test_send_survey_outside_a_scan_is_not_available(db, world):
    card = await create_card(db)
    error = await _refusal(SEND_SURVEY, await _ctx(card))
    assert (error.code, error.params) == ("action_not_available", {"kind": "send_survey"})


async def _survey_notify_ctx(db, **card):
    """A run of a rule about surveys: its subject is a survey, not a card."""
    ctx = await _ctx(await create_card(db))
    ctx.subject.card = {"id": "survey-1", "type": model.SURVEY_SUBJECT, **card}
    ctx.collector = notices.Collector()
    return ctx


NOTICE_TEXTS: dict[str, str] = {
    "title_template": "Late",
    "message_template": "Body",
    "summary_title_template": "{{count}} waiting",
}


async def test_the_survey_context_names_the_survey_the_rule_and_the_day(db, world):
    ctx = await _survey_notify_ctx(db, name="Q1", pending=2)
    assert ctx.survey_context() == {
        "survey": {"name": "Q1", "pending": 2},
        "rule": {"name": "Rule"},
        "today": ctx.subject.today,
    }


async def test_notify_about_a_survey_collects_exactly_what_it_says(db, world):
    ctx = await _survey_notify_ctx(db, name="Q1")
    action = _notify(_user(world.user.id), **NOTICE_TEXTS)
    await actions.execute(action, ctx)
    assert ctx.collector._surveys == [
        notices.SurveyNotice(
            str(world.user.id), "survey-1", "Q1", "Late", "Body", "{{count}} waiting"
        )
    ]


@pytest.mark.parametrize("name", ["Billing", ""])
async def test_notify_about_a_card_collects_exactly_what_it_says(db, world, name):
    card = await create_card(db)
    ctx = await _ctx(card)
    ctx.subject.card["name"] = name
    ctx.collector = notices.Collector()
    action = _notify(_user(world.user.id), **NOTICE_TEXTS)
    await actions.execute(action, ctx)
    assert ctx.collector._notices == [
        notices.Notice(str(world.user.id), str(card.id), name, "Late", "Body", "{{count}} waiting")
    ]


async def test_remind_survey_only_counts_the_survey_during_a_scan(db, world):
    ctx = await _ctx(await create_card(db))
    ctx.collector = notices.Collector()
    result = await actions.execute({"kind": "remind_survey"}, ctx)
    assert result == actions.ActionResult("remind_survey", "survey_reminder_added")
    assert ctx.counters == {"reminder_surveys": 1}


async def test_remind_survey_outside_a_scan_is_not_available(db, world):
    card = await create_card(db)
    error = await _refusal({"kind": "remind_survey"}, await _ctx(card))
    assert (error.code, error.params) == ("action_not_available", {"kind": "remind_survey"})


# --- webhook -----------------------------------------------------------------------------

HOOK_URL = "https://hooks.example.com/tok-123?key=v"
HOOK = {"kind": "webhook", "url": HOOK_URL}


@pytest.fixture
async def hooks(db, world, monkeypatch) -> list[dict]:
    """The host is allowed and ``webhook.send`` is faked; the calls it got."""
    await automation_settings.save({"webhook_allow_hosts": ["hooks.example.com"]}, db=db)
    calls: list[dict] = []

    async def fake(url, body, *, allow_hosts, secret):
        calls.append(
            {"url": url, "body": json.loads(body), "hosts": list(allow_hosts), "secret": secret}
        )
        return 201

    monkeypatch.setattr(webhook, "send", fake)
    return calls


async def test_a_webhook_sends_the_card_and_opens_no_write(db, world, hooks):
    card = await create_card(db, name="Billing")
    ctx = await _ctx(card, event={"event": "card.created", "timestamp": "2026-01-02T03:04:05"})
    result = await actions.execute(HOOK, ctx)
    (call,) = hooks
    assert (result.code, result.params) == (
        "webhook_sent",
        {"host": "hooks.example.com", "status": 201},
    )
    assert ctx.counters == {"webhooks": 1}
    assert (call["url"], call["hosts"], call["secret"]) == (
        HOOK_URL,
        ["hooks.example.com"],
        None,
    )
    assert call["body"]["card"]["name"] == "Billing"
    assert (call["body"]["trigger"], call["body"]["timestamp"]) == (
        "card.created",
        "2026-01-02T03:04:05",
    )
    assert call["body"]["rule"] == {"id": RULE["id"], "name": "Rule"}


async def test_a_webhook_outside_an_event_is_a_schedule_with_a_time(db, world, hooks):
    card = await create_card(db)
    await actions.execute(HOOK, await _ctx(card))
    body = hooks[0]["body"]
    assert body["trigger"] == "schedule"
    assert body["timestamp"].endswith("+00:00")


async def test_the_body_drops_the_cost_fields_of_the_card_type(db, world, hooks):
    money = {COST_FIELD: 424242, COST_ITEMS_KEY: [424242], min(LICENSE_KEYS): [424242]}
    card = await create_card(db, attributes={**money, "notes": "n"})
    changes = {"attributes": {"old": {**money}, "new": {**money, "notes": "n"}}}
    data = await gateway.get_card(str(card.id))
    ctx = await _ctx(card, event={"event": "card.updated"})
    ctx.subject = await subjects.build_subject(data, need=NEED, changes=changes)
    await actions.execute(HOOK, ctx)
    body = hooks[0]["body"]
    assert "424242" not in json.dumps(body)
    assert not [key for key in money if key in json.dumps(body)]
    assert body["changes"] == {"attributes": {"old": {}, "new": {"notes": "n"}}}


async def test_changes_are_sent_only_for_an_update(db, world, hooks):
    card = await create_card(db)
    changes = {"name": {"old": "a", "new": "b"}}
    ctx = await _ctx_with_changes(card, changes)
    await actions.execute(HOOK, ctx)
    assert hooks[0]["body"]["changes"] is None


async def test_a_relation_event_names_nothing_of_the_other_end(db, world, hooks):
    card = await create_card(db)
    other = await create_card(db, card_type="ITComponent", name="Hidden Server")
    ctx = await _ctx(
        card,
        event={
            "event": "relation.created",
            "data": {
                "type": "app_to_itc",
                "source_id": str(card.id),
                "target_id": str(other.id),
                "target_name": "Hidden Server",
            },
        },
    )
    await actions.execute(HOOK, ctx)
    text = json.dumps(hooks[0]["body"])
    assert "Hidden Server" not in text and str(other.id) not in text
    assert hooks[0]["body"]["trigger"] == "relation.created"


async def test_the_body_reads_the_card_as_earlier_actions_left_it(db, world, hooks):
    card = await create_card(db, name="Billing")
    ctx = await _ctx(card)
    await _run({"kind": "set_name", "template": "Renamed"}, ctx)
    await actions.execute(HOOK, ctx)
    assert hooks[0]["body"]["card"]["name"] == "Renamed"


async def test_a_named_secret_signs_the_call(db, world, hooks):
    await webhook_secrets.put(db, "ci", "s" * 20)
    card = await create_card(db)
    await actions.execute({**HOOK, "secret": "ci"}, await _ctx(card))
    assert hooks[0]["secret"] == "s" * 20


@pytest.mark.parametrize("dry_run", [False, True])
async def test_a_missing_secret_sends_nothing(db, world, hooks, dry_run):
    card = await create_card(db)
    error = await _refusal({**HOOK, "secret": "gone"}, await _ctx(card, dry_run=dry_run))
    assert (error.code, error.params) == ("webhook_secret_missing", {"name": "gone"})
    assert hooks == []


async def test_a_test_run_calls_nobody(db, world, monkeypatch):
    await automation_settings.save({"webhook_allow_hosts": ["hooks.example.com"]}, db=db)

    async def never(*args, **kwargs):
        raise AssertionError("a test run called out")

    monkeypatch.setattr(webhook, "send", never)
    monkeypatch.setattr(webhook, "resolve_host", never)
    card = await create_card(db)
    ctx = await _ctx(card, dry_run=True)
    result = await actions.execute(HOOK, ctx)
    assert (result.code, result.params) == ("webhook_sent", {"host": "hooks.example.com"})
    assert ctx.counters == {"webhooks": 1}


async def test_a_test_run_still_refuses_a_host_not_on_the_list(db, world):
    card = await create_card(db)
    error = await _refusal(HOOK, await _ctx(card, dry_run=True))
    assert (error.code, error.params) == (
        "webhook_host_not_allowed",
        {"host": "hooks.example.com"},
    )


async def test_the_summary_names_the_host_and_never_the_path(db, world, hooks, monkeypatch):
    card = await create_card(db)
    result = await actions.execute(HOOK, await _ctx(card))
    assert "tok-123" not in json.dumps(result.as_dict())

    async def refused(url, body, **kwargs):
        raise webhook.WebhookError("webhook_rejected", {"host": "hooks.example.com", "status": 500})

    monkeypatch.setattr(webhook, "send", refused)
    error = await _refusal(HOOK, await _ctx(card))
    assert (error.code, error.params) == (
        "webhook_rejected",
        {"host": "hooks.example.com", "status": 500},
    )
