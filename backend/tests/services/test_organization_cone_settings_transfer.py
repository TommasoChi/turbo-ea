"""A workspace bundle cannot activate or deactivate its destination's cones."""

import json

import pytest

from app.models.app_settings import AppSettings
from app.services.workspace_io import apply_bundle, build_bundle, diff_bundle, parse_bundle, schema
from app.services.workspace_io.bundle import WorkspaceBundle
from tests.conftest import create_role, create_user

KEY = "organizationVisibilityCones"


@pytest.mark.parametrize("destination", [None, False, True])
@pytest.mark.parametrize("source", [None, False, True])
@pytest.mark.parametrize("dry_run", [False, True])
async def test_transfer_preserves_destination_activation_and_other_imported_settings(
    db, destination, source, dry_run
):
    await create_role(db, key="admin", permissions={"*": True})
    admin = await create_user(db, role="admin")
    before = {"ext.example.keep": "original"}
    settings = AppSettings(id="default", general_settings=before, email_settings={})
    if destination is not None:
        settings.organization_visibility_cones = destination
    db.add(settings)
    await db.flush()
    incoming = {"ext.example.imported": "new"}
    if source is not None:
        incoming[KEY] = source
    bundle = WorkspaceBundle(
        manifest={},
        sheets={
            schema.SHEET_SETTINGS: [{"key": "general_settings", "value": json.dumps(incoming)}]
        },
    )
    if dry_run:
        result = await diff_bundle(db, bundle, admin)
    else:
        result = await apply_bundle(db, bundle, admin, commit=False)
    assert result.total_failed == 0
    await db.refresh(settings)
    assert settings.organization_visibility_cones is (destination is True)
    assert settings.general_settings == (
        before if dry_run else {**before, "ext.example.imported": "new"}
    )
    if not dry_run:
        repeated = await apply_bundle(db, bundle, admin, commit=False)
        assert repeated.total_failed == 0
        assert (
            next(
                section for section in repeated.sections if section.sheet == schema.SHEET_SETTINGS
            ).updated
            == 0
        )


@pytest.mark.parametrize("destination", [False, True])
async def test_reserved_key_only_bundle_is_a_noop_and_export_omits_it(db, destination):
    await create_role(db, key="admin", permissions={"*": True})
    admin = await create_user(db, role="admin")
    settings = AppSettings(
        id="default",
        general_settings={KEY: not destination, "ext.example.keep": "original"},
        email_settings={},
        organization_visibility_cones=destination,
    )
    db.add(settings)
    await db.flush()
    bundle = WorkspaceBundle(
        manifest={},
        sheets={
            schema.SHEET_SETTINGS: [
                {"key": "general_settings", "value": json.dumps({KEY: not destination})}
            ]
        },
    )
    result = await apply_bundle(db, bundle, admin, commit=False)
    assert result.total_failed == 0
    assert (
        next(
            section for section in result.sections if section.sheet == schema.SHEET_SETTINGS
        ).updated
        == 0
    )
    await db.refresh(settings)
    assert settings.general_settings == {KEY: not destination, "ext.example.keep": "original"}
    assert settings.organization_visibility_cones is destination
    exported = parse_bundle(await build_bundle(db))
    try:
        general = next(
            row["value"]
            for row in exported.rows(schema.SHEET_SETTINGS)
            if row["key"] == "general_settings"
        )
        if isinstance(general, str):
            general = json.loads(general)
        assert general == {"ext.example.keep": "original"}
    finally:
        exported.close()
