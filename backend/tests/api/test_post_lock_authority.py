"""Authorization must reflect revocations made while a write lock waits."""

import pytest
from sqlalchemy import select, update

from app.models.card_type import CardType
from app.models.role import Role
from app.models.sso_invitation import SsoInvitation
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.user import User
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)


def revoke_at_lock(monkeypatch, db, table, revoke):
    execute = db.execute
    observed = []

    def intercept(original):
        async def wrapped(statement, *args, **kwargs):
            if (
                not observed
                and getattr(statement, "_for_update_arg", None) is not None
                and table in str(statement)
            ):
                observed.append(True)
                await revoke(execute)
            return await original(statement, *args, **kwargs)

        return wrapped

    for name in ("execute", "scalar", "scalars"):
        monkeypatch.setattr(db, name, intercept(getattr(db, name)))
    return observed


@pytest.mark.parametrize(
    "change,requested,status",
    [
        ("invite_revoked", "member", 403),
        ("invite_revoked", None, 403),
        ("inactive", "member", 401),
        ("role_revoked", "member", 403),
        ("admin_to_delegate", "custom", 403),
        ("admin_to_delegate_default", "custom", 201),
        ("wildcard_after_demotion", "member", 403),
    ],
)
async def test_invitation_rechecks_authority_after_role_lock(
    client, db, monkeypatch, change, requested, status
):
    privileged = change.startswith("admin_to_delegate") or change == "wildcard_after_demotion"
    actor_role = await create_role(
        db,
        key="inviter",
        permissions={"admin.users": True} if privileged else {"users.invite": True},
    )
    member = await create_role(db, key="member", permissions={})
    await create_role(
        db,
        key="viewer",
        permissions={},
        is_default=change != "admin_to_delegate_default",
    )
    await create_role(db, key="revoked", permissions={})
    await create_role(
        db,
        key="custom",
        permissions={"inventory.view": True},
        is_default=change == "admin_to_delegate_default",
    )
    actor = await create_user(db, email="actor@test.com", role="inviter")
    actor_id, role_id = actor.id, actor_role.id
    headers = auth_headers(actor)

    async def revoke(execute):
        if change == "inactive":
            statement = update(User).where(User.id == actor_id).values(is_active=False)
        elif change == "role_revoked":
            statement = update(User).where(User.id == actor_id).values(role="revoked")
        else:
            statement = (
                update(Role)
                .where(Role.id == role_id)
                .values(permissions={"users.invite": True} if privileged else {})
            )
        await execute(statement.execution_options(synchronize_session=False))
        if change == "wildcard_after_demotion":
            await execute(
                update(Role)
                .where(Role.id == member.id)
                .values(permissions={"*": True})
                .execution_options(synchronize_session=False)
            )

    observed = revoke_at_lock(monkeypatch, db, "roles", revoke)
    email = "new-after-wait@test.com"
    result = await client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "email": email,
            "display_name": "New",
            "password": "Pass1234",
            "role": requested,
            "send_email": True,
        },
    )
    assert observed
    assert result.status_code == status, result.text
    saved = await db.scalar(select(User).where(User.email == email))
    invitation = await db.scalar(select(SsoInvitation).where(SsoInvitation.email == email))
    if status == 201:
        assert saved.role == "custom" and invitation.role == "custom"
    else:
        assert saved is None and invitation is None


@pytest.mark.parametrize("kind", ["tasks", "wbs"])
@pytest.mark.parametrize(
    "change,status",
    [
        ("ppm.view", 403),
        ("ppm.manage", 403),
        ("inventory.edit", 403),
        ("inactive", 401),
        ("type_view", 404),
        ("card_edit", 403),
        ("stakeholder_view", 404),
    ],
)
async def test_external_reference_rechecks_authority_after_row_lock(
    client, db, monkeypatch, kind, change, status
):
    from app.models.ppm_task import PpmTask
    from app.models.ppm_wbs import PpmWbs

    permissions = {
        "ppm.view": True,
        "ppm.manage": True,
        "inventory.view": True,
        "inventory.edit": change not in {"card_edit", "stakeholder_view"},
    }
    role = await create_role(db, key="writer", permissions=permissions)
    card_type = await create_card_type(
        db,
        key="Initiative",
        role_permissions={"writer": {"inventory.view": False}}
        if change == "stakeholder_view"
        else {},
    )
    actor = await create_user(db, email="writer@test.com", role="writer")
    card = await create_card(db, card_type="Initiative")
    definition = None
    if change in {"card_edit", "stakeholder_view"}:
        definition = await create_stakeholder_role_def(
            db,
            card_type_key="Initiative",
            key="editor",
            permissions={"card.view": True, "card.edit": True},
        )
        db.add(Stakeholder(card_id=card.id, user_id=actor.id, role="editor"))
        await db.flush()
        await PermissionService.stakeholder_role_permissions(db, "Initiative", "editor")
    model = PpmTask if kind == "tasks" else PpmWbs
    row = model(
        initiative_id=card.id,
        title="Preserve",
        external_url="https://example.test/task",
        external_ref="OLD",
    )
    db.add(row)
    await db.flush()
    row_id, role_id, actor_id, type_id = row.id, role.id, actor.id, card_type.id
    definition_id = definition.id if definition else None
    headers = auth_headers(actor)
    await PermissionService.load_all_type_role_permissions(db)
    await PermissionService.load_type_role_permissions(db, "Initiative")

    async def revoke(execute):
        if change == "inactive":
            statement = update(User).where(User.id == actor_id).values(is_active=False)
        elif change == "type_view":
            statement = (
                update(CardType)
                .where(CardType.id == type_id)
                .values(role_permissions={"writer": {"inventory.view": False}})
            )
        elif change in {"card_edit", "stakeholder_view"}:
            statement = (
                update(StakeholderRoleDefinition)
                .where(StakeholderRoleDefinition.id == definition_id)
                .values(
                    permissions={
                        "card.view": change != "stakeholder_view",
                        "card.edit": False,
                    }
                )
            )
        else:
            statement = (
                update(Role)
                .where(Role.id == role_id)
                .values(permissions={**permissions, change: False})
            )
        await execute(statement.execution_options(synchronize_session=False))

    observed = revoke_at_lock(monkeypatch, db, model.__tablename__, revoke)
    response = await client.patch(
        f"/api/v1/ppm/{kind}/{row_id}",
        headers=headers,
        json={"external_ref": "NEW", "title": "Must not persist"},
    )
    assert observed
    assert response.status_code == status, response.text
    await db.refresh(row)
    assert row.external_ref == "OLD" and row.title == "Preserve"


@pytest.mark.parametrize("kind", ["tasks", "wbs"])
async def test_patch_without_external_fields_does_not_add_reauthentication(
    client, db, monkeypatch, kind
):
    from app.api.v1 import ppm
    from app.models.ppm_task import PpmTask
    from app.models.ppm_wbs import PpmWbs

    await create_role(db, key="admin", permissions={"*": True})
    actor = await create_user(db, email="admin@test.com", role="admin")
    await create_card_type(db, key="Initiative")
    card = await create_card(db, card_type="Initiative")
    model = PpmTask if kind == "tasks" else PpmWbs
    row = model(initiative_id=card.id, title="Original")
    db.add(row)
    await db.flush()

    async def unexpected(*args, **kwargs):
        raise AssertionError("Nonlocking update must preserve its existing authorization path")

    monkeypatch.setattr(ppm, "reauthorize_after_lock", unexpected, raising=False)
    response = await client.patch(
        f"/api/v1/ppm/{kind}/{row.id}",
        headers=auth_headers(actor),
        json={"title": "Updated"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["title"] == "Updated"
