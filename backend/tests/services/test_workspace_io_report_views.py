"""Workspace copies carry content; owners retain instance-local access decisions."""

import copy
import io
import json
import uuid
from unittest.mock import AsyncMock

import pytest
from openpyxl import Workbook
from sqlalchemy import event, select

from app.models.bookmark import bookmark_shares
from app.models.saved_report import saved_report_shares
from app.models.user import User
from app.services.workspace_io import applier, entities, remap, schema
from app.services.workspace_io import bundle as bundle_io
from app.services.workspace_io.entities import apply_entity_section, export_entity_section
from app.services.workspace_io.exporter import build_bundle
from app.services.workspace_io.sections import ENTITY_SECTIONS
from tests.conftest import create_role, create_user


@pytest.fixture(params=["SavedReports", "Bookmarks"])
def section(request):
    return next(s for s in ENTITY_SECTIONS if s.sheet == request.param)


def _owner_column(section):
    return section.user_fk_columns[0]


def _row(section, owner, **changes):
    row = {"id": str(uuid.uuid4()), "name": "Portable content", "visibility": "shared"}
    row[f"{_owner_column(section)}__email"] = owner.email
    if section.sheet == "SavedReports":
        row.update(description="Description", report_type="matrix", config={}, thumbnail=None)
    else:
        row.update(
            card_type=None,
            filters={},
            columns=["name"],
            column_state=None,
            column_filter_model=None,
            sort={},
            query=None,
            is_default=True,
            odata_enabled=True,
            created_via="system",
            updated_via="system",
        )
    row.update(changes)
    return row


def _bundle(section, rows):
    return bundle_io.WorkspaceBundle(
        manifest={"format_version": schema.FORMAT_VERSION}, sheets={section.sheet: rows}
    )


def _object(section, row, owner):
    values = {key: copy.deepcopy(value) for key, value in row.items() if "__" not in key}
    values.pop("workspace_content", None)
    values["id"] = uuid.UUID(values["id"])
    values[_owner_column(section)] = owner.id
    return section.model(**values)


async def _apply(db, section, rows, user, dry_run):
    result = await applier.apply_selected(
        db, _bundle(section, rows), user, sheets={section.sheet}, dry_run=dry_run
    )
    return next(s for s in result.sections if s.sheet == section.sheet)


async def _stored(db, section, identifier):
    return await db.scalar(
        select(section.model)
        .where(section.model.id == uuid.UUID(identifier))
        .execution_options(populate_existing=True)
    )


@pytest.mark.parametrize("visibility", ["public", "shared"])
async def test_export_selects_only_eligible_content_before_serialization(db, section, visibility):
    await create_role(db)
    owner = await create_user(db)
    private = _row(section, owner, visibility="private", name="Private must not leave")
    eligible = _row(section, owner, visibility=visibility)
    db.add_all([_object(section, private, owner), _object(section, eligible, owner)])
    await db.flush()
    statements = []

    def capture(state):
        if state.is_select and section.model in state.all_mappers[0].class_.__mro__:
            statements.append(state.statement)

    event.listen(db.sync_session, "do_orm_execute", capture)
    try:
        _, rows = await export_entity_section(db, section, {}, {owner.id: owner.email}, {})
    finally:
        event.remove(db.sync_session, "do_orm_execute", capture)
    assert len(rows) == 1
    assert rows[0]["id"] == eligible["id"]
    assert rows[0]["workspace_content"] is True
    assert rows[0]["visibility"] == "private"
    if section.sheet == "Bookmarks":
        assert rows[0]["is_default"] is False
        assert rows[0]["odata_enabled"] is False
    assert any("visibility" in str(stmt.whereclause) for stmt in statements)


async def test_export_manifest_and_overflow_assets_exclude_private_content(db, section):
    await create_role(db)
    owner = await create_user(db)
    private = _row(section, owner, visibility="private")
    field = "thumbnail" if section.sheet == "SavedReports" else "query"
    private[field] = "PRIVATE_CONTENT_" * 4000 if field == "thumbnail" else {"secret": "p" * 40000}
    db.add_all([_object(section, private, owner), _object(section, _row(section, owner), owner)])
    await db.flush()
    with bundle_io.parse_bundle(await build_bundle(db)) as bundle:
        assert len(bundle.rows(section.sheet)) == 1
        assert bundle.manifest["sections"][section.sheet] == 1
        assert not any(key.startswith("overflow/") for key in bundle.assets.keys())


@pytest.mark.parametrize(
    "visibility,marked,dry_run",
    [
        ("public", False, False),
        ("shared", False, True),
        ("private", True, False),
        ("private", True, True),
    ],
)
async def test_new_copy_is_private(db, section, dry_run, visibility, marked):
    await create_role(db)
    owner = await create_user(db)
    row = _row(section, owner, visibility=visibility)
    if marked:
        row["workspace_content"] = True
    result = await _apply(db, section, [row], owner, dry_run)
    assert (result.created, result.conflict, result.failed) == (1, 0, 0)
    stored = await _stored(db, section, row["id"])
    if dry_run:
        assert stored is None
        return
    assert stored.visibility == "private"
    assert getattr(stored, _owner_column(section)) == owner.id
    table = saved_report_shares if section.sheet == "SavedReports" else bookmark_shares
    assert (await db.execute(select(table))).all() == []
    if section.sheet == "Bookmarks":
        assert (stored.is_default, stored.odata_enabled) == (False, False)


@pytest.mark.parametrize(
    "local_state,dry_run",
    [
        ("private", False),
        ("public", True),
        ("shared", False),
        ("wrong_owner", True),
        ("edited", False),
    ],
)
async def test_existing_access_is_local(db, section, dry_run, local_state):
    await create_role(db)
    owner, peer = await create_user(db), await create_user(db)
    row = _row(section, owner)
    local = dict(
        row, visibility=local_state if local_state in {"private", "public", "shared"} else "shared"
    )
    if local_state == "edited":
        local["name"] = "Production title"
    obj = _object(section, local, peer if local_state == "wrong_owner" else owner)
    db.add(obj)
    await db.flush()
    table = saved_report_shares if section.sheet == "SavedReports" else bookmark_shares
    grant = {
        "saved_report_id" if section.sheet == "SavedReports" else "bookmark_id": obj.id,
        "user_id": peer.id,
    }
    if section.sheet == "Bookmarks":
        grant["can_edit"] = True
    await db.execute(table.insert().values(**grant))
    before = {c.name: copy.deepcopy(getattr(obj, c.name)) for c in obj.__table__.columns}
    result = await _apply(db, section, [dict(row, visibility="public")], owner, dry_run)
    assert (result.skipped, result.updated, result.conflict, result.failed) == (1, 0, 0, 0)
    assert result.errors == []
    stored = await _stored(db, section, row["id"])
    assert {c: getattr(stored, c) for c in before} == before
    assert [dict(r._mapping) for r in (await db.execute(select(table))).all()] == [grant]


@pytest.mark.parametrize(
    "edit",
    [
        None,
        "name",
        "description",
        "columns",
        "query",
        "private",
        "owner",
        "missing",
        "boolean_number",
    ],
)
async def test_stale_references_heal_only_equal_portable_content(db, section, edit):
    await create_role(db)
    owner, peer = await create_user(db), await create_user(db)
    old, new = str(uuid.uuid4()), str(uuid.uuid4())
    row = _row(section, owner)
    field = "config" if section.sheet == "SavedReports" else "filters"
    row[field] = {"custom_reference": old}
    local = copy.deepcopy(row)
    if edit == "name":
        local["name"] = "Locally edited"
    elif edit == "description":
        local["description" if section.sheet == "SavedReports" else "sort"] = (
            "Edited" if section.sheet == "SavedReports" else {"name": "desc"}
        )
    elif edit == "columns":
        local["report_type" if section.sheet == "SavedReports" else "columns"] = (
            "table" if section.sheet == "SavedReports" else ["description"]
        )
    elif edit == "private":
        local["visibility"] = "private"
    elif edit == "query":
        local["thumbnail" if section.sheet == "SavedReports" else "query"] = (
            "Production thumbnail" if section.sheet == "SavedReports" else {"start": "Provider"}
        )
    elif edit == "boolean_number":
        row[field]["enabled"] = True
        local[field]["enabled"] = 1
    obj = _object(section, local, peer if edit == "owner" else owner)
    db.add(obj)
    await db.flush()
    if edit == "missing":
        row.pop("name")
    context = remap.RemapContext()
    context.ids.record(remap.CARDS, old, new)
    sr = applier.SectionResult(sheet=section.sheet)
    await apply_entity_section(
        db,
        section,
        _bundle(section, [row]),
        sr,
        None,
        {owner.email.lower(): owner.id},
        context,
        actor=owner,
    )
    stored = await _stored(db, section, row["id"])
    expected = copy.deepcopy(local[field])
    expected["custom_reference"] = new if edit is None else old
    assert getattr(stored, field) == expected
    assert sr.references.get("healed", 0) == (1 if edit is None else 0)
    assert sr.conflict == 0


@pytest.mark.parametrize("dry_run", [True, False], ids=["preview", "apply"])
@pytest.mark.parametrize("private_first", [True, False])
async def test_duplicate_ids_conflict_before_visibility_filter(db, section, dry_run, private_first):
    await create_role(db)
    owner = await create_user(db)
    public = _row(section, owner)
    private = dict(public, visibility="private")
    good = _row(section, owner, name="Unrelated valid item")
    pair = [private, public] if private_first else [public, private]
    result = await _apply(db, section, [*pair, good], owner, dry_run)
    assert (result.conflict, result.created, result.skipped, result.failed) == (2, 1, 0, 0)
    assert await _stored(db, section, public["id"]) is None
    assert (await _stored(db, section, good["id"]) is None) is dry_run


async def test_malformed_content_id_keeps_valid_sibling(db, section):
    await create_role(db)
    owner = await create_user(db)
    invalid = _row(section, owner, id="not-a-uuid")
    good = _row(section, owner, name="Valid sibling")
    result = await _apply(db, section, [invalid, good], owner, False)
    assert (result.conflict, result.created, result.failed) == (1, 1, 0)
    stored = (await db.scalars(select(section.model))).all()
    assert [(str(row.id), row.name) for row in stored] == [(good["id"], "Valid sibling")]


@pytest.mark.parametrize(
    "marker,visibility",
    [
        (None, "public"),
        (False, "shared"),
        ("true", "private"),
        (1, "private"),
        (True, "public"),
        (True, "shared"),
        (True, None),
        (False, "private"),
    ],
)
async def test_invalid_markers_are_instance_local(db, section, marker, visibility):
    await create_role(db)
    owner = await create_user(db)
    row = _row(section, owner, workspace_content=marker, visibility=visibility)
    result = await _apply(db, section, [row], owner, False)
    assert (result.created, result.conflict, result.failed) == (0, 0, 0)
    assert result.skip_reasons == {"instance_local": 1}
    assert await _stored(db, section, row["id"]) is None


@pytest.mark.parametrize("visibility", [None, "unknown", "private"])
async def test_legacy_rows_require_explicit_eligible_visibility(db, section, visibility):
    await create_role(db)
    owner = await create_user(db)
    row = _row(section, owner, visibility=visibility)
    result = await _apply(db, section, [row], owner, False)
    assert result.skip_reasons == {"instance_local": 1}
    assert (result.created, result.failed, result.conflict) == (0, 0, 0)


@pytest.mark.parametrize("dry_run", [True, False], ids=["preview", "apply"])
@pytest.mark.parametrize("owner_case", ["missing", "ambiguous"])
async def test_new_items_require_unique_owner_without_selecting_users(
    db, section, dry_run, owner_case
):
    await create_role(db)
    actor = await create_user(db)
    row = _row(section, actor)
    row[f"{_owner_column(section)}__email"] = "Owner@example.com"
    if owner_case == "ambiguous":
        await create_user(db, email="Owner@example.com")
        await create_user(db, email="owner@example.com")
    before = set((await db.scalars(select(User.id))).all())
    good = _row(section, actor)
    result = await _apply(db, section, [row, good], actor, dry_run)
    assert (result.conflict, result.created, result.failed) == (1, 1, 0)
    assert set((await db.scalars(select(User.id))).all()) == before
    assert await _stored(db, section, row["id"]) is None


@pytest.mark.parametrize(
    "from_path,dry_run", [(False, True), (True, False)], ids=["bytes-preview", "path-apply"]
)
async def test_private_overflow_is_unread_beside_large_eligible_query(
    db, tmp_path, from_path, dry_run
):
    await create_role(db)
    owner = await create_user(db)
    report_section = next(s for s in ENTITY_SECTIONS if s.sheet == "SavedReports")
    view_section = next(s for s in ENTITY_SECTIONS if s.sheet == "Bookmarks")
    private = _row(
        report_section,
        owner,
        visibility="private",
        config=bundle_io.OVERFLOW_PREFIX + "overflow/private.txt",
    )
    query = {"start": "Application", "where": {"name": "x" * 40000}}
    good = _row(view_section, owner, query=query)
    assets = {"overflow/private.txt": b"\xff\xfe"}
    wb = Workbook(write_only=True)
    for section, row in [(report_section, private), (view_section, good)]:
        cells = {
            key: json.dumps(value) if isinstance(value, (dict, list)) else value
            for key, value in row.items()
        }
        bundle_io.write_sheet(wb, section.sheet, list(cells), [cells], assets)
    buffer = io.BytesIO()
    wb.save(buffer)
    raw = bundle_io.pack({"format_version": schema.FORMAT_VERSION}, buffer.getvalue(), assets)
    source = raw
    if from_path:
        source = tmp_path / "legacy-content.zip"
        source.write_bytes(raw)
    with bundle_io.parse_bundle(source) as bundle:
        assert bundle.parse_errors == []
        result = await applier.apply_selected(
            db, bundle, owner, sheets={"SavedReports", "Bookmarks"}, dry_run=dry_run
        )
        reports = next(s for s in result.sections if s.sheet == "SavedReports")
        views = next(s for s in result.sections if s.sheet == "Bookmarks")
        assert reports.skip_reasons == {"instance_local": 1}
        assert (views.created, views.failed, views.conflict) == (1, 0, 0)
    assert await _stored(db, report_section, private["id"]) is None
    restored = await _stored(db, view_section, good["id"])
    if dry_run:
        assert restored is None
    else:
        assert restored.query == query
        assert (restored.visibility, restored.is_default, restored.odata_enabled) == (
            "private",
            False,
            False,
        )


async def test_duplicate_content_overflow_is_unread_and_valid_sibling_imports(db, section):
    await create_role(db)
    owner = await create_user(db)
    field = "config" if section.sheet == "SavedReports" else "query"
    duplicate = _row(
        section, owner, **{field: bundle_io.OVERFLOW_PREFIX + "overflow/duplicate.txt"}
    )
    private = dict(duplicate, id=duplicate["id"].upper(), visibility="private")
    good = _row(section, owner, name="Valid sibling")
    assets = {"overflow/duplicate.txt": b"\xff\xfe"}
    rows = [
        {
            key: json.dumps(value) if isinstance(value, (dict, list)) else value
            for key, value in row.items()
        }
        for row in [private, duplicate, good]
    ]
    wb = Workbook(write_only=True)
    bundle_io.write_sheet(wb, section.sheet, list(rows[0]), rows, assets)
    buffer = io.BytesIO()
    wb.save(buffer)
    raw = bundle_io.pack({"format_version": schema.FORMAT_VERSION}, buffer.getvalue(), assets)
    with bundle_io.parse_bundle(raw) as bundle:
        assert len(bundle.rows(section.sheet)) == 3
        result = await applier.apply_selected(
            db, bundle, owner, sheets={section.sheet}, dry_run=False
        )
    sr = next(part for part in result.sections if part.sheet == section.sheet)
    assert (sr.conflict, sr.created, sr.failed, sr.skipped) == (2, 1, 0, 0)
    stored = (await db.scalars(select(section.model))).all()
    assert [(str(row.id), row.name) for row in stored] == [(good["id"], "Valid sibling")]


async def test_content_id_uses_its_canonical_uuid_with_valid_sibling(db, section):
    await create_role(db)
    owner = await create_user(db)
    canonical = str(uuid.uuid4())
    spaced = _row(section, owner, id=f" {canonical} ", name="Spaced UUID")
    good = _row(section, owner, name="Valid sibling")
    result = await _apply(db, section, [spaced, good], owner, False)
    assert (result.created, result.failed, result.conflict) == (2, 0, 0)
    stored = (await db.scalars(select(section.model))).all()
    assert {(str(row.id), row.name) for row in stored} == {
        (canonical, "Spaced UUID"),
        (good["id"], "Valid sibling"),
    }


async def test_existing_content_locks_only_eligible_input_ids_and_refreshes(db, section):
    await create_role(db)
    owner = await create_user(db)
    eligible = _row(section, owner)
    excluded = _row(section, owner, visibility="private", name="Private input")
    unrelated = _row(section, owner, name="Unrelated local content")
    db.add_all(_object(section, row, owner) for row in [eligible, excluded, unrelated])
    await db.flush()
    statements = []

    def capture(state):
        if state.is_select and any(mapper.class_ is section.model for mapper in state.all_mappers):
            statements.append(state.statement)

    event.listen(db.sync_session, "do_orm_execute", capture)
    try:
        result = await _apply(db, section, [eligible, excluded], owner, False)
    finally:
        event.remove(db.sync_session, "do_orm_execute", capture)
    assert (result.updated, result.conflict, result.failed) == (0, 0, 0)
    locked = [stmt for stmt in statements if stmt._for_update_arg is not None]
    assert len(locked) == 1
    statement = locked[0]
    assert statement.get_execution_options().get("populate_existing") is True
    assert statement.whereclause is not None
    assert str(section.model.__table__.c.id) in [str(col) for col in statement._order_by_clauses]
    selected_ids = {
        str(value)
        for values in statement.compile().params.values()
        if isinstance(values, (tuple, list, set))
        for value in values
    }
    assert selected_ids == {eligible["id"]}


async def test_sparse_marked_sheet_keeps_empty_marker_instance_local(db, section):
    await create_role(db)
    owner = await create_user(db)
    good = _row(section, owner, visibility="private", workspace_content=True)
    sparse = _row(section, owner, visibility="shared", name="Empty marker")
    columns = list(sparse)
    wb = Workbook(write_only=True)
    ws = wb.create_sheet(section.sheet)
    ws.append([*columns, "workspace_content"])
    for row in [good, sparse]:
        values = [
            json.dumps(row[key]) if isinstance(row[key], (dict, list)) else row[key]
            for key in columns
        ]
        ws.append([*values, True] if row is good else values)
    buffer = io.BytesIO()
    wb.save(buffer)
    raw = bundle_io.pack({"format_version": schema.FORMAT_VERSION}, buffer.getvalue(), {})
    with bundle_io.parse_bundle(raw) as bundle:
        assert "workspace_content" in bundle.rows(section.sheet)[1]
        assert bundle.rows(section.sheet)[1]["workspace_content"] is None
        result = await applier.apply_selected(
            db, bundle, owner, sheets={section.sheet}, dry_run=False
        )
    sr = next(part for part in result.sections if part.sheet == section.sheet)
    assert (sr.created, sr.conflict, sr.failed) == (1, 0, 0)
    assert sr.skip_reasons == {"instance_local": 1}
    assert await _stored(db, section, sparse["id"]) is None


async def test_full_transfer_maps_report_and_view_to_new_inactive_owner(db):
    from sqlalchemy import delete

    await create_role(db)
    await create_role(db, key="member", permissions={})
    actor = await create_user(db)
    source_owner = await create_user(db, email="Source.Owner@example.com", role="member")
    source_owner_id = source_owner.id
    sections = [
        section for section in ENTITY_SECTIONS if section.sheet in {"SavedReports", "Bookmarks"}
    ]
    rows = {section.sheet: _row(section, source_owner) for section in sections}
    db.add_all(_object(section, rows[section.sheet], source_owner) for section in sections)
    await db.flush()
    raw = await build_bundle(db)
    await db.execute(delete(User).where(User.id == source_owner_id))
    await db.flush()
    with bundle_io.parse_bundle(raw) as bundle:
        result = await applier.apply_bundle(db, bundle, actor)
    assert result.total_failed == 0, result.as_dict()
    imported_owner = await db.scalar(select(User).where(User.email == "Source.Owner@example.com"))
    assert imported_owner is not None and imported_owner.id != source_owner_id
    assert imported_owner.is_active is False
    assert imported_owner.password_hash is None
    for section in sections:
        stored = await _stored(db, section, rows[section.sheet]["id"])
        assert getattr(stored, _owner_column(section)) == imported_owner.id
        assert stored.visibility == "private"
        if section.sheet == "Bookmarks":
            assert (stored.is_default, stored.odata_enabled) == (False, False)
    assert (await db.execute(select(bookmark_shares))).all() == []
    assert (await db.execute(select(saved_report_shares))).all() == []


async def test_content_owner_mapping_is_shared_between_eligible_sections(db, monkeypatch):
    await create_role(db)
    owner = await create_user(db)
    sections = [
        section for section in ENTITY_SECTIONS if section.sheet in {"SavedReports", "Bookmarks"}
    ]
    rows = {section.sheet: _row(section, owner) for section in sections}
    source = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={sheet: [row] for sheet, row in rows.items()},
    )
    owner_lookup = AsyncMock(wraps=applier._content_owners)
    monkeypatch.setattr(applier, "_content_owners", owner_lookup)
    monkeypatch.setattr(entities, "_content_owners", owner_lookup)

    result = await applier._run(db, source, owner, dry_run=False, sheets=set(rows), commit=False)

    assert result.total_conflict == result.total_failed == 0
    assert owner_lookup.await_count == 1
    for section in sections:
        stored = await _stored(db, section, rows[section.sheet]["id"])
        assert getattr(stored, _owner_column(section)) == owner.id
        assert stored.visibility == "private"


@pytest.mark.parametrize(
    "selected",
    [{schema.SHEET_SETTINGS}, {"SavedReports"}, {"SavedReports", "Bookmarks"}],
    ids=["settings-only", "empty-report", "empty-content"],
)
async def test_content_owner_lookup_is_skipped_when_no_selected_content(db, monkeypatch, selected):
    await create_role(db)
    owner = await create_user(db)
    source = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            schema.SHEET_SETTINGS: [{"key": "general_settings", "value": {"currency": "CHF"}}],
            "SavedReports": [],
            "Bookmarks": [],
        },
    )
    if selected == {schema.SHEET_SETTINGS}:
        report_section = next(
            section for section in ENTITY_SECTIONS if section.sheet == "SavedReports"
        )
        source.sheets["SavedReports"] = [_row(report_section, owner)]
    owner_lookup = AsyncMock(wraps=applier._content_owners)
    monkeypatch.setattr(applier, "_content_owners", owner_lookup)
    monkeypatch.setattr(entities, "_content_owners", owner_lookup)

    result = await applier._run(db, source, owner, dry_run=False, sheets=selected, commit=False)

    assert result.total_conflict == result.total_failed == 0
    owner_lookup.assert_not_awaited()


@pytest.mark.parametrize("dry_run", [True, False], ids=["preview", "apply"])
@pytest.mark.parametrize("include_users", [True, False], ids=["with-users", "content-only"])
async def test_source_owners_with_case_distinct_emails_remain_ambiguous(
    db, section, dry_run, include_users
):
    from types import SimpleNamespace

    await create_role(db)
    actor = await create_user(db)
    destination_owner = await create_user(db, email="Owner@example.com")
    source_owners = [
        SimpleNamespace(email="Owner@example.com"),
        SimpleNamespace(email="owner@example.com"),
    ]
    ambiguous_rows = [_row(section, owner) for owner in source_owners]
    good = _row(section, actor, name="Unambiguous sibling")
    source = _bundle(section, [*ambiguous_rows, good])
    source.sheets[schema.SHEET_USERS] = [
        {"source_id": str(uuid.uuid4()), "email": owner.email, "role": "admin"}
        for owner in source_owners
    ]
    selected = {section.sheet}
    if include_users:
        selected.add(schema.SHEET_USERS)
    result = await applier.apply_selected(db, source, actor, sheets=selected, dry_run=dry_run)
    sr = next(part for part in result.sections if part.sheet == section.sheet)
    assert (sr.conflict, sr.created, sr.failed) == (2, 1, 0)
    assert len(sr.errors) == 2
    assert all("missing or ambiguous" in error for error in sr.errors)
    matching_users = await db.scalars(select(User.id).where(User.email.ilike("owner@example.com")))
    assert matching_users.all() == [destination_owner.id]
    for row in ambiguous_rows:
        assert await _stored(db, section, row["id"]) is None
    stored = await _stored(db, section, good["id"])
    if dry_run:
        assert stored is None
    else:
        assert getattr(stored, _owner_column(section)) == actor.id
        assert stored.visibility == "private"


async def test_existing_content_locks_in_globally_ordered_bounded_batches(db):
    await create_role(db)
    owner = await create_user(db)
    section = next(section for section in ENTITY_SECTIONS if section.sheet == "SavedReports")
    rows = [_row(section, owner, id=str(uuid.UUID(int=index))) for index in range(501, 0, -1)]
    db.add_all(_object(section, row, owner) for row in rows)
    await db.flush()
    statements = []

    def capture(state):
        if (
            state.is_select
            and any(mapper.class_ is section.model for mapper in state.all_mappers)
            and state.statement._for_update_arg is not None
        ):
            statements.append(state.statement)

    event.listen(db.sync_session, "do_orm_execute", capture)
    try:
        result = await _apply(db, section, rows, owner, False)
    finally:
        event.remove(db.sync_session, "do_orm_execute", capture)
    assert (result.skipped, result.updated, result.failed, result.conflict) == (501, 0, 0, 0)
    batches = [
        [
            str(identifier)
            for values in statement.compile().params.values()
            if isinstance(values, (tuple, list, set))
            for identifier in values
        ]
        for statement in statements
    ]
    assert [len(batch) for batch in batches] == [500, 1]
    assert [identifier for batch in batches for identifier in batch] == sorted(
        row["id"] for row in rows
    )
    assert all(
        statement.get_execution_options().get("populate_existing") is True
        for statement in statements
    )
    assert all(
        str(section.model.__table__.c.id) in [str(col) for col in statement._order_by_clauses]
        for statement in statements
    )
