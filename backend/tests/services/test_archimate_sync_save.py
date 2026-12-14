"""Ordinary native saves preserve metadata and isolated diagram link sets."""

from uuid import UUID

import pytest
from fastapi import HTTPException

from app.models.diagram import Diagram
from app.schemas.diagrams import DiagramUpdate
from app.services.archimate.sync_save import (
    authorize_native_creation,
    native_card_ids,
    parse_proposed_snapshot,
    parse_save_snapshots,
    parse_stored_snapshot,
    replace_native_card_ids,
    update_diagram_metadata,
)
from tests.services.test_archimate_sync_preview import XML


@pytest.mark.parametrize("field", ["name", "description"])
@pytest.mark.parametrize("value", [None, "Before", "After", ""])
def test_metadata_records_only_actual_changes_and_accepts_explicit_empty(field, value):
    diagram = Diagram(name="Before", description="Before")
    body = DiagramUpdate(**{field: value})
    result = update_diagram_metadata(diagram, body)
    assert getattr(diagram, field) == ("Before" if value is None else value)
    other = "description" if field == "name" else "name"
    assert getattr(diagram, other) == "Before"
    assert result == (
        {field: {"old": "Before", "new": value}} if value is not None and value != "Before" else {}
    )


@pytest.mark.parametrize(
    "parser,status,detail",
    [
        (parse_stored_snapshot, 404, "Diagram not found"),
        (parse_proposed_snapshot, 422, "sync_invalid_reference"),
    ],
)
def test_invalid_snapshot_reports_the_correct_read_or_write_error(parser, status, detail):
    with pytest.raises(HTTPException) as error:
        parser("<invalid")
    assert error.value.status_code == status
    assert error.value.detail == detail


def test_snapshot_pair_reuses_unchanged_snapshot_and_parses_changed_xml():
    old, same = parse_save_snapshots(XML, XML)
    assert same is old
    old, new = parse_save_snapshots(XML, XML.replace("Old", "New"))
    assert new is not old
    assert old.elements["e"].name == "Old"
    assert new.elements["e"].name == "New"


async def test_link_set_replacement_only_changes_the_requested_diagram(db):
    from tests.conftest import create_card, create_card_type, create_diagram

    await create_card_type(db)
    first, kept, added = [await create_card(db, name=n) for n in ("First", "Kept", "Added")]
    diagram = await create_diagram(db, card_ids=[first.id, kept.id])
    other = await create_diagram(db, card_ids=[first.id])
    await replace_native_card_ids(db, diagram.id, {first.id, kept.id}, {kept.id, added.id})
    assert await native_card_ids(db, diagram.id) == {kept.id, added.id}
    assert await native_card_ids(db, other.id) == {first.id}
    await replace_native_card_ids(db, diagram.id, {kept.id, added.id}, {kept.id, added.id})
    assert await native_card_ids(db, diagram.id) == {kept.id, added.id}


@pytest.mark.parametrize(
    "supplied,valid",
    [
        (None, True),
        ([str(UUID(int=2)), str(UUID(int=1))], True),
        ([str(UUID(int=1)), str(UUID(int=2)), str(UUID(int=1))], True),
        ([], False),
        ([str(UUID(int=3))], False),
    ],
)
async def test_creation_links_exact_authorized_references_and_checks_manage(
    monkeypatch, supplied, valid
):
    from unittest.mock import AsyncMock

    from app.services.archimate import sync_save

    db, user, snapshot = object(), object(), object()
    module = AsyncMock()
    viewpoint = AsyncMock()
    permission = AsyncMock()
    authorize = AsyncMock(return_value={UUID(int=2), UUID(int=1)})
    monkeypatch.setattr(sync_save, "require_module", module)
    monkeypatch.setattr(sync_save, "require_creation_viewpoint", viewpoint)
    monkeypatch.setattr(sync_save, "require_archimate_permission", permission)
    monkeypatch.setattr(sync_save, "authorize_snapshot", authorize)
    if valid:
        assert await authorize_native_creation(db, user, "business", snapshot, supplied) == [
            str(UUID(int=1)),
            str(UUID(int=2)),
        ]
    else:
        with pytest.raises(HTTPException) as error:
            await authorize_native_creation(db, user, "business", snapshot, supplied)
        assert error.value.status_code == 422
        assert error.value.detail == "sync_invalid_reference"
    module.assert_awaited_once_with(db)
    viewpoint.assert_awaited_once_with(db, "business")
    permission.assert_awaited_once_with(db, user, "business", "manage")
    authorize.assert_awaited_once_with(db, user, snapshot)


@pytest.mark.parametrize(
    "supplied,detail",
    [
        (None, None),
        ([str(UUID(int=2))], None),
        ([str(UUID(int=3))], "sync_invalid_reference"),
        (["invalid"], "sync_invalid_reference"),
    ],
)
async def test_locked_save_requires_exact_xml_ids_and_preserves_hidden_database_links(
    monkeypatch, supplied, detail
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from app.services.archimate import sync_save
    from app.services.archimate.sync_revision import content_digest

    db, user = object(), object()
    current = {UUID(int=1), UUID(int=3)}
    diagram = Diagram(
        id=UUID(int=9),
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        data={"xml": XML},
        archimate_sync_enabled=True,
    )
    digest = content_digest(diagram, current)
    stored = SimpleNamespace(card_ids={UUID(int=1)})
    proposed = SimpleNamespace(card_ids={UUID(int=2)})
    scope = SimpleNamespace(
        with_candidate_grants=AsyncMock(), hidden_card_ids=AsyncMock(return_value={UUID(int=3)})
    )
    scope.with_candidate_grants.return_value = scope
    references = SimpleNamespace(card_ids={UUID(int=1), UUID(int=2)})
    monkeypatch.setattr(sync_save, "native_card_ids", AsyncMock(return_value=current))
    scope_load = AsyncMock(return_value=scope)
    monkeypatch.setattr(sync_save.CardReadScope, "load", scope_load)
    load_refs = AsyncMock(return_value=references)
    monkeypatch.setattr(sync_save, "load_snapshot_references", load_refs)
    readable = Mock(return_value=True)
    monkeypatch.setattr(sync_save, "snapshot_readable", readable)
    body = DiagramUpdate(expected_digest=digest, card_ids=supplied)
    if detail:
        with pytest.raises(HTTPException) as error:
            await sync_save.validate_locked_save(
                db,
                user,
                diagram,
                prepared_digest=digest,
                stored=stored,
                proposed=proposed,
                body=body,
            )
        assert error.value.status_code == 422
        assert error.value.detail == detail
        scope.hidden_card_ids.assert_not_awaited()
    else:
        actual_scope, actual_current, wanted = await sync_save.validate_locked_save(
            db, user, diagram, prepared_digest=digest, stored=stored, proposed=proposed, body=body
        )
        assert actual_scope is scope
        assert actual_current == current
        assert wanted == {UUID(int=2), UUID(int=3)}
        scope.hidden_card_ids.assert_awaited_once_with(db, current, mode="module")
    scope_load.assert_awaited_once_with(db, user, fresh=True)
    load_refs.assert_awaited_once_with(db, [stored, proposed])
    scope.with_candidate_grants.assert_awaited_once_with(db, references.card_ids, mode="module")
    assert readable.call_args_list[0].args == (stored, references, scope)
    assert readable.call_args_list[1].args == (proposed, references, scope)


@pytest.mark.parametrize("readable_results", [[False], [True, False]])
async def test_locked_save_hides_a_diagram_if_either_snapshot_is_unreadable(
    monkeypatch, readable_results
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from app.services.archimate import sync_save
    from app.services.archimate.sync_revision import content_digest

    diagram = Diagram(id=UUID(int=9), name="Native", data={"xml": XML})
    digest = content_digest(diagram, set())
    scope = SimpleNamespace(with_candidate_grants=AsyncMock(), hidden_card_ids=AsyncMock())
    scope.with_candidate_grants.return_value = scope
    monkeypatch.setattr(sync_save, "native_card_ids", AsyncMock(return_value=set()))
    monkeypatch.setattr(sync_save.CardReadScope, "load", AsyncMock(return_value=scope))
    monkeypatch.setattr(
        sync_save,
        "load_snapshot_references",
        AsyncMock(return_value=SimpleNamespace(card_ids=set())),
    )
    monkeypatch.setattr(sync_save, "snapshot_readable", Mock(side_effect=readable_results))
    with pytest.raises(HTTPException) as error:
        await sync_save.validate_locked_save(
            object(),
            object(),
            diagram,
            prepared_digest=digest,
            stored=object(),
            proposed=object(),
            body=DiagramUpdate(expected_digest=digest),
        )
    assert error.value.status_code == 404
    assert error.value.detail == "Diagram not found"
    scope.hidden_card_ids.assert_not_awaited()


async def test_locked_save_rejects_a_changed_prepared_revision_before_authorization(monkeypatch):
    from unittest.mock import AsyncMock

    from app.services.archimate import sync_save

    diagram = Diagram(id=UUID(int=9), name="Native", data={"xml": XML})
    monkeypatch.setattr(sync_save, "native_card_ids", AsyncMock(return_value=set()))
    load = AsyncMock()
    monkeypatch.setattr(sync_save.CardReadScope, "load", load)
    with pytest.raises(HTTPException) as error:
        await sync_save.validate_locked_save(
            object(),
            object(),
            diagram,
            prepared_digest="stale",
            stored=object(),
            proposed=object(),
            body=DiagramUpdate(),
        )
    assert error.value.status_code == 409
    assert error.value.detail == "diagram_changed"
    load.assert_not_awaited()
