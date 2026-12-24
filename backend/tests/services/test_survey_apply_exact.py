"""``services/survey_apply.py`` pinned beyond its happy paths: what each relation and
stakeholder change publishes and recalculates, what a response writes onto the card, and
which responses the stakeholder pre-lock lets through."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select, update

from app.models.calculation import Calculation
from app.models.event import Event
from app.models.relation import Relation
from app.models.stakeholder import Stakeholder
from app.models.survey import Survey, SurveyResponse
from app.models.user import User
from app.services import (
    calculation_engine,
    card_read_scope,
    card_write_service,
    stakeholder_service,
)
from app.services import survey_apply as sa
from app.services.bo_relationship_constants import BO_TYPE, ER_RELATION
from tests.conftest import (
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)
from tests.lifecycle_lock_helpers import load_maintainer

FIELD = {"relation_type_key": "relAppToITC", "direction": "outgoing"}
STAKE_FIELD = {"key": "who", "kind": "stakeholder", "role": "observer"}


async def _events(db, event_type):
    return list(await db.scalars(select(Event).where(Event.event_type == event_type)))


async def _env(db):
    await create_card_type(db, key="Application", label="Application")
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_relation_type(
        db, key="relAppToITC", source_type_key="Application", target_type_key="ITComponent"
    )
    app = await create_card(db, name="App")
    keep = await create_card(db, card_type="ITComponent", name="Keep")
    drop = await create_card(db, card_type="ITComponent", name="Drop")
    add = await create_card(db, card_type="ITComponent", name="Add")
    for peer in (keep, drop):
        await create_relation(db, type_key="relAppToITC", source_id=app.id, target_id=peer.id)
    actor = await create_user(db, email="actor@x.com")
    return app, keep, drop, add, actor


@pytest.fixture
def calc_calls(monkeypatch):
    calls: list[uuid.UUID] = []

    async def fake(db, card, **kwargs):
        calls.append(card.id)
        return []

    monkeypatch.setattr(calculation_engine, "run_calculations_for_card", fake)
    return calls


async def test_a_relation_answer_publishes_created_and_deleted_events_to_both_ends(db, calc_calls):
    app, keep, drop, add, actor = await _env(db)
    changed = await sa.apply_relation_change(
        db, app, FIELD, [{"id": str(keep.id)}, {"id": str(add.id)}], actor.id
    )
    assert changed is True

    created = await _events(db, "relation.created")
    assert sorted((e.card_id, e.data["direction"]) for e in created) == sorted(
        [(app.id, "outgoing"), (add.id, "incoming")]
    )
    for event in created:
        assert event.user_id == actor.id
        assert event.data["source"] == "survey_response"
        assert event.data["type"] == "relAppToITC"
        assert (event.data["source_id"], event.data["target_id"]) == (str(app.id), str(add.id))
        assert (event.data["source_name"], event.data["target_name"]) == ("App", "Add")

    deleted = await _events(db, "relation.deleted")
    assert sorted((e.card_id, e.data["direction"]) for e in deleted) == sorted(
        [(app.id, "outgoing"), (drop.id, "incoming")]
    )
    for event in deleted:
        assert event.user_id == actor.id
        assert event.data["source"] == "survey_response"
        assert (event.data["source_id"], event.data["target_id"]) == (str(app.id), str(drop.id))
        assert (event.data["source_name"], event.data["target_name"]) == ("App", "Drop")

    rows = await db.scalars(select(Relation).where(Relation.type == "relAppToITC"))
    assert {r.target_id for r in rows} == {keep.id, add.id}


async def test_a_relation_answer_carries_the_callers_extra_instead_of_the_default(db, calc_calls):
    app, keep, drop, add, actor = await _env(db)
    await sa.apply_relation_change(
        db, app, FIELD, [{"id": str(keep.id)}], actor.id, {"survey_name": "Q3"}
    )
    events = await _events(db, "relation.deleted")
    assert len(events) == 2
    for event in events:
        assert event.data["survey_name"] == "Q3"
        assert "source" not in event.data


async def test_every_touched_card_is_recalculated_and_an_untouched_one_is_not(db, calc_calls):
    app, keep, drop, add, actor = await _env(db)
    for card_type in ("Application", "ITComponent"):
        db.add(
            Calculation(
                name=card_type,
                formula="relation_count.relAppToITC",
                target_type_key=card_type,
                target_field_key="n",
                is_active=True,
                execution_order=0,
            )
        )
    await db.flush()
    await sa.apply_relation_change(
        db, app, FIELD, [{"id": str(keep.id)}, {"id": str(add.id)}], actor.id
    )
    assert sorted(calc_calls) == sorted([app.id, drop.id, add.id])


async def test_an_unchanged_relation_answer_recalculates_nothing(db, calc_calls):
    app, keep, drop, add, actor = await _env(db)
    changed = await sa.apply_relation_change(
        db, app, FIELD, [{"id": str(keep.id)}, {"id": str(drop.id)}], actor.id
    )
    assert changed is False
    assert calc_calls == []
    assert await _events(db, "relation.created") == []
    assert await _events(db, "relation.deleted") == []


async def test_a_removal_alone_reports_a_change(db, calc_calls):
    app, keep, drop, add, actor = await _env(db)
    assert await sa.apply_relation_change(db, app, FIELD, [], actor.id) is True
    assert not (await db.scalars(select(Relation).where(Relation.type == "relAppToITC"))).all()


async def test_an_incoming_field_links_the_peer_as_the_source(db, calc_calls):
    app, keep, drop, add, actor = await _env(db)
    other = await create_card(db, name="Other app")
    field = {"relation_type_key": "relAppToITC", "direction": "incoming"}
    await sa.apply_relation_change(
        db, keep, field, [{"id": str(app.id)}, {"id": str(other.id)}], actor.id
    )
    created = await _events(db, "relation.created")
    assert {(e.data["source_id"], e.data["target_id"]) for e in created} == {
        (str(other.id), str(keep.id))
    }
    rows = list(await db.scalars(select(Relation).where(Relation.type == "relAppToITC")))
    assert {(r.source_id, r.target_id) for r in rows} == {
        (app.id, keep.id),
        (app.id, drop.id),
        (other.id, keep.id),
    }
    await sa.apply_relation_change(db, keep, field, [], actor.id)
    deleted = await _events(db, "relation.deleted")
    assert {(e.data["source_id"], e.data["target_id"]) for e in deleted} == {
        (str(app.id), str(keep.id)),
        (str(other.id), str(keep.id)),
    }


async def test_a_stale_field_direction_never_writes_the_relation_backwards(db, calc_calls):
    app, keep, drop, add, actor = await _env(db)
    stale = {"relation_type_key": "relAppToITC", "direction": "incoming"}
    await sa.apply_relation_change(
        db, app, stale, [{"id": str(keep.id)}, {"id": str(add.id)}], actor.id
    )
    rows = list(await db.scalars(select(Relation).where(Relation.type == "relAppToITC")))
    assert {(r.source_id, r.target_id) for r in rows} == {(app.id, keep.id), (app.id, add.id)}


async def test_a_card_the_actor_cannot_read_refuses_the_whole_answer_as_404(db, calc_calls):
    await create_role(db, key="surveyor", permissions={"surveys.manage": True})
    await create_card_type(db, key="Application", label="Application")
    await create_card_type(
        db,
        key="ITComponent",
        label="IT Component",
        role_permissions={"surveyor": {"inventory.view": False}},
    )
    await create_relation_type(
        db, key="relAppToITC", source_type_key="Application", target_type_key="ITComponent"
    )
    app = await create_card(db, name="App")
    hidden = await create_card(db, card_type="ITComponent", name="Hidden")
    actor = await create_user(db, role="surveyor", email="blind@x.com")
    with pytest.raises(HTTPException) as error:
        await sa.apply_relation_change(
            db, app, FIELD, [{"id": str(hidden.id)}], actor.id, actor=actor
        )
    assert error.value.status_code == 404
    assert not (await db.scalars(select(Relation))).all()


async def test_a_malformed_relation_answer_is_refused(db, calc_calls):
    app, keep, drop, add, actor = await _env(db)
    with pytest.raises(sa.SurveyFieldError):
        await sa.apply_relation_change(db, app, FIELD, "not-a-list", actor.id)
    with pytest.raises(sa.SurveyFieldError):
        await sa.apply_relation_change(db, app, FIELD, ["nope"], actor.id)


async def test_only_business_object_links_lock_their_pairs(db, calc_calls, monkeypatch):
    from app.services import card_write_service

    pairs: list[list] = []

    async def capture(session, batch):
        pairs.append(sorted((k, str(s), str(t)) for k, s, t in batch))

    monkeypatch.setattr(card_write_service, "lock_bo_relation_writes", capture)
    app, keep, drop, add, actor = await _env(db)
    await sa.apply_relation_change(db, app, FIELD, [{"id": str(add.id)}], actor.id)
    assert pairs == []

    await create_card_type(db, key=BO_TYPE, label="Business Object")
    await create_relation_type(
        db, key=ER_RELATION, source_type_key=BO_TYPE, target_type_key=BO_TYPE
    )
    first = await create_card(db, card_type=BO_TYPE, name="First")
    second = await create_card(db, card_type=BO_TYPE, name="Second")
    er = {"relation_type_key": ER_RELATION, "direction": "outgoing"}
    await sa.apply_relation_change(db, first, er, [{"id": str(second.id)}], actor.id)
    assert pairs == [[(ER_RELATION, str(first.id), str(second.id))]]
    rows = list(await db.scalars(select(Relation).where(Relation.type == ER_RELATION)))
    assert [(r.source_id, r.target_id) for r in rows] == [(first.id, second.id)]


# ── stakeholders ────────────────────────────────────────────────────────────


async def _holders_env(db):
    await create_card_type(db, key="Application", label="Application")
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="observer", label="Observer"
    )
    actor = await create_user(db, email="holder-actor@x.com")
    one = await create_user(db, email="one@x.com", display_name="One")
    two = await create_user(db, email="two@x.com", display_name="Two")
    card = await create_card(db, name="Roles")
    db.add(Stakeholder(card_id=card.id, user_id=one.id, role="observer"))
    await db.flush()
    return actor, one, two, card


def _ref(user):
    return {"id": str(user.id)}


@pytest.fixture
def rescored(monkeypatch):
    calls = []

    async def fake_rescore(session, card_id):
        calls.append(card_id)

    monkeypatch.setattr(stakeholder_service, "rescore_after_stakeholder_change", fake_rescore)
    return calls


async def test_stakeholder_changes_publish_one_event_per_person_and_rescore_once(db, rescored):
    actor, one, two, card = await _holders_env(db)
    changed = await sa.apply_stakeholder_change(
        db,
        card,
        "observer",
        [_ref(two)],
        actor.id,
        {"survey_name": "Q3"},
        snapshot=[_ref(one)],
    )
    assert changed is True
    assert rescored == [card.id]
    (added,) = await _events(db, "stakeholder.added")
    (removed,) = await _events(db, "stakeholder.removed")
    for event, person in ((added, two), (removed, one)):
        assert event.card_id == card.id
        assert event.user_id == actor.id
        assert event.data["user_id"] == str(person.id)
        assert event.data["user_display_name"] == person.display_name
        assert event.data["role"] == "observer"
        assert event.data["role_label"] == "Observer"
        assert event.data["summary"] == f"{person.display_name} · Observer"
        assert event.data["survey_name"] == "Q3"
    rows = await db.scalars(select(Stakeholder).where(Stakeholder.card_id == card.id))
    assert {r.user_id for r in rows} == {two.id}


async def test_an_unchanged_stakeholder_answer_publishes_and_rescores_nothing(db, rescored):
    actor, one, two, card = await _holders_env(db)
    changed = await sa.apply_stakeholder_change(
        db, card, "observer", [_ref(one)], actor.id, snapshot=[_ref(one)]
    )
    assert changed is False
    assert rescored == []
    assert await _events(db, "stakeholder.added") == []
    assert await _events(db, "stakeholder.removed") == []


async def test_a_role_the_card_type_lacks_is_refused_by_name(db):
    actor, one, two, card = await _holders_env(db)
    with pytest.raises(
        sa.SurveyFieldError, match="Unknown stakeholder role for Application: ghost"
    ):
        await sa.apply_stakeholder_change(db, card, "ghost", [_ref(two)], actor.id)


async def test_the_users_are_locked_unless_the_caller_already_did(db, monkeypatch):
    locked = []

    async def fake_lock(session, ids, **kwargs):
        locked.append(set(ids))

    monkeypatch.setattr(stakeholder_service, "lock_stakeholder_users", fake_lock)
    actor, one, two, card = await _holders_env(db)
    await sa.apply_stakeholder_change(db, card, "observer", [_ref(two)], actor.id)
    assert locked == [{two.id}]
    await sa.apply_stakeholder_change(
        db, card, "observer", [_ref(one)], actor.id, users_locked=True
    )
    assert locked == [{two.id}]


# ── stakeholder_answer_user_ids / lock_survey_stakeholder_cards ─────────────


def test_answer_user_ids_come_only_from_unconfirmed_stakeholder_answers_with_a_value():
    one, two, three, four = (uuid.uuid4() for _ in range(4))
    fields = [
        STAKE_FIELD,
        {"key": "confirmed", "kind": "stakeholder", "role": "owner"},
        {"key": "empty", "kind": "stakeholder", "role": "x"},
        {"key": "plain"},
        {"key": "rel", "kind": "relation", "relation_type_key": "r", "direction": "outgoing"},
    ]
    responses = {
        "who": {"new_value": [{"id": str(one)}, str(two)]},
        "confirmed": {"confirmed": True, "new_value": [str(three)]},
        "empty": {"new_value": None},
        "plain": {"new_value": [str(four)]},
        "rel": {"new_value": [str(four)]},
        "unknown": {"new_value": [str(four)]},
    }
    assert sa.stakeholder_answer_user_ids(fields, responses) == {one, two}
    assert sa.stakeholder_answer_user_ids(None, responses) == set()
    assert sa.stakeholder_answer_user_ids(fields, None) == set()
    assert sa.stakeholder_answer_user_ids(fields, {"who": "not a dict"}) == set()


def test_answer_user_ids_refuse_a_malformed_list():
    with pytest.raises(sa.SurveyFieldError):
        sa.stakeholder_answer_user_ids([STAKE_FIELD], {"who": {"new_value": "x"}})


async def _locking_env(db, monkeypatch):
    calls = SimpleNamespace(authorized=[], users=[], cards=[], refused=set())

    async def authorize(session, actor, card_id, **kwargs):
        calls.authorized.append(card_id)
        if card_id in calls.refused:
            raise HTTPException(status_code=403, detail="no")

    async def lock_users(session, ids, **kwargs):
        calls.users.append(set(ids))

    async def lock_cards(session, ids):
        calls.cards.append(list(ids))

    monkeypatch.setattr(stakeholder_service, "authorize_stakeholder_card", authorize)
    monkeypatch.setattr(stakeholder_service, "lock_stakeholder_users", lock_users)
    monkeypatch.setattr(stakeholder_service, "lock_stakeholder_cards", lock_cards)
    await create_card_type(db, key="Application", label="Application")
    actor = await create_user(db, email="locker@x.com")
    return calls, actor


async def _survey(db, fields, actor):
    survey = Survey(
        name="S", target_type_key="Application", fields=fields, created_by=actor.id, status="active"
    )
    db.add(survey)
    await db.flush()
    return survey


async def _response(db, survey, card, user, answers, **kw):
    row = SurveyResponse(
        survey_id=survey.id,
        card_id=card.id,
        user_id=user.id,
        status=kw.get("status", "completed"),
        applied=kw.get("applied", False),
        responses=answers,
    )
    db.add(row)
    await db.flush()
    return row


async def test_the_pre_lock_does_nothing_for_a_survey_without_stakeholder_fields(db, monkeypatch):
    calls, actor = await _locking_env(db, monkeypatch)
    survey = await _survey(db, [{"key": "note"}, "junk"], actor)
    card = await create_card(db)
    row = await _response(db, survey, card, actor, {"note": {"new_value": "x"}})
    await sa.lock_survey_stakeholder_cards(db, survey, [str(row.id)], actor)
    assert (calls.authorized, calls.users, calls.cards) == ([], [], [])


async def test_the_pre_lock_covers_only_completed_unapplied_authorized_responses(db, monkeypatch):
    calls, actor = await _locking_env(db, monkeypatch)
    survey = await _survey(db, [STAKE_FIELD, "junk"], actor)
    other_survey = await _survey(db, [STAKE_FIELD], actor)
    people = [await create_user(db, email=f"p{i}@x.com") for i in range(6)]
    cards = [await create_card(db, name=f"C{i}") for i in range(6)]
    ok, pending, done, refused, foreign, broken = cards
    calls.refused = {refused.id}

    def answer(user):
        return {"who": {"new_value": [str(user.id)]}}

    rows = [
        await _response(db, survey, ok, people[0], answer(people[0])),
        await _response(db, survey, pending, people[1], answer(people[1]), status="pending"),
        await _response(db, survey, done, people[2], answer(people[2]), applied=True),
        await _response(db, survey, refused, people[3], answer(people[3])),
        await _response(db, other_survey, foreign, people[4], answer(people[4])),
        await _response(db, survey, broken, people[5], {"who": {"new_value": "garbage"}}),
    ]
    await sa.lock_survey_stakeholder_cards(db, survey, [str(r.id) for r in rows], actor)

    assert set(calls.authorized) == {ok.id, refused.id, broken.id}
    assert calls.authorized == sorted(calls.authorized)
    assert calls.users == [{people[0].id}]
    assert calls.cards == [sorted([ok.id, broken.id])]


async def test_the_pre_lock_ignores_responses_not_in_the_batch(db, monkeypatch):
    calls, actor = await _locking_env(db, monkeypatch)
    survey = await _survey(db, [STAKE_FIELD], actor)
    first, second = await create_card(db, name="One"), await create_card(db, name="Two")
    mine = await _response(db, survey, first, actor, {"who": {"new_value": [str(actor.id)]}})
    other = await create_user(db, email="other@x.com")
    await _response(db, survey, second, other, {"who": {"new_value": [str(other.id)]}})
    await sa.lock_survey_stakeholder_cards(db, survey, [str(mine.id)], actor)
    assert calls.authorized == [first.id]
    assert calls.users == [{actor.id}]
    assert calls.cards == [[first.id]]


# ── apply_response ──────────────────────────────────────────────────────────


def _survey_ns(fields):
    return SimpleNamespace(id=uuid.uuid4(), name="Quarterly", fields=fields)


def _response_ns(user, answers):
    return SimpleNamespace(id=uuid.uuid4(), user_id=user.id, responses=answers)


async def _admin(db):
    await create_role(db, key="admin", permissions={"*": True})
    return await create_user(db, email="admin@x.com")


SCHEMA = [
    {
        "section": "Main",
        "fields": [
            {"key": "note", "label": "Note", "type": "text"},
            {"key": "other", "label": "Other", "type": "text"},
            {"key": "budget", "label": "Budget", "type": "cost"},
        ],
    }
]


async def test_attribute_answers_merge_onto_the_live_attributes_with_provenance(db):
    admin = await _admin(db)
    await create_card_type(db, key="Application", fields_schema=SCHEMA)
    card = await create_card(db, attributes={"note": "old", "other": "keep"})
    survey = _survey_ns([{"key": "note"}, {"key": "other"}])
    resp = _response_ns(
        admin,
        {
            "note": {"new_value": "fresh"},
            "other": {"confirmed": True, "new_value": "ignored"},
        },
    )
    assert await sa.apply_response(db, survey, resp, card, admin, can_edit_costs=True) is True
    assert card.attributes == {"note": "fresh", "other": "keep"}
    (event,) = await _events(db, "card.updated")
    assert event.data["source"] == "survey_response"
    assert event.data["survey_id"] == str(survey.id)
    assert event.data["response_id"] == str(resp.id)
    assert event.data["respondent_name"] == admin.display_name


async def test_a_response_with_nothing_to_write_changes_nothing(db):
    admin = await _admin(db)
    await create_card_type(db, key="Application", fields_schema=SCHEMA)
    card = await create_card(db, attributes={"note": "old"})
    survey = _survey_ns([{"key": "note"}, {"key": "other"}])
    resp = _response_ns(
        admin,
        {
            "note": {"new_value": None},
            "other": "not-a-dict",
            "missing": {"confirmed": True},
        },
    )
    assert await sa.apply_response(db, survey, resp, card, admin, can_edit_costs=True) is False
    assert card.attributes == {"note": "old"}
    assert await _events(db, "card.updated") == []


async def test_an_answer_for_a_field_the_survey_does_not_declare_is_a_plain_attribute(db):
    admin = await _admin(db)
    await create_card_type(db, key="Application", fields_schema=SCHEMA)
    card = await create_card(db, attributes={})
    resp = _response_ns(admin, {"note": {"new_value": "n"}})
    assert await sa.apply_response(db, _survey_ns(None), resp, card, admin, can_edit_costs=True)
    assert card.attributes == {"note": "n"}


async def test_without_the_cost_right_a_cost_answer_is_dropped_and_the_rest_applies(db):
    admin = await _admin(db)
    await create_card_type(db, key="Application", fields_schema=SCHEMA)
    card = await create_card(db, attributes={"budget": 100, "note": "old"})
    survey = _survey_ns([{"key": "budget"}, {"key": "note"}])
    resp = _response_ns(admin, {"budget": {"new_value": 999}, "note": {"new_value": "new"}})
    await sa.apply_response(db, survey, resp, card, admin, can_edit_costs=False)
    assert card.attributes == {"budget": 100, "note": "new"}
    other = await create_card(db, attributes={"budget": 100})
    await sa.apply_response(db, survey, resp, other, admin, can_edit_costs=True)
    assert other.attributes == {"budget": 999, "note": "new"}


async def test_lifecycle_answers_set_clear_and_ignore_phases(db):
    admin = await _admin(db)
    await create_card_type(db, key="Application")
    card = await create_card(
        db, lifecycle={"plan": "2024-01-01", "endOfLife": "2030-01-01", "active": "2025-01-01"}
    )
    survey = _survey_ns(
        [
            {"key": "lc:plan", "kind": "lifecycle", "phase": "plan"},
            {"key": "lc:eol", "kind": "lifecycle", "phase": "endOfLife"},
            {"key": "lc:active", "kind": "lifecycle", "phase": "active"},
        ]
    )
    resp = _response_ns(
        admin,
        {
            "lc:plan": {"new_value": "2023-02-03"},
            "lc:eol": {"new_value": ""},
            "lc:active": {"new_value": None},
        },
    )
    assert await sa.apply_response(db, survey, resp, card, admin, can_edit_costs=True) is True
    assert card.lifecycle == {"plan": "2023-02-03", "active": "2025-01-01"}


async def test_a_lifecycle_answer_that_is_not_a_date_is_refused(db):
    admin = await _admin(db)
    await create_card_type(db, key="Application")
    card = await create_card(db)
    survey = _survey_ns([{"key": "lc", "kind": "lifecycle", "phase": "plan"}])
    resp = _response_ns(admin, {"lc": {"new_value": "soon"}})
    with pytest.raises(sa.SurveyFieldError, match="Not a date: soon"):
        await sa.apply_response(db, survey, resp, card, admin, can_edit_costs=True)


@pytest.mark.parametrize("report", [True, False])
async def test_a_maintained_phase_keeps_its_date_and_is_reported_when_asked(db, report):
    from app.services.extensions.registry import extension_registry

    admin = await _admin(db)
    await create_card_type(db, key="Application")
    load_maintainer()
    try:
        card = await create_card(
            db,
            lifecycle={"plan": "2024-01-01", "endOfLife": "2029-01-01"},
            lifecycle_maintained={"ext": "acme-sync", "phases": ["endOfLife"]},
        )
        survey = _survey_ns(
            [
                {"key": "lc:plan", "kind": "lifecycle", "phase": "plan"},
                {"key": "lc:eol", "kind": "lifecycle", "phase": "endOfLife"},
            ]
        )
        resp = _response_ns(
            admin, {"lc:plan": {"new_value": "2023-01-01"}, "lc:eol": {"new_value": ""}}
        )
        skipped: list[str] = []
        await sa.apply_response(
            db,
            survey,
            resp,
            card,
            admin,
            can_edit_costs=True,
            skipped_phases=skipped if report else None,
        )
        assert card.lifecycle == {"plan": "2023-01-01", "endOfLife": "2029-01-01"}
        assert skipped == (["endOfLife"] if report else [])
    finally:
        extension_registry.clear()


async def test_an_unmaintained_card_reports_no_skipped_phase(db):
    admin = await _admin(db)
    await create_card_type(db, key="Application")
    card = await create_card(db, lifecycle={})
    survey = _survey_ns([{"key": "lc", "kind": "lifecycle", "phase": "plan"}])
    skipped: list[str] = []
    await sa.apply_response(
        db,
        survey,
        _response_ns(admin, {"lc": {"new_value": "2023-01-01"}}),
        card,
        admin,
        can_edit_costs=True,
        skipped_phases=skipped,
    )
    assert skipped == []
    assert card.lifecycle == {"plan": "2023-01-01"}


async def test_a_relation_answer_is_applied_and_counts_as_a_change(db, calc_calls):
    admin = await _admin(db)
    app, keep, drop, add, _actor = await _env(db)
    survey = _survey_ns([{"key": "peers", "kind": "relation", **FIELD}])
    resp = _response_ns(admin, {"peers": {"new_value": [{"id": str(add.id)}]}})
    assert await sa.apply_response(db, survey, resp, app, admin, can_edit_costs=True) is True
    rows = await db.scalars(select(Relation).where(Relation.type == "relAppToITC"))
    assert {r.target_id for r in rows} == {add.id}
    created = await _events(db, "relation.created")
    assert {e.data["survey_id"] for e in created} == {str(survey.id)}
    assert {e.user_id for e in created} == {admin.id}


async def test_a_stakeholder_answer_needs_the_manage_right(db):
    admin = await _admin(db)
    await create_card_type(db, key="Application", label="Application")
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="observer", label="Observer"
    )
    person = await create_user(db, email="new-holder@x.com")
    card = await create_card(db)
    survey = _survey_ns([STAKE_FIELD])
    resp = _response_ns(admin, {"who": {"new_value": [_ref(person)], "current_value": []}})
    with pytest.raises(sa.SurveyFieldError, match="requires stakeholders.manage on the card"):
        await sa.apply_response(
            db, survey, resp, card, admin, can_edit_costs=True, can_manage_stakeholders=False
        )
    assert not (await db.scalars(select(Stakeholder))).all()

    assert await sa.apply_response(db, survey, resp, card, admin, can_edit_costs=True) is True
    rows = await db.scalars(select(Stakeholder).where(Stakeholder.card_id == card.id))
    assert [(r.user_id, r.role) for r in rows] == [(person.id, "observer")]
    (event,) = await _events(db, "stakeholder.added")
    assert event.data["survey_name"] == "Quarterly"


@pytest.mark.parametrize("users_locked", [True, False])
async def test_stakeholder_users_are_locked_up_front_unless_the_caller_did(
    db, monkeypatch, users_locked
):
    admin = await _admin(db)
    await create_card_type(db, key="Application", label="Application")
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="observer", label="Observer"
    )
    person = await create_user(db, email="locked-holder@x.com")
    card = await create_card(db)
    locked: list[set] = []
    real_lock = stakeholder_service.lock_stakeholder_users

    async def lock(session, ids, **kwargs):
        locked.append(set(ids))
        await real_lock(session, ids, **kwargs)

    monkeypatch.setattr(stakeholder_service, "lock_stakeholder_users", lock)
    resp = _response_ns(admin, {"who": {"new_value": [_ref(person)], "current_value": []}})
    await sa.apply_response(
        db,
        _survey_ns([STAKE_FIELD]),
        resp,
        card,
        admin,
        can_edit_costs=True,
        users_locked=users_locked,
    )
    if users_locked:
        assert not any(person.id in ids for ids in locked)
    else:
        assert {person.id} in locked


# ── exact arguments, defaults and sequencing ────────────────────────────────


async def test_an_incoming_answer_leaves_other_relation_types_alone(db, calc_calls):
    app, keep, drop, add, actor = await _env(db)
    await create_relation_type(
        db, key="relOther", source_type_key="Application", target_type_key="ITComponent"
    )
    other = await create_relation(db, type_key="relOther", source_id=app.id, target_id=keep.id)
    field = {"relation_type_key": "relAppToITC", "direction": "incoming"}
    await sa.apply_relation_change(db, keep, field, [], actor.id)
    assert [
        r.id for r in await db.scalars(select(Relation).where(Relation.target_id == keep.id))
    ] == [other.id]


async def test_an_unknown_actor_writes_as_a_nameless_one(db, monkeypatch):
    app, *_ = await _env(db)
    seen = []

    class StopError(Exception):
        pass

    async def check(session, write_actor, card_ids):
        seen.append(write_actor)
        raise StopError

    monkeypatch.setattr(card_write_service, "require_relation_organization_admin", check)
    actor_id = uuid.uuid4()
    with pytest.raises(StopError):
        await sa.apply_relation_change(db, app, FIELD, [], actor_id)
    assert seen == [card_write_service.WriteActor(user_id=actor_id, display_name="")]


@pytest.fixture
def read_checks(monkeypatch):
    seen: list[tuple[uuid.UUID, str]] = []
    real = card_read_scope.require_card_readable

    async def spy(db, user, card_id, *, mode, **kwargs):
        seen.append((card_id, mode))
        return await real(db, user, card_id, mode=mode, **kwargs)

    monkeypatch.setattr(card_read_scope, "require_card_readable", spy)
    monkeypatch.setattr(sa, "require_card_readable", spy)
    return seen


async def test_relation_endpoints_are_read_checked_in_module_mode(db, calc_calls, read_checks):
    app, keep, drop, add, actor = await _env(db)
    await sa.apply_relation_change(
        db, app, FIELD, [str(keep.id), str(drop.id), str(add.id)], actor.id, actor=actor
    )
    assert sorted(read_checks) == sorted([(app.id, "module"), (add.id, "module")])


async def test_a_stakeholder_answer_is_read_checked_in_module_mode(db, read_checks):
    admin = await _admin(db)
    _actor, _one, two, card = await _holders_env(db)
    resp = _response_ns(admin, {"who": {"new_value": [_ref(two)], "current_value": []}})
    await sa.apply_response(db, _survey_ns([STAKE_FIELD]), resp, card, admin, can_edit_costs=True)
    assert set(read_checks) == {(card.id, "module")}


async def test_a_relation_answer_is_applied_as_the_applying_user(db, monkeypatch):
    admin = await _admin(db)
    await create_card_type(db, key="Application")
    card = await create_card(db)
    seen = []

    async def apply(*args, actor=None):
        seen.append(actor)
        return False

    monkeypatch.setattr(sa, "apply_relation_change", apply)
    survey = _survey_ns([{"key": "peers", "kind": "relation", **FIELD}])
    resp = _response_ns(admin, {"peers": {"new_value": []}})
    await sa.apply_response(db, survey, resp, card, admin, can_edit_costs=True)
    assert seen == [admin]


async def test_the_stakeholder_refusal_is_worded_for_the_applier(db):
    admin = await _admin(db)
    _actor, _one, two, card = await _holders_env(db)
    resp = _response_ns(admin, {"who": {"new_value": [_ref(two)]}})
    with pytest.raises(sa.SurveyFieldError) as error:
        await sa.apply_response(
            db,
            _survey_ns([STAKE_FIELD]),
            resp,
            card,
            admin,
            can_edit_costs=True,
            can_manage_stakeholders=False,
        )
    assert str(error.value) == (
        "Applying a stakeholder answer requires stakeholders.manage on the card"
    )


async def test_even_a_dropped_answer_on_an_organization_needs_an_admin(db):
    await create_role(db, key="member", permissions={"surveys.manage": True})
    actor = await create_user(db, role="member")
    await create_card_type(db, key="Organization", label="Organization")
    card = await create_card(db, card_type="Organization")
    resp = _response_ns(actor, {"costs:items": {"new_value": []}})
    with pytest.raises(HTTPException) as error:
        await sa.apply_response(db, _survey_ns([]), resp, card, actor, can_edit_costs=True)
    assert error.value.status_code == 403


async def test_a_junk_answer_does_not_stop_the_ones_after_it(db):
    admin = await _admin(db)
    await create_card_type(db, key="Application", fields_schema=SCHEMA)
    card = await create_card(db, attributes={})
    resp = _response_ns(admin, {"other": "junk", "note": {"new_value": "n"}})
    await sa.apply_response(db, _survey_ns([]), resp, card, admin, can_edit_costs=True)
    assert card.attributes == {"note": "n"}


async def test_clearing_a_phase_the_card_never_had_is_accepted(db):
    admin = await _admin(db)
    await create_card_type(db, key="Application")
    card = await create_card(db, lifecycle={"plan": "2024-01-01"})
    survey = _survey_ns([{"key": "lc", "kind": "lifecycle", "phase": "endOfLife"}])
    resp = _response_ns(admin, {"lc": {"new_value": ""}})
    await sa.apply_response(db, survey, resp, card, admin, can_edit_costs=True)
    assert card.lifecycle == {"plan": "2024-01-01"}


async def test_a_license_proposal_is_skipped_unless_the_right_is_given(db):
    admin = await _admin(db)
    await create_card_type(db, key="Application")
    card = await create_card(db)
    survey = _survey_ns([{"key": "licenses:items", "kind": "licenses"}])
    ops = {"ops": [{"op": "confirm", "year": 2026, "license_id": str(uuid.uuid4())}]}
    resp = _response_ns(admin, {"licenses:items": {"new_value": ops}})
    skipped: list[str] = []
    await sa.apply_response(
        db, survey, resp, card, admin, can_edit_costs=True, skipped_fields=skipped
    )
    assert skipped == ["licenses:items"]


async def test_a_direct_apply_locks_the_stakeholder_users_by_default(db, monkeypatch):
    admin = await _admin(db)
    _actor, _one, two, card = await _holders_env(db)
    locked: list[set] = []

    async def lock(session, ids, **kwargs):
        locked.append(set(ids))

    monkeypatch.setattr(stakeholder_service, "lock_stakeholder_users", lock)
    resp = _response_ns(admin, {"who": {"new_value": [_ref(two)], "current_value": []}})
    await sa.apply_response(db, _survey_ns([STAKE_FIELD]), resp, card, admin, can_edit_costs=True)
    assert locked == [{two.id}]


@pytest.mark.parametrize(
    "later",
    [
        pytest.param({"note": {"new_value": "same"}}, id="attribute"),
        pytest.param({"who": {"new_value": [], "current_value": []}}, id="stakeholder"),
        pytest.param({"costs:items": {"new_value": {"ops": []}}}, id="proposal"),
    ],
)
async def test_a_later_unchanged_answer_keeps_the_earlier_change(db, calc_calls, later):
    admin = await _admin(db)
    app, keep, drop, add, _actor = await _env(db)
    app.attributes = {"note": "same"}
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="observer", label="Observer"
    )
    survey = _survey_ns(
        [
            {"key": "peers", "kind": "relation", **FIELD},
            {"key": "note"},
            STAKE_FIELD,
            {"key": "costs:items", "kind": "cost_items"},
        ]
    )
    resp = _response_ns(admin, {"peers": {"new_value": []}, **later})
    assert await sa.apply_response(db, survey, resp, app, admin, can_edit_costs=True) is True


@pytest.mark.parametrize(
    ("ops", "allowed"),
    [
        pytest.param([], True, id="empty"),
        pytest.param(
            [{"op": "confirm", "year": 2026, "license_id": str(uuid.uuid4())}],
            False,
            id="not-allowed",
        ),
    ],
)
async def test_a_proposal_that_writes_nothing_is_not_a_change(db, ops, allowed):
    changed = await sa._apply_proposal(
        db,
        None,
        uuid.uuid4(),
        "licenses:items",
        {"ops": ops},
        allowed=allowed,
        messages=[],
        skipped_fields=None,
        event_extra={},
    )
    assert changed is False


async def test_a_proposal_without_a_message_sink_says_so(db):
    ops = [{"op": "confirm", "year": 2026, "license_id": str(uuid.uuid4())}]
    with pytest.raises(ValueError) as error:
        await sa._apply_proposal(
            db,
            None,
            uuid.uuid4(),
            "licenses:items",
            {"ops": ops},
            allowed=True,
            messages=None,
            skipped_fields=None,
            event_extra={},
        )
    assert str(error.value) == "deferred_messages is required to write a cost or license proposal"


async def test_a_custom_role_of_the_card_type_is_known(db):
    actor, _one, two, card = await _holders_env(db)
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="tech_lead", label="Tech lead"
    )
    assert await sa.apply_stakeholder_change(db, card, "tech_lead", [_ref(two)], actor.id)


async def test_a_person_deactivated_behind_the_session_is_not_added(db):
    actor, one, two, card = await _holders_env(db)
    await db.execute(
        update(User)
        .where(User.id == two.id)
        .values(is_active=False)
        .execution_options(synchronize_session=False)
    )
    assert two.is_active is True  # the session still holds the stale row
    changed = await sa.apply_stakeholder_change(
        db,
        card,
        "observer",
        [_ref(one), _ref(two)],
        actor.id,
        users_locked=True,
    )
    assert changed is False


async def test_the_same_role_on_another_card_is_left_alone(db, rescored):
    actor, one, two, card = await _holders_env(db)
    other = await create_card(db, name="Other")
    db.add(Stakeholder(card_id=other.id, user_id=two.id, role="observer"))
    await db.flush()
    await sa.apply_stakeholder_change(db, card, "observer", [_ref(one)], actor.id)
    rows = await db.scalars(select(Stakeholder).where(Stakeholder.card_id == other.id))
    assert [r.user_id for r in rows] == [two.id]


async def test_a_refused_card_does_not_stop_the_ones_after_it(db, monkeypatch):
    calls, actor = await _locking_env(db, monkeypatch)
    survey = await _survey(db, [STAKE_FIELD], actor)
    cards = [await create_card(db, name=f"C{i}") for i in range(2)]
    first, second = sorted(cards, key=lambda c: c.id)
    calls.refused = {first.id}
    rows = [
        await _response(db, survey, card, actor, {"who": {"new_value": [str(actor.id)]}})
        for card in cards
    ]
    await sa.lock_survey_stakeholder_cards(db, survey, [str(r.id) for r in rows], actor)
    assert calls.cards == [[second.id]]


async def test_the_pre_lock_takes_the_response_rows_in_id_order(db, monkeypatch):
    calls, actor = await _locking_env(db, monkeypatch)
    survey = await _survey(db, [STAKE_FIELD], actor)
    seen: list[str] = []
    real = db.scalars

    async def spy(stmt, *args, **kwargs):
        seen.append(str(stmt))
        return await real(stmt, *args, **kwargs)

    monkeypatch.setattr(db, "scalars", spy)
    await sa.lock_survey_stakeholder_cards(db, survey, [str(uuid.uuid4())], actor)
    assert "ORDER BY survey_responses.id" in seen[0]
