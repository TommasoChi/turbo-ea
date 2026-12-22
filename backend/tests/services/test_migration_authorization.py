"""Preflight must reject chart writes before any migration pass changes data."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models.card import Card
from app.models.stakeholder import Stakeholder
from app.models.tag import CardTag
from app.services.migration import apply as ap
from tests.conftest import (
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_tag,
    create_tag_group,
    create_user,
)
from tests.migration_helpers import make_migration
from tests.services.test_migration_apply_exact import PASSES, identity, stage, zero


@pytest.fixture
async def chart_import(db, monkeypatch):
    await create_role(db, key="member", permissions={"inventory.view": True})
    await create_role(db, key="admin", permissions={"*": True})
    await create_card_type(db, key="Application", has_hierarchy=True)
    await create_card_type(db, key="Organization", has_hierarchy=True)
    await create_relation_type(
        db, key="org_app", source_type_key="Organization", target_type_key="Application"
    )
    member = await create_user(db, role="member")
    admin = await create_user(db, role="admin")
    migration = await make_migration(db, user=member)
    organization = await create_card(db, card_type="Organization", name="Position")
    application = await create_card(db, card_type="Application", name="Application")
    group = await create_tag_group(db)
    tag = await create_tag(db, group=group)
    for source, target, kind in (
        ("org", organization.id, "card"),
        ("app", application.id, "card"),
        ("tag", tag.id, "tag"),
        ("person@example.com", admin.id, "user"),
    ):
        await identity(db, source, target, kind=kind)
    runners = []
    for _, name in PASSES:
        runner = AsyncMock(return_value=zero())
        monkeypatch.setattr(ap, name, runner)
        runners.append(runner)
    return SimpleNamespace(
        m=migration,
        member=member,
        admin=admin,
        org=organization,
        app=application,
        tag=tag,
        runners=runners,
    )


async def assert_preflight(db, env, *, denied, expected_holders=None):
    if denied:
        with pytest.raises(HTTPException) as exc:
            await ap.apply_migration(db, env.m, env.member)
        assert exc.value.status_code == 403
        assert exc.value.detail == "Not enough permissions"
        assert all(runner.await_count == 0 for runner in env.runners)
    else:
        await assert_applied(db, env, env.member, expected_holders=expected_holders)


async def assert_applied(db, env, actor, *, expected_holders=None):
    result = await ap.apply_migration(db, env.m, actor)
    assert result == {**zero(), "per_pass": {name: zero() for name, _ in PASSES}}
    for (kind, _), runner in zip(PASSES, env.runners, strict=True):
        if kind == "subscription":
            runner.assert_awaited_once_with(
                db, env.m, actor, holders=expected_holders or {}, deferred_messages=None
            )
        else:
            runner.assert_awaited_once_with(db, env.m, actor)


@pytest.mark.parametrize("indicator", ["stored", "staged_type", "payload_type"])
async def test_chart_card_preflight_denies_each_independent_type_indicator(
    db, chart_import, indicator
):
    env = chart_import
    await stage(
        db,
        env,
        "card",
        "changed-position",
        action="update",
        target_id=env.org.id if indicator == "stored" else None,
        card_type_key="Organization" if indicator == "staged_type" else "Application",
        data={
            "payload": {
                "type": "Organization" if indicator == "payload_type" else "Application",
                "name": "Updated",
            }
        },
    )
    await assert_preflight(db, env, denied=True)
    await db.refresh(env.org)
    assert env.org.name == "Position"


@pytest.mark.parametrize("action", ["skip", "conflict"])
async def test_chart_card_preflight_leaves_terminal_actions_to_their_pass(db, chart_import, action):
    env = chart_import
    await stage(
        db,
        env,
        "card",
        "unchanged-position",
        action=action,
        target_id=env.org.id,
        card_type_key="Organization",
        data={"payload": {"type": "Organization"}},
    )
    await assert_preflight(db, env, denied=False)


@pytest.mark.parametrize("tag_source", ["identity", "staged", "pending"])
@pytest.mark.parametrize("existing", [False, True])
async def test_chart_tag_preflight_distinguishes_writes_from_existing_links(
    db, chart_import, tag_source, existing
):
    env = chart_import
    source = "tag" if tag_source == "identity" else "new-tag"
    if tag_source != "identity":
        await stage(
            db,
            env,
            "tag",
            source,
            action="skip" if tag_source == "staged" else "create",
            target_id=env.tag.id if tag_source == "staged" else None,
        )
    if existing:
        db.add(CardTag(card_id=env.org.id, tag_id=env.tag.id))
    other_tag = await create_tag(db, group=await create_tag_group(db, name="Other"))
    db.add(CardTag(card_id=env.app.id, tag_id=env.tag.id))
    db.add(CardTag(card_id=env.org.id, tag_id=other_tag.id))
    await db.flush()
    await stage(db, env, "card_tag", "link", data={"entity_id": "org", "tag_id": source})
    await assert_preflight(db, env, denied=not existing or tag_source == "pending")


@pytest.mark.parametrize("kind", ["card", "tag", "relation", "user"])
async def test_unresolved_chart_tag_does_not_use_another_staged_entity_kind(db, chart_import, kind):
    env = chart_import
    await stage(db, env, kind, "unresolved-tag", action="skip", target_id=env.tag.id)
    await stage(db, env, "card_tag", "link", data={"entity_id": "org", "tag_id": "unresolved-tag"})
    await assert_preflight(db, env, denied=kind == "tag")


async def test_unresolved_chart_tag_does_not_use_a_different_migration(db, chart_import):
    env = chart_import
    other = SimpleNamespace(m=await make_migration(db, user=env.member))
    await stage(db, other, "tag", "foreign-tag", action="skip", target_id=env.tag.id)
    await stage(db, env, "card_tag", "link", data={"entity_id": "org", "tag_id": "foreign-tag"})
    await assert_preflight(db, env, denied=False)


@pytest.mark.parametrize("reference", [None, "missing", "wrong-kind", "other-migration"])
async def test_subscription_card_fallback_is_scoped_to_its_own_card_rows(
    db, chart_import, reference
):
    env = chart_import
    if reference == "wrong-kind":
        await stage(db, env, "tag", reference, action="skip", target_id=env.org.id)
    elif reference == "other-migration":
        other = SimpleNamespace(m=await make_migration(db, user=env.member))
        await stage(db, other, "card", reference, action="skip", target_id=env.org.id)
    await stage(
        db,
        env,
        "subscription",
        "assignment",
        data={"entity_id": reference, "user_email": "person@example.com"},
    )
    await assert_preflight(
        db, env, denied=False, expected_holders={"person@example.com": env.admin.id}
    )


@pytest.mark.parametrize("kind", ["user", "card"])
async def test_subscription_does_not_adopt_a_pending_person_from_another_migration(
    db, chart_import, kind
):
    env = chart_import
    other = SimpleNamespace(m=await make_migration(db, user=env.member))
    await stage(db, other, kind, "foreign@example.com", action="create")
    await stage(
        db,
        env,
        "subscription",
        "assignment",
        data={"entity_id": "org", "user_email": "foreign@example.com"},
    )
    await assert_preflight(db, env, denied=False)


@pytest.mark.parametrize("reference", ["identity", "staged"])
@pytest.mark.parametrize("role", [None, "responsible", "observer"])
@pytest.mark.parametrize("existing", [False, True])
async def test_chart_subscription_preflight_uses_the_exact_card_person_and_role(
    db, chart_import, reference, role, existing
):
    env = chart_import
    source = "org" if reference == "identity" else "position"
    if reference == "staged":
        await stage(db, env, "card", source, action="skip", target_id=env.org.id)
    actual_role = role or "responsible"
    if existing:
        db.add(Stakeholder(card_id=env.org.id, user_id=env.admin.id, role=actual_role))
    db.add(Stakeholder(card_id=env.app.id, user_id=env.admin.id, role=actual_role))
    db.add(Stakeholder(card_id=env.org.id, user_id=env.member.id, role=actual_role))
    db.add(
        Stakeholder(
            card_id=env.org.id,
            user_id=env.admin.id,
            role="observer" if actual_role != "observer" else "responsible",
        )
    )
    await db.flush()
    payload = {"entity_id": source, "user_email": "person@example.com"}
    if role is not None:
        payload["tea_role_key"] = role
    await stage(db, env, "subscription", "assignment", data=payload)
    await assert_preflight(
        db, env, denied=not existing, expected_holders={"person@example.com": env.admin.id}
    )


@pytest.mark.parametrize("action", ["create", "skip", "conflict"])
@pytest.mark.parametrize("kind", ["user", "card"])
async def test_chart_subscription_preflight_checks_only_creatable_or_existing_staged_users(
    db, chart_import, action, kind
):
    env = chart_import
    await stage(db, env, kind, "pending@example.com", action=action)
    await stage(
        db,
        env,
        "subscription",
        "assignment",
        data={"entity_id": "org", "user_email": "pending@example.com"},
    )
    await assert_preflight(db, env, denied=kind == "user" and action != "conflict")


@pytest.mark.parametrize("action", ["create", "update"])
@pytest.mark.parametrize("changes", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
async def test_chart_relation_preflight_checks_mutations_in_both_directions(
    db, chart_import, action, changes, reverse
):
    env = chart_import
    if reverse:
        await create_relation_type(
            db, key="app_org", source_type_key="Application", target_type_key="Organization"
        )
    key = "app_org" if reverse else "org_app"
    source, target = (env.app, env.org) if reverse else (env.org, env.app)
    relation = await create_relation(
        db, type_key=key, source_id=source.id, target_id=target.id, attributes={"note": "stored"}
    )
    await stage(
        db,
        env,
        "relation",
        "edge",
        action=action,
        target_id=relation.id if action == "update" else None,
        data={
            "tea_type": key,
            "from_entity_id": "app" if reverse else "org",
            "to_entity_id": "org" if reverse else "app",
            "attributes": {"note": "new" if changes else "stored"},
        },
    )
    await assert_preflight(db, env, denied=changes)
    await db.refresh(relation)
    assert relation.attributes == {"note": "stored"}


@pytest.mark.parametrize("reverse", [False, True])
async def test_pending_relation_checks_the_existing_chart_endpoint_before_all_passes(
    db, chart_import, reverse
):
    env = chart_import
    await stage(
        db,
        env,
        "card",
        "pending-app",
        card_type_key="Application",
        data={"payload": {"type": "Application", "name": "Pending Application"}},
    )
    await stage(
        db,
        env,
        "relation",
        "pending-edge",
        data={
            "tea_type": "org_app",
            "from_entity_id": "pending-app" if reverse else "org",
            "to_entity_id": "org" if reverse else "pending-app",
        },
    )
    await assert_preflight(db, env, denied=True)
    assert await db.scalar(select(Card.id).where(Card.name == "Pending Application")) is None


async def test_effective_admin_can_apply_chart_rows_before_the_passes(db, chart_import):
    env = chart_import
    await stage(
        db,
        env,
        "card",
        "position",
        card_type_key="Organization",
        data={"payload": {"type": "Organization", "name": "Position"}},
    )
    await assert_applied(db, env, env.admin)
