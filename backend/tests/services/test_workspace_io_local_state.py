"""Personal choices and recipient grants stay on their original instance."""

import io
import json
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from openpyxl import Workbook
from sqlalchemy import insert, select

from app.models.bookmark import Bookmark, bookmark_shares
from app.models.diagram_favorite import DiagramFavorite
from app.models.saved_report import SavedReport, saved_report_shares
from app.models.tag import TagGroup
from app.models.user_favorite import UserFavorite
from app.services.workspace_io import applier, apply_bundle, build_bundle, diff_bundle, parse_bundle
from app.services.workspace_io import bundle as bundle_io
from tests.conftest import create_card, create_card_type, create_diagram, create_user

LOCAL_SHEETS = ("CardFavorites", "DiagramFavorites", "BookmarkShares", "SavedReportShares")


@pytest.fixture
async def local_state(db):
    owner = await create_user(db, email="owner@example.com")
    recipient = await create_user(db, email="local-recipient@example.com", role="member")
    incoming = await create_user(db, email="source-recipient@example.com", role="member")
    await create_card_type(db)
    active = await create_card(db, name="Active")
    archived = await create_card(db, name="Archived", status="ARCHIVED")
    diagram = await create_diagram(db, user_id=owner.id, card_ids=(active.id,))
    view = Bookmark(user_id=owner.id, name="Local view", visibility="shared")
    report = SavedReport(
        owner_id=owner.id, name="Local report", report_type="inventory", visibility="shared"
    )
    db.add_all(
        [
            view,
            report,
            UserFavorite(user_id=owner.id, card_id=active.id),
            UserFavorite(user_id=owner.id, card_id=archived.id),
            DiagramFavorite(user_id=owner.id, diagram_id=diagram.id),
        ]
    )
    await db.flush()
    await db.execute(
        insert(bookmark_shares).values(bookmark_id=view.id, user_id=recipient.id, can_edit=False)
    )
    await db.execute(
        insert(saved_report_shares).values(saved_report_id=report.id, user_id=recipient.id)
    )
    return SimpleNamespace(
        actor=owner,
        rows={
            "CardFavorites": [
                {
                    "id": str(uuid.uuid4()),
                    "user_id__email": incoming.email,
                    "card_id__ref": "Active",
                    "card_id__type": "Application",
                },
                {"id": "invalid", "user_id__email": "unknown@example.com"},
            ],
            "DiagramFavorites": [
                {
                    "id": str(uuid.uuid4()),
                    "user_id__email": incoming.email,
                    "diagram_id": str(diagram.id),
                },
                {"id": "invalid", "user_id__email": "unknown@example.com"},
            ],
            "BookmarkShares": [
                {"bookmark_id": str(view.id), "user_email": incoming.email, "can_edit": True},
                {
                    "bookmark_id": str(view.id),
                    "user_email": "unknown@example.com",
                    "can_edit": "not a boolean",
                },
                {
                    "bookmark_id": str(view.id),
                    "user_email": recipient.email,
                    "can_edit": True,
                },
            ],
            "SavedReportShares": [
                {"saved_report_id": str(report.id), "user_email": incoming.email},
                {"saved_report_id": str(report.id), "user_email": "unknown@example.com"},
            ],
        },
    )


async def test_trust_is_instance_local(db, local_state, monkeypatch, tmp_path):
    from app.config import settings
    from app.core.extension_signing import publisher_public_keys
    from tests.teax_helpers import make_keypair, trust_publisher_in_app, use_trust_store

    monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", True)
    monkeypatch.setattr(settings, "EXTENSION_LOCAL_PUBLIC_KEYS", "")
    use_trust_store(monkeypatch, tmp_path / "source")
    source_key = make_keypair()[1]
    trust_publisher_in_app("source", source_key)
    assert publisher_public_keys() == {"source": source_key}
    with parse_bundle(await build_bundle(db)) as bundle:
        dest = use_trust_store(monkeypatch, tmp_path / "destination")
        assert publisher_public_keys() == {}
        dest_key = make_keypair()[1]
        trust_publisher_in_app("destination", dest_key)
        before = dest.read_bytes()
        result = await apply_bundle(db, bundle, local_state.actor)
        assert result.total_failed == 0, result.as_dict()
        assert dest.read_bytes() == before
        assert publisher_public_keys() == {"destination": dest_key}


async def _snapshot_local_state(db):
    statements = (
        select(
            UserFavorite.id, UserFavorite.user_id, UserFavorite.card_id, UserFavorite.created_at
        ),
        select(
            DiagramFavorite.id,
            DiagramFavorite.user_id,
            DiagramFavorite.diagram_id,
            DiagramFavorite.created_at,
        ),
        select(bookmark_shares),
        select(saved_report_shares),
    )
    return [set((await db.execute(statement)).all()) for statement in statements]


def _assert_local_sections(result, rows, selected):
    sections = [section for section in result.sections if section.sheet in LOCAL_SHEETS]
    expected = [sheet for sheet in LOCAL_SHEETS if sheet in rows and sheet in selected]
    assert [section.sheet for section in sections] == expected
    for section in sections:
        assert (
            section.created,
            section.updated,
            section.skipped,
            section.conflict,
            section.failed,
        ) == (
            0,
            0,
            len(rows[section.sheet]),
            0,
            0,
        )
        assert section.skip_reasons == {"instance_local": len(rows[section.sheet])}
        assert section.errors == []
        assert section.notes == {}


@pytest.mark.parametrize("include_archived", [False, True])
async def test_local_sheets_never_travel(db, local_state, include_archived):
    with parse_bundle(await build_bundle(db, include_archived=include_archived)) as bundle:
        assert set(LOCAL_SHEETS).isdisjoint(bundle.sheets)
        assert set(LOCAL_SHEETS).isdisjoint(bundle.manifest["sections"])
        assert len(bundle.rows("Diagrams")) == 1
        assert len(bundle.rows("DiagramCards")) == 1


@pytest.mark.parametrize("selective", [False, True], ids=["full", "selected"])
@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "preview"])
async def test_legacy_local_rows_preserve_destination(db, local_state, selective, dry_run):
    before = await _snapshot_local_state(db)
    bundle = bundle_io.WorkspaceBundle(manifest={}, sheets=local_state.rows, assets={})
    if selective:
        result = await applier.apply_selected(
            db, bundle, local_state.actor, sheets=set(LOCAL_SHEETS), dry_run=dry_run
        )
    elif dry_run:
        result = await diff_bundle(db, bundle, local_state.actor)
    else:
        result = await apply_bundle(db, bundle, local_state.actor)
    assert await _snapshot_local_state(db) == before
    _assert_local_sections(result, local_state.rows, set(LOCAL_SHEETS))
    assert result.total_failed == 0, result.as_dict()


@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "preview"])
async def test_legacy_shares_only_never_resolves_recipients(db, local_state, monkeypatch, dry_run):
    before = await _snapshot_local_state(db)
    context = AsyncMock(wraps=applier._load_entity_context)
    monkeypatch.setattr(applier, "_load_entity_context", context)
    shares = {sheet: local_state.rows[sheet] for sheet in ("BookmarkShares", "SavedReportShares")}
    bundle = bundle_io.WorkspaceBundle(manifest={}, sheets=shares, assets={})
    result = await applier.apply_selected(
        db, bundle, local_state.actor, sheets=set(shares), dry_run=dry_run
    )
    assert await _snapshot_local_state(db) == before
    context.assert_not_awaited()
    _assert_local_sections(result, shares, set(shares))


@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "preview"])
async def test_only_present_selected_local_sheets_are_counted(db, local_state, dry_run):
    rows = {sheet: local_state.rows[sheet] for sheet in ("BookmarkShares", "CardFavorites")}
    selected = {"CardFavorites", "DiagramFavorites"}
    before = await _snapshot_local_state(db)
    result = await applier.apply_selected(
        db,
        bundle_io.WorkspaceBundle(manifest={}, sheets=rows, assets={}),
        local_state.actor,
        sheets=selected,
        dry_run=dry_run,
    )
    assert [section.sheet for section in result.sections] == ["CardFavorites"]
    _assert_local_sections(result, rows, selected)
    assert await _snapshot_local_state(db) == before


@pytest.mark.parametrize("sheet", LOCAL_SHEETS)
@pytest.mark.parametrize("from_path", [False, True], ids=["bytes", "path"])
@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "preview"])
async def test_ignored_local_overflow_does_not_block_valid_row(
    db, tmp_path, sheet, from_path, dry_run
):
    actor = await create_user(db)
    workbook = Workbook(write_only=True)
    token = bundle_io.OVERFLOW_PREFIX + "overflow/local.txt"
    bundle_io.write_sheet(workbook, sheet, ["id", "can_edit"], [{"id": token, "can_edit": token}])
    bundle_io.write_sheet(
        workbook, "TagGroups", ["name", "mode"], [{"name": "Portable", "mode": "multi"}]
    )
    output = io.BytesIO()
    workbook.save(output)
    raw = bundle_io.pack(
        {"format_version": "1"}, output.getvalue(), {"overflow/local.txt": b"\xff\xfe"}
    )
    source = raw
    if from_path:
        source = tmp_path / "legacy-local.zip"
        source.write_bytes(raw)
    with parse_bundle(source) as bundle:
        assert bundle.rows(sheet)[0]["id"] == token
        result = await applier.apply_selected(
            db, bundle, actor, sheets={sheet, "TagGroups"}, dry_run=dry_run
        )
        _assert_local_sections(result, bundle.sheets, {sheet})
    portable = next(section for section in result.sections if section.sheet == "TagGroups")
    assert (portable.created, portable.updated, portable.conflict, portable.failed) == (1, 0, 0, 0)
    stored = await db.scalar(select(TagGroup).where(TagGroup.name == "Portable"))
    assert (stored is None) is dry_run


@pytest.mark.parametrize("from_path", [False, True], ids=["bytes", "path"])
@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "preview"])
async def test_unknown_setting_overflow_does_not_block_portable_settings(
    db, tmp_path, from_path, dry_run
):
    from app.models.app_settings import AppSettings

    actor = await create_user(db)
    workbook = Workbook(write_only=True)
    token = bundle_io.OVERFLOW_PREFIX + "overflow/unknown-setting.txt"
    bundle_io.write_sheet(
        workbook,
        "Settings",
        ["key", "value"],
        [
            {"key": "future_local_settings", "value": token},
            {"key": "general_settings", "value": '{"currency":"USD"}'},
        ],
    )
    output = io.BytesIO()
    workbook.save(output)
    raw = bundle_io.pack(
        {"format_version": "1"}, output.getvalue(), {"overflow/unknown-setting.txt": b"\xff\xfe"}
    )
    source = raw
    if from_path:
        source = tmp_path / "unknown-setting.zip"
        source.write_bytes(raw)
    with parse_bundle(source) as bundle:
        assert bundle.rows("Settings")[0]["value"] == token
        result = await applier.apply_selected(
            db, bundle, actor, sheets={"Settings"}, dry_run=dry_run
        )
    settings_result = next(section for section in result.sections if section.sheet == "Settings")
    assert settings_result.skip_reasons == {"instance_local": 1}
    assert settings_result.updated == 1
    assert settings_result.failed == 0
    assert settings_result.conflict == 0
    settings = await db.get(AppSettings, "default")
    assert (settings is None) is dry_run
    if settings is not None:
        assert settings.general_settings["currency"] == "USD"


@pytest.mark.parametrize("from_path", [False, True], ids=["bytes", "path"])
@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "preview"])
@pytest.mark.parametrize("first_value", ['{"currency":"USD"}', "[]"], ids=["valid", "rejected"])
async def test_duplicate_setting_overflow_preserves_first_row(
    db, tmp_path, from_path, dry_run, first_value
):
    from app.models.app_settings import AppSettings

    actor = await create_user(db)
    workbook = Workbook(write_only=True)
    first_token = bundle_io.OVERFLOW_PREFIX + "overflow/first-settings.txt"
    duplicate_token = bundle_io.OVERFLOW_PREFIX + "overflow/duplicate-settings.txt"
    bundle_io.write_sheet(
        workbook,
        "Settings",
        ["key", "value"],
        [
            {"key": "general_settings", "value": first_token},
            {"key": "general_settings", "value": duplicate_token},
        ],
    )
    output = io.BytesIO()
    workbook.save(output)
    raw = bundle_io.pack(
        {"format_version": "1"},
        output.getvalue(),
        {
            "overflow/first-settings.txt": first_value.encode("utf-8"),
            "overflow/duplicate-settings.txt": b"\xff\xfe",
        },
    )
    source = raw
    if from_path:
        source = tmp_path / "duplicate-setting.zip"
        source.write_bytes(raw)
    with parse_bundle(source) as bundle:
        assert bundle.rows("Settings")[0]["value"] == first_value
        assert bundle.rows("Settings")[1]["value"] == duplicate_token
        result = await applier.apply_selected(
            db, bundle, actor, sheets={"Settings"}, dry_run=dry_run
        )
    settings_result = next(section for section in result.sections if section.sheet == "Settings")
    assert settings_result.skip_reasons == {"duplicate_in_bundle": 1}
    rejected = first_value == "[]"
    assert settings_result.updated == (0 if rejected else 1)
    assert (settings_result.failed, settings_result.conflict) == (0, int(rejected))
    assert settings_result.errors == (
        ["Settings general_settings: invalid value"] if rejected else []
    )
    settings = await db.get(AppSettings, "default")
    assert (settings is None) is dry_run
    if settings is not None:
        assert settings.general_settings.get("currency") == (None if rejected else "USD")


@pytest.mark.parametrize("sheet", ["SavedReports", "Bookmarks"])
@pytest.mark.parametrize("identifier", [None, "invalid-item-id"], ids=["missing-id", "invalid-id"])
@pytest.mark.parametrize("from_path", [False, True], ids=["bytes", "path"])
@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "preview"])
async def test_invalid_content_id_overflow_keeps_diagnostics_and_valid_sibling(
    db, tmp_path, sheet, identifier, from_path, dry_run
):
    actor = await create_user(db)
    workbook = Workbook(write_only=True)
    token = bundle_io.OVERFLOW_PREFIX + "overflow/invalid-content.txt"
    bundle_io.write_sheet(
        workbook,
        sheet,
        ["id", "visibility", "config"],
        [{"id": identifier, "visibility": "shared", "config": token}],
    )
    bundle_io.write_sheet(
        workbook, "TagGroups", ["name", "mode"], [{"name": "Valid sibling", "mode": "multi"}]
    )
    output = io.BytesIO()
    workbook.save(output)
    raw = bundle_io.pack(
        {"format_version": "1"}, output.getvalue(), {"overflow/invalid-content.txt": b"\xff\xfe"}
    )
    source = raw
    if from_path:
        source = tmp_path / "invalid-content.zip"
        source.write_bytes(raw)
    with parse_bundle(source) as bundle:
        assert bundle.rows(sheet)[0]["config"] == token
        result = await applier.apply_selected(
            db, bundle, actor, sheets={sheet, "TagGroups"}, dry_run=dry_run
        )
    invalid = next(section for section in result.sections if section.sheet == sheet)
    assert (invalid.created, invalid.updated, invalid.conflict, invalid.failed) == (0, 0, 1, 0)
    assert invalid.errors == [f"{sheet}: invalid item id — row skipped"]
    sibling = next(section for section in result.sections if section.sheet == "TagGroups")
    assert (sibling.created, sibling.updated, sibling.conflict, sibling.failed) == (1, 0, 0, 0)
    stored = await db.scalar(select(TagGroup).where(TagGroup.name == "Valid sibling"))
    assert (stored is None) is dry_run


@pytest.mark.parametrize("outcome_kind", ["conflict", "failed", "updated", "identical", "local"])
def test_general_settings_row_counts_one_outcome_and_preserves_prior_results(outcome_kind):
    target = applier.SectionResult(
        "Settings",
        created=2,
        updated=3,
        skipped=4,
        conflict=5,
        failed=6,
        errors=["Previous row"],
        skip_reasons={"already_present": 4},
    )
    outcome = applier.SectionResult("Settings", errors=["Current row"])
    if outcome_kind == "conflict":
        outcome.conflict = 2
        outcome.failed = 3
        outcome.updated = 4
    elif outcome_kind == "failed":
        outcome.failed = 3
        outcome.updated = 4
    elif outcome_kind == "updated":
        outcome.updated = 4
    else:
        outcome.skip("identical" if outcome_kind == "identical" else "instance_local")
    applier._count_general_settings_row(target, outcome)
    assert (target.created, target.updated, target.skipped, target.conflict, target.failed) == (
        2,
        3 + int(outcome_kind == "updated"),
        4 + int(outcome_kind in {"identical", "local"}),
        5 + int(outcome_kind == "conflict"),
        6 + int(outcome_kind == "failed"),
    )
    assert target.errors == ["Previous row", "Current row"]
    expected_reasons = {"already_present": 4}
    if outcome_kind in {"identical", "local"}:
        expected_reasons["identical" if outcome_kind == "identical" else "instance_local"] = 1
    assert target.skip_reasons == expected_reasons


def test_general_settings_replaces_timeline_and_accumulates_updates():
    from app.models.app_settings import AppSettings

    settings = AppSettings(
        general_settings={
            "currency": "EUR",
            "pml.timeline": {"actual_end_key": "oldEnd", "old_key": "obsolete"},
            "sso": {"enabled": True, "client_id": "destination-client"},
        }
    )
    result = applier.SectionResult("Settings", updated=3)
    incoming = {"currency": "USD", "pml.timeline": {"actual_end_key": "actualEnd"}}
    applier._apply_general_setting(settings, incoming, result, set())
    assert settings.general_settings == {
        "currency": "USD",
        "pml.timeline": {"actual_end_key": "actualEnd"},
        "sso": {"enabled": True, "client_id": "destination-client"},
    }
    assert (result.updated, result.skipped, result.conflict) == (4, 0, 0)
    applier._apply_general_setting(settings, {"currency": "GBP"}, result, set())
    assert settings.general_settings == {
        "currency": "GBP",
        "pml.timeline": {"actual_end_key": "actualEnd"},
        "sso": {"enabled": True, "client_id": "destination-client"},
    }
    assert (result.updated, result.skipped, result.conflict) == (5, 0, 0)


def test_workspace_general_settings_decodes_json_and_excludes_connections():
    source = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            "Settings": [
                {
                    "key": "general_settings",
                    "value": (
                        '{"currency":"USD","sso":{"enabled":true},'
                        '"ai":{"enabledTypes":["Application"]}}'
                    ),
                }
            ]
        },
    )
    assert applier._workspace_general_settings(source) == {
        "currency": "USD",
        "ai": {"enabledTypes": ["Application"]},
    }


def test_legacy_timeline_normalization_keeps_nested_source_settings_unchanged():
    original = {"pml.timeline": {"actual_end_key": "ActualEnd"}, "currency": "EUR"}
    source = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            "Settings": [
                {
                    "key": "general_settings",
                    "value": original,
                }
            ]
        },
    )
    normalized = applier._normalize_legacy_initiative_dates(source, {"Settings"})
    assert normalized.rows("Settings")[0]["value"] == {
        "pml.timeline": {"actual_end_key": "actualEnd"},
        "currency": "EUR",
    }
    assert source.rows("Settings")[0]["value"] == {
        "pml.timeline": {"actual_end_key": "ActualEnd"},
        "currency": "EUR",
    }


async def test_duplicate_general_settings_keeps_later_portable_row(db):
    from app.models.app_settings import AppSettings

    source = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            "Settings": [
                {"key": "general_settings", "value": {"currency": "USD"}},
                {"key": "general_settings", "value": {"currency": "GBP"}},
                {"key": "custom_logo_mime", "value": None},
            ]
        },
    )
    result = applier.SectionResult("Settings")
    await applier._apply_settings(db, source, result, False)
    assert (await db.get(AppSettings, "default")).general_settings == {"currency": "USD"}
    assert (result.updated, result.skipped, result.conflict, result.failed) == (1, 2, 0, 0)
    assert result.skip_reasons == {"duplicate_in_bundle": 1, "identical": 1}
    assert result.errors == []


async def test_invalid_general_settings_preserves_previous_conflict_count(db):
    source = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            "Settings": [
                {"key": "general_settings", "value": []},
            ]
        },
    )
    result = applier.SectionResult("Settings", conflict=2, errors=["Earlier setting conflict"])
    await applier._apply_settings(db, source, result, False)
    assert (result.updated, result.skipped, result.conflict, result.failed) == (0, 0, 3, 0)
    assert result.errors == ["Earlier setting conflict", "Settings general_settings: invalid value"]


def test_native_sync_authority_is_excluded_from_workspace_columns():
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    section = next(s for s in ENTITY_SECTIONS if s.sheet == "Diagrams")
    assert "archimate_sync_enabled" not in section.value_columns()
    assert not any(s.model.__tablename__ == "archimate_sync_submissions" for s in ENTITY_SECTIONS)


def test_automations_tables_are_instance_local():
    from app.models.base import Base
    from app.services.workspace_io.schema import CONFIG_SECTIONS
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    local = {
        "automations_runs",
        "automations_holds",
        "automations_notify_queue",
        "automations_notify_state",
        "automations_survey_reminders",
    }
    assert local <= set(Base.metadata.tables)
    assert not local & {s.model.__tablename__ for s in ENTITY_SECTIONS}
    assert not local & {s.model.__tablename__ for s in CONFIG_SECTIONS}
    assert [s.sheet for s in ENTITY_SECTIONS if s.model.__tablename__ == "automations_rules"] == [
        "AutomationRules"
    ]


async def test_incoming_sync_authority_is_ignored_and_existing_flag_stays_local(db):
    from app.models.diagram import Diagram

    actor = await create_user(db)
    existing = await create_diagram(db, user_id=actor.id)
    existing.archimate_sync_enabled = True
    incoming_id = uuid.uuid4()
    source = bundle_io.WorkspaceBundle(
        manifest={},
        assets={},
        sheets={
            "Diagrams": [
                {
                    "id": str(existing.id),
                    "name": "existing",
                    "kind": "drawio",
                    "archimate_sync_enabled": False,
                },
                {
                    "id": str(incoming_id),
                    "name": "incoming",
                    "kind": "drawio",
                    "archimate_sync_enabled": True,
                },
            ]
        },
    )
    result = await applier.apply_selected(db, source, actor, sheets={"Diagrams"}, dry_run=False)
    assert result.total_failed == 0, result.as_dict()
    await db.refresh(existing)
    assert existing.archimate_sync_enabled is True
    imported = await db.get(Diagram, incoming_id)
    assert imported is not None
    assert imported.archimate_sync_enabled is False


def native_bundle(identifier, *, viewpoint="transfer", xml=None):
    xml = xml or (
        Path(__file__).resolve().parents[3]
        / "frontend/src/features/archimate/exchange/fixtures/multiview.xml"
    ).read_text(encoding="utf-8")
    return bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            "Diagrams": [
                {
                    "id": str(identifier),
                    "name": "Imported native",
                    "kind": "archimate",
                    "viewpoint_key": viewpoint,
                    "data__xml__asset": "native.xml",
                    "data__meta": json.dumps({"card_refs": [str(uuid.uuid4())]}),
                    "archimate_sync_enabled": True,
                }
            ]
        },
        assets={"native.xml": xml.encode()},
    )


async def provision_native_transfer(db):
    from app.models.archimate_viewpoint import ArchimateViewpoint, ArchimateViewpointObject
    from app.models.enterprise_object import EnterpriseObject

    db.add(ArchimateViewpoint(key="transfer", name="Transfer viewpoint", layer="business"))
    for key in ("BusinessActor", "BusinessProcess"):
        db.add(EnterpriseObject(key=key, name=key, is_standard=True, layer="business"))
    await db.flush()
    for key in ("BusinessActor", "BusinessProcess"):
        db.add(ArchimateViewpointObject(viewpoint_key="transfer", enterprise_object_key=key))
    await db.flush()


@pytest.mark.parametrize(
    "missing", ["viewpoint", "hidden_viewpoint", "object", "hidden_object", "membership"]
)
async def test_native_transfer_rejects_unprovisioned_configuration_before_writes(db, missing):
    from app.models.archimate_viewpoint import ArchimateViewpoint, ArchimateViewpointObject
    from app.models.diagram import Diagram
    from app.models.enterprise_object import EnterpriseObject

    actor = await create_user(db)
    if missing != "viewpoint":
        await provision_native_transfer(db)
        if missing == "hidden_viewpoint":
            (await db.scalar(select(ArchimateViewpoint))).is_hidden = True
        elif missing in {"object", "hidden_object"}:
            obj = await db.scalar(
                select(EnterpriseObject).where(EnterpriseObject.key == "BusinessActor")
            )
            if missing == "object":
                membership = await db.scalar(
                    select(ArchimateViewpointObject).where(
                        ArchimateViewpointObject.enterprise_object_key == obj.key
                    )
                )
                await db.delete(membership)
                await db.flush()
                await db.delete(obj)
            else:
                obj.is_hidden = True
        else:
            await db.delete(await db.scalar(select(ArchimateViewpointObject)))
        await db.flush()
    identifier = uuid.uuid4()
    source = native_bundle(identifier)
    preview = await diff_bundle(db, source, actor)
    assert preview.total_failed == 1
    errors = str(preview.as_dict())
    assert ("transfer" if "viewpoint" in missing else "Business") in errors
    with pytest.raises(ValueError, match="configuration"):
        await apply_bundle(db, source, actor)
    assert await db.get(Diagram, identifier) is None


@pytest.mark.parametrize("change", ["contents", "removed", "newly_present", "missing_preview"])
async def test_native_import_rejects_stale_destination(db, change):
    from app.models.diagram import Diagram

    actor = await create_user(db)
    await provision_native_transfer(db)
    existing = None if change == "newly_present" else await create_diagram(db, user_id=actor.id)
    identifier = existing.id if existing else uuid.uuid4()
    source = native_bundle(identifier)
    if existing is not None:
        existing.kind = "archimate"
        existing.archimate_version = "3.2"
        existing.data = {"xml": source.assets["native.xml"].decode()}
        await db.flush()
    preview = await diff_bundle(db, source, actor)
    assert preview.total_failed == 0
    if change == "contents":
        existing.name = "Changed after preview"
    elif change == "removed":
        await db.delete(existing)
    elif change == "newly_present":
        db.add(Diagram(id=identifier, name="Concurrent destination", kind="drawio"))
    await db.flush()
    with pytest.raises(ValueError, match="preview"):
        await apply_bundle(
            db,
            source,
            actor,
            native_revisions=None if change == "missing_preview" else preview.native_revisions,
        )
    if change == "contents":
        assert (await db.get(Diagram, identifier)).name == "Changed after preview"


async def test_native_import_preserves_local_authority_and_links(db):
    from app.models.diagram import Diagram, diagram_cards
    from app.models.enterprise_object import EnterpriseObjectCardMapping

    actor = await create_user(db)
    await create_card_type(db)
    card = await create_card(db)
    existing = await create_diagram(db, user_id=actor.id, card_ids=(card.id,))
    existing.archimate_sync_enabled = True
    await provision_native_transfer(db)
    mapping = EnterpriseObjectCardMapping(
        enterprise_object_key="BusinessActor", card_type_key="Application", is_ldv_default=True
    )
    db.add(mapping)
    await db.flush()
    source = native_bundle(existing.id)
    existing.kind = "archimate"
    existing.archimate_version = "3.2"
    existing.data = {"xml": source.assets["native.xml"].decode()}
    await db.flush()
    preview = await diff_bundle(db, source, actor)
    assert preview.total_failed == 0
    result = await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
    assert result.total_failed == 0
    await db.refresh(existing)
    assert existing.kind == "archimate"
    assert existing.archimate_sync_enabled is True
    assert existing.data["card_refs"] == []
    await db.refresh(mapping)
    assert mapping.is_ldv_default is True
    assert list(
        await db.scalars(
            select(diagram_cards.c.card_id).where(diagram_cards.c.diagram_id == existing.id)
        )
    ) == [card.id]
    identifier = uuid.uuid4()
    source = native_bundle(identifier)
    preview = await diff_bundle(db, source, actor)
    await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
    assert (await db.get(Diagram, identifier)).archimate_sync_enabled is False


@pytest.mark.parametrize("mapped", [True, False])
def test_native_xml_rewrites_reserved_links_and_keeps_occurrences(mapped):
    from xml.etree.ElementTree import SubElement, tostring

    from app.services.archimate.exchange_properties import CARD_ID_DEFINITION, replace_properties
    from app.services.archimate.sync_exchange import SyncLink, parse_sync_snapshot, with_sync_link
    from app.services.workspace_io.remap import IdMap, RemapContext, rewrite_diagram_row

    source = native_bundle(uuid.uuid4())
    snapshot = parse_sync_snapshot(source.assets["native.xml"].decode())
    ns = "{http://www.opengroup.org/xsd/archimate/3.0/}"
    style = SubElement(snapshot.nodes["id-multi-n1"].xml, f"{ns}style")
    SubElement(style, f"{ns}lineColor", r="12", g="34", b="56")
    card, relation, dest_card, dest_relation = (uuid.uuid4() for _ in range(4))
    replace_properties(snapshot.elements["id-multi-actor"].xml, {CARD_ID_DEFINITION: str(card)})
    xml = with_sync_link(snapshot, "id-multi-r1", SyncLink("inventory", relation, "assigns"))
    row = {"kind": "archimate", "data": {"xml": xml, "card_refs": [str(card)]}}
    ids = IdMap(
        cards={str(card): str(dest_card)} if mapped else {},
        relations={str(relation): str(dest_relation)} if mapped else {},
    )
    rewrite_diagram_row(row, RemapContext(ids=ids))
    result = parse_sync_snapshot(row["data"]["xml"])
    assert result.card_ids == ({dest_card} if mapped else set())
    assert result.inventory_relation_ids == ({dest_relation} if mapped else set())
    assert result.elements["id-multi-actor"].card_reference == (str(dest_card) if mapped else None)
    assert row["data"]["card_refs"] == ([str(dest_card)] if mapped else [])
    assert set(result.nodes) == set(snapshot.nodes)
    assert set(result.views) == set(snapshot.views)
    assert result.nodes["id-multi-n1"].xml.attrib == snapshot.nodes["id-multi-n1"].xml.attrib
    assert tostring(result.nodes["id-multi-n1"].xml) == tostring(snapshot.nodes["id-multi-n1"].xml)
    if not mapped:
        assert result.relationships["id-multi-r1"].sync_link is None


@pytest.fixture
async def independent_workspace(test_engine):
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.schema import CreateSchema, DropSchema

    from app.models.base import Base

    schema = f"s7_destination_{uuid.uuid4().hex}"
    async with test_engine.connect() as connection:
        await connection.execute(CreateSchema(schema))
        await connection.commit()
        scoped = await connection.execution_options(schema_translate_map={None: schema})
        try:
            await scoped.run_sync(Base.metadata.create_all)
            await scoped.commit()
            async with AsyncSession(bind=scoped, expire_on_commit=False) as destination:
                yield destination
                await destination.rollback()
        finally:
            await scoped.rollback()
            await scoped.execute(DropSchema(schema, cascade=True))
            await scoped.commit()


@pytest.mark.parametrize("omit_relation", [False, True])
async def test_native_transfer_reassigns_inventory_ids_in_second_workspace(
    db, independent_workspace, omit_relation
):
    from starlette.requests import Request

    from app.api.v1.diagrams import get_diagram
    from app.models.archimate_sync_submission import ArchimateSyncSubmission
    from app.models.archimate_viewpoint import ArchimateViewpoint
    from app.models.card import Card
    from app.models.diagram import Diagram
    from app.models.relation import Relation
    from app.services.archimate.exchange_properties import CARD_ID_DEFINITION, replace_properties
    from app.services.archimate.sync_exchange import SyncLink, parse_sync_snapshot, with_sync_link
    from tests.conftest import auth_headers, create_relation, create_relation_type, create_role

    actor = await create_user(db)
    await create_card_type(db)
    await create_relation_type(
        db, key="assigns", source_type_key="Application", target_type_key="Application"
    )
    first = await create_card(db, name="First")
    second = await create_card(db, name="Second")
    relation = await create_relation(
        db, type_key="assigns", source_id=first.id, target_id=second.id
    )
    await provision_native_transfer(db)
    source = native_bundle(uuid.uuid4())
    snapshot = parse_sync_snapshot(source.assets["native.xml"].decode())
    for key, card in zip(("id-multi-actor", "id-multi-process"), (first, second), strict=True):
        replace_properties(snapshot.elements[key].xml, {CARD_ID_DEFINITION: str(card.id)})
    xml = with_sync_link(snapshot, "id-multi-r1", SyncLink("inventory", relation.id, "assigns"))
    diagram = await create_diagram(
        db, user_id=actor.id, data={"xml": xml}, card_ids=(first.id, second.id)
    )
    diagram.kind = "archimate"
    diagram.archimate_version = "3.2"
    diagram.viewpoint_key = "transfer"
    diagram.archimate_sync_enabled = True
    await db.flush()
    original_cards = {first.id, second.id}
    original_relation = relation.id
    identifier = diagram.id
    receipt = ArchimateSyncSubmission(
        actor_id=actor.id,
        effective_actor_id=actor.id,
        effective_role_key="admin",
        diagram_id=diagram.id,
        submission_uuid=uuid.uuid4(),
        request_fingerprint="a" * 64,
        result_digest="b" * 64,
        operation_results=[],
    )
    db.add(receipt)
    await db.flush()
    archive = parse_bundle(await build_bundle(db))
    destination = independent_workspace
    await create_role(destination, key="admin", permissions={"*": True})
    destination_actor = await create_user(destination, email=actor.email)
    rejected = await diff_bundle(destination, archive, destination_actor)
    assert rejected.total_failed == 1
    assert "transfer" in str(rejected.as_dict())
    assert list(await destination.scalars(select(Card))) == []
    await provision_native_transfer(destination)
    await create_card_type(destination)
    matched = await create_card(destination, name="First")
    assert destination_actor.id != actor.id
    source_registry = await db.scalar(select(ArchimateViewpoint))
    target_registry = await destination.scalar(select(ArchimateViewpoint))
    assert source_registry.id != target_registry.id
    if omit_relation:
        archive.sheets.pop("Relations")
    preview = await diff_bundle(destination, archive, destination_actor)
    result = await apply_bundle(
        destination, archive, destination_actor, native_revisions=preview.native_revisions
    )
    assert result.total_failed == 0, result.as_dict()
    imported = await destination.get(Diagram, identifier)
    snapshot = parse_sync_snapshot(imported.data["xml"])
    target_cards = {card.name: card.id for card in await destination.scalars(select(Card))}
    assert target_cards["First"] == matched.id
    assert snapshot.elements["id-multi-actor"].card_id == target_cards["First"]
    assert snapshot.elements["id-multi-process"].card_id == target_cards["Second"]
    assert snapshot.card_ids == set(target_cards.values())
    assert not snapshot.card_ids.intersection(original_cards)
    target_relations = list(await destination.scalars(select(Relation)))
    assert snapshot.inventory_relation_ids == {row.id for row in target_relations}
    assert len(target_relations) == (0 if omit_relation else 1)
    if not omit_relation:
        assert (target_relations[0].source_id, target_relations[0].target_id) == (
            target_cards["First"],
            target_cards["Second"],
        )
    assert original_relation not in snapshot.inventory_relation_ids
    assert list(await destination.scalars(select(ArchimateSyncSubmission))) == []
    assert await db.get(ArchimateSyncSubmission, receipt.id) is receipt
    assert imported.archimate_sync_enabled is False
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": f"/api/v1/diagrams/{identifier}",
            "headers": [
                (key.lower().encode(), value.encode())
                for key, value in auth_headers(destination_actor).items()
            ],
        }
    )
    detail = await get_diagram(
        request=request, diagram_id=str(identifier), db=destination, user=destination_actor
    )
    assert detail["native_access"] == "full"
    assert "xml" in detail["data"]
    assert await db.get(Card, first.id) is first


async def test_native_transfer_does_not_replace_a_restricted_destination(db):
    from fastapi import HTTPException

    from app.services.archimate.exchange_properties import CARD_ID_DEFINITION, replace_properties
    from app.services.archimate.sync_exchange import parse_sync_snapshot
    from tests.conftest import create_role

    await create_role(
        db, key="importer", label="Importer", permissions={"admin.import_workspace": True}
    )
    actor = await create_user(db, role="importer")
    card_type = await create_card_type(db)
    card_type.role_permissions = {"importer": {"inventory.view": False}}
    card = await create_card(db)
    await provision_native_transfer(db)
    source = native_bundle(uuid.uuid4())
    snapshot = parse_sync_snapshot(source.assets["native.xml"].decode())
    replace_properties(snapshot.elements["id-multi-actor"].xml, {CARD_ID_DEFINITION: str(card.id)})
    diagram = await create_diagram(db, user_id=actor.id, data={"xml": snapshot.to_xml()})
    diagram.kind = "archimate"
    diagram.archimate_version = "3.2"
    diagram.viewpoint_key = "transfer"
    diagram.archimate_sync_enabled = True
    await db.flush()
    source = native_bundle(diagram.id)
    before = diagram.data.copy()
    with pytest.raises(HTTPException) as exc:
        await diff_bundle(db, source, actor)
    assert (exc.value.status_code, exc.value.detail) == (404, "Diagram not found")
    assert diagram.data == before
    assert diagram.archimate_sync_enabled is True


def test_content_pack_sheet_set_keeps_native_diagrams_out():
    from app.services.extensions.content_pack import CONTENT_ALLOWED_SHEETS

    assert "Diagrams" not in CONTENT_ALLOWED_SHEETS
