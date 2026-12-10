"""Test setup shared by the snapshot API and concurrent submissions."""

import uuid

from app.models.app_settings import AppSettings
from app.models.archimate_viewpoint import ArchimateViewpoint, ArchimateViewpointObject
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from tests.conftest import create_card, create_card_type, create_role, create_user


async def setup_ldv_snapshot(db):
    await create_role(db)
    actor = await create_user(db)
    await create_card_type(db)
    card = await create_card(db, name="Reviewed application")
    db.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
    db.add(EnterpriseObject(key="ApplicationComponent", name="Component", layer="application"))
    db.add(ArchimateViewpoint(key="ldv", name="LDV", layer="application"))
    await db.flush()
    db.add(
        ArchimateViewpointObject(viewpoint_key="ldv", enterprise_object_key="ApplicationComponent")
    )
    db.add(
        EnterpriseObjectCardMapping(
            card_type_key="Application", enterprise_object_key="ApplicationComponent"
        )
    )
    await db.flush()
    body = {
        "name": "Snapshot",
        "viewpoint_key": "ldv",
        "submission_uuid": str(uuid.uuid4()),
        "host_context": {
            "host": "report",
            "effective_date": "2026-12-10",
            "preview_planned": False,
            "persist_retired": False,
        },
        "cards": [
            {
                "id": str(card.id),
                "label": card.name,
                "element_type": "ApplicationComponent",
                "decision": "auto",
                "bounds": {"x": 45, "y": 70, "width": 160, "height": 80},
            }
        ],
        "relations": [],
    }
    return actor, card, body
