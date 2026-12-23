"""Fixtures the engine and action tests share: the rules' own sessions run on the test session."""

from __future__ import annotations

from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from app.services import notification_service
from tests.conftest import (
    create_card_type,
    create_relation_type,
    create_role,
    create_stakeholder_role_def,
    create_tag,
    create_tag_group,
    create_user,
)

COST_FIELD = "costTotalAnnual"

APPLICATION_FIELDS = [
    {
        "section": "General",
        "fields": [
            {"key": "notes", "type": "text", "label": "Notes"},
            {"key": "users", "type": "number", "label": "Users"},
            {"key": COST_FIELD, "type": "cost", "label": "Annual cost"},
            {"key": "must_have", "type": "text", "label": "Must have", "required": True},
        ],
    }
]


@pytest.fixture
def rules_env(monkeypatch, db):
    """Every session the engine, the gateway and the settings open is the test session."""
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


@pytest.fixture
def bell(rules_env, monkeypatch) -> list[dict]:
    """The rows handed to notification delivery, in order."""
    sent: list[dict] = []

    async def fake(recipients, **kwargs):
        sent.extend(recipients)
        return len(recipients)

    monkeypatch.setattr(notification_service, "deliver_notification_batch", fake)
    return sent


@pytest.fixture
async def world(db, rules_env):
    """Application (hierarchical, with fields and a subtype), IT Component, Organization."""
    await create_role(db, key="admin", label="Admin")
    await create_card_type(
        db,
        key="Application",
        label="Application",
        fields_schema=APPLICATION_FIELDS,
        has_hierarchy=True,
        subtypes=[{"key": "web", "label": "Web"}, {"key": "batch", "label": "Batch"}],
    )
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_card_type(db, key="Organization", label="Organization")
    await create_relation_type(db, key="app_to_itc")
    await create_relation_type(
        db,
        key="app_to_app",
        label="Application to Application",
        source_type_key="Application",
        target_type_key="Application",
    )
    await create_stakeholder_role_def(db, card_type_key="Application", key="owner", label="Owner")
    await create_stakeholder_role_def(
        db, card_type_key="Organization", key="responsible", label="Responsible"
    )
    group = await create_tag_group(db, name="Env", mode="multi")
    tag = await create_tag(db, group=group, name="prod")
    narrow = await create_tag_group(
        db, name="Only ITC", mode="multi", restrict_to_types=["ITComponent"]
    )
    wrong = await create_tag(db, group=narrow, name="itc-only")
    user = await create_user(db, role="admin", display_name="Ada")
    other = await create_user(db, role="admin", display_name="Bob")
    return SimpleNamespace(tag=tag, wrong_tag=wrong, user=user, other=other, db=db)
