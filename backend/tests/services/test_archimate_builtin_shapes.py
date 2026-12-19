from __future__ import annotations

from sqlalchemy import select

from app.models.enterprise_object import EnterpriseObjectCardMapping
from app.services import seed
from app.services.archimate.ldv_mapping import load_ldv_scopes, resolve_ldv_shape


async def test_fresh_install_resolves_every_factory_type_and_subtype(db):
    await seed.seed_metamodel(db)
    scopes = await load_ldv_scopes(db)
    for definition in seed.TYPES:
        type_key = definition["key"]
        for subtype_key in (None, *(s["key"] for s in definition.get("subtypes", []))):
            shape = resolve_ldv_shape(type_key, subtype_key, scopes)
            assert shape.element_type is not None, (type_key, subtype_key, shape.reason)


async def test_fresh_install_uses_reviewed_defaults_and_preserves_alternatives(db):
    await seed.seed_metamodel(db)
    scopes = await load_ldv_scopes(db)
    expected = {
        ("Platform", None): "TechnologyService",
        ("Organization", None): "Stakeholder",
        ("BusinessContext", None): "BusinessService",
        ("Objective", "valueGate"): "Value",
        ("Platform", "digital"): "ApplicationCollaboration",
        ("BusinessContext", "valueStream"): "ValueStream",
        ("Organization", "region"): "Location",
        ("Organization", "businessUnit"): "BusinessActor",
        ("Organization", "customer"): "BusinessActor",
        ("Organization", "legalEntity"): "BusinessActor",
        ("Platform", "technical"): "TechnologyService",
        ("ITComponent", "hardware"): "Device",
        ("TechCategory", None): "Grouping",
    }
    for (type_key, subtype_key), element in expected.items():
        assert resolve_ldv_shape(type_key, subtype_key, scopes).element_type == element
    rows = (
        await db.scalars(select(EnterpriseObjectCardMapping).filter_by(archimate_version="3.2"))
    ).all()
    assert {(r.enterprise_object_key, r.card_type_key, r.card_subtype_key) for r in rows} >= {
        ("Grouping", "Platform", None),
        ("BusinessActor", "Organization", None),
        ("Assessment", "Objective", "valueGate"),
    }
    preferred = {
        (r.enterprise_object_key, r.card_type_key, r.card_subtype_key)
        for r in rows
        if r.is_ldv_default
    }
    assert {(element, *scope) for scope, element in expected.items()} <= preferred
    assert not any(
        r.card_subtype_key in {"Service", "directorate", "employee", "dataBase", "externalService"}
        for r in rows
    )


async def test_subtypes_without_a_factory_override_inherit_parent_changes(db):
    await seed.seed_metamodel(db)
    rows = (
        await db.scalars(select(EnterpriseObjectCardMapping).filter_by(archimate_version="3.2"))
    ).all()
    application = next(r for r in rows if r.card_type_key == "Application")
    application.enterprise_object_key = "ApplicationService"
    await db.flush()
    scopes = await load_ldv_scopes(db)
    assert (
        resolve_ldv_shape("Application", "microservice", scopes).element_type
        == "ApplicationService"
    )
    assert not any(r.card_type_key == "Application" and r.card_subtype_key for r in rows)


async def test_restart_preserves_changed_and_cleared_preferences(db):
    await seed.seed_metamodel(db)
    rows = (
        await db.scalars(select(EnterpriseObjectCardMapping).filter_by(archimate_version="3.2"))
    ).all()
    platform = next(
        r
        for r in rows
        if r.card_type_key == "Platform" and r.card_subtype_key is None and r.is_ldv_default
    )
    platform.is_ldv_default = False
    organization = next(
        r
        for r in rows
        if r.card_type_key == "Organization" and r.card_subtype_key is None and r.is_ldv_default
    )
    organization.enterprise_object_key = "BusinessRole"
    await db.flush()
    await seed.seed_metamodel(db)
    await db.refresh(platform)
    await db.refresh(organization)
    assert platform.is_ldv_default is False
    assert organization.enterprise_object_key == "BusinessRole"
    assert organization.is_ldv_default is True


async def test_deleted_subtype_mapping_inherits_changed_parent_after_restart(db):
    await seed.seed_metamodel(db)
    platform = (
        select(EnterpriseObjectCardMapping)
        .filter_by(archimate_version="3.2")
        .where(EnterpriseObjectCardMapping.card_type_key == "Platform")
    )
    technical = platform.where(EnterpriseObjectCardMapping.card_subtype_key == "technical")
    await db.delete((await db.scalars(technical)).one())
    parent = platform.where(
        EnterpriseObjectCardMapping.card_subtype_key.is_(None),
        EnterpriseObjectCardMapping.is_ldv_default,
    )
    (await db.scalars(parent)).one().enterprise_object_key = "Node"
    await db.flush()

    await seed.seed_metamodel(db)
    assert await db.scalar(technical) is None
    scopes = await load_ldv_scopes(db)
    assert resolve_ldv_shape("Platform", "technical", scopes).element_type == "Node"


async def test_existing_factory_install_keeps_legacy_mappings_and_no_preference(db, monkeypatch):
    from app.services.archimate.enterprise_object_seed import seed_card_mappings

    async def legacy_seed(session, **_kwargs):
        await seed_card_mappings(session)

    with monkeypatch.context() as legacy:
        legacy.setattr(seed, "seed_card_mappings", legacy_seed)
        await seed.seed_metamodel(db)
    before = {
        (r.enterprise_object_key, r.card_type_key, r.card_subtype_key, r.is_ldv_default)
        for r in await db.scalars(
            select(EnterpriseObjectCardMapping).filter_by(archimate_version="3.2")
        )
    }
    assert before and not any(r[3] for r in before)
    await seed.seed_metamodel(db)
    after = {
        (r.enterprise_object_key, r.card_type_key, r.card_subtype_key, r.is_ldv_default)
        for r in await db.scalars(
            select(EnterpriseObjectCardMapping).filter_by(archimate_version="3.2")
        )
    }
    assert after == before


async def test_existing_type_without_mapping_markers_is_not_a_fresh_install(db):
    from tests.conftest import create_card_type

    await create_card_type(db, key="CustomExisting")
    await seed.seed_metamodel(db)
    rows = (
        await db.scalars(select(EnterpriseObjectCardMapping).filter_by(archimate_version="3.2"))
    ).all()
    assert rows and not any(r.is_ldv_default for r in rows)
    assert not any(r.card_type_key == "CustomExisting" for r in rows)
