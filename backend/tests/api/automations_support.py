"""Shared setup of the Automations API tests: the rules' sessions, the roles and a card world."""

from __future__ import annotations

from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from app.models.card_type import CardType
from app.services import notification_service
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card_type,
    create_relation_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)
from tests.services.automations.conftest import APPLICATION_FIELDS

RULE = {
    "name": "Mark new applications",
    "description": "",
    "subject_type": "Application",
    "trigger": {"kind": "card.created"},
    "conditions": {"mode": "all", "members": []},
    "actions": [{"kind": "set_field", "field": "notes", "value": "seen"}],
    "options": {"once_per_subject": True, "reconcile": True},
}


def rule_body(**changes) -> dict:
    return {**RULE, **changes}


def stakeholder_actions(user_id) -> list[dict]:
    return [
        {
            "kind": "assign_stakeholder",
            "role": "owner",
            "assignee": {"kind": "user", "user_id": str(user_id)},
        }
    ]


@pytest.fixture(name="rule_sessions")
def automation_rule_sessions(monkeypatch, db):
    """Every session the rules machinery opens is the test session."""
    from app.services.automations import (
        engine,
        gateway,
        notices,
        rule_service,
        subjects,
        survey_batch,
        survey_reminders,
        webhook_secrets,
    )
    from app.services.automations import settings as automation_settings

    @asynccontextmanager
    async def fake_session():
        yield db

    modules = (
        gateway,
        engine,
        notices,
        automation_settings,
        survey_batch,
        survey_reminders,
        webhook_secrets,
        rule_service,
    )
    for module in modules:
        monkeypatch.setattr(module, "async_session", fake_session)

    async def fake_deliver(recipients, *, notif_type, actor_id=None, require_card_read=False):
        return len(recipients)

    monkeypatch.setattr(notification_service, "deliver_notification_batch", fake_deliver)
    subjects.invalidate_snapshot()
    yield
    subjects.invalidate_snapshot()


@pytest.fixture(name="world")
async def automation_world(db, rule_sessions):
    """Roles, users and the card types a rule needs."""
    await create_role(db, key="admin", label="Admin")
    await create_role(
        db, key="viewer_only", label="V", permissions={"automations.view": True}, is_system=False
    )
    await create_role(
        db,
        key="manager",
        label="M",
        permissions={"automations.view": True, "automations.manage": True, "inventory.view": True},
        is_system=False,
    )
    await create_role(
        db,
        key="granter",
        label="G",
        permissions={
            "automations.view": True,
            "automations.manage": True,
            "automations.grant_roles": True,
            "inventory.view": True,
        },
        is_system=False,
    )
    await create_role(
        db, key="nobody", label="N", permissions={"inventory.view": True}, is_system=False
    )
    await create_card_type(
        db,
        key="Application",
        label="Application",
        fields_schema=APPLICATION_FIELDS,
        has_hierarchy=True,
        subtypes=[{"key": "web", "label": "Web"}],
    )
    await create_card_type(db, key="Secret", label="Secret")
    await create_relation_type(
        db,
        key="app_to_secret",
        label="uses",
        source_type_key="Application",
        target_type_key="Secret",
    )
    await create_stakeholder_role_def(db, card_type_key="Application", key="owner", label="Owner")
    users = {
        name: await create_user(db, role=role, display_name=name.title())
        for name, role in {
            "admin": "admin",
            "viewer": "viewer_only",
            "manager": "manager",
            "granter": "granter",
            "nobody": "nobody",
        }.items()
    }
    return SimpleNamespace(
        db=db,
        users=users,
        headers={name: auth_headers(u) for name, u in users.items()},
    )


async def hide_secret_from(db, role_key: str) -> None:
    """Deny ``role_key`` the View of the Secret card type."""
    from sqlalchemy import select

    ct = (await db.execute(select(CardType).where(CardType.key == "Secret"))).scalar_one()
    ct.role_permissions = {role_key: {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
