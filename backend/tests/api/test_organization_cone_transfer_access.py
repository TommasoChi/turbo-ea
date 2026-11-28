"""Imported ambiguous branches stay suspended in an already active workspace."""

import json

import pytest
from sqlalchemy import select

from app.models.app_settings import AppSettings
from app.models.card import Card
from app.models.stakeholder import Stakeholder
from app.services.workspace_io import apply_bundle, schema
from app.services.workspace_io.bundle import WorkspaceBundle
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)


@pytest.mark.parametrize("state", ["orphaned", "unconfirmed_root"])
async def test_active_destination_keeps_valid_cone_and_requires_explicit_imported_branch_review(
    client, db, state
):
    await create_role(db, key="admin", permissions={"*": True})
    await create_role(db, key="member", permissions={"inventory.view": True})
    admin = await create_user(db, email="transfer-chart-admin@example.com", role="admin")
    manager = await create_user(db, email="transfer-chart-manager@example.com", role="member")
    report = await create_user(db, email="transfer-chart-report@example.com", role="member")
    await create_card_type(db, key="Organization", label="Organization", has_hierarchy=True)
    await create_card_type(
        db, key="Application", role_permissions={"member": {"inventory.view": False}}
    )
    position = await create_stakeholder_role_def(
        db, card_type_key="Organization", key="position", permissions={}
    )
    position.is_position_role = True
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="reader", permissions={"card.view": True}
    )
    valid_root = await create_card(db, card_type="Organization", name="Valid root")
    valid_child = await create_card(
        db, card_type="Organization", name="Valid child", parent_id=valid_root.id
    )
    valid_root.organization_cone_state = valid_child.organization_cone_state = "connected"
    control = await create_card(db, name="Valid unrelated branch")
    suspended = await create_card(db, name="Imported branch data")
    colleague = await create_user(db, email="valid-chart-report@example.com", role="member")
    db.add_all(
        [
            AppSettings(id="default", organization_visibility_cones=True),
            Stakeholder(card_id=valid_root.id, user_id=manager.id, role="position"),
            Stakeholder(card_id=valid_child.id, user_id=colleague.id, role="position"),
            Stakeholder(card_id=control.id, user_id=colleague.id, role="reader"),
            Stakeholder(card_id=suspended.id, user_id=report.id, role="reader"),
        ]
    )
    await db.flush()
    root_row = {"type": "Organization", "name": "Imported root"}
    if state == "orphaned":
        root_row["organization_cone_state"] = state
    bundle = WorkspaceBundle(
        manifest={},
        sheets={
            schema.SHEET_SETTINGS: [
                {
                    "key": "general_settings",
                    "value": json.dumps({"organizationVisibilityCones": False}),
                }
            ],
            schema.SHEET_CARDS: [
                root_row,
                {"type": "Organization", "name": "Imported child", "parent_path": "Imported root"},
            ],
        },
    )
    result = await apply_bundle(db, bundle, admin, commit=False)
    assert result.total_failed == result.total_conflict == 0
    imported_root = await db.scalar(select(Card).where(Card.name == "Imported root"))
    imported_child = await db.scalar(select(Card).where(Card.name == "Imported child"))
    assert imported_root.organization_cone_state == state
    assert imported_child.parent_id == imported_root.id
    db.add_all(
        [
            Stakeholder(card_id=imported_root.id, user_id=manager.id, role="position"),
            Stakeholder(card_id=imported_child.id, user_id=report.id, role="position"),
        ]
    )
    await db.flush()
    headers = auth_headers(manager)
    assert (await client.get(f"/api/v1/cards/{control.id}", headers=headers)).status_code == 200
    assert (await client.get(f"/api/v1/cards/{suspended.id}", headers=headers)).status_code == 404
    payload = (
        {"parent_id": str(valid_root.id), "reattach_organization_branch": True}
        if state == "orphaned"
        else {"confirm_organization_root": True}
    )
    response = await client.patch(
        f"/api/v1/cards/{imported_root.id}", headers=auth_headers(admin), json=payload
    )
    assert response.status_code == 200
    await db.refresh(imported_root)
    assert imported_root.organization_cone_state == "connected"
    assert (await client.get(f"/api/v1/cards/{control.id}", headers=headers)).status_code == 200
    assert (await client.get(f"/api/v1/cards/{suspended.id}", headers=headers)).status_code == 200
