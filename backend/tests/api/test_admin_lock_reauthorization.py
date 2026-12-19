"""Administrative writers recheck authority after waiting on their row locks."""

import pytest
from sqlalchemy import select

from app.models.audit_log import AuditLogEntry
from app.models.dashboard import Dashboard
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from tests.conftest import (
    auth_headers,
    create_card_type,
    create_relation_type,
    create_role,
    create_user,
)


@pytest.mark.parametrize(
    "operation", ["widgets", "type", "relation", "add_mapping", "remove_mapping"]
)
async def test_admin_writer_rejects_permission_revoked_at_lock(client, db, monkeypatch, operation):
    permission = "admin.dashboards" if operation == "widgets" else "admin.metamodel"
    role = await create_role(db, key="manager", permissions={permission: True})
    user = await create_user(db, role="manager")
    card_type = await create_card_type(db)
    relation = await create_relation_type(db)
    dashboard = Dashboard(key="lock-test", name="Original", widgets=[], allowed_roles=[])
    obj = EnterpriseObject(key="LockObject", name="Lock Object")
    db.add_all([dashboard, obj])
    await db.flush()
    mapping = EnterpriseObjectCardMapping(
        enterprise_object_key=obj.key, card_type_key=card_type.key
    )
    if operation == "remove_mapping":
        db.add(mapping)
        await db.flush()
    if operation == "widgets":
        url, method, payload = (
            f"/api/v1/dashboards/{dashboard.id}",
            "patch",
            {"widgets": [], "name": "Changed"},
        )
    elif operation == "type":
        url, method, payload = (
            f"/api/v1/metamodel/types/{card_type.key}",
            "patch",
            {"label": "Changed"},
        )
    elif operation == "relation":
        url, method, payload = (
            f"/api/v1/metamodel/relation-types/{relation.key}",
            "patch",
            {"label": "Changed"},
        )
    elif operation == "add_mapping":
        url, method, payload = (
            f"/api/v1/metamodel/enterprise-objects/{obj.key}/card-mappings",
            "post",
            {"card_type_key": card_type.key},
        )
    else:
        url, method, payload = (
            f"/api/v1/metamodel/enterprise-objects/{obj.key}/card-mappings/{mapping.id}",
            "delete",
            None,
        )
    execute = db.execute
    locked = False

    async def revoke(statement, *args, **kwargs):
        nonlocal locked
        result = await execute(statement, *args, **kwargs)
        if getattr(statement, "_for_update_arg", None) is not None and not locked:
            locked = True
            role.permissions = {permission: False}
            await db.flush()
        return result

    monkeypatch.setattr(db, "execute", revoke)
    kwargs = {"headers": auth_headers(user)}
    if payload is not None:
        kwargs["json"] = payload
    response = await getattr(client, method)(url, **kwargs)
    assert locked
    assert response.status_code == 403, response.text
    await db.refresh(dashboard)
    await db.refresh(card_type)
    await db.refresh(relation)
    assert dashboard.name == "Original" and dashboard.widgets == []
    assert card_type.label != "Changed" and relation.label != "Changed"
    persisted = await db.scalar(select(EnterpriseObjectCardMapping.id))
    assert (persisted is not None) == (operation == "remove_mapping")
    assert not await db.scalar(select(AuditLogEntry.id))
