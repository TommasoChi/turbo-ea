"""The workspace applier's sections, pinned to exact values.

The round-trip tests prove a bundle survives export → import; these pin what
each section does with every kind of row — what it creates, what it updates,
what it leaves alone, which counter a row lands in and the error a refused row
leaves behind — because the nightly mutation run showed those were the values
no test compared.
"""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import event, select

from app.core.permissions import VIEWER_PERMISSIONS
from app.models.app_settings import AppSettings
from app.models.bookmark import Bookmark, bookmark_shares
from app.models.card_type import CardType
from app.models.diagram import Diagram, diagram_cards
from app.models.diagram_group import DiagramGroup, diagram_group_members
from app.models.relation_type import RelationType
from app.models.role import Role
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.tag import Tag, TagGroup
from app.models.user import User
from app.services.bo_relationship_constants import BO_RELATIONSHIP_KIND
from app.services.card_resolver import CardResolver
from app.services.workspace_io import applier, schema
from app.services.workspace_io.bundle import WorkspaceBundle
from app.services.workspace_io.secrets import EMAIL_SECRET_PATHS, GENERAL_SECRET_PATHS
from app.services.workspace_io.sections import (
    SHEET_DIAGRAM_CARDS,
    SHEET_DIAGRAM_GROUP_MEMBERS,
)
from tests.conftest import create_card, create_card_type, create_role, create_user

BRANDING_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
    b"\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01"
    b"\r\n\xb4\x00\x00\x00\x00IEND\xaeB" + b"\x60\x82"
)


def bundle(sheet: str, rows: list[dict], assets: dict | None = None) -> WorkspaceBundle:
    return WorkspaceBundle(manifest={}, sheets={sheet: rows}, assets=assets or {})


def section(sheet: str = "X") -> applier.SectionResult:
    return applier.SectionResult(sheet=sheet)


def counts(sr: applier.SectionResult) -> tuple[int, int, int, int, int]:
    return sr.created, sr.updated, sr.skipped, sr.conflict, sr.failed


# ── results ─────────────────────────────────────────────────────────────────


def test_a_skip_is_counted_under_its_reason():
    sr = section("Cards")
    sr.skip()
    sr.skip("identical")
    sr.skip("identical")
    assert sr.skipped == 3
    assert sr.skip_reasons == {"already_present": 1, "identical": 2}


def test_a_section_reports_at_most_fifty_errors_and_a_copy_of_its_reasons():
    sr = applier.SectionResult(sheet="Cards", created=1, updated=2, conflict=3, failed=4)
    sr.errors = [f"e{i}" for i in range(60)]
    sr.skip("identical")
    report = sr.as_dict()
    assert report == {
        "sheet": "Cards",
        "created": 1,
        "updated": 2,
        "skipped": 1,
        "conflict": 3,
        "failed": 4,
        "errors": [f"e{i}" for i in range(50)],
        "errors_total": 60,
        "skip_reasons": {"identical": 1},
        "references": {},
        "notes": {},
    }
    report["skip_reasons"]["x"] = 1
    assert sr.skip_reasons == {"identical": 1}
    report["references"]["x"] = 1
    assert sr.references == {}
    report["notes"]["x"] = 1
    assert sr.notes == {}


def test_a_section_tallies_its_notes_by_key():
    sr = applier.SectionResult(sheet="Users")
    sr.note("users_deactivated")
    sr.note("users_deactivated", 2)
    sr.note("other")
    assert sr.notes == {"users_deactivated": 3, "other": 1}
    assert sr.as_dict()["notes"] == {"users_deactivated": 3, "other": 1}


def test_an_apply_result_totals_its_sections():
    a = applier.SectionResult(sheet="A", created=1, updated=2, conflict=4, failed=8)
    a.skip()
    b = applier.SectionResult(sheet="B", created=16, updated=32, conflict=64, failed=128)
    b.skip()
    b.skip()
    result = applier.ApplyResult(dry_run=True, sections=[a, b])
    assert result.total_failed == 136
    assert result.total_conflict == 68
    assert result.as_dict() == {
        "dry_run": True,
        "sections": [a.as_dict(), b.as_dict()],
        "missing_extensions": [],
        "totals": {"created": 17, "updated": 34, "skipped": 3, "conflict": 68, "failed": 136},
    }
    assert applier.ApplyResult(dry_run=False).as_dict()["totals"] == {
        "created": 0,
        "updated": 0,
        "skipped": 0,
        "conflict": 0,
        "failed": 0,
    }


# ── row helpers ─────────────────────────────────────────────────────────────


def test_coercion_keeps_only_the_columns_the_sheet_carries():
    row = {"key": "A", "translations": '{"de": "x"}', "fields_schema": "", "extra": 1}
    out = applier._coerce(
        row,
        ("key", "label", "translations", "fields_schema"),
        frozenset({"translations", "fields_schema"}),
    )
    assert out == {"key": "A", "translations": {"de": "x"}, "fields_schema": None}


def test_coercion_leaves_a_non_json_column_as_written():
    assert applier._coerce({"key": '{"a": 1}'}, ("key",), frozenset()) == {"key": '{"a": 1}'}


def test_an_update_writes_only_the_columns_that_differ():
    current = SimpleNamespace(a=1, b="x", c="keep")
    sr = section()
    applier._update_if_changed(current, {"a": 1, "b": "y", "z": 9}, ["a", "b", "c"], sr)
    assert (current.a, current.b, current.c) == (1, "y", "keep")
    assert not hasattr(current, "z")
    assert counts(sr) == (0, 1, 0, 0, 0)


def test_an_identical_row_is_skipped_as_identical():
    current = SimpleNamespace(a=1, b="x")
    sr = section()
    applier._update_if_changed(current, {"a": 1, "b": "x"}, ["a", "b"], sr)
    applier._update_if_changed(current, {}, ["a", "b"], sr)
    assert counts(sr) == (0, 0, 2, 0, 0)
    assert sr.skip_reasons == {"identical": 2}


def test_an_asset_is_found_by_its_exact_name_or_with_an_extension():
    assets = {"branding/logo2.png": b"no", "branding/logo.png": b"yes", "branding/favicon": b"f"}
    b = WorkspaceBundle(manifest={}, sheets={}, assets=assets)
    assert applier._find_asset(b, "branding/logo") == b"yes"
    assert applier._find_asset(b, "branding/favicon") == b"f"
    assert applier._find_asset(b, "branding/missing") is None


def test_settings_merge_never_writes_a_secret_at_any_depth():
    target = {
        "sso": {"client_secret": "keep", "enabled": False},
        "ai": {"apiKey": "k"},
        "theme": "dark",
        "nested": {"a": 1},
    }
    incoming = {
        "sso": {"client_secret": "evil", "enabled": True},
        "ai": {"apiKey": "evil", "model": "m"},
        "theme": "light",
        "nested": "flat",
        "new": [1],
    }
    merged = applier._merge_settings(target, incoming, GENERAL_SECRET_PATHS)
    assert merged == {
        "sso": {"client_secret": "keep", "enabled": True},
        "ai": {"apiKey": "k", "model": "m"},
        "theme": "light",
        "nested": "flat",
        "new": [1],
    }
    assert target["sso"] == {"client_secret": "keep", "enabled": False}
    assert target["theme"] == "dark"


def test_settings_merge_protects_top_level_and_deep_secrets():
    assert applier._merge_settings(
        {"smtp_password": "keep"},
        {"smtp_password": "evil", "smtp_host": "h"},
        EMAIL_SECRET_PATHS,
    ) == {"smtp_password": "keep", "smtp_host": "h"}
    deep = (("a", "b", "c"),)
    assert applier._merge_settings(
        {"a": {"b": {"c": "keep", "x": 1}}}, {"a": {"b": {"c": "evil", "d": 2}}}, deep
    ) == {"a": {"b": {"c": "keep", "x": 1, "d": 2}}}


def test_settings_merge_replaces_a_scalar_with_a_dict():
    assert applier._merge_settings({"x": 1}, {"x": {"y": 2}}, ()) == {"x": {"y": 2}}


def test_settings_merge_drops_a_secret_inside_a_block_the_target_lacks():
    # Fixed in 2.157.3: with no ``sso`` / ``ai`` block on the target, the
    # incoming one was copied wholesale, secret included.
    merged = applier._merge_settings(
        {"theme": "dark", "ai": "off"},
        {
            "sso": {"client_secret": "evil", "enabled": True},
            "ai": {"apiKey": "evil", "model": "m"},
        },
        GENERAL_SECRET_PATHS,
    )
    assert merged == {"theme": "dark", "sso": {"enabled": True}, "ai": {"model": "m"}}
    deep = (("a", "b", "c"),)
    assert applier._merge_settings({}, {"a": {"b": {"c": "evil", "d": 2}}}, deep) == {
        "a": {"b": {"d": 2}}
    }


# ── metamodel ───────────────────────────────────────────────────────────────


async def card_type(db, key):
    return (await db.execute(select(CardType).where(CardType.key == key))).scalar_one_or_none()


async def test_a_new_card_type_is_created_and_blank_json_is_normalised(db):
    rows = [
        {
            "key": "Widget",
            "label": "Widget",
            "color": "#123456",
            "fields_schema": '[{"section": "S", "fields": []}]',
            "reference_config": "",
            "role_permissions": "",
            "translations": "",
            "built_in": False,
        },
        {"label": "No key"},
        {"key": "", "label": "Empty key"},
    ]
    sr = section()
    await applier._apply_card_types(db, bundle(schema.SHEET_CARD_TYPES, rows), sr, False)
    ct = await card_type(db, "Widget")
    assert (ct.label, ct.color, ct.built_in) == ("Widget", "#123456", False)
    assert ct.fields_schema == [{"section": "S", "fields": []}]
    assert (ct.reference_config, ct.role_permissions, ct.translations) == ({}, {}, {})
    assert counts(sr) == (1, 0, 0, 0, 2)


async def test_an_existing_card_type_keeps_its_identity(db):
    await create_card_type(db, key="App", label="Old", built_in=True)
    rows = [{"key": "App", "label": "New", "built_in": False, "translations": ""}]
    sr = section()
    await applier._apply_card_types(db, bundle(schema.SHEET_CARD_TYPES, rows), sr, False)
    ct = await card_type(db, "App")
    assert (ct.label, ct.built_in, ct.translations) == ("New", True, {})
    assert counts(sr) == (0, 1, 0, 0, 0)
    await applier._apply_card_types(db, bundle(schema.SHEET_CARD_TYPES, rows), sr, False)
    assert counts(sr) == (0, 1, 1, 0, 0)
    assert sr.skip_reasons == {"identical": 1}


async def test_a_card_type_listed_twice_is_created_once(db):
    rows = [{"key": "Twin", "label": "One"}, {"key": "Twin", "label": "Two"}]
    sr = section()
    await applier._apply_card_types(db, bundle(schema.SHEET_CARD_TYPES, rows), sr, False)
    assert (await card_type(db, "Twin")).label == "Two"
    assert counts(sr) == (1, 1, 0, 0, 0)


async def relation_type(db, key):
    return (
        await db.execute(select(RelationType).where(RelationType.key == key))
    ).scalar_one_or_none()


async def test_relation_types_are_created_updated_and_keyed(db):
    await create_card_type(db, key="Application", label="Application")
    await create_card_type(db, key="ITComponent", label="IT Component")
    db.add(
        RelationType(
            key="old",
            label="was",
            reverse_label="was by",
            source_type_key="Application",
            target_type_key="ITComponent",
            built_in=True,
        )
    )
    await db.flush()
    rows = [
        {
            "key": "uses",
            "label": "uses",
            "reverse_label": "used by",
            "source_type_key": "Application",
            "target_type_key": "ITComponent",
            "attributes_schema": '[{"key": "k"}]',
        },
        {"key": "old", "label": "now", "built_in": False},
        {"key": "uses", "label": "uses"},
        {"label": "keyless"},
    ]
    sr = section()
    await applier._apply_relation_types(db, bundle(schema.SHEET_RELATION_TYPES, rows), sr, False)
    uses = await relation_type(db, "uses")
    assert (uses.label, uses.reverse_label, uses.attributes_schema) == (
        "uses",
        "used by",
        [{"key": "k"}],
    )
    old = await relation_type(db, "old")
    assert (old.label, old.built_in) == ("now", True)
    assert counts(sr) == (1, 1, 1, 0, 1)


# ── config sections ─────────────────────────────────────────────────────────


def config(sheet: str):
    (sec,) = [s for s in schema.CONFIG_SECTIONS if s.sheet == sheet]
    return applier._make_config_applier(sec)


async def test_an_imported_role_has_its_legacy_permissions_renamed(db):
    rows = [
        {
            "key": "auditor",
            "label": "Auditor",
            "permissions": '{"subscriptions.view": true, "inventory.view": true}',
        },
        {"key": "plain", "label": "Plain"},
        {"label": "keyless"},
    ]
    sr = section()
    await config(schema.SHEET_ROLES)(db, bundle(schema.SHEET_ROLES, rows), sr, False)
    roles = {r.key: r for r in (await db.execute(select(Role))).scalars().all()}
    assert roles["auditor"].permissions == {"stakeholders.view": True, "inventory.view": True}
    assert roles["plain"].permissions == {}
    assert counts(sr) == (2, 0, 0, 0, 1)


async def test_an_existing_role_takes_the_bundle_values_but_not_a_new_key(db):
    await create_role(db, key="auditor", label="Old", permissions={"inventory.view": True})
    rows = [
        {"key": "auditor", "label": "New", "permissions": '{"inventory.quality_seal": true}'},
        {"key": "auditor", "label": "New", "permissions": '{"inventory.approval_status": true}'},
    ]
    sr = section()
    await config(schema.SHEET_ROLES)(db, bundle(schema.SHEET_ROLES, rows), sr, False)
    role = (await db.execute(select(Role).where(Role.key == "auditor"))).scalar_one()
    assert (role.label, role.permissions) == ("New", {"inventory.approval_status": True})
    assert counts(sr) == (0, 1, 1, 0, 0)


async def test_an_imported_stakeholder_role_loses_its_dead_card_keys(db):
    await create_card_type(db, key="Application", label="Application")
    rows = [
        {
            "card_type_key": "Application",
            "key": "owner",
            "label": "Owner",
            "permissions": '{"card.quality_seal": true, "card.view": true}',
        },
        {"key": "half", "label": "No type"},
        {"card_type_key": "Application", "label": "No key"},
    ]
    sr = section()
    sheet = schema.SHEET_STAKEHOLDER_ROLES
    await config(sheet)(db, bundle(sheet, rows), sr, False)
    srd = (await db.execute(select(StakeholderRoleDefinition))).scalars().all()
    assert [(d.card_type_key, d.key, d.permissions) for d in srd] == [
        ("Application", "owner", {"card.view": True})
    ]
    assert counts(sr) == (1, 0, 0, 0, 2)


@pytest.mark.parametrize(
    "type_key,key,flag,detail",
    [
        ("Organization", "manager", "not-bool", "Invalid position role flag"),
        ("Application", "manager", True, "Invalid position role"),
        ("Organization", "observer", True, "Invalid position role"),
    ],
)
async def test_invalid_position_definition_is_rejected_before_insert(
    db, type_key, key, flag, detail
):
    await create_card_type(db, key=type_key)
    sheet = schema.SHEET_STAKEHOLDER_ROLES
    rows = [{"card_type_key": type_key, "key": key, "label": "Position", "is_position_role": flag}]
    with pytest.raises(HTTPException) as error:
        await config(sheet)(db, bundle(sheet, rows), section(sheet), False)
    assert (error.value.status_code, error.value.detail) == (422, detail)
    assert (await db.scalars(select(StakeholderRoleDefinition))).all() == []


@pytest.mark.parametrize("change", ["create", "update", "identical"])
@pytest.mark.parametrize("actor_role", [None, "member", "admin"])
async def test_organization_role_import_requires_admin_only_when_content_changes(
    db, change, actor_role
):
    await create_card_type(db, key="Organization")
    sheet = schema.SHEET_STAKEHOLDER_ROLES
    old = None
    if change != "create":
        old = StakeholderRoleDefinition(
            card_type_key="Organization",
            key="manager",
            label="Stored",
            is_position_role=False,
        )
        db.add(old)
        await db.flush()
    actor = await create_user(db, role=actor_role) if actor_role else None
    row = {
        "card_type_key": "Organization",
        "key": "manager",
        "label": "Stored" if change == "identical" else "Imported",
        "is_position_role": False,
    }
    definition = next(s for s in schema.CONFIG_SECTIONS if s.sheet == sheet)
    apply = applier._make_config_applier(definition, actor)
    result = section(sheet)
    if actor_role != "admin" and change != "identical":
        with pytest.raises(HTTPException) as error:
            await apply(db, bundle(sheet, [row]), result, False)
        assert (error.value.status_code, error.value.detail) == (403, "Not enough permissions")
        if old is not None:
            await db.refresh(old)
            assert old.label == "Stored"
        else:
            assert (await db.scalars(select(StakeholderRoleDefinition))).all() == []
    else:
        await apply(db, bundle(sheet, [row]), result, False)
        stored = (await db.scalars(select(StakeholderRoleDefinition))).one()
        assert (stored.key, stored.label, stored.is_position_role) == (
            "manager",
            row["label"],
            False,
        )
        assert (
            counts(result)
            == {
                "create": (1, 0, 0, 0, 0),
                "update": (0, 1, 0, 0, 0),
                "identical": (0, 0, 1, 0, 0),
            }[change]
        )


@pytest.mark.parametrize("type_key,key", [("Organization", "manager"), ("Application", "observer")])
async def test_valid_position_flag_applies_only_to_organization_non_observer(db, type_key, key):
    await create_card_type(db, key=type_key)
    actor = await create_user(db)
    sheet = schema.SHEET_STAKEHOLDER_ROLES
    definition = next(s for s in schema.CONFIG_SECTIONS if s.sheet == sheet)
    flag = type_key == "Organization"
    await applier._make_config_applier(definition, actor)(
        db,
        bundle(
            sheet,
            [{"card_type_key": type_key, "key": key, "label": "Role", "is_position_role": flag}],
        ),
        section(sheet),
        False,
    )
    stored = (await db.scalars(select(StakeholderRoleDefinition))).one()
    assert (stored.card_type_key, stored.key, stored.is_position_role) == (type_key, key, flag)


@pytest.mark.parametrize("actor_role", [None, "member", "admin"])
async def test_role_import_cannot_change_organization_denials_without_admin(db, actor_role):
    organization = await create_card_type(db, key="Organization", role_permissions={})
    actor = await create_user(db, role=actor_role) if actor_role else None
    definition = next(s for s in schema.CONFIG_SECTIONS if s.sheet == schema.SHEET_ROLES)
    incoming = bundle(schema.SHEET_ROLES, [{"key": "imported", "label": "Imported"}])
    result = section(schema.SHEET_ROLES)
    if actor_role != "admin":
        with pytest.raises(HTTPException) as error:
            await applier._make_config_applier(definition, actor)(db, incoming, result, False)
        assert (error.value.status_code, error.value.detail) == (403, "Not enough permissions")
        assert organization.role_permissions == {}
    else:
        await applier._make_config_applier(definition, actor)(db, incoming, result, False)
        await db.refresh(organization)
        assert organization.role_permissions == {
            "imported": {
                "inventory.create": False,
                "inventory.edit": False,
                "inventory.delete": False,
            }
        }


@pytest.mark.parametrize("create", [False, True])
@pytest.mark.parametrize("actor_role", [None, "member", "admin"])
async def test_importing_an_organization_matrix_requires_admin_for_actual_changes(
    db, create, actor_role
):
    matrix = {
        "member": {
            "inventory.create": False,
            "inventory.edit": False,
            "inventory.delete": False,
            "inventory.view": True,
        }
    }
    await create_role(db, key="member", permissions={"inventory.view": True})
    organization = None
    if not create:
        organization = await create_card_type(
            db, key="Organization", label="Organization", role_permissions=matrix
        )
    actor = await create_user(db, role=actor_role) if actor_role else None
    rows = [
        {
            "key": "Organization",
            "label": "Organization",
            "role_permissions": json.dumps(matrix),
        }
    ]
    result = section(schema.SHEET_CARD_TYPES)
    apply = applier._apply_card_types
    if create and actor_role != "admin":
        with pytest.raises(HTTPException) as error:
            await apply(db, bundle(schema.SHEET_CARD_TYPES, rows), result, True, user=actor)
        assert (error.value.status_code, error.value.detail) == (403, "Not enough permissions")
        assert await card_type(db, "Organization") is None
    else:
        await apply(db, bundle(schema.SHEET_CARD_TYPES, rows), result, True, user=actor)
        if organization is None:
            organization = await card_type(db, "Organization")
        await db.refresh(organization)
        assert organization.role_permissions == matrix
        assert counts(result) == ((1, 0, 0, 0, 0) if create else (0, 0, 1, 0, 0))


@pytest.mark.parametrize("actor_role", [None, "member", "admin"])
async def test_role_reimport_keeps_an_already_normalized_organization_matrix(db, actor_role):
    matrix = {
        "imported": {
            "inventory.create": False,
            "inventory.edit": False,
            "inventory.delete": False,
        }
    }
    organization = await create_card_type(db, key="Organization", role_permissions=matrix)
    await create_role(db, key="imported", label="Imported", permissions={})
    actor = await create_user(db, role=actor_role) if actor_role else None
    definition = next(s for s in schema.CONFIG_SECTIONS if s.sheet == schema.SHEET_ROLES)
    result = section(schema.SHEET_ROLES)
    await applier._make_config_applier(definition, actor)(
        db,
        bundle(schema.SHEET_ROLES, [{"key": "imported", "label": "Imported"}]),
        result,
        False,
    )
    await db.refresh(organization)
    assert organization.role_permissions == matrix
    assert counts(result) == (0, 0, 1, 0, 0)


# ── tags ────────────────────────────────────────────────────────────────────


async def test_tag_groups_are_created_updated_and_named(db):
    db.add(TagGroup(name="Old", mode="multi", description="d"))
    await db.flush()
    rows = [
        {
            "name": "Domain",
            "mode": "single",
            "restrict_to_types": '["Application"]',
            "mandatory": True,
            "description": "Where it lives",
        },
        {"name": "Old", "mode": "single"},
        {"name": "Old", "mode": "single"},
        {"description": "nameless"},
    ]
    sr = section()
    await applier._apply_tag_groups(db, bundle(schema.SHEET_TAG_GROUPS, rows), sr, False)
    groups = {g.name: g for g in (await db.execute(select(TagGroup))).scalars().all()}
    domain = groups["Domain"]
    assert (domain.mode, domain.restrict_to_types, domain.mandatory, domain.description) == (
        "single",
        ["Application"],
        True,
        "Where it lives",
    )
    assert (groups["Old"].mode, groups["Old"].description) == ("single", "d")
    assert counts(sr) == (1, 1, 1, 0, 1)


async def tags_in(db):
    return {t.name: t for t in (await db.execute(select(Tag))).scalars().all()}


async def test_a_tag_needs_its_group_and_a_name(db):
    db.add(TagGroup(name="Domain"))
    await db.flush()
    rows = [
        {"group_name": "Domain", "name": "Finance", "color": "#111111", "description": "money"},
        {"group_name": "Nope", "name": "Lost"},
        {"group_name": "Domain", "name": ""},
    ]
    sr = section()
    await applier._apply_tags(db, bundle(schema.SHEET_TAGS, rows), sr, False)
    finance = (await tags_in(db))["Finance"]
    assert (finance.color, finance.description, finance.sort_order) == ("#111111", "money", 0)
    assert counts(sr) == (1, 0, 0, 2, 0)
    assert sr.errors == [
        "tag 'Lost': group 'Nope' not found — skipped",
        "tag '': group 'Domain' not found — skipped",
    ]


@pytest.mark.parametrize(
    "change",
    [{"color": "#222222"}, {"sort_order": 3}, {"description": "new"}],
)
async def test_any_one_changed_tag_field_updates_all_three(db, change):
    group = TagGroup(name="Domain")
    db.add(group)
    await db.flush()
    db.add(Tag(tag_group_id=group.id, name="Finance", color="#111111", sort_order=0))
    await db.flush()
    row = {"group_name": "Domain", "name": "Finance", "color": "#111111", "sort_order": 0}
    sr = section()
    await applier._apply_tags(db, bundle(schema.SHEET_TAGS, [{**row, **change}]), sr, False)
    finance = (await tags_in(db))["Finance"]
    expected = {"color": "#111111", "sort_order": 0, "description": None, **change}
    assert (finance.color, finance.sort_order, finance.description) == (
        expected["color"],
        expected["sort_order"],
        expected["description"],
    )
    assert counts(sr) == (0, 1, 0, 0, 0)


async def test_an_unchanged_tag_is_skipped_and_a_missing_order_reads_zero(db):
    group = TagGroup(name="Domain")
    db.add(group)
    await db.flush()
    db.add(Tag(tag_group_id=group.id, name="Finance", color="#111111", sort_order=0))
    await db.flush()
    rows = [
        {"group_name": "Domain", "name": "Finance", "color": "#111111"},
        {"group_name": "Domain", "name": "New"},
        {"group_name": "Domain", "name": "New", "sort_order": 0},
    ]
    sr = section()
    await applier._apply_tags(db, bundle(schema.SHEET_TAGS, rows), sr, False)
    assert counts(sr) == (1, 0, 2, 0, 0)
    assert sr.skip_reasons == {"identical": 2}


# ── users ───────────────────────────────────────────────────────────────────


async def users_by_email(db):
    return {u.email: u for u in (await db.execute(select(User))).scalars().all()}


async def test_imported_users_land_deactivated_with_safe_defaults(db):
    await create_role(db, key="member", label="Member")
    await create_role(
        db,
        key="viewer",
        label="Viewer",
        permissions=VIEWER_PERMISSIONS,
        is_system=True,
        is_default=True,
    )
    await create_user(db, email="existing@test.com")
    rows = [
        {
            "email": "  New@X.com ",
            "display_name": "",
            "role": "viewer",
            "auth_provider": "",
            "locale": "",
        },
        {"email": "boss@x.com", "role": "superuser", "display_name": "Boss"},
        {"email": "sso@x.com", "auth_provider": "sso", "locale": "de", "display_name": "S"},
        {"email": "EXISTING@test.com"},
        {"email": "new@x.com"},
        {"email": ""},
        {"display_name": "No email"},
    ]
    sr = section()
    await applier._apply_users(db, bundle(schema.SHEET_USERS, rows), sr, False)
    users = await users_by_email(db)
    new = users["New@X.com"]
    assert (new.display_name, new.role, new.is_active) == ("New@X.com", "viewer", False)
    assert (new.auth_provider, new.locale, new.password_hash) == ("local", "en", None)
    assert (users["boss@x.com"].role, users["boss@x.com"].display_name) == ("viewer", "Boss")
    sso = users["sso@x.com"]
    assert (sso.auth_provider, sso.locale, sso.display_name) == ("sso", "de", "S")
    assert sso.role == "viewer" and not sso.is_active
    assert not users["boss@x.com"].is_active
    assert users["existing@test.com"].is_active
    assert counts(sr) == (3, 0, 2, 0, 2)
    assert sr.skip_reasons == {"user_exists": 2}
    # Every created user is named as deactivated; a matched one is not (#1435).
    assert sr.notes == {"users_deactivated": 3}


async def test_a_dry_run_counts_the_users_it_would_create_deactivated(db):
    await create_role(
        db,
        key="viewer",
        label="Viewer",
        permissions=VIEWER_PERMISSIONS,
        is_system=True,
        is_default=True,
    )
    await create_user(db, email="here@test.com")
    rows = [{"email": "here@test.com"}, {"email": "new@x.com"}]
    sr = section()
    await applier._apply_users(db, bundle(schema.SHEET_USERS, rows), sr, True)
    assert sr.notes == {"users_deactivated": 1}
    assert (sr.created, sr.skipped, sr.conflict) == (1, 1, 0)
    users = await users_by_email(db)
    assert users["new@x.com"].role == "viewer" and not users["new@x.com"].is_active
    assert users["here@test.com"].is_active


# ── settings ────────────────────────────────────────────────────────────────


_MAIL_RUNTIME = (
    "EMAIL_METHOD",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USER",
    "SMTP_FROM",
    "SMTP_TLS",
    "_app_base_url",
    "EMAIL_OAUTH_TENANT_ID",
    "EMAIL_OAUTH_CLIENT_ID",
    "EMAIL_GRAPH_SENDER",
)


@pytest.fixture
def runtime(monkeypatch):
    """The running mail configuration, as a callable that reads it now.

    An import used to push the bundle's mail settings onto it, in the preview
    too; it must stay what it was. Every field is put back afterwards, so a
    regression fails its own test and not the ones that run next.
    """
    from app.config import settings as app_config

    for name in _MAIL_RUNTIME:
        monkeypatch.setattr(app_config, name, getattr(app_config, name))
    from app.services.email_backends import runtime as mail_runtime

    runtime_calls = []
    monkeypatch.setattr(mail_runtime, "apply_email_settings_to_runtime", runtime_calls.append)
    monkeypatch.setattr(
        applier, "apply_email_settings_to_runtime", runtime_calls.append, raising=False
    )

    def snapshot():
        assert runtime_calls == []
        return {name: getattr(app_config, name) for name in _MAIL_RUNTIME}

    return snapshot


async def settings_row(db):
    return (
        await db.execute(select(AppSettings).where(AppSettings.id == "default"))
    ).scalar_one_or_none()


# A bundle's mail settings as an instance before #1507 wrote them: every key
# the runtime reads, none of them a secret.
SOURCE_MAIL = {
    "method": "graph_api",
    "smtp_host": "mail.source.example",
    "smtp_port": 2525,
    "smtp_user": "source-user",
    "smtp_from": "ea@source.example",
    "smtp_tls": False,
    "app_base_url": "https://ea.source.example",
    "oauth_tenant_id": "source-tenant",
    "oauth_client_id": "source-client",
    "graph_sender": "ea@source.example",
}


async def test_settings_create_the_row_and_leave_the_mail_settings_alone(db, runtime):
    before = runtime()
    rows = [
        {"key": "general_settings", "value": '{"theme": "dark"}'},
        {"key": "email_settings", "value": json.dumps(SOURCE_MAIL)},
        {"key": "custom_logo_mime", "value": '"image/png"'},
        {"key": "custom_favicon_mime", "value": '"image/png"'},
        {"value": '{"ignored": true}'},
    ]
    assets = {"branding/logo.png": BRANDING_PNG, "branding/favicon.png": BRANDING_PNG}
    sr = section()
    await applier._apply_settings(db, bundle(schema.SHEET_SETTINGS, rows, assets), sr, False)
    row = await settings_row(db)
    assert row.general_settings == {"theme": "dark"}
    assert row.email_settings == {}
    assert (row.custom_logo_mime, row.custom_favicon_mime) == ("image/png", "image/png")
    binaries = (await db.execute(select(AppSettings.custom_logo, AppSettings.custom_favicon))).one()
    assert tuple(binaries) == (BRANDING_PNG, BRANDING_PNG)
    assert runtime() == before
    assert counts(sr) == (0, 3, 2, 0, 0)


async def test_unchanged_settings_are_skipped_and_the_runtime_is_left_alone(db, runtime):
    before = runtime()
    db.add(
        AppSettings(
            id="default",
            general_settings={"theme": "dark"},
            email_settings={"smtp_host": "mail"},
            custom_logo_mime="image/svg+xml",
        )
    )
    await db.flush()
    rows = [
        {"key": "general_settings", "value": '{"theme": "dark"}'},
        {"key": "email_settings", "value": json.dumps(SOURCE_MAIL)},
        {"key": "custom_logo_mime", "value": ""},
    ]
    sr = section()
    await applier._apply_settings(db, bundle(schema.SHEET_SETTINGS, rows), sr, False)
    row = await settings_row(db)
    assert row.custom_logo_mime == "image/svg+xml"
    assert row.email_settings == {"smtp_host": "mail"}
    assert runtime() == before
    assert counts(sr) == (0, 0, 3, 0, 0)
    assert sr.skip_reasons == {"identical": 2, "instance_local": 1}


def settings_rows(general: dict, email: dict) -> list[dict]:
    return [
        {"key": "general_settings", "value": json.dumps(general)},
        {"key": "email_settings", "value": json.dumps(email)},
    ]


async def test_a_bundle_cannot_plant_a_secret_on_a_fresh_instance(db, runtime):
    """Fixed in 2.157.3: the exporter strips secrets, the importer did not, so a
    hand-edited bundle wrote them — in plain text, or as another instance's
    undecryptable ``enc:`` token. Since #1507 the blocks they sat in do not
    land at all."""
    before = runtime()
    general = {
        "theme": "dark",
        "sso": {"client_secret": "evil", "enabled": True},
        "ai": {"apiKey": "evil", "model": "m"},
        "ext.jira.secret.token": "planted",
        "ext.jira.project": "P",
        "ext.secret.mode": "an extension named secret",
        "legacy": "enc:from-another-instance",
    }
    email = {
        "smtp_host": "mail",
        "smtp_password": "evil",
        "oauth_client_secret": "evil",
        "service_account_json": "{}",
        "relay": {"token": "enc:x"},
    }
    sr = section()
    await applier._apply_settings(
        db, bundle(schema.SHEET_SETTINGS, settings_rows(general, email)), sr, False
    )
    row = await settings_row(db)
    assert row.general_settings == {
        "theme": "dark",
        "ext.jira.project": "P",
        "ext.secret.mode": "an extension named secret",
    }
    assert row.email_settings == {}
    assert runtime() == before
    assert counts(sr) == (0, 1, 1, 0, 0)


async def test_an_import_keeps_the_target_s_own_secrets(db, runtime):
    target_general = {
        "sso": {"client_secret": "enc:mine", "client_id": "mine", "enabled": False},
        "ext.jira.secret.token": "enc:mine-too",
    }
    target_email = {"smtp_password": "enc:pw", "smtp_host": "mine"}
    db.add(
        AppSettings(
            id="default",
            general_settings=json.loads(json.dumps(target_general)),
            email_settings=dict(target_email),
        )
    )
    await db.flush()
    general = {
        "sso": {"enabled": True, "client_id": "theirs"},
        "ext.jira.secret.token": "planted",
    }
    email = {"smtp_host": "mail", "smtp_password": "evil"}
    sr = section()
    await applier._apply_settings(
        db, bundle(schema.SHEET_SETTINGS, settings_rows(general, email)), sr, False
    )
    row = await settings_row(db)
    assert row.general_settings == target_general
    assert row.email_settings == target_email
    assert counts(sr) == (0, 0, 2, 0, 0)


# What an instance on 2.239.0 or earlier wrote into a bundle's general settings.
SOURCE_GENERAL = {
    "currency": "CHF",
    "sso": {
        "enabled": True,
        "provider": "oidc",
        "client_id": "source-client",
        "issuer_url": "https://idp.source.example",
        "authorization_endpoint": "https://idp.source.example/authorize",
        "token_endpoint": "https://idp.source.example/token",
        "jwks_uri": "https://idp.source.example/keys",
        "role_claim": "groups",
        "role_map": [{"value": "Everyone", "role": "admin"}],
        "extra_scopes": "groups",
    },
    "ai": {
        "enabled": True,
        "providerType": "openai",
        "providerUrl": "https://llm.source.example",
        "model": "source-model",
        "apiVersion": "2026-01",
        "searchProvider": "duckduckgo",
        "searchUrl": "",
        "enabledTypes": ["Application", "ITComponent"],
        "portfolioInsightsEnabled": True,
    },
    "mcp": {"enabled": True},
    "registrationEnabled": True,
    "updateCheck": {"latestVersion": "9.9.9", "notifiedVersion": "9.9.9"},
    "extensionStoreCheck": {"knownKeys": ["source"]},
    "lastAnnouncedVersion": "9.9.9",
    "announcedFromVersion": "9.9.8",
}


async def test_an_older_bundle_does_not_change_how_the_target_signs_in_or_connects(db, runtime):
    """#1507: a bundle exported before these settings stayed behind carries the
    source's SSO client and endpoints, its AI provider, its mail server and its
    access switches. The target keeps every one of its own; the workspace's
    preferences, the two AI ones among them, still land."""
    before = runtime()
    target_general = {
        "currency": "EUR",
        "sso": {
            "enabled": True,
            "provider": "microsoft",
            "client_id": "target-client",
            "client_secret": "enc:target",
            "tenant_id": "target-tenant",
            "role_claim": "roles",
            "role_map": [{"value": "EA-Admins", "role": "admin"}],
        },
        "ai": {
            "enabled": False,
            "providerType": "ollama",
            "providerUrl": "http://ollama:11434",
            "apiKey": "enc:target-key",
            "model": "target-model",
            "enabledTypes": ["Application"],
            "portfolioInsightsEnabled": False,
        },
        "mcp": {"enabled": False},
        "registrationEnabled": False,
        "updateCheck": {"latestVersion": "2.238.0"},
        "extensionStoreCheck": {"knownKeys": ["target"]},
        "lastAnnouncedVersion": "2.238.0",
        "announcedFromVersion": "2.237.0",
    }
    target_email = {
        "method": "smtp_basic",
        "smtp_host": "mail.target.example",
        "smtp_password": "enc:target-pw",
        "app_base_url": "https://ea.target.example",
    }
    db.add(
        AppSettings(
            id="default",
            general_settings=json.loads(json.dumps(target_general)),
            email_settings=dict(target_email),
        )
    )
    await db.flush()

    sr = section()
    await applier._apply_settings(
        db, bundle(schema.SHEET_SETTINGS, settings_rows(SOURCE_GENERAL, SOURCE_MAIL)), sr, False
    )
    row = await settings_row(db)
    assert row.general_settings == {
        **target_general,
        "currency": "CHF",
        "ai": {
            **target_general["ai"],
            "enabledTypes": ["Application", "ITComponent"],
            "portfolioInsightsEnabled": True,
        },
    }
    assert row.email_settings == target_email
    assert runtime() == before
    assert counts(sr) == (0, 1, 1, 0, 0)


async def test_an_older_bundle_configures_nothing_on_a_target_that_has_none(db, runtime):
    """A new instance is configured by hand: no SSO block appears with the
    source's client and no secret, no AI provider, no open registration."""
    before = runtime()
    sr = section()
    await applier._apply_settings(
        db, bundle(schema.SHEET_SETTINGS, settings_rows(SOURCE_GENERAL, SOURCE_MAIL)), sr, False
    )
    row = await settings_row(db)
    assert row.general_settings == {
        "currency": "CHF",
        "ai": {"enabledTypes": ["Application", "ITComponent"], "portfolioInsightsEnabled": True},
    }
    assert row.email_settings == {}
    assert runtime() == before
    assert counts(sr) == (0, 1, 1, 0, 0)


async def test_only_connection_settings_in_a_bundle_is_no_change_at_all(db, runtime):
    """Nothing that travels differs, so the section reports a skip and not an
    update the admin would look for in vain."""
    db.add(AppSettings(id="default", general_settings={"currency": "CHF"}, email_settings={}))
    await db.flush()
    general = {k: v for k, v in SOURCE_GENERAL.items() if k != "ai"}
    general["ai"] = {"enabled": True, "providerUrl": "https://llm.source.example"}
    sr = section()
    await applier._apply_settings(
        db, bundle(schema.SHEET_SETTINGS, settings_rows(general, SOURCE_MAIL)), sr, False
    )
    row = await settings_row(db)
    assert row.general_settings == {"currency": "CHF"}
    assert counts(sr) == (0, 0, 2, 0, 0)
    assert sr.skip_reasons == {"identical": 1, "instance_local": 1}


async def test_settings_that_are_not_objects_are_ignored(db, runtime):
    db.add(AppSettings(id="default", general_settings={"theme": "dark"}, email_settings={}))
    await db.flush()
    rows = [
        {"key": "general_settings", "value": '"flat"'},
        {"key": "email_settings", "value": "[1]"},
    ]
    sr = section()
    await applier._apply_settings(db, bundle(schema.SHEET_SETTINGS, rows), sr, False)
    assert (await settings_row(db)).general_settings == {"theme": "dark"}
    assert counts(sr) == (0, 0, 1, 1, 0)


# ── associations ────────────────────────────────────────────────────────────


@pytest.fixture
async def diagram_env(db):
    await create_card_type(db, key="Application", label="Application")
    app = await create_card(db, name="Billing")
    await create_card(db, name="Twin")
    await create_card(db, name="Twin")
    diagram = Diagram(name="Landscape", data={})
    group = DiagramGroup(name="Folder")
    db.add_all([diagram, group])
    await db.flush()
    resolver = await CardResolver.load(db, {"Application"})
    return SimpleNamespace(app=app, diagram=diagram, group=group, resolver=resolver)


async def test_diagram_card_links_resolve_their_card_and_skip_repeats(db, diagram_env):
    env = diagram_env
    d = str(env.diagram.id)
    rows = [
        {"diagram_id": d, "card_type": "Application", "card_ref": "Billing"},
        {"diagram_id": d, "card_type": "Application", "card_ref": "Billing"},
        {"diagram_id": d, "card_type": "Application", "card_ref": "Twin"},  # ambiguous
        {"diagram_id": d, "card_type": "Application", "card_ref": "Nobody"},
        {"diagram_id": str(uuid.uuid4()), "card_type": "Application", "card_ref": "Billing"},
        {"diagram_id": d, "card_type": "Application"},
        {"diagram_id": d, "card_ref": "Billing"},
        {"card_type": "Application", "card_ref": "Billing"},
    ]
    sr = section()
    await applier._apply_diagram_cards(db, bundle(SHEET_DIAGRAM_CARDS, rows), sr, env.resolver)
    links = (await db.execute(select(diagram_cards))).all()
    assert [(r.diagram_id, r.card_id) for r in links] == [(env.diagram.id, env.app.id)]
    assert counts(sr) == (1, 0, 1, 3, 3)
    sr2 = section()
    await applier._apply_diagram_cards(db, bundle(SHEET_DIAGRAM_CARDS, rows[:1]), sr2, env.resolver)
    assert counts(sr2) == (0, 0, 1, 0, 0)
    assert sr2.skip_reasons == {"already_present": 1}


async def test_no_diagram_card_rows_touch_nothing(db, monkeypatch):
    async def boom(*a, **k):
        raise AssertionError("queried")

    monkeypatch.setattr(db, "execute", boom)
    sr = section()
    await applier._apply_diagram_cards(db, bundle(SHEET_DIAGRAM_CARDS, []), sr, None)
    await applier._apply_diagram_group_members(db, bundle(SHEET_DIAGRAM_GROUP_MEMBERS, []), sr)
    assert counts(sr) == (0, 0, 0, 0, 0)


async def test_group_members_need_both_ends_to_exist(db, diagram_env):
    env = diagram_env
    d, g = str(env.diagram.id), str(env.group.id)
    rows = [
        {"diagram_id": d, "group_id": g},
        {"diagram_id": d, "group_id": g},
        {"diagram_id": d, "group_id": str(uuid.uuid4())},
        {"diagram_id": str(uuid.uuid4()), "group_id": g},
        {"diagram_id": d},
        {"group_id": g},
    ]
    sr = section()
    await applier._apply_diagram_group_members(db, bundle(SHEET_DIAGRAM_GROUP_MEMBERS, rows), sr)
    members = (await db.execute(select(diagram_group_members))).all()
    assert [(m.diagram_id, m.group_id) for m in members] == [(env.diagram.id, env.group.id)]
    assert counts(sr) == (1, 0, 1, 2, 2)
    sr2 = section()
    await applier._apply_diagram_group_members(
        db, bundle(SHEET_DIAGRAM_GROUP_MEMBERS, rows[:1]), sr2
    )
    assert sr2.skip_reasons == {"already_present": 1}


async def test_import_does_not_attach_cards_or_groups_to_the_private_bo_diagram(db, diagram_env):
    env = diagram_env
    bo = Diagram(name="BO Relationship", kind=BO_RELATIONSHIP_KIND)
    db.add(bo)
    await db.flush()
    card_links = section(SHEET_DIAGRAM_CARDS)
    groups = section(SHEET_DIAGRAM_GROUP_MEMBERS)
    diagrams = (bo, env.diagram)

    await applier._apply_diagram_cards(
        db,
        bundle(
            SHEET_DIAGRAM_CARDS,
            [
                {"diagram_id": diagram.id, "card_type": "Application", "card_ref": env.app.name}
                for diagram in diagrams
            ],
        ),
        card_links,
        env.resolver,
    )
    await applier._apply_diagram_group_members(
        db,
        bundle(
            SHEET_DIAGRAM_GROUP_MEMBERS,
            [{"diagram_id": diagram.id, "group_id": env.group.id} for diagram in diagrams],
        ),
        groups,
    )

    assert counts(card_links) == counts(groups) == (1, 0, 0, 1, 0)
    assert (await db.execute(select(diagram_cards))).all() == [(env.diagram.id, env.app.id)]
    assert (await db.execute(select(diagram_group_members))).all() == [
        (env.diagram.id, env.group.id)
    ]


async def test_legacy_bookmark_shares_never_add_grants(db):
    owner = await create_user(db, email="owner@test.com")
    await create_user(db, email="friend@test.com")
    await create_user(db, email="other@test.com")
    bm = Bookmark(user_id=owner.id, name="My view")
    db.add(bm)
    await db.flush()
    b = str(bm.id)
    rows = [
        {"bookmark_id": b, "user_email": "Friend@Test.com", "can_edit": 1},
        {"bookmark_id": b, "user_email": "other@test.com"},
        {"bookmark_id": b, "user_email": "friend@test.com"},
        {"bookmark_id": b, "user_email": "ghost@test.com"},
        {"bookmark_id": str(uuid.uuid4()), "user_email": "friend@test.com"},
        {"bookmark_id": b},
        {"user_email": "friend@test.com"},
    ]
    result = await applier.apply_selected(
        db, bundle("BookmarkShares", rows), owner, sheets={"BookmarkShares"}, dry_run=False
    )
    assert [s.sheet for s in result.sections] == ["BookmarkShares"]
    sr = result.sections[0]
    shares = {(s.user_id, s.can_edit) for s in (await db.execute(select(bookmark_shares))).all()}
    assert shares == set()
    assert counts(sr) == (0, 0, 7, 0, 0)
    assert sr.skip_reasons == {"instance_local": 7}
    assert sr.errors == []


# ── counters accumulate, and a refused row never ends a section ─────────────


def test_every_changed_row_adds_to_the_updated_count():
    sr = section()
    applier._update_if_changed(SimpleNamespace(a=1), {"a": 2}, ["a"], sr)
    applier._update_if_changed(SimpleNamespace(a=1), {"a": 3}, ["a"], sr)
    assert counts(sr) == (0, 2, 0, 0, 0)


def test_a_secret_name_is_protected_only_under_its_own_parent():
    merged = applier._merge_settings(
        {"sso": {"client_secret": "keep"}},
        {"sso": {"apiKey": "not a secret here", "client_secret": "evil"}},
        GENERAL_SECRET_PATHS,
    )
    assert merged == {"sso": {"client_secret": "keep", "apiKey": "not a secret here"}}


async def test_card_types_after_a_refused_row_are_still_created(db):
    rows = [
        {"label": "No key"},
        {"key": "Widget", "label": "W"},
        {"key": ""},
        {"key": "Gadget", "label": "G"},
    ]
    sr = section()
    await applier._apply_card_types(db, bundle(schema.SHEET_CARD_TYPES, rows), sr, False)
    assert (await card_type(db, "Widget")).label == "W"
    assert (await card_type(db, "Gadget")) is not None
    assert counts(sr) == (2, 0, 0, 0, 2)


async def test_relation_types_after_a_refused_row_are_still_created(db):
    await create_card_type(db, key="Application", label="Application")
    rows = [
        {"label": "keyless"},
        {
            "key": "a",
            "label": "a",
            "source_type_key": "Application",
            "target_type_key": "Application",
        },
        {"key": ""},
        {
            "key": "b",
            "label": "b",
            "source_type_key": "Application",
            "target_type_key": "Application",
        },
    ]
    sr = section()
    await applier._apply_relation_types(db, bundle(schema.SHEET_RELATION_TYPES, rows), sr, False)
    assert (await relation_type(db, "b")) is not None
    assert counts(sr) == (2, 0, 0, 0, 2)


async def test_a_role_listed_twice_is_created_once(db):
    rows = [{"key": "auditor", "label": "First"}, {"key": "auditor", "label": "Second"}]
    sr = section()
    await config(schema.SHEET_ROLES)(db, bundle(schema.SHEET_ROLES, rows), sr, False)
    roles = (await db.execute(select(Role).where(Role.key == "auditor"))).scalars().all()
    assert [r.label for r in roles] == ["Second"]
    assert counts(sr) == (1, 1, 0, 0, 0)


async def test_tag_groups_after_a_refused_row_are_created_once_each(db):
    rows = [
        {"description": "nameless"},
        {"name": "Domain", "mode": "single"},
        {"name": ""},
        {"name": "Region"},
        {"name": "Domain", "mode": "multi"},
    ]
    sr = section()
    await applier._apply_tag_groups(db, bundle(schema.SHEET_TAG_GROUPS, rows), sr, False)
    groups = (await db.execute(select(TagGroup))).scalars().all()
    assert sorted(g.name for g in groups) == ["Domain", "Region"]
    assert {g.name: g.mode for g in groups}["Domain"] == "multi"
    assert counts(sr) == (2, 1, 0, 0, 2)


async def test_several_tags_are_created_and_updated_in_one_pass(db):
    group = TagGroup(name="Domain")
    db.add(group)
    await db.flush()
    db.add_all(
        [
            Tag(tag_group_id=group.id, name="A", color="#000000", sort_order=0),
            Tag(tag_group_id=group.id, name="B", color="#000000", sort_order=0),
        ]
    )
    await db.flush()
    rows = [
        {"group_name": "Domain", "name": "A", "color": "#111111"},
        {"group_name": "Domain", "name": "B", "color": "#222222"},
        {"group_name": "Domain", "name": "C", "sort_order": 5},
        {"group_name": "Domain", "name": "D", "sort_order": 7},
    ]
    sr = section()
    await applier._apply_tags(db, bundle(schema.SHEET_TAGS, rows), sr, False)
    tags = await tags_in(db)
    assert (tags["C"].sort_order, tags["D"].sort_order) == (5, 7)
    assert counts(sr) == (2, 2, 0, 0, 0)


async def test_settings_keep_what_the_bundle_does_not_mention(db, runtime):
    db.add(
        AppSettings(
            id="default",
            general_settings={"theme": "dark", "keep": 1},
            email_settings={"smtp_host": "old", "smtp_port": 25},
        )
    )
    await db.flush()
    rows = [
        {"key": "general_settings", "value": '{"theme": "light"}'},
        {"key": "email_settings", "value": '{"smtp_host": "new"}'},
    ]
    sr = applier.SectionResult(sheet=schema.SHEET_SETTINGS, updated=3)
    await applier._apply_settings(db, bundle(schema.SHEET_SETTINGS, rows), sr, False)
    row = await settings_row(db)
    assert row.general_settings == {"theme": "light", "keep": 1}
    assert row.email_settings == {"smtp_host": "old", "smtp_port": 25}
    assert sr.updated == 4


async def test_several_diagram_links_and_members_are_created(db, diagram_env):
    env = diagram_env
    second_card = await create_card(db, name="Payroll")
    second_group = DiagramGroup(name="Other folder")
    db.add(second_group)
    await db.flush()
    resolver = await CardResolver.load(db, {"Application"})
    d = str(env.diagram.id)
    cards_rows = [
        {"diagram_id": d, "card_type": "Application", "card_ref": "Billing"},
        {"diagram_id": d, "card_type": "Application", "card_ref": "Payroll"},
    ]
    sr = section()
    await applier._apply_diagram_cards(db, bundle(SHEET_DIAGRAM_CARDS, cards_rows), sr, resolver)
    assert counts(sr) == (2, 0, 0, 0, 0)
    assert {r.card_id for r in (await db.execute(select(diagram_cards))).all()} == {
        env.app.id,
        second_card.id,
    }
    member_rows = [
        {"diagram_id": d, "group_id": str(env.group.id)},
        {"diagram_id": d, "group_id": str(second_group.id)},
    ]
    sr2 = section()
    await applier._apply_diagram_group_members(
        db, bundle(SHEET_DIAGRAM_GROUP_MEMBERS, member_rows), sr2
    )
    assert counts(sr2) == (2, 0, 0, 0, 0)


# ── extension contributions survive a CardTypes import ──────────────────────
# A row replaces fields_schema / subtypes / section_config whole. The shared
# guard (`extensions/contribution_guard.py`) runs on the row before the
# comparison, in preview and apply alike, so what an active extension
# contributed here stays, a re-import is a no-op and the preview counts what
# the apply writes. The heal after a real apply is only a fallback.

IMPORT_EXT = "sample-ext"
IMPORT_MANIFEST = {
    "metamodel": {
        "field_sections": [
            {
                "card_type": "Gadget",
                "section": "Sample",
                "fields": [{"key": "s1", "label": "S1", "type": "text"}],
            }
        ],
        "subtypes": [{"card_type": "Gadget", "subtypes": [{"key": "sub", "label": "Sub"}]}],
    }
}
CONTRIBUTED = {
    "section": "Sample",
    "ext": IMPORT_EXT,
    "fields": [{"key": "s1", "label": "S1", "type": "text", "ext": IMPORT_EXT}],
}
ADMIN = {"section": "Core", "fields": [{"key": "c1", "label": "C1", "type": "text"}]}
SUB = {"key": "sub", "label": "Sub", "ext": IMPORT_EXT}


@pytest.fixture
async def import_env(db, monkeypatch):
    from app.models.extension import Extension
    from app.services.extensions import field_contributions
    from app.services.extensions.registry import extension_registry

    extension_registry.clear()
    db.add(
        Extension(
            key=IMPORT_EXT,
            name="Sample",
            version="1.0.0",
            capabilities=["metamodel"],
            manifest=IMPORT_MANIFEST,
        )
    )
    ct = await create_card_type(
        db,
        key="Gadget",
        label="Gadget",
        fields_schema=json.loads(json.dumps([ADMIN, CONTRIBUTED])),
        subtypes=[dict(SUB)],
        section_config={"__order": ["custom:1", "relations", "custom:0"]},
    )
    healed: list = []
    real_heal = field_contributions.heal_contributions

    async def heal(session):
        healed.append(await real_heal(session))
        return healed[-1]

    monkeypatch.setattr(field_contributions, "heal_contributions", heal)
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    user = await create_user(db, email="importer@test.com", role="admin")
    yield SimpleNamespace(ct=ct, healed=healed, user=user)
    extension_registry.clear()


def type_row(fields_schema, **extra) -> dict:
    row = {"key": "Gadget", "fields_schema": json.dumps(fields_schema)}
    row.update({k: json.dumps(v) for k, v in extra.items()})
    return row


async def import_types(db, env, rows, *, dry_run: bool) -> applier.SectionResult:
    result = await applier.apply_selected(
        db,
        bundle(schema.SHEET_CARD_TYPES, rows),
        env.user,
        sheets={schema.SHEET_CARD_TYPES},
        dry_run=dry_run,
    )
    return result.sections[0]


async def test_an_import_keeps_an_active_extensions_section_and_order(db, import_env):
    rows = [
        type_row(
            [ADMIN],
            subtypes=[],
            section_config={"__order": ["relations", "custom:0"]},
        )
    ]
    # Everything the row lacks is the active extension's: nothing to write.
    preview = await import_types(db, import_env, rows, dry_run=True)
    assert counts(preview) == (0, 0, 1, 0, 0)
    await db.refresh(import_env.ct)
    applied = await import_types(db, import_env, rows, dry_run=False)
    assert counts(applied) == counts(preview)
    ct = await card_type(db, "Gadget")
    assert ct.fields_schema == [ADMIN, CONTRIBUTED]
    assert ct.subtypes == [SUB]
    assert ct.section_config == {"__order": ["custom:1", "relations", "custom:0"]}
    # The guard kept everything: the fallback heal found nothing to do.
    assert import_env.healed == [[]]


async def test_a_restored_section_goes_back_where_the_stored_config_had_it(db, import_env):
    """The restored section is placed from THIS instance's stored
    ``section_config``: next to its stored neighbour (here below Relations,
    where an admin dragged it — not the default ``before:relations``), and it
    gets its own stored per-section entry back."""
    import_env.ct.section_config = {
        "__order": ["relations", "custom:0", "custom:1"],
        "custom:1": {"defaultExpanded": False},
    }
    await db.flush()
    rows = [type_row([ADMIN], section_config={"__order": ["relations", "custom:0"]})]
    sr = await import_types(db, import_env, rows, dry_run=False)
    assert counts(sr) == (0, 0, 1, 0, 0)
    ct = await card_type(db, "Gadget")
    assert ct.fields_schema == [ADMIN, CONTRIBUTED]
    assert ct.section_config == {
        "__order": ["relations", "custom:0", "custom:1"],
        "custom:1": {"defaultExpanded": False},
    }


async def test_an_identical_bundle_imported_again_is_a_no_op(db, import_env):
    relabelled = {"section": "Main", "fields": [{"key": "c1", "label": "Renamed", "type": "text"}]}
    rows = [type_row([relabelled], section_config={"__order": ["relations", "custom:0"]})]
    preview = await import_types(db, import_env, rows, dry_run=True)
    assert counts(preview) == (0, 1, 0, 0, 0)
    assert (await card_type(db, "Gadget")).fields_schema == [ADMIN, CONTRIBUTED]
    first = await import_types(db, import_env, rows, dry_run=False)
    assert counts(first) == counts(preview)
    ct = await card_type(db, "Gadget")
    assert ct.fields_schema == [relabelled, CONTRIBUTED]
    assert ct.section_config == {"__order": ["custom:1", "relations", "custom:0"]}
    second = await import_types(db, import_env, rows, dry_run=False)
    assert counts(second) == (0, 0, 1, 0, 0)
    assert second.skip_reasons == {"identical": 1}


async def test_a_bundle_cannot_drop_or_mint_a_stamp(db, import_env):
    unstamped = {"section": "Sample", "fields": [{"key": "s1", "label": "S1", "type": "text"}]}
    claimed = {
        "section": "Core",
        "ext": "foreign-ext",
        "fields": [{"key": "c1", "label": "C1", "type": "text", "ext": "foreign-ext"}],
    }
    sub = {"key": "sub", "label": "Sub"}
    rows = [type_row([claimed, unstamped], subtypes=[sub])]
    sr = await import_types(db, import_env, rows, dry_run=False)
    assert counts(sr) == (0, 0, 1, 0, 0)
    ct = await card_type(db, "Gadget")
    assert ct.fields_schema == [ADMIN, CONTRIBUTED]
    assert ct.subtypes == [SUB]


async def test_a_stamped_key_new_to_this_instance_keeps_its_stamp(db, import_env):
    foreign = {
        "section": "Foreign",
        "ext": "foreign-ext",
        "fields": [{"key": "f1", "label": "F1", "type": "text", "ext": "foreign-ext"}],
    }
    foreign_sub = {"key": "fsub", "label": "F", "ext": "foreign-ext"}
    rows = [type_row([ADMIN, CONTRIBUTED, foreign], subtypes=[SUB, foreign_sub])]
    assert counts(await import_types(db, import_env, rows, dry_run=False)) == (0, 1, 0, 0, 0)
    ct = await card_type(db, "Gadget")
    assert ct.fields_schema == [ADMIN, CONTRIBUTED, foreign]
    assert ct.subtypes == [SUB, foreign_sub]
    assert counts(await import_types(db, import_env, rows, dry_run=False)) == (0, 0, 1, 0, 0)


async def test_an_inactive_extensions_stamps_can_be_dropped_by_an_import(db, import_env):
    import_env.ct.fields_schema = [
        *import_env.ct.fields_schema,
        {"section": "Leftover", "ext": "gone-ext", "fields": [{"key": "n", "label": "N"}]},
    ]
    await db.flush()
    rows = [type_row([ADMIN, CONTRIBUTED])]
    assert counts(await import_types(db, import_env, rows, dry_run=False)) == (0, 1, 0, 0, 0)
    assert (await card_type(db, "Gadget")).fields_schema == [ADMIN, CONTRIBUTED]


async def test_the_heal_is_isolated_from_the_import(db, import_env, monkeypatch):
    """A raising extension in the fallback heal never fails the import."""
    from app.services.extensions import field_contributions

    async def broken(session, key, manifest):
        raise RuntimeError("bad manifest")

    monkeypatch.setattr(field_contributions, "apply_field_contributions", broken)
    import_env.ct.fields_schema = [ADMIN]  # missing before the import
    await db.flush()
    sr = await import_types(db, import_env, [type_row([ADMIN])], dry_run=False)
    assert counts(sr) == (0, 0, 1, 0, 0)
    assert import_env.healed == [[]]
    assert (await card_type(db, "Gadget")).fields_schema == [ADMIN]


# A bundle may keep a stamp on a key new to this instance only as an ORPHAN
# stamp (no such extension installed here). A stamp naming an extension that
# IS installed here is kept only on what that extension's manifest contributes
# to the type — on an existing type and on a type the import creates alike.
FORGED = {
    "section": "Forged",
    "ext": IMPORT_EXT,
    "fields": [{"key": "forged", "label": "F", "type": "text", "ext": IMPORT_EXT}],
}
FORGED_SUB = {"key": "fsub", "label": "F", "ext": IMPORT_EXT}
ORPHAN = {
    "section": "Foreign",
    "ext": "foreign-ext",
    "fields": [{"key": "f1", "label": "F1", "type": "text", "ext": "foreign-ext"}],
}


def unstamped(item):
    out = {k: v for k, v in item.items() if k != "ext"}
    if "fields" in out:
        out["fields"] = [{k: v for k, v in f.items() if k != "ext"} for f in out["fields"]]
    return out


async def test_a_forged_stamp_of_an_installed_extension_is_stripped(db, import_env):
    rows = [type_row([ADMIN, CONTRIBUTED, FORGED, ORPHAN], subtypes=[SUB, FORGED_SUB])]
    assert counts(await import_types(db, import_env, rows, dry_run=False)) == (0, 1, 0, 0, 0)
    ct = await card_type(db, "Gadget")
    assert ct.fields_schema == [ADMIN, CONTRIBUTED, unstamped(FORGED), ORPHAN]
    assert ct.subtypes == [SUB, unstamped(FORGED_SUB)]
    assert counts(await import_types(db, import_env, rows, dry_run=False)) == (0, 0, 1, 0, 0)


async def test_a_contributed_key_new_to_this_instance_keeps_its_stamp(db, import_env):
    import_env.ct.fields_schema = [ADMIN]
    import_env.ct.subtypes = []
    await db.flush()
    rows = [type_row([ADMIN, CONTRIBUTED], subtypes=[SUB])]
    assert counts(await import_types(db, import_env, rows, dry_run=False)) == (0, 1, 0, 0, 0)
    ct = await card_type(db, "Gadget")
    assert ct.fields_schema == [ADMIN, CONTRIBUTED]
    assert ct.subtypes == [SUB]


async def test_a_new_type_takes_the_same_stamp_rule(db, import_env):
    from sqlalchemy import select

    from app.models.extension import Extension

    ext = (await db.execute(select(Extension).where(Extension.key == IMPORT_EXT))).scalar_one()
    widget_contribution = {
        "card_type": "Widget",
        "section": "Sample",
        "fields": [{"key": "s1", "label": "S1", "type": "text"}],
    }
    ext.manifest = {
        "metamodel": {
            "field_sections": [
                *IMPORT_MANIFEST["metamodel"]["field_sections"],
                widget_contribution,
            ],
            "subtypes": [{"card_type": "Widget", "subtypes": [{"key": "sub", "label": "Sub"}]}],
        }
    }
    await db.flush()
    flagged = {
        **CONTRIBUTED,
        "ext_protected": True,
        "fields": [{**CONTRIBUTED["fields"][0], "ext_locked": True}],
    }
    row = {
        "key": "Widget",
        "label": "Widget",
        "fields_schema": json.dumps([flagged, FORGED, ORPHAN]),
        "subtypes": json.dumps([SUB, FORGED_SUB]),
    }
    sr = await import_types(db, import_env, [row], dry_run=False)
    assert counts(sr)[0] == 1
    ct = await card_type(db, "Widget")
    assert ct.fields_schema == [CONTRIBUTED, unstamped(FORGED), ORPHAN]
    assert ct.subtypes == [SUB, unstamped(FORGED_SUB)]
    again = await import_types(db, import_env, [row], dry_run=False)
    assert counts(again) == (0, 0, 1, 0, 0)


@pytest.mark.parametrize("incoming", [[], [{"key": "actualStart", "type": "text"}]])
async def test_workspace_card_type_import_preserves_builtin_actual_dates(db, incoming):
    current_fields = [
        {"key": "actualStart", "type": "date", "label": "Actual Start", "built_in": True},
        {"key": "actualEnd", "type": "date", "label": "Actual End", "built_in": True},
    ]
    ct = await create_card_type(
        db,
        key="Initiative",
        label="Initiative",
        built_in=True,
        fields_schema=[{"section": "Cost & Timeline", "fields": current_fields}],
    )
    incoming_schema = [{"section": "Custom", "fields": incoming}]
    rows = [{"key": "Initiative", "fields_schema": json.dumps(incoming_schema)}]
    await applier._apply_card_types(db, bundle(schema.SHEET_CARD_TYPES, rows), section(), False)
    fields = [field for sec in ct.fields_schema for field in sec["fields"]]
    for original in current_fields:
        assert [field for field in fields if field["key"] == original["key"]] == [original]


@pytest.mark.parametrize(
    "value,reason", [("{}", "identical"), ('{"sso": {"enabled": true}}', "instance_local")]
)
async def test_empty_general_has_one_accurate_outcome(db, value, reason):
    sr = section()
    await applier._apply_settings(
        db, bundle(schema.SHEET_SETTINGS, [{"key": "general_settings", "value": value}]), sr, False
    )
    assert counts(sr) == (0, 0, 1, 0, 0)
    assert sr.skip_reasons == {reason: 1}


async def test_every_settings_row_has_its_own_outcome(db):
    rows = [
        {"key": "general_settings", "value": '"not an object"'},
        {"key": "email_settings", "value": "not even JSON"},
        {"key": "custom_logo_mime", "value": '"image/png"'},
        {"key": "custom_favicon_mime", "value": None},
        {"key": "unknown", "value": "invalid JSON"},
        {"value": "{}"},
    ]
    sr = section()
    await applier._apply_settings(
        db, bundle(schema.SHEET_SETTINGS, rows, {"branding/logo.png": BRANDING_PNG}), sr, False
    )
    assert sum(counts(sr)) == len(rows)
    assert counts(sr) == (0, 1, 4, 1, 0)
    assert sr.skip_reasons == {"instance_local": 3, "identical": 1}
    assert (await settings_row(db)).custom_logo_mime == "image/png"


async def test_bad_json_settings_does_not_stop_later_rows(db):
    sr = section()
    rows = [
        {"key": "general_settings", "value": "{bad"},
        {"key": "custom_logo_mime", "value": '"image/png"'},
    ]
    await applier._apply_settings(
        db, bundle(schema.SHEET_SETTINGS, rows, {"branding/logo.png": BRANDING_PNG}), sr, False
    )
    assert counts(sr) == (0, 1, 0, 1, 0)


async def test_encrypted_ai_preference_does_not_configure_fresh_target(db):
    sr = section()
    await applier._apply_settings(
        db,
        bundle(
            schema.SHEET_SETTINGS,
            [{"key": "general_settings", "value": '{"ai":{"enabledTypes":"enc:x"}}'}],
        ),
        sr,
        False,
    )
    assert (await settings_row(db)).general_settings == {}
    assert counts(sr) == (0, 0, 1, 0, 0)


@pytest.mark.parametrize("value", ["{bad", "[]", "null", json.dumps('{"currency":"CHF"}')])
async def test_bad_json_settings_is_reported_in_selected_import(db, value):
    actor = await create_user(db, role="admin")
    source = bundle(schema.SHEET_SETTINGS, [{"key": "general_settings", "value": value}])
    result = await applier._run(
        db, source, actor, dry_run=True, sheets={schema.SHEET_SETTINGS}, commit=False
    )
    sr = next(part for part in result.sections if part.sheet == schema.SHEET_SETTINGS)
    assert counts(sr) == (0, 0, 0, 1, 0)


async def test_duplicate_settings_row_is_counted_without_overwriting(db):
    rows = [
        {"key": "general_settings", "value": '{"currency":"EUR"}'},
        {"key": "general_settings", "value": '{"currency":"CHF"}'},
    ]
    sr = section()
    await applier._apply_settings(db, bundle(schema.SHEET_SETTINGS, rows), sr, False)
    assert counts(sr) == (0, 1, 1, 0, 0)
    assert sr.skip_reasons == {"duplicate_in_bundle": 1}
    assert (await settings_row(db)).general_settings == {"currency": "EUR"}


@pytest.mark.parametrize("first_value", ['{"currency":"EUR"}', "{bad"])
def test_duplicate_settings_do_not_trigger_legacy_date_normalization(first_value):
    source = WorkspaceBundle(
        manifest={},
        sheets={
            schema.SHEET_SETTINGS: [
                {"key": "general_settings", "value": first_value},
                {
                    "key": "general_settings",
                    "value": {"pml.timeline": {"actual_end_key": "ActualEnd"}},
                },
            ],
            schema.SHEET_CARDS: [
                {"type": "Initiative", "attributes": {"ActualEnd": "Custom milestone"}}
            ],
            schema.SHEET_CALCULATIONS: [
                {
                    "target_type_key": "Initiative",
                    "target_field_key": "ActualEnd",
                    "formula": "card.ActualEnd",
                }
            ],
        },
    )
    normalized = applier._normalize_legacy_initiative_dates(source, None)
    assert normalized.rows(schema.SHEET_CARDS) == source.rows(schema.SHEET_CARDS)
    assert normalized.rows(schema.SHEET_CALCULATIONS) == source.rows(schema.SHEET_CALCULATIONS)
    assert normalized.rows(schema.SHEET_SETTINGS)[1] == source.rows(schema.SHEET_SETTINGS)[1]


@pytest.mark.parametrize("kind", ["logo", "favicon"])
@pytest.mark.parametrize("value", ["17", "{bad"])
async def test_rejected_branding_row_keeps_previous_asset(db, kind, value):
    blob_key = f"custom_{kind}"
    mime_key = f"custom_{kind}_mime"
    previous = b"PREVIOUS-BRANDING"
    db.add(AppSettings(id="default", **{blob_key: previous, mime_key: "image/png"}))
    await db.flush()
    sr = section()
    source = bundle(
        schema.SHEET_SETTINGS,
        [{"key": mime_key, "value": value}],
        {f"branding/{kind}.webp": b"REPLACEMENT-BRANDING"},
    )
    await applier._apply_settings(db, source, sr, False)
    assert counts(sr) == (0, 0, 0, 1, 0)
    stored = (
        await db.execute(select(getattr(AppSettings, blob_key), getattr(AppSettings, mime_key)))
    ).one()
    assert tuple(stored) == (previous, "image/png")


@pytest.mark.parametrize("kind", ["logo", "favicon"])
@pytest.mark.parametrize("has_mime_row", [False, True])
@pytest.mark.parametrize("at_limit", [False, True], ids=["small", "exact-limit"])
async def test_branding_asset_applies_with_valid_or_absent_mime_row(
    db, kind, has_mime_row, at_limit
):
    blob_key = f"custom_{kind}"
    mime_key = f"custom_{kind}_mime"
    db.add(AppSettings(id="default", **{blob_key: b"PREVIOUS", mime_key: "image/gif"}))
    await db.flush()
    rows = [{"key": mime_key, "value": '"image/png"'}] if has_mime_row else []
    sr = section()
    image = BRANDING_PNG
    if at_limit:
        image += b"\x00" * (2 * 1024 * 1024 - len(image))
    source = bundle(schema.SHEET_SETTINGS, rows, {f"branding/{kind}.png": image})
    await applier._apply_settings(db, source, sr, False)
    stored = (
        await db.execute(select(getattr(AppSettings, blob_key), getattr(AppSettings, mime_key)))
    ).one()
    assert tuple(stored) == (image, "image/png")
    assert counts(sr) == (0, 1, 0, 0, 0)


@pytest.mark.parametrize("kind", ["logo", "favicon"])
@pytest.mark.parametrize("dry_run", [True, False], ids=["preview", "apply"])
@pytest.mark.parametrize("has_mime_row", [False, True])
@pytest.mark.parametrize("invalid", ["content", "oversized", "mime"])
async def test_invalid_branding_preserves_destination_and_imports_valid_siblings(
    db, kind, dry_run, has_mime_row, invalid
):
    actor = await create_user(db, role="admin")
    other_kind = "favicon" if kind == "logo" else "logo"
    blob_key, mime_key = f"custom_{kind}", f"custom_{kind}_mime"
    before = BRANDING_PNG + b"previous"
    previous_other = BRANDING_PNG + b"other"
    db.add(
        AppSettings(
            id="default",
            general_settings={"theme": "light"},
            **{
                blob_key: before,
                mime_key: "image/png",
                f"custom_{other_kind}": previous_other,
                f"custom_{other_kind}_mime": "image/png",
            },
        )
    )
    await db.flush()
    if invalid == "content":
        incoming = b"plain text fixture"
    elif invalid == "oversized":
        incoming = BRANDING_PNG + b"\x00" * (2 * 1024 * 1024)
    else:
        incoming = BRANDING_PNG
    rows = [{"key": "general_settings", "value": {"theme": "dark"}}]
    if has_mime_row or invalid == "mime":
        rows.append(
            {"key": mime_key, "value": '"image/jpeg"' if invalid == "mime" else '"image/png"'}
        )
    source = bundle(
        schema.SHEET_SETTINGS,
        rows,
        {f"branding/{kind}.png": incoming, f"branding/{other_kind}.png": BRANDING_PNG},
    )
    result = await applier.apply_selected(
        db, source, actor, sheets={schema.SHEET_SETTINGS}, dry_run=dry_run
    )
    sr = next(part for part in result.sections if part.sheet == schema.SHEET_SETTINGS)
    assert (sr.conflict, sr.updated, sr.failed) == (1, 2, 0)
    assert len(sr.errors) == 1 and mime_key in sr.errors[0]
    stored = (
        await db.execute(
            select(
                getattr(AppSettings, blob_key),
                getattr(AppSettings, mime_key),
                getattr(AppSettings, f"custom_{other_kind}"),
                AppSettings.general_settings,
            )
        )
    ).one()
    assert stored[0:2] == (before, "image/png")
    assert stored[2] == (previous_other if dry_run else BRANDING_PNG)
    assert stored[3] == {"theme": "light" if dry_run else "dark"}


@pytest.mark.parametrize("kind", ["logo", "favicon"])
async def test_mime_only_branding_cannot_relabel_unverified_destination(db, kind):
    blob_key, mime_key = f"custom_{kind}", f"custom_{kind}_mime"
    before = b"previous unverified bytes"
    db.add(AppSettings(id="default", **{blob_key: before, mime_key: "image/svg+xml"}))
    await db.flush()
    sr = section()
    source = bundle(schema.SHEET_SETTINGS, [{"key": mime_key, "value": '"image/png"'}])
    await applier._apply_settings(db, source, sr, False)
    assert counts(sr) == (0, 0, 0, 1, 0)
    stored = await db.execute(
        select(getattr(AppSettings, blob_key), getattr(AppSettings, mime_key))
    )
    assert tuple(stored.one()) == (before, "image/svg+xml")


@pytest.mark.parametrize("kind", ["logo", "favicon"])
@pytest.mark.parametrize(
    "value,asset,stored_image,message",
    [
        (17, BRANDING_PNG, BRANDING_PNG, "Branding MIME must be a string"),
        ("image/png", None, None, "Branding image is missing or exceeds the size limit"),
        (
            "image/png",
            BRANDING_PNG + b"\x00" * (2 * 1024 * 1024),
            BRANDING_PNG,
            "Branding image is missing or exceeds the size limit",
        ),
        (
            "image/png",
            b"plain text fixture",
            BRANDING_PNG,
            "Branding image must match a supported raster MIME",
        ),
        (
            "image/jpeg",
            BRANDING_PNG,
            BRANDING_PNG,
            "Branding image must match a supported raster MIME",
        ),
    ],
    ids=["invalid-mime-type", "missing-image", "oversized-image", "non-image", "mime-mismatch"],
)
def test_branding_validation_reports_the_reason_without_partial_updates(
    kind, value, asset, stored_image, message
):
    blob_key, mime_key = f"custom_{kind}", f"custom_{kind}_mime"
    previous = BRANDING_PNG + b"previous"
    settings = AppSettings(**{blob_key: previous, mime_key: "image/png"})
    sr = section(schema.SHEET_SETTINGS)
    with pytest.raises(ValueError) as error:
        applier._apply_branding_setting(
            settings, mime_key, value, (blob_key, asset), {blob_key: stored_image}, sr
        )
    assert str(error.value) == message
    assert getattr(settings, blob_key) == previous
    assert getattr(settings, mime_key) == "image/png"
    assert counts(sr) == (0, 0, 0, 0, 0)


@pytest.mark.parametrize("kind", ["logo", "favicon"])
@pytest.mark.parametrize("same_asset", [False, True], ids=["mime-only", "same-asset"])
def test_identical_branding_preserves_the_image_and_reports_the_skip_reason(kind, same_asset):
    blob_key, mime_key = f"custom_{kind}", f"custom_{kind}_mime"
    settings = AppSettings(**{blob_key: BRANDING_PNG, mime_key: "image/png"})
    sr = section(schema.SHEET_SETTINGS)
    applier._apply_branding_setting(
        settings,
        mime_key,
        "image/png",
        (blob_key, BRANDING_PNG if same_asset else None),
        {blob_key: BRANDING_PNG},
        sr,
    )
    assert counts(sr) == (0, 0, 1, 0, 0)
    assert sr.skip_reasons == {"identical": 1}
    assert getattr(settings, blob_key) == BRANDING_PNG
    assert getattr(settings, mime_key) == "image/png"


@pytest.mark.parametrize("kind", ["logo", "favicon"])
@pytest.mark.parametrize("previous_mime", ["image/png", "image/gif"])
async def test_mime_only_branding_uses_stored_bytes_and_reimport_is_identical(
    db, kind, previous_mime
):
    blob_key, mime_key = f"custom_{kind}", f"custom_{kind}_mime"
    db.add(AppSettings(id="default", **{blob_key: BRANDING_PNG, mime_key: previous_mime}))
    await db.flush()
    source = bundle(schema.SHEET_SETTINGS, [{"key": mime_key, "value": '"image/png"'}])
    sr = section(schema.SHEET_SETTINGS)
    await applier._apply_settings(db, source, sr, False)
    expected = (0, 0, 1, 0, 0) if previous_mime == "image/png" else (0, 1, 0, 0, 0)
    assert counts(sr) == expected
    assert sr.errors == []
    stored = (
        await db.execute(select(getattr(AppSettings, blob_key), getattr(AppSettings, mime_key)))
    ).one()
    assert tuple(stored) == (BRANDING_PNG, "image/png")
    repeated = section(schema.SHEET_SETTINGS)
    await applier._apply_settings(db, source, repeated, False)
    assert counts(repeated) == (0, 0, 1, 0, 0)
    assert repeated.skip_reasons == {"identical": 1}


async def test_two_invalid_branding_assets_report_both_conflicts_and_keep_both_images(db):
    previous = BRANDING_PNG + b"previous"
    db.add(
        AppSettings(
            id="default",
            custom_logo=previous,
            custom_logo_mime="image/png",
            custom_favicon=previous,
            custom_favicon_mime="image/png",
        )
    )
    await db.flush()
    sr = section(schema.SHEET_SETTINGS)
    source = bundle(
        schema.SHEET_SETTINGS,
        [],
        {"branding/logo.png": b"invalid logo fixture", "branding/favicon.png": b"invalid favicon"},
    )
    await applier._apply_settings(db, source, sr, False)
    assert counts(sr) == (0, 0, 0, 2, 0)
    assert sr.errors == [
        "Settings custom_logo_mime: invalid value",
        "Settings custom_favicon_mime: invalid value",
    ]
    stored = (
        await db.execute(
            select(
                AppSettings.custom_logo,
                AppSettings.custom_logo_mime,
                AppSettings.custom_favicon,
                AppSettings.custom_favicon_mime,
            )
        )
    ).one()
    assert tuple(stored) == (previous, "image/png", previous, "image/png")


async def test_general_settings_only_does_not_fetch_branding_bytes(db, monkeypatch):
    execute = db.execute
    branding_reads = []

    async def record_execute(statement, *args, **kwargs):
        if statement.is_select:
            projected = {column.keyname for column in statement.compile()._result_columns}
            if projected & {"custom_logo", "custom_favicon"}:
                branding_reads.append(statement)
        return await execute(statement, *args, **kwargs)

    monkeypatch.setattr(db, "execute", record_execute)
    sr = section(schema.SHEET_SETTINGS)
    source = bundle(
        schema.SHEET_SETTINGS, [{"key": "general_settings", "value": {"currency": "EUR"}}]
    )
    await applier._apply_settings(db, source, sr, False)
    assert counts(sr) == (0, 1, 0, 0, 0)
    assert branding_reads == []


# ── legacy formula rename ───────────────────────────────────────────────


@pytest.mark.parametrize(
    "formula, expected",
    [
        pytest.param(
            "if data.ActualEnd:\n    data[\"ActualEnd\"] or data['ActualEnd']\ndata.ActualEnd\n",
            "if data.ActualEnd:\n    data[\"actualEnd\"] or data['actualEnd']\ndata.actualEnd\n",
            id="unparsable-line-kept-then-indented-and-plain",
        ),
        pytest.param(
            '    "é" + data.ActualEnd + data.ActualEnd\r\n',
            '    "é" + data.actualEnd + data.actualEnd\r\n',
            id="byte-offsets-and-crlf",
        ),
        pytest.param(
            "data['Actual' 'End'] + data.ActualEnd\n",
            "data['actualEnd'] + data.actualEnd\n",
            id="replacements-that-change-length",
        ),
        pytest.param(
            'other.ActualEnd + data.Other + other["ActualEnd"] + data["Other"]\n'
            'data[x] + other["Other"] + x.data.Other + "data.ActualEnd"\n',
            None,
            id="everything-else-is-left-alone",
        ),
    ],
)
def test_the_legacy_date_rename_touches_only_the_initiative_references(formula, expected):
    assert applier._rename_legacy_date_formula(formula) == (expected or formula)


# ── relation mapping cells ──────────────────────────────────────────────


@pytest.mark.parametrize(
    "body, edit",
    [
        ({"archimate_inverse": ""}, None),
        (
            {"archimate_relationship": "", "archimate_access_mode": ""},
            {
                "archimate_relationship": None,
                "archimate_access_mode": None,
                "archimate_inverse": False,
            },
        ),
    ],
)
def test_blank_mapping_cells_clear_the_mapping_or_say_nothing(monkeypatch, body, edit):
    applied = []
    previous = dict.fromkeys(
        ("archimate_relationship", "archimate_access_mode", "archimate_inverse"), "stored"
    )
    monkeypatch.setattr(applier.mapping_profiles, "relation_values", lambda _current: previous)
    monkeypatch.setattr(
        applier.mapping_profiles,
        "apply_relation",
        lambda _db, _relation, changes, _current: applied.append(changes),
    )
    result = applier.SectionResult(sheet="RelationTypes")
    relation = SimpleNamespace(id=uuid.uuid4(), key="r")

    applier._apply_relation_mapping(None, relation, dict(body), {}, result)

    assert result.errors == []
    assert applied == ([] if edit is None else [edit])


# ── stakeholder account locks ───────────────────────────────────────────


async def test_import_share_locks_the_named_accounts_in_ordered_batches(db, monkeypatch):
    ids = [uuid.UUID(int=i) for i in range(1, 502)]
    emails = {f"u{i.int}@test.com": i for i in ids}

    async def email_map(_db):
        return emails

    monkeypatch.setattr(applier, "_load_user_email_map", email_map)
    rows = [{"user_id__email": email.upper()} for email in reversed(list(emails))]
    queries: list[tuple[str, tuple]] = []
    bind = db.sync_session.get_bind()

    def capture(_conn, _cursor, statement, parameters, *_args):
        if "FROM users" in statement:
            queries.append((" ".join(statement.split()), tuple(parameters)))

    event.listen(bind, "before_cursor_execute", capture)
    try:
        await applier._lock_stakeholder_import_users(db, SimpleNamespace(rows=lambda _s: rows))
    finally:
        event.remove(bind, "before_cursor_execute", capture)

    assert [[uuid.UUID(str(v)) for v in values] for _, values in queries] == [
        ids[:500],
        ids[500:],
    ]
    assert all(sql.endswith("ORDER BY users.id FOR SHARE") for sql, _ in queries)
