"""Personal choices and recipient grants stay on their original instance."""

import io
import uuid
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
