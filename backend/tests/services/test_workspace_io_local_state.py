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
