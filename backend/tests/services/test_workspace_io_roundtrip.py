"""Database-backed integration tests for the workspace export/import round-trip.

Requires the project conftest + a live test Postgres (auto-provisioned by
``./scripts/test.sh``). Covers the high-risk paths: hierarchy + relation
reference fidelity on import, idempotent re-import, and secret exclusion.
"""

from __future__ import annotations

import asyncio
import io
import json
import uuid
from datetime import UTC

import pytest
from sqlalchemy import delete, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import encrypt_value
from app.models.app_settings import AppSettings
from app.models.card import Card
from app.models.card_type import CardType
from app.models.comment import Comment
from app.models.diagram import Diagram
from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.models.relation import Relation
from app.models.relation_type import RelationType
from app.models.risk import Risk, RiskCard
from app.models.role import Role
from app.models.user import User
from app.schemas.bo_relationship import BoLayoutUpdate
from app.services.bo_relationship import save_bo_layout, set_bo_master
from app.services.bo_relationship_constants import BO_RELATIONSHIP_DIAGRAM_ID, BO_RELATIONSHIP_KIND
from app.services.permission_service import PermissionService
from app.services.workspace_io import (
    apply_bundle,
    build_bundle,
    diff_bundle,
    parse_bundle,
    schema,
)
from app.services.workspace_io import bundle as bundle_io
from app.services.workspace_io import exporter as exp
from app.services.workspace_io.applier import apply_selected
from tests.conftest import (
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_user,
)
from tests.services.workspace_io_helpers import reimported_role_permissions

pytestmark = pytest.mark.asyncio


async def test_card_types_only_rescores_weighted_subtype_changes(db, card_update_sql):
    from app.services.data_quality import calc_data_quality

    actor = await create_user(db)
    await create_card_type(db, section_config={"__dataQuality": {"lifecycle": 0, "subtype": 1}})
    card = await create_card(db, subtype="old", description="Filled", data_quality=100)
    await create_card_type(db, key="OtherType")
    other = await create_card(db, card_type="OtherType", data_quality=37)
    archived = await create_card(db, status="ARCHIVED", data_quality=42)
    old = [{"key": "old", "label": "Original"}]
    new = [{"key": "new", "label": "New"}]
    for changes, expected in [
        ({"subtypes": new}, 50),
        ({"subtypes": old}, 100),
        ({"subtypes": new}, 50),
        ({"section_config": {"__dataQuality": {"lifecycle": 0, "subtype": 3}}}, 25),
        ({"subtypes": []}, 100),
        ({"subtypes": new}, 25),
        ({"section_config": {"__dataQuality": {"lifecycle": 0}}}, 100),
    ]:
        before = card.data_quality
        for preview in (True, False):
            card_update_sql.clear()
            result = await _transfer(
                db,
                actor,
                {schema.SHEET_CARD_TYPES: [{"key": "Application", **changes}]},
                selected=True,
                preview=preview,
            )
            assert result.total_failed == 0, result.as_dict()
            await db.refresh(card)
            assert card.subtype == "old"
            assert card.data_quality == (before if preview else expected)
            assert card.data_quality == await calc_data_quality(db, card)
            if not preview:
                assert card_update_sql.statements
                assert not card_update_sql.bumped()
    await db.refresh(other)
    await db.refresh(archived)
    assert other.data_quality == 37
    assert archived.data_quality == 42


async def test_card_types_only_skips_label_and_equivalent_weight_edits(db, card_update_sql):
    actor = await create_user(db)
    await create_card_type(
        db,
        subtypes=[{"key": "live", "label": "Old"}],
        section_config={"__dataQuality": {"subtype": 1}},
    )
    # A deliberately stale score makes an unnecessary rescore observable.
    card = await create_card(db, subtype="live", data_quality=37)
    card_update_sql.clear()
    row = {
        "key": "Application",
        "subtypes": [{"key": "live", "label": "Renamed"}],
        "section_config": {"__dataQuality": {"subtype": 1, "description": 1}},
    }
    result = await _transfer(db, actor, {schema.SHEET_CARD_TYPES: [row]}, selected=True)
    assert result.total_failed == 0, result.as_dict()
    assert (
        await db.scalar(select(CardType.subtypes).where(CardType.key == "Application"))
        == row["subtypes"]
    )
    await db.refresh(card)
    assert card.data_quality == 37
    assert not card_update_sql.statements


async def test_selected_role_requirement_rescores_only_affected_type(db, card_update_sql):
    from app.models.stakeholder import Stakeholder
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition
    from app.services.data_quality import rescore_card_type
    from tests.conftest import create_stakeholder_role_def

    actor = await create_user(db, role="admin")
    await create_card_type(
        db,
        section_config={
            "__dataQuality": {
                "description": 0,
                "lifecycle": 0,
                "relations": 0,
                "tags": 0,
                "stakeholders": 1,
            }
        },
    )
    await create_card_type(db, key="OtherType")
    await create_stakeholder_role_def(db)
    await create_stakeholder_role_def(db, key="missingOwner", label="Missing owner")
    card = await create_card(db)
    untouched = await create_card(db, card_type="OtherType", data_quality=37)
    db.add(Stakeholder(card_id=card.id, user_id=actor.id, role="responsible"))
    await db.flush()
    await rescore_card_type(db, "Application")
    await db.flush()
    card_id, untouched_id = card.id, untouched.id
    assert card.data_quality == 100

    def role_bundle(required):
        return bundle_io.WorkspaceBundle(
            manifest={},
            sheets={
                schema.SHEET_STAKEHOLDER_ROLES: [
                    {
                        "card_type_key": "Application",
                        "key": "missingOwner",
                        "is_required": required,
                    }
                ]
            },
        )

    preview = await apply_selected(
        db, role_bundle(True), actor, sheets={schema.SHEET_STAKEHOLDER_ROLES}, dry_run=True
    )
    assert preview.total_failed == 0
    assert await db.scalar(select(Card.data_quality).where(Card.id == card_id)) == 100
    assert (
        await db.scalar(
            select(StakeholderRoleDefinition.is_required).where(
                StakeholderRoleDefinition.card_type_key == "Application",
                StakeholderRoleDefinition.key == "missingOwner",
            )
        )
        is False
    )

    for required, expected_score in [(True, 0), (False, 100)]:
        card_update_sql.clear()
        applied = await apply_selected(
            db, role_bundle(required), actor, sheets={schema.SHEET_STAKEHOLDER_ROLES}, dry_run=False
        )
        assert applied.total_failed == 0
        assert (
            await db.scalar(select(Card.data_quality).where(Card.id == card_id)) == expected_score
        )
        assert await db.scalar(select(Card.data_quality).where(Card.id == untouched_id)) == 37
        assert card_update_sql.statements
        assert not card_update_sql.bumped()


@pytest.mark.parametrize("import_mode", ["selected", "mixed", "full"])
async def test_imported_role_requirement_serializes_with_creation(test_engine, import_mode):
    from sqlalchemy import func
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.models.license_metric import LicenseMetric
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition
    from app.services.card_write_service import WriteActor
    from app.services.card_write_service import create_card as write_card
    from app.services.data_quality import calc_data_quality
    from tests.conftest import create_stakeholder_role_def

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    key = "ImportedRequirementRace" + uuid.uuid4().hex[:10]
    async with sessions() as setup:
        existing_metric_ids = set(await setup.scalars(select(LicenseMetric.id)))
        had_settings = await setup.get(AppSettings, "default") is not None
        created_admin_role = await setup.scalar(select(Role.id).where(Role.key == "admin")) is None
        if created_admin_role:
            await create_role(setup)
        await create_card_type(
            setup,
            key=key,
            fields_schema=[{"section": "Details", "fields": [{"key": "a", "weight": 4}]}],
            section_config={
                "__dataQuality": {
                    "description": 0,
                    "lifecycle": 0,
                    "relations": 0,
                    "tags": 0,
                    "stakeholders": 1,
                }
            },
        )
        await create_stakeholder_role_def(setup, card_type_key=key, counts_for_quality=False)
        actor = await create_user(setup, role="admin")
        await setup.commit()
        actor_id = actor.id
        incoming = bundle_io.WorkspaceBundle(
            manifest={},
            sheets={
                schema.SHEET_STAKEHOLDER_ROLES: [
                    {"card_type_key": key, "key": "responsible", "is_required": True}
                ]
            },
        )

    try:
        async with sessions() as creating, sessions() as importing, sessions() as observer:
            creating_pid = await creating.scalar(select(func.pg_backend_pid()))
            importing_pid = await importing.scalar(select(func.pg_backend_pid()))
            await write_card(
                creating,
                WriteActor(user_id=None, display_name="Quality test"),
                type_key=key,
                name="Created during required-role import",
                attributes={"a": "filled"},
                dry_run=True,
            )
            importing_actor = await importing.get(User, actor_id)
            import_call = (
                apply_bundle(importing, incoming, importing_actor)
                if import_mode == "full"
                else apply_selected(
                    importing,
                    incoming,
                    importing_actor,
                    sheets=(
                        {schema.SHEET_STAKEHOLDER_ROLES, schema.SHEET_CARD_TAGS}
                        if import_mode == "mixed"
                        else {schema.SHEET_STAKEHOLDER_ROLES}
                    ),
                    dry_run=False,
                )
            )
            task = asyncio.create_task(import_call)
            try:

                async def wait_for_import_outcome():
                    while not task.done():
                        blockers = await observer.scalar(
                            select(func.pg_blocking_pids(importing_pid))
                        )
                        if creating_pid in blockers:
                            return
                        await asyncio.sleep(0.01)

                await asyncio.wait_for(wait_for_import_outcome(), timeout=10)
                await creating.commit()
                imported = await asyncio.wait_for(task, timeout=10)
                assert imported.total_failed == 0
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        async with sessions() as reader:
            card = await reader.scalar(select(Card).where(Card.type == key))
            assert await calc_data_quality(reader, card) == 80.0
            assert card.data_quality == 80.0
    finally:
        async with sessions() as cleanup:
            await cleanup.execute(delete(Card).where(Card.type == key))
            await cleanup.execute(delete(User).where(User.id == actor_id))
            await cleanup.execute(
                delete(StakeholderRoleDefinition).where(
                    StakeholderRoleDefinition.card_type_key == key
                )
            )
            await cleanup.execute(delete(CardType).where(CardType.key == key))
            if created_admin_role:
                await cleanup.execute(delete(Role).where(Role.key == "admin"))
            if not had_settings:
                await cleanup.execute(delete(AppSettings).where(AppSettings.id == "default"))
            added_metric_ids = (
                set(await cleanup.scalars(select(LicenseMetric.id))) - existing_metric_ids
            )
            if added_metric_ids:
                await cleanup.execute(
                    delete(LicenseMetric).where(LicenseMetric.id.in_(added_metric_ids))
                )
            await cleanup.commit()


async def test_role_import_and_metamodel_update_share_type_first_lock_order(
    test_engine, monkeypatch
):
    from sqlalchemy import func
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.api.v1 import stakeholder_roles
    from app.models.audit_log import AuditLogEntry
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition
    from app.schemas.stakeholder_role import StakeholderRoleUpdate
    from app.services import data_quality
    from tests.conftest import create_stakeholder_role_def

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    key = "RoleDefinitionLockRace" + uuid.uuid4().hex[:10]
    async with sessions() as setup:
        created_admin_role = await setup.scalar(select(Role.id).where(Role.key == "admin")) is None
        if created_admin_role:
            await create_role(setup)
        await create_card_type(
            setup,
            key=key,
            fields_schema=[{"section": "Details", "fields": [{"key": "a", "weight": 4}]}],
            section_config={
                "__dataQuality": {
                    "description": 0,
                    "lifecycle": 0,
                    "relations": 0,
                    "tags": 0,
                    "stakeholders": 1,
                }
            },
        )
        await create_stakeholder_role_def(setup, card_type_key=key, counts_for_quality=False)
        actor = await create_user(setup, role="admin")
        await create_card(setup, card_type=key, attributes={"a": "filled"}, data_quality=100)
        await setup.commit()
        actor_id = actor.id
        incoming = bundle_io.WorkspaceBundle(
            manifest={},
            sheets={
                schema.SHEET_STAKEHOLDER_ROLES: [
                    {
                        "card_type_key": key,
                        "key": "responsible",
                        "label": "Imported",
                        "is_required": False,
                    }
                ]
            },
        )

    type_locked, release_import = asyncio.Event(), asyncio.Event()
    real_lock = data_quality.lock_scoring_configuration

    async def lock_then_pause(db, type_keys):
        await real_lock(db, type_keys)
        if db is importing:
            type_locked.set()
            await release_import.wait()

    monkeypatch.setattr(data_quality, "lock_scoring_configuration", lock_then_pause)
    try:
        async with sessions() as importing, sessions() as editing, sessions() as observer:
            importing_actor = await importing.get(User, actor_id)
            editing_actor = await editing.get(User, actor_id)
            importing_pid = await importing.scalar(select(func.pg_backend_pid()))
            editing_pid = await editing.scalar(select(func.pg_backend_pid()))
            import_task = asyncio.create_task(
                apply_selected(
                    importing,
                    incoming,
                    importing_actor,
                    sheets={schema.SHEET_STAKEHOLDER_ROLES},
                    dry_run=False,
                )
            )
            edit_task = None
            try:
                await asyncio.wait_for(type_locked.wait(), timeout=10)
                edit_task = asyncio.create_task(
                    stakeholder_roles.update_stakeholder_role(
                        key,
                        "responsible",
                        StakeholderRoleUpdate(is_required=True, label="Edited"),
                        db=editing,
                        user=editing_actor,
                    )
                )

                async def wait_for_editor_outcome():
                    while not edit_task.done():
                        blockers = await observer.scalar(select(func.pg_blocking_pids(editing_pid)))
                        if importing_pid in blockers:
                            return
                        await asyncio.sleep(0.01)

                await asyncio.wait_for(wait_for_editor_outcome(), timeout=10)
                release_import.set()
                imported, edited = await asyncio.wait_for(
                    asyncio.gather(import_task, edit_task), timeout=10
                )
                assert imported.total_failed == 0
                assert edited["is_required"] is True
                assert edited["label"] == "Edited"
            finally:
                release_import.set()
                tasks = [import_task] + ([edit_task] if edit_task is not None else [])
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        async with sessions() as reader:
            role = await reader.scalar(
                select(StakeholderRoleDefinition).where(
                    StakeholderRoleDefinition.card_type_key == key
                )
            )
            card = await reader.scalar(select(Card).where(Card.type == key))
            assert (role.is_required, role.label) == (True, "Edited")
            assert await data_quality.calc_data_quality(reader, card) == 80.0
            assert card.data_quality == 80.0
    finally:
        async with sessions() as cleanup:
            await cleanup.execute(
                delete(AuditLogEntry).where(AuditLogEntry.actor_user_id == actor_id)
            )
            await cleanup.execute(delete(Card).where(Card.type == key))
            await cleanup.execute(delete(User).where(User.id == actor_id))
            await cleanup.execute(
                delete(StakeholderRoleDefinition).where(
                    StakeholderRoleDefinition.card_type_key == key
                )
            )
            await cleanup.execute(delete(CardType).where(CardType.key == key))
            if created_admin_role:
                await cleanup.execute(delete(Role).where(Role.key == "admin"))
            await cleanup.commit()


async def test_role_only_import_locks_organization_before_updating_role(test_engine):
    from sqlalchemy import func
    from sqlalchemy.ext.asyncio import async_sessionmaker

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    role_key = "RoleOnlyLockRace" + uuid.uuid4().hex[:10]
    async with sessions() as setup:
        organization = await setup.scalar(select(CardType).where(CardType.key == "Organization"))
        created_organization = organization is None
        if created_organization:
            organization = await create_card_type(setup, key="Organization")
        original_permissions = organization.role_permissions
        created_admin_role = await setup.scalar(select(Role.id).where(Role.key == "admin")) is None
        if created_admin_role:
            await create_role(setup)
        await create_role(setup, key=role_key, label="Original")
        actor = await create_user(setup, role="admin")
        await setup.commit()
        actor_id = actor.id
    incoming = bundle_io.WorkspaceBundle(
        manifest={}, sheets={schema.SHEET_ROLES: [{"key": role_key, "label": "Imported"}]}
    )
    try:
        async with sessions() as first, sessions() as importing, sessions() as observer:
            await first.scalar(
                select(CardType).where(CardType.key == "Organization").with_for_update()
            )
            first_pid = await first.scalar(select(func.pg_backend_pid()))
            import_pid = await importing.scalar(select(func.pg_backend_pid()))
            actor = await importing.get(User, actor_id)
            task = asyncio.create_task(
                apply_selected(
                    importing, incoming, actor, sheets={schema.SHEET_ROLES}, dry_run=False
                )
            )
            try:

                async def wait_for_import_outcome():
                    while not task.done():
                        blockers = await observer.scalar(select(func.pg_blocking_pids(import_pid)))
                        if first_pid in blockers:
                            return
                        await asyncio.sleep(0.01)

                await asyncio.wait_for(wait_for_import_outcome(), timeout=10)
                role = await first.scalar(
                    select(Role).where(Role.key == role_key).with_for_update(nowait=True)
                )
                assert role.label == "Original"
                await first.commit()
                imported = await asyncio.wait_for(task, timeout=10)
                assert imported.total_failed == 0
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        async with sessions() as reader:
            assert await reader.scalar(select(Role.label).where(Role.key == role_key)) == "Imported"
    finally:
        async with sessions() as cleanup:
            await cleanup.execute(delete(User).where(User.id == actor_id))
            await cleanup.execute(delete(Role).where(Role.key == role_key))
            if created_admin_role:
                await cleanup.execute(delete(Role).where(Role.key == "admin"))
            if created_organization:
                await cleanup.execute(delete(CardType).where(CardType.key == "Organization"))
            else:
                organization = await cleanup.scalar(
                    select(CardType).where(CardType.key == "Organization")
                )
                organization.role_permissions = original_permissions
            await cleanup.commit()


async def test_selected_stakeholders_rescore_only_imported_assignments(db, card_update_sql):
    from app.models.stakeholder import Stakeholder
    from app.services.data_quality import rescore_cards
    from tests.conftest import create_stakeholder_role_def

    actor = await create_user(db, role="admin")
    await create_card_type(
        db,
        section_config={
            "__dataQuality": {
                "description": 0,
                "lifecycle": 0,
                "relations": 0,
                "tags": 0,
                "stakeholders": 1,
            }
        },
    )
    role = await create_stakeholder_role_def(db)
    role.is_required = True
    card = await create_card(db)
    untouched = await create_card(db, name="Unrelated", data_quality=37)
    assignment = Stakeholder(card_id=card.id, user_id=actor.id, role="responsible")
    db.add_all(
        [assignment, Stakeholder(card_id=untouched.id, user_id=actor.id, role="responsible")]
    )
    await db.flush()
    with parse_bundle(await build_bundle(db)) as exported:
        incoming = bundle_io.WorkspaceBundle(
            manifest={}, sheets={"Stakeholders": exported.rows("Stakeholders")}
        )
    await db.delete(assignment)
    await db.flush()
    await rescore_cards(db, [card.id])
    await db.flush()
    card_id, untouched_id = card.id, untouched.id
    assert card.data_quality == 0

    preview = await apply_selected(db, incoming, actor, sheets={"Stakeholders"}, dry_run=True)
    assert preview.total_failed == 0
    assert await db.scalar(select(Card.data_quality).where(Card.id == card_id)) == 0
    assert await db.scalar(select(Stakeholder.id).where(Stakeholder.card_id == card_id)) is None

    card_update_sql.clear()
    applied = await apply_selected(db, incoming, actor, sheets={"Stakeholders"}, dry_run=False)
    assert applied.total_failed == 0
    [section] = applied.sections
    assert section.created == 1
    assert section.skipped == 1
    assert await db.scalar(select(Card.data_quality).where(Card.id == card_id)) == 100
    assert await db.scalar(select(Card.data_quality).where(Card.id == untouched_id)) == 37
    assert card_update_sql.statements
    assert not card_update_sql.bumped()


@pytest.mark.parametrize("import_mode", ["selected", "mixed", "full"])
async def test_selected_first_stakeholder_and_user_disable_keep_current_score(
    test_engine, monkeypatch, import_mode
):
    from sqlalchemy import func
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.api.v1 import users
    from app.models.audit_log import AuditLogEntry
    from app.models.license_metric import LicenseMetric
    from app.models.stakeholder import Stakeholder
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition
    from app.services import data_quality
    from app.services.event_bus import request_batch_id
    from tests.conftest import create_stakeholder_role_def

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    key = "SelectedHolderRace" + uuid.uuid4().hex[:10]
    async with sessions() as setup:
        existing_metric_ids = set(await setup.scalars(select(LicenseMetric.id)))
        had_settings = await setup.get(AppSettings, "default") is not None
        created_admin_role = await setup.scalar(select(Role.id).where(Role.key == "admin")) is None
        if created_admin_role:
            await create_role(setup)
        await create_card_type(
            setup,
            key=key,
            fields_schema=[{"section": "Details", "fields": [{"key": "a", "weight": 4}]}],
            section_config={
                "__dataQuality": {
                    "description": 0,
                    "lifecycle": 0,
                    "relations": 0,
                    "tags": 0,
                    "stakeholders": 1,
                }
            },
        )
        role = await create_stakeholder_role_def(setup, card_type_key=key)
        role.is_required = True
        actor = await create_user(setup, role="admin")
        holder = await create_user(setup, role="admin")
        card = await create_card(setup, card_type=key, attributes={"a": "filled"}, data_quality=80)
        await setup.commit()
        card_id, actor_id, holder_id = card.id, actor.id, holder.id
        user_ids = [actor_id, holder_id]
        incoming = bundle_io.WorkspaceBundle(
            manifest={},
            sheets={
                "Stakeholders": [
                    {
                        "id": str(uuid.uuid4()),
                        "card_id__type": key,
                        "card_id__ref": card.name,
                        "user_id__email": holder.email,
                        "role": "responsible",
                    }
                ]
            },
        )

    scored, release_import = asyncio.Event(), asyncio.Event()
    real_rescore = data_quality.rescore_cards
    real_calc = data_quality.calc_data_quality

    async def score_then_pause(db, card_ids, **kwargs):
        changed = await real_rescore(db, card_ids, **kwargs)
        if db is assignment:
            scored.set()
            await release_import.wait()
        return changed

    monkeypatch.setattr(data_quality, "rescore_cards", score_then_pause)

    async def calc_then_pause(db, card):
        result = await real_calc(db, card)
        if db is assignment and card.id == card_id:
            scored.set()
            await release_import.wait()
        return result

    monkeypatch.setattr(data_quality, "calc_data_quality", calc_then_pause)
    batch_token = request_batch_id.set(None)
    try:
        async with sessions() as assignment, sessions() as account, sessions() as observer:
            assignment_actor = await assignment.get(User, actor_id)
            account_actor = await account.get(User, actor_id)
            assignment_pid = await assignment.scalar(select(func.pg_backend_pid()))
            account_pid = await account.scalar(select(func.pg_backend_pid()))
            import_call = (
                apply_bundle(assignment, incoming, assignment_actor)
                if import_mode == "full"
                else apply_selected(
                    assignment,
                    incoming,
                    assignment_actor,
                    sheets=(
                        {"Stakeholders", schema.SHEET_CARD_TAGS}
                        if import_mode == "mixed"
                        else {"Stakeholders"}
                    ),
                    dry_run=False,
                )
            )
            task = asyncio.create_task(import_call)
            account_task = None
            try:
                await asyncio.wait_for(scored.wait(), timeout=10)
                account_task = asyncio.create_task(
                    users.update_user(
                        str(holder_id),
                        users.UserUpdate(is_active=False),
                        db=account,
                        current_user=account_actor,
                    )
                )

                async def wait_for_account_outcome():
                    while not account_task.done():
                        blockers = await observer.scalar(select(func.pg_blocking_pids(account_pid)))
                        if assignment_pid in blockers:
                            return
                        await asyncio.sleep(0.01)

                await asyncio.wait_for(wait_for_account_outcome(), timeout=10)
                release_import.set()
                imported, updated = await asyncio.wait_for(
                    asyncio.gather(task, account_task), timeout=10
                )
                assert imported.total_failed == 0
                assert updated["is_active"] is False
            finally:
                release_import.set()
                tasks = [task] + ([account_task] if account_task is not None else [])
                for running in tasks:
                    if not running.done():
                        running.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        async with sessions() as reader:
            stored = await reader.get(Card, card_id)
            assert await data_quality.calc_data_quality(reader, stored) == 80
            assert stored.data_quality == 80
            assert await reader.scalar(select(User.is_active).where(User.id == holder_id)) is False
            assert await reader.scalar(select(Stakeholder.id).where(Stakeholder.card_id == card_id))
    finally:
        request_batch_id.reset(batch_token)
        async with sessions() as cleanup:
            await cleanup.execute(delete(Event).where(Event.user_id.in_(user_ids)))
            await cleanup.execute(
                delete(AuditLogEntry).where(AuditLogEntry.actor_user_id.in_(user_ids))
            )
            await cleanup.execute(
                delete(MutationBatch).where(MutationBatch.actor_user_id.in_(user_ids))
            )
            await cleanup.execute(delete(Card).where(Card.id == card_id))
            await cleanup.execute(delete(User).where(User.id.in_(user_ids)))
            await cleanup.execute(
                delete(StakeholderRoleDefinition).where(
                    StakeholderRoleDefinition.card_type_key == key
                )
            )
            await cleanup.execute(delete(CardType).where(CardType.key == key))
            if created_admin_role:
                await cleanup.execute(delete(Role).where(Role.key == "admin"))
            if not had_settings:
                await cleanup.execute(delete(AppSettings).where(AppSettings.id == "default"))
            added_metric_ids = (
                set(await cleanup.scalars(select(LicenseMetric.id))) - existing_metric_ids
            )
            if added_metric_ids:
                await cleanup.execute(
                    delete(LicenseMetric).where(LicenseMetric.id.in_(added_metric_ids))
                )
            await cleanup.commit()


@pytest.mark.parametrize("import_mode", ["selected", "mixed", "full"])
async def test_import_skips_holder_deleted_before_user_lock(test_engine, monkeypatch, import_mode):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.models.license_metric import LicenseMetric
    from app.models.stakeholder import Stakeholder
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition
    from app.services.workspace_io import applier
    from tests.conftest import create_stakeholder_role_def

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    key = "DeletedImportedHolder" + uuid.uuid4().hex[:10]
    async with sessions() as setup:
        existing_metric_ids = set(await setup.scalars(select(LicenseMetric.id)))
        had_settings = await setup.get(AppSettings, "default") is not None
        created_admin_role = await setup.scalar(select(Role.id).where(Role.key == "admin")) is None
        if created_admin_role:
            await create_role(setup)
        await create_card_type(setup, key=key)
        role = await create_stakeholder_role_def(setup, card_type_key=key)
        role.is_required = True
        actor = await create_user(setup, role="admin")
        holder = await create_user(setup, role="member")
        card = await create_card(setup, card_type=key)
        await setup.commit()
        card_id, actor_id, holder_id = card.id, actor.id, holder.id
        incoming = bundle_io.WorkspaceBundle(
            manifest={},
            sheets={
                "Stakeholders": [
                    {
                        "id": str(uuid.uuid4()),
                        "card_id__type": key,
                        "card_id__ref": card.name,
                        "user_id__email": holder.email,
                        "role": "responsible",
                    }
                ]
            },
        )

    mapped, release_map = asyncio.Event(), asyncio.Event()
    real_map = applier._load_user_email_map
    paused = False

    async def map_then_pause(db):
        nonlocal paused
        result = await real_map(db)
        if db is importing and not paused:
            paused = True
            mapped.set()
            await release_map.wait()
        return result

    monkeypatch.setattr(applier, "_load_user_email_map", map_then_pause)
    try:
        async with sessions() as importing, sessions() as deleting:
            importing_actor = await importing.get(User, actor_id)
            import_call = (
                apply_bundle(importing, incoming, importing_actor)
                if import_mode == "full"
                else apply_selected(
                    importing,
                    incoming,
                    importing_actor,
                    sheets=(
                        {"Stakeholders", schema.SHEET_CARD_TAGS}
                        if import_mode == "mixed"
                        else {"Stakeholders"}
                    ),
                    dry_run=False,
                )
            )
            task = asyncio.create_task(import_call)
            try:
                await asyncio.wait_for(mapped.wait(), timeout=10)
                await deleting.execute(delete(User).where(User.id == holder_id))
                await deleting.commit()
                release_map.set()
                imported = await asyncio.wait_for(task, timeout=10)
                assert imported.total_failed == 0
                [section] = [s for s in imported.sections if s.sheet == "Stakeholders"]
                assert section.created == 0
                assert section.conflict == 1
            finally:
                release_map.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        async with sessions() as reader:
            assert await reader.get(User, holder_id) is None
            assert (
                await reader.scalar(select(Stakeholder.id).where(Stakeholder.card_id == card_id))
                is None
            )
    finally:
        async with sessions() as cleanup:
            await cleanup.execute(delete(Card).where(Card.id == card_id))
            await cleanup.execute(delete(User).where(User.id.in_([actor_id, holder_id])))
            await cleanup.execute(
                delete(StakeholderRoleDefinition).where(
                    StakeholderRoleDefinition.card_type_key == key
                )
            )
            await cleanup.execute(delete(CardType).where(CardType.key == key))
            if created_admin_role:
                await cleanup.execute(delete(Role).where(Role.key == "admin"))
            if not had_settings:
                await cleanup.execute(delete(AppSettings).where(AppSettings.id == "default"))
            added_metric_ids = (
                set(await cleanup.scalars(select(LicenseMetric.id))) - existing_metric_ids
            )
            if added_metric_ids:
                await cleanup.execute(
                    delete(LicenseMetric).where(LicenseMetric.id.in_(added_metric_ids))
                )
            await cleanup.commit()


async def test_selected_role_and_holder_import_lock_cards_in_global_order(test_engine, monkeypatch):
    from sqlalchemy import func
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.api.v1 import users
    from app.models.audit_log import AuditLogEntry
    from app.models.stakeholder import Stakeholder
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition
    from app.services import data_quality, stakeholder_service
    from app.services.event_bus import request_batch_id
    from tests.conftest import create_stakeholder_role_def

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    key = "SelectedCardOrder" + uuid.uuid4().hex[:10]
    async with sessions() as setup:
        had_settings = await setup.get(AppSettings, "default") is not None
        created_admin_role = await setup.scalar(select(Role.id).where(Role.key == "admin")) is None
        if created_admin_role:
            await create_role(setup)
        await create_card_type(
            setup,
            key=key,
            fields_schema=[{"section": "Details", "fields": [{"key": "a", "weight": 4}]}],
            section_config={
                "__dataQuality": {
                    "description": 0,
                    "lifecycle": 0,
                    "relations": 0,
                    "tags": 0,
                    "stakeholders": 1,
                }
            },
        )
        await create_stakeholder_role_def(setup, card_type_key=key, counts_for_quality=False)
        actor = await create_user(setup, role="admin")
        old_holder = await create_user(setup, role="admin")
        new_holder = await create_user(setup, role="admin")
        cards = [
            await create_card(
                setup,
                card_type=key,
                name=name,
                attributes={"a": "filled"},
                data_quality=100,
            )
            for name in ("First", "Second")
        ]
        first, second = sorted(cards, key=lambda card: card.id)
        setup.add_all(
            Stakeholder(card_id=card.id, user_id=old_holder.id, role="responsible")
            for card in cards
        )
        await setup.commit()
        card_ids = [first.id, second.id]
        user_ids = [actor.id, old_holder.id, new_holder.id]
        incoming = bundle_io.WorkspaceBundle(
            manifest={},
            sheets={
                schema.SHEET_STAKEHOLDER_ROLES: [
                    {"card_type_key": key, "key": "responsible", "is_required": True}
                ],
                "Stakeholders": [
                    {
                        "id": str(uuid.uuid4()),
                        "card_id__type": key,
                        "card_id__ref": second.name,
                        "user_id__email": new_holder.email,
                        "role": "responsible",
                    }
                ],
            },
        )

    locked, release_import = asyncio.Event(), asyncio.Event()
    real_lock_cards = stakeholder_service.lock_stakeholder_cards

    async def lock_then_pause(db, ids):
        await real_lock_cards(db, ids)
        if db is importing:
            locked.set()
            await release_import.wait()

    monkeypatch.setattr(stakeholder_service, "lock_stakeholder_cards", lock_then_pause)
    batch_token = request_batch_id.set(None)
    try:
        async with sessions() as importing, sessions() as account, sessions() as observer:
            importing_actor = await importing.get(User, user_ids[0])
            account_actor = await account.get(User, user_ids[0])
            importing_pid = await importing.scalar(select(func.pg_backend_pid()))
            account_pid = await account.scalar(select(func.pg_backend_pid()))
            task = asyncio.create_task(
                apply_selected(
                    importing,
                    incoming,
                    importing_actor,
                    sheets={schema.SHEET_STAKEHOLDER_ROLES, "Stakeholders"},
                    dry_run=False,
                )
            )
            account_task = None
            try:
                await asyncio.wait_for(locked.wait(), timeout=10)
                account_task = asyncio.create_task(
                    users.update_user(
                        str(user_ids[1]),
                        users.UserUpdate(is_active=False),
                        db=account,
                        current_user=account_actor,
                    )
                )

                async def wait_for_account_block():
                    while not account_task.done():
                        if importing_pid in await observer.scalar(
                            select(func.pg_blocking_pids(account_pid))
                        ):
                            return
                        await asyncio.sleep(0.01)
                    await account_task
                    raise AssertionError("The account update did not wait for the import")

                await asyncio.wait_for(wait_for_account_block(), timeout=10)
                release_import.set()
                imported, updated = await asyncio.wait_for(
                    asyncio.gather(task, account_task), timeout=10
                )
                assert imported.total_failed == 0
                assert updated["is_active"] is False
            finally:
                release_import.set()
                tasks = [task] + ([account_task] if account_task is not None else [])
                for running in tasks:
                    if not running.done():
                        running.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        async with sessions() as reader:
            for card_id, expected in zip(card_ids, [80, 100], strict=True):
                card = await reader.get(Card, card_id)
                assert await data_quality.calc_data_quality(reader, card) == expected
                assert card.data_quality == expected
    finally:
        request_batch_id.reset(batch_token)
        async with sessions() as cleanup:
            await cleanup.execute(delete(Event).where(Event.user_id.in_(user_ids)))
            await cleanup.execute(
                delete(AuditLogEntry).where(AuditLogEntry.actor_user_id.in_(user_ids))
            )
            await cleanup.execute(
                delete(MutationBatch).where(MutationBatch.actor_user_id.in_(user_ids))
            )
            await cleanup.execute(delete(Card).where(Card.type == key))
            await cleanup.execute(delete(User).where(User.id.in_(user_ids)))
            await cleanup.execute(
                delete(StakeholderRoleDefinition).where(
                    StakeholderRoleDefinition.card_type_key == key
                )
            )
            await cleanup.execute(delete(CardType).where(CardType.key == key))
            if created_admin_role:
                await cleanup.execute(delete(Role).where(Role.key == "admin"))
            if not had_settings:
                await cleanup.execute(delete(AppSettings).where(AppSettings.id == "default"))
            await cleanup.commit()


@pytest.mark.parametrize("flag", [True, False])
async def test_required_role_flag_roundtrip_and_legacy_preservation(db, flag):
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition
    from tests.conftest import create_stakeholder_role_def

    actor = await create_user(db)
    await create_card_type(db)
    role = await create_stakeholder_role_def(db)
    role.is_required = flag
    await db.flush()
    with parse_bundle(await build_bundle(db)) as exported:
        [row] = exported.rows(schema.SHEET_STAKEHOLDER_ROLES)
        assert row["is_required"] == flag
        role.is_required = not flag
        await db.flush()
        result = await apply_selected(
            db, exported, actor, sheets={schema.SHEET_STAKEHOLDER_ROLES}, dry_run=False
        )
        assert result.total_failed == 0
        await db.refresh(role)
        assert role.is_required is flag

    role.is_required = True
    await db.flush()
    legacy = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            schema.SHEET_STAKEHOLDER_ROLES: [
                {"card_type_key": "Application", "key": "responsible", "label": "Legacy owner"},
                {"card_type_key": "Application", "key": "legacyNew", "label": "New legacy role"},
            ]
        },
    )
    result = await apply_selected(
        db, legacy, actor, sheets={schema.SHEET_STAKEHOLDER_ROLES}, dry_run=False
    )
    assert result.total_failed == 0
    await db.refresh(role)
    assert role.is_required is True
    assert role.label == "Legacy owner"
    new = await db.scalar(
        select(StakeholderRoleDefinition).where(StakeholderRoleDefinition.key == "legacyNew")
    )
    assert new.is_required is False


async def test_calculation_flags_round_trip(db):
    from app.models.calculation import Calculation

    actor = await create_user(db)
    calc = Calculation(
        name="Fill",
        target_type_key="Application",
        target_field_key="costBudget",
        formula="1",
        only_when_empty=True,
        blanks_as_zero=True,
    )
    db.add(calc)
    await db.flush()
    with parse_bundle(await build_bundle(db)) as exported:
        [row] = exported.rows(schema.SHEET_CALCULATIONS)
        assert row["only_when_empty"] is True
        assert row["blanks_as_zero"] is True
        await db.delete(calc)
        await db.flush()
        result = await apply_selected(
            db, exported, actor, sheets={schema.SHEET_CALCULATIONS}, dry_run=False
        )
        assert result.total_failed == 0
    created = await db.scalar(select(Calculation).where(Calculation.name == "Fill"))
    assert created.only_when_empty is True
    assert created.blanks_as_zero is True

    legacy = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            schema.SHEET_CALCULATIONS: [
                {
                    "name": "Fill",
                    "target_type_key": "Application",
                    "target_field_key": "costBudget",
                    "formula": "2",
                }
            ]
        },
    )
    result = await apply_selected(
        db, legacy, actor, sheets={schema.SHEET_CALCULATIONS}, dry_run=False
    )
    assert result.total_failed == 0
    await db.refresh(created)
    assert created.formula == "2"
    assert created.only_when_empty is True
    assert created.blanks_as_zero is True


async def test_apply_bundle_without_commit_keeps_transaction_open(db):
    user = await create_user(db, email="import-transaction@example.com")
    await db.flush()
    bundle = parse_bundle(await build_bundle(db))
    commits = []

    def record_commit(session):
        commits.append(True)

    event.listen(db.sync_session, "after_commit", record_commit)
    try:
        result = await apply_bundle(db, bundle, user, commit=False)
        assert result.total_failed == 0
        assert commits == []
    finally:
        event.remove(db.sync_session, "after_commit", record_commit)
        bundle.close()


async def test_import_keeps_target_master_and_imports_incoming_crud(db):
    relation_type = "relAppToDataObj"
    actor = await create_user(db)
    await create_card_type(db, key="DataObject")
    await create_card_type(db, key="Application")
    await create_relation_type(
        db, key=relation_type, source_type_key="Application", target_type_key="DataObject"
    )
    target = await create_card(db, card_type="DataObject", name="Customer")
    master = await create_card(db, name="Current Master")
    incoming = await create_card(db, name="New Link")
    await create_relation(
        db,
        type_key=relation_type,
        source_id=master.id,
        target_id=target.id,
        attributes={"dataOwnership": "master"},
    )
    bundle = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            schema.SHEET_RELATIONS: [
                {
                    "type": relation_type,
                    "source_type": "Application",
                    "source_ref": incoming.name,
                    "target_type": "DataObject",
                    "target_ref": target.name,
                    "attributes": {"dataOwnership": "master", "update": True},
                }
            ]
        },
    )
    preview = await apply_selected(db, bundle, actor, sheets={schema.SHEET_RELATIONS}, dry_run=True)
    assert preview.sections[0].references == {"bo_master_conflict": 1}
    assert await db.scalar(select(Relation).where(Relation.source_id == incoming.id)) is None
    result = await apply_selected(db, bundle, actor, sheets={schema.SHEET_RELATIONS}, dry_run=False)
    assert result.sections[0].created == 1
    assert result.sections[0].references == {"bo_master_conflict": 1}
    relations = await db.scalars(select(Relation).where(Relation.target_id == target.id))
    assert {rel.source_id: rel.attributes for rel in relations} == {
        master.id: {"dataOwnership": "master"},
        incoming.id: {"update": True},
    }
    replay = await apply_selected(db, bundle, actor, sheets={schema.SHEET_RELATIONS}, dry_run=False)
    assert replay.sections[0].skipped == 1
    assert replay.sections[0].references == {}


async def test_import_waits_for_live_master_assignment(test_engine):
    relation_key = "relAppToDataObj"
    async with AsyncSession(test_engine, expire_on_commit=False) as setup, setup.begin():
        role = await create_role(setup, key="workspace-master-concurrency")
        actor = await create_user(setup, role=role.key)
        bo_type = await create_card_type(setup, key="DataObject")
        app_type = await create_card_type(setup, key="Application")
        relation_type = await create_relation_type(
            setup, key=relation_key, source_type_key="Application", target_type_key="DataObject"
        )
        target = await create_card(setup, card_type="DataObject", name="Customer")
        master = await create_card(setup, name="Current Master")
        incoming = await create_card(setup, name="New Link")
        await create_relation(
            setup, type_key=relation_key, source_id=master.id, target_id=target.id
        )

    bundle = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            schema.SHEET_RELATIONS: [
                {
                    "type": relation_key,
                    "source_type": "Application",
                    "source_ref": incoming.name,
                    "target_type": "DataObject",
                    "target_ref": target.name,
                    "attributes": {"dataOwnership": "master", "update": True},
                }
            ]
        },
    )
    try:
        importer_reached_lock = asyncio.Event()
        lock_parameters = []

        def observe_lock(_conn, _cursor, statement, params, _context, _executemany):
            if "pg_advisory_xact_lock" in statement:
                lock_parameters.append(params)
                if len(lock_parameters) == 2:
                    importer_reached_lock.set()

        async def import_relations():
            async with AsyncSession(test_engine) as session, session.begin():
                connection = await session.connection()
                event.listen(connection.sync_connection, "before_cursor_execute", observe_lock)
                return await apply_selected(
                    session, bundle, actor, sheets={schema.SHEET_RELATIONS}, dry_run=False
                )

        async with AsyncSession(test_engine, expire_on_commit=False) as writer:
            connection = await writer.connection()
            event.listen(connection.sync_connection, "before_cursor_execute", observe_lock)
            await set_bo_master(writer, actor, target.id, master.id)
            importer = asyncio.create_task(import_relations())
            try:
                await asyncio.wait_for(importer_reached_lock.wait(), timeout=5)
                assert lock_parameters[0] == lock_parameters[1]
                assert not importer.done()
                await writer.commit()
                result = await asyncio.wait_for(importer, timeout=10)
            finally:
                if not importer.done():
                    importer.cancel()
                await asyncio.gather(importer, return_exceptions=True)

        assert result.sections[0].created == 1
        assert result.sections[0].references == {"bo_master_conflict": 1}
        async with AsyncSession(test_engine) as verify:
            relations = list(
                await verify.scalars(select(Relation).where(Relation.target_id == target.id))
            )
            assert {rel.source_id: rel.attributes for rel in relations} == {
                master.id: {"dataOwnership": "master"},
                incoming.id: {"update": True},
            }
    finally:
        async with AsyncSession(test_engine) as cleanup, cleanup.begin():
            await cleanup.execute(delete(Event).where(Event.user_id == actor.id))
            await cleanup.execute(
                delete(MutationBatch).where(MutationBatch.actor_user_id == actor.id)
            )
            await cleanup.execute(
                delete(Card).where(Card.id.in_([target.id, master.id, incoming.id]))
            )
            await cleanup.execute(delete(RelationType).where(RelationType.id == relation_type.id))
            await cleanup.execute(
                delete(CardType).where(CardType.id.in_([bo_type.id, app_type.id]))
            )
            await cleanup.execute(delete(User).where(User.id == actor.id))
            await cleanup.execute(delete(Role).where(Role.id == role.id))
        PermissionService.invalidate_role_cache(role.key)
        PermissionService.invalidate_type_permission_cache()


async def test_diagram_import_waits_for_save_and_keeps_saved_positions(test_engine):
    async with AsyncSession(test_engine, expire_on_commit=False) as setup, setup.begin():
        role = await create_role(setup, key="workspace-diagram-concurrency")
        actor = await create_user(setup, role=role.key)
        bo_type = await create_card_type(setup, key="DataObject")
        card = await create_card(setup, card_type="DataObject", name="Customer")
        setup.add(
            Diagram(
                id=BO_RELATIONSHIP_DIAGRAM_ID,
                name="BO Relationship",
                kind=BO_RELATIONSHIP_KIND,
            )
        )

    source_id = str(uuid.uuid4())
    data = {
        "nodes": {
            source_id: {
                "id": source_id,
                "name": card.name,
                "subtype": None,
                "isPersonalData": False,
                "isPaymentData": False,
            }
        },
        "edges": {},
        "positions": {source_id: {"x": 1, "y": 2}},
        "application_links": {},
    }
    bundle = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            schema.SHEET_CARDS: [{"source_id": source_id, "type": "DataObject", "name": card.name}],
            "Diagrams": [
                {
                    "id": str(BO_RELATIONSHIP_DIAGRAM_ID),
                    "name": "BO Relationship",
                    "kind": BO_RELATIONSHIP_KIND,
                    "data__meta": json.dumps(data),
                }
            ],
        },
    )
    try:
        importer_reached_lock = asyncio.Event()

        def observe_lock(_conn, _cursor, statement, _params, _context, _executemany):
            if "FROM diagrams" in statement and "FOR UPDATE" in statement:
                importer_reached_lock.set()

        async def import_diagram():
            async with AsyncSession(test_engine) as session, session.begin():
                connection = await session.connection()
                event.listen(connection.sync_connection, "before_cursor_execute", observe_lock)
                return await apply_selected(
                    session, bundle, actor, sheets={"Diagrams"}, dry_run=False
                )

        async with AsyncSession(test_engine, expire_on_commit=False) as writer:
            await save_bo_layout(
                writer, actor, BoLayoutUpdate(positions={card.id: {"x": 8, "y": 9}})
            )
            importer = asyncio.create_task(import_diagram())
            try:
                await asyncio.wait_for(importer_reached_lock.wait(), timeout=5)
                assert not importer.done()
                await writer.commit()
                result = await asyncio.wait_for(importer, timeout=10)
            finally:
                if not importer.done():
                    importer.cancel()
                await asyncio.gather(importer, return_exceptions=True)

        assert result.sections[0].skipped == 1
        assert result.sections[0].updated == 0
        async with AsyncSession(test_engine) as verify:
            diagram = await verify.get(Diagram, BO_RELATIONSHIP_DIAGRAM_ID)
            assert diagram.data["positions"] == {str(card.id): {"x": 8, "y": 9}}
    finally:
        async with AsyncSession(test_engine) as cleanup, cleanup.begin():
            await cleanup.execute(delete(Event).where(Event.user_id == actor.id))
            await cleanup.execute(
                delete(MutationBatch).where(MutationBatch.actor_user_id == actor.id)
            )
            await cleanup.execute(delete(Diagram).where(Diagram.id == BO_RELATIONSHIP_DIAGRAM_ID))
            # The import creates the settings singleton when it is absent.
            await cleanup.execute(delete(AppSettings))
            await cleanup.execute(delete(Card).where(Card.id == card.id))
            await cleanup.execute(delete(CardType).where(CardType.id == bo_type.id))
            await cleanup.execute(delete(User).where(User.id == actor.id))
            await cleanup.execute(delete(Role).where(Role.id == role.id))
        PermissionService.invalidate_role_cache(role.key)
        PermissionService.invalidate_type_permission_cache()


def _make_bundle(sheets: dict[str, tuple[tuple[str, ...], frozenset[str], list[dict]]]) -> bytes:
    """Build a bundle zip from raw section records (mirrors the exporter)."""
    import openpyxl

    wb = openpyxl.Workbook(write_only=True)
    for sheet, (columns, json_cols, records) in sheets.items():
        rows = [
            {c: bundle_io.to_cell(rec.get(c), is_json=c in json_cols) for c in columns}
            for rec in records
        ]
        bundle_io.write_sheet(wb, sheet, list(columns), rows)
    buf = io.BytesIO()
    wb.save(buf)
    return bundle_io.pack(
        {"format_version": schema.FORMAT_VERSION, "app_version": "test", "sections": {}},
        buf.getvalue(),
        {},
    )


@pytest.mark.parametrize("dry_run", [True, False], ids=["preview", "apply"])
async def test_numeric_card_type_in_bad_workbook_row_keeps_valid_sibling(db, dry_run):
    await create_role(db)
    await create_card_type(db, key="Application")
    user = await create_user(db, role="admin")
    raw = _make_bundle(
        {
            schema.SHEET_CARDS: (
                ("type", "name"),
                frozenset(),
                [
                    {"type": "Application", "name": "Valid sibling"},
                    {"type": 123, "name": None},
                ],
            )
        }
    )
    with parse_bundle(raw) as incoming:
        assert type(incoming.rows(schema.SHEET_CARDS)[1]["type"]) is int
        result = await apply_selected(
            db, incoming, user, sheets={schema.SHEET_CARDS}, dry_run=dry_run
        )
    cards_section = next(
        section for section in result.sections if section.sheet == schema.SHEET_CARDS
    )
    assert (cards_section.created, cards_section.failed) == (1, 1)
    assert result.total_failed == 1
    stored = list(await db.scalars(select(Card.name).where(Card.type == "Application")))
    assert stored == ([] if dry_run else ["Valid sibling"])


async def test_import_creates_hierarchy_and_relation(db):
    """The create path: a card type, a parent→child hierarchy, and a relation
    between two cards all land correctly from a hand-built bundle."""
    user = await create_user(db, email="importer@test.com", role="admin")

    card_types = [
        {c: None for c in exp.CARD_TYPE_COLUMNS}
        | {
            "key": "Widget",
            "label": "Widget",
            "icon": "widgets",
            "color": "#123456",
            "has_hierarchy": True,
            "has_successors": False,
            "subtypes": [],
            "fields_schema": [],
            "stakeholder_roles": [],
            "section_config": {},
            "built_in": False,
            "is_hidden": False,
            "sort_order": 0,
            "translations": {},
        }
    ]
    relation_types = [
        {c: None for c in exp.RELATION_TYPE_COLUMNS}
        | {
            "key": "widget_link",
            "label": "links to",
            "reverse_label": "linked from",
            "source_type_key": "Widget",
            "target_type_key": "Widget",
            "cardinality": "n:m",
            "attributes_schema": [],
            "built_in": False,
            "is_hidden": False,
            "sort_order": 0,
            "translations": {},
            "source_visible": True,
            "source_mandatory": False,
            "target_visible": True,
            "target_mandatory": False,
        }
    ]
    cards = [
        {
            "type": "Widget",
            "name": "Parent",
            "parent_path": "",
            "subtype": None,
            "description": "the parent",
            "external_id": "ext-parent",
            "alias": None,
            "approval_status": "DRAFT",
            "status": "ACTIVE",
            "lifecycle": {},
            "attributes": {},
        },
        {
            "type": "Widget",
            "name": "Child",
            "parent_path": "Parent",
            "subtype": None,
            "description": "the child",
            "external_id": "ext-child",
            "alias": None,
            "approval_status": "DRAFT",
            "status": "ACTIVE",
            "lifecycle": {},
            "attributes": {},
        },
    ]
    relations = [
        {
            "type": "widget_link",
            "source_type": "Widget",
            "source_ref": "Parent",
            "target_type": "Widget",
            "target_ref": "Parent / Child",
            "description": "p->c",
            "attributes": {},
        }
    ]

    raw = _make_bundle(
        {
            schema.SHEET_CARD_TYPES: (exp.CARD_TYPE_COLUMNS, exp.CARD_TYPE_JSON, card_types),
            schema.SHEET_RELATION_TYPES: (
                exp.RELATION_TYPE_COLUMNS,
                exp.RELATION_TYPE_JSON,
                relation_types,
            ),
            schema.SHEET_CARDS: (exp.CARD_COLUMNS, exp.CARD_JSON, cards),
            schema.SHEET_RELATIONS: (exp.RELATION_COLUMNS, exp.RELATION_JSON, relations),
        }
    )

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert result.total_conflict == 0, result.as_dict()

    parent = (
        await db.execute(select(Card).where(Card.name == "Parent", Card.type == "Widget"))
    ).scalar_one()
    child = (
        await db.execute(select(Card).where(Card.name == "Child", Card.type == "Widget"))
    ).scalar_one()
    assert child.parent_id == parent.id  # hierarchy preserved by parent_path

    rel = (await db.execute(select(Relation).where(Relation.type == "widget_link"))).scalar_one()
    assert rel.source_id == parent.id and rel.target_id == child.id


async def test_export_roundtrip_is_idempotent(db):
    """Export a seeded workspace, re-import it, and confirm no new cards or
    relations are created (upsert-by-key = all skip)."""
    user = await create_user(db, email="rt@test.com", role="admin")
    await create_card_type(db, key="Application", label="Application")
    parent = await create_card(db, card_type="Application", name="Root App", user_id=user.id)
    await create_card(
        db, card_type="Application", name="Leaf App", parent_id=parent.id, user_id=user.id
    )

    raw = await build_bundle(db)
    bundle = parse_bundle(raw)

    # Dry-run preview writes nothing and reports zero creates for cards.
    cards_before = (await db.execute(select(Card))).scalars().all()
    preview = await diff_bundle(db, bundle, user)
    cards_after_preview = (await db.execute(select(Card))).scalars().all()
    assert len(cards_before) == len(cards_after_preview)
    cards_section = next(s for s in preview.sections if s.sheet == schema.SHEET_CARDS)
    assert cards_section.created == 0  # both already exist → skipped

    # Real apply is a no-op for cards too.
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    cards_section = next(s for s in result.sections if s.sheet == schema.SHEET_CARDS)
    assert cards_section.created == 0
    assert len(cards_before) == len((await db.execute(select(Card))).scalars().all())

    # Re-importing an unchanged export into the same instance is a true no-op:
    # nothing is created and nothing is reported as updated (config/metamodel
    # sections skip identical rows instead of blindly re-writing them).
    totals = result.as_dict()["totals"]
    assert totals["created"] == 0, result.as_dict()
    assert totals["updated"] == 0, result.as_dict()

    # Every skip carries a reason so the preview can explain itself: cards are
    # "already_present", the existing user is "user_exists", and unchanged
    # metamodel rows are "identical".
    sections = {s["sheet"]: s for s in result.as_dict()["sections"]}
    assert sections[schema.SHEET_CARDS]["skip_reasons"] == {"already_present": 2}
    assert sections[schema.SHEET_USERS]["skip_reasons"] == {"user_exists": 1}
    ct_reasons = sections[schema.SHEET_CARD_TYPES]["skip_reasons"]
    assert ct_reasons.get("identical", 0) >= 1
    for s in result.as_dict()["sections"]:
        assert s["skipped"] == sum(s["skip_reasons"].values()), s

    # The manifest has always carried the source app version — assert it stays.
    assert bundle.manifest.get("app_version")


async def test_export_excludes_secrets(db):
    """Encrypted secrets must never appear anywhere in the exported bundle, and
    since #1507 neither do the settings they belong to."""
    row = AppSettings(
        id="default",
        general_settings={
            "currency": "EUR",
            "sso": {
                "enabled": True,
                "client_id": "pub",
                "issuer_url": "https://idp.source.example",
                "client_secret": encrypt_value("TOPSECRET"),
            },
            "ai": {
                "enabled": True,
                "model": "gpt",
                "providerUrl": "https://llm.source.example",
                "apiKey": encrypt_value("APIKEY123"),
                "enabledTypes": ["Application"],
            },
            "mcp": {"enabled": True},
            "registrationEnabled": True,
        },
        email_settings={
            "smtp_host": "mail.source.example",
            "app_base_url": "https://ea.source.example",
            "smtp_password": encrypt_value("MAILPW"),
        },
    )
    db.add(row)
    await db.flush()

    raw = await build_bundle(db)

    # The bundle is a (compressed) zip, so scan the *decompressed* parsed
    # content, not the raw bytes.
    import json

    bundle = parse_bundle(raw)
    haystack = json.dumps(bundle.manifest) + json.dumps(bundle.sheets, default=str)

    # Neither the secret keys nor any encrypted (`enc:`) token appear anywhere.
    assert "client_secret" not in haystack
    assert "apiKey" not in haystack
    assert "smtp_password" not in haystack
    assert "enc:" not in haystack
    # Nor does anything that says how the source signs in, reaches its AI
    # provider or sends mail.
    assert "source.example" not in haystack

    # The Settings sheet holds the general settings that travel and the two
    # branding MIME types: no row for the mail settings.
    settings_rows = {r["key"]: r["value"] for r in bundle.rows(schema.SHEET_SETTINGS)}
    assert set(settings_rows) == {"general_settings", "custom_logo_mime", "custom_favicon_mime"}
    assert json.loads(settings_rows["general_settings"]) == {
        "currency": "EUR",
        "ai": {"enabledTypes": ["Application"]},
    }


async def test_the_relation_sweep_marker_is_instance_local(db):
    """The sweep's last swept day is neither exported nor applied: a bundle
    exported after the source swept must not make the target skip the days it
    has not swept yet, and the target keeps its own marker."""
    import json

    from app.services.relation_lifecycle_sweep import MARKER_KEY

    user = await create_user(db, email="marker@test.com", role="admin")
    db.add(
        AppSettings(
            id="default",
            general_settings={"currency": "EUR", MARKER_KEY: "2026-06-15"},
            email_settings={},
        )
    )
    await db.flush()

    bundle = parse_bundle(await build_bundle(db))
    settings_rows = {r["key"]: r for r in bundle.rows(schema.SHEET_SETTINGS)}
    exported = json.loads(settings_rows["general_settings"]["value"])
    assert exported["currency"] == "EUR"
    assert MARKER_KEY not in exported

    # A hand-edited bundle carrying a later marker changes nothing on the
    # target, whose own marker (an earlier day it still has to sweep from) stays.
    settings_rows["general_settings"]["value"] = json.dumps(
        {"currency": "CHF", MARKER_KEY: "2026-12-31"}
    )
    row = (await db.execute(select(AppSettings).where(AppSettings.id == "default"))).scalar_one()
    row.general_settings = {"currency": "EUR", MARKER_KEY: "2026-06-01"}
    await db.flush()
    result = await apply_bundle(db, bundle, user)
    assert result.total_failed == 0, result.as_dict()
    await db.refresh(row)
    assert row.general_settings == {"currency": "CHF", MARKER_KEY: "2026-06-01"}


async def test_the_sso_configuration_stays_on_its_instance(db):
    """#1507: no part of ``sso.*`` travels, the directory role map included. It
    names the source directory's groups, and an import skips the checks the
    settings route runs on it, so a target keeps the one it was given there."""
    import json

    user = await create_user(db, email="rolemap@test.com", role="admin")
    source = {
        "enabled": True,
        "provider": "okta",
        "client_id": "source-client",
        "domain": "source.okta.example",
        "role_claim": "groups",
        "role_map": [{"value": "Everyone", "role": "admin"}],
        "extra_scopes": "groups offline_access",
    }
    db.add(
        AppSettings(
            id="default",
            general_settings={"currency": "CHF", "sso": source},
            email_settings={"smtp_host": "mail.source.example"},
        )
    )
    await db.flush()

    bundle = parse_bundle(await build_bundle(db))
    settings_rows = {r["key"]: r for r in bundle.rows(schema.SHEET_SETTINGS)}
    assert json.loads(settings_rows["general_settings"]["value"]) == {"currency": "CHF"}
    assert "email_settings" not in settings_rows

    # The same database now plays the target, with a configuration of its own.
    target = {
        "enabled": False,
        "provider": "microsoft",
        "client_id": "target-client",
        "client_secret": "enc:target",
        "tenant_id": "target-tenant",
        "role_claim": "roles",
        "role_map": [{"value": "EA-Admins", "role": "admin"}],
    }
    row = (await db.execute(select(AppSettings).where(AppSettings.id == "default"))).scalar_one()
    row.general_settings = {"currency": "EUR", "sso": dict(target)}
    row.email_settings = {"smtp_host": "mail.target.example"}
    await db.flush()

    preview = await diff_bundle(db, bundle, user)
    assert preview.total_failed == 0, preview.as_dict()
    await db.refresh(row)
    assert row.general_settings == {"currency": "EUR", "sso": target}  # a preview writes nothing

    result = await apply_bundle(db, bundle, user)
    assert result.total_failed == 0, result.as_dict()
    await db.refresh(row)
    assert row.general_settings == {"currency": "CHF", "sso": target}
    assert row.email_settings == {"smtp_host": "mail.target.example"}


async def test_module_entities_roundtrip_and_recreate(db):
    """Generic entity sections: a comment, a risk, and a risk-card link export
    and re-import with preserved UUIDs, user remap (by email), and card-FK
    resolution."""
    user = await create_user(db, email="owner@test.com", role="admin")
    await create_card_type(db, key="Application", label="Application")
    card = await create_card(db, card_type="Application", name="App One", user_id=user.id)

    comment = Comment(card_id=card.id, user_id=user.id, content="hello")
    risk = Risk(reference="R-000001", title="Test risk", status="identified")
    db.add_all([comment, risk])
    await db.flush()
    db.add(RiskCard(risk_id=risk.id, card_id=card.id))
    risk.owner_id = user.id
    await db.flush()
    risk_id = risk.id

    raw = await build_bundle(db)

    # Re-importing onto the same data is a no-op for these entities (PKs exist).
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    risks_section = next(s for s in result.sections if s.sheet == "Risks")
    assert risks_section.created == 0 and risks_section.skipped == 1

    # Delete the module rows, then re-apply: they come back with the same ids,
    # the owner remapped by email and the card-link re-resolved by ref.
    await db.execute(delete(RiskCard))
    await db.execute(delete(Risk).where(Risk.id == risk_id))
    await db.execute(delete(Comment).where(Comment.id == comment.id))
    await db.flush()

    result2 = await apply_bundle(db, parse_bundle(raw), user)
    assert result2.total_failed == 0, result2.as_dict()

    restored = (await db.execute(select(Risk).where(Risk.id == risk_id))).scalar_one()
    assert restored.reference == "R-000001"
    assert restored.owner_id == user.id  # remapped by email
    link = (await db.execute(select(RiskCard).where(RiskCard.risk_id == risk_id))).scalar_one()
    assert link.card_id == card.id  # card FK resolved by ref
    assert (
        await db.execute(select(Comment).where(Comment.id == comment.id))
    ).scalar_one().content == "hello"


async def test_process_element_organizations_roundtrip(db):
    """The M:N step ↔ Organization junction exports and re-imports with the
    element FK preserved verbatim and the organization card FK resolved by ref."""
    from app.models.process_element import ProcessElement, ProcessElementOrganization

    user = await create_user(db, email="bpm-owner@test.com", role="admin")
    await create_card_type(db, key="BusinessProcess", label="Business Process")
    await create_card_type(db, key="Organization", label="Organization")
    process = await create_card(db, card_type="BusinessProcess", name="O2C", user_id=user.id)
    org_a = await create_card(db, card_type="Organization", name="Sales", user_id=user.id)
    org_b = await create_card(db, card_type="Organization", name="Finance", user_id=user.id)
    callee = await create_card(db, card_type="BusinessProcess", name="Quote", user_id=user.id)

    elem = ProcessElement(
        process_id=process.id,
        bpmn_element_id="task_1",
        element_type="callActivity",
        name="Create Quote",
        lane_name="Sales",
        sequence_order=0,
        called_element=str(callee.id),
        business_process_id=callee.id,
    )
    db.add(elem)
    await db.flush()
    elem_id = elem.id
    db.add(ProcessElementOrganization(element_id=elem_id, organization_id=org_a.id))
    db.add(ProcessElementOrganization(element_id=elem_id, organization_id=org_b.id))
    await db.flush()

    raw = await build_bundle(db)

    # Delete the module rows, then re-apply: same ids, card FKs re-resolved.
    await db.execute(
        delete(ProcessElementOrganization).where(ProcessElementOrganization.element_id == elem_id)
    )
    await db.execute(delete(ProcessElement).where(ProcessElement.id == elem_id))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    restored = (
        await db.execute(
            select(ProcessElementOrganization.organization_id).where(
                ProcessElementOrganization.element_id == elem_id
            )
        )
    ).all()
    assert {row[0] for row in restored} == {org_a.id, org_b.id}
    # The call activity's process link is a card FK, remapped by reference.
    restored_elem = (
        await db.execute(select(ProcessElement).where(ProcessElement.id == elem_id))
    ).scalar_one()
    assert restored_elem.business_process_id == callee.id
    # Same instance, so the callee kept its id; the copy following a callee to
    # a new id on another instance is pinned in test_workspace_io_id_remap.py.
    assert restored_elem.called_element == str(callee.id)


async def test_a_lane_row_its_organizations_and_lane_element_id_roundtrip(db):
    """A pool/lane row (element_type ``lane``), its Organization junction row and
    a step's ``lane_element_id`` — a plain column, transferred by introspection —
    survive an export and re-import."""
    from app.models.process_element import ProcessElement, ProcessElementOrganization

    user = await create_user(db, email="lane-owner@test.com", role="admin")
    await create_card_type(db, key="BusinessProcess", label="Business Process")
    await create_card_type(db, key="Organization", label="Organization")
    process = await create_card(db, card_type="BusinessProcess", name="O2C", user_id=user.id)
    org = await create_card(db, card_type="Organization", name="Sales", user_id=user.id)

    lane = ProcessElement(
        process_id=process.id,
        bpmn_element_id="Lane_Sales",
        element_type="lane",
        name="Sales",
        lane_element_id="Pool_1",
        sequence_order=5,
    )
    step = ProcessElement(
        process_id=process.id,
        bpmn_element_id="task_1",
        element_type="task",
        name="Quote",
        lane_name="Sales",
        lane_element_id="Lane_Sales",
        sequence_order=0,
    )
    db.add_all([lane, step])
    await db.flush()
    lane_id, step_id = lane.id, step.id
    db.add(ProcessElementOrganization(element_id=lane_id, organization_id=org.id))
    await db.flush()

    raw = await build_bundle(db)

    await db.execute(
        delete(ProcessElementOrganization).where(ProcessElementOrganization.element_id == lane_id)
    )
    await db.execute(delete(ProcessElement).where(ProcessElement.id.in_([lane_id, step_id])))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    rows = {
        row.id: row
        for row in (
            await db.execute(
                select(ProcessElement).where(ProcessElement.id.in_([lane_id, step_id]))
            )
        ).scalars()
    }
    assert rows[lane_id].element_type == "lane"
    assert rows[lane_id].lane_element_id == "Pool_1"
    assert rows[step_id].lane_element_id == "Lane_Sales"
    junction = (
        await db.execute(
            select(ProcessElementOrganization.organization_id).where(
                ProcessElementOrganization.element_id == lane_id
            )
        )
    ).all()
    assert [row[0] for row in junction] == [org.id]


async def test_large_json_blob_survives_export_import(db):
    """A card whose attributes exceed Excel's 32k cell limit round-trips intact
    (regression for the 'Unterminated string' import error)."""
    user = await create_user(db, email="big@test.com", role="admin")
    await create_card_type(db, key="Application", label="Application")
    big_attrs = {"notes": "z" * 40000, "k": list(range(50))}
    await create_card(
        db, card_type="Application", name="Big App", attributes=big_attrs, user_id=user.id
    )

    raw = await build_bundle(db)
    # The oversized cell must have been offloaded, not truncated.
    _, _, assets = bundle_io.unpack(raw)
    assert any(k.startswith("overflow/") for k in assets)

    bundle = parse_bundle(raw)
    card_rows = {r["name"]: r for r in bundle.rows(schema.SHEET_CARDS)}
    import json

    assert json.loads(card_rows["Big App"]["attributes"])["notes"] == "z" * 40000

    # Delete and re-import: the attributes come back whole.
    await db.execute(delete(Card).where(Card.name == "Big App"))
    await db.flush()
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    restored = (await db.execute(select(Card).where(Card.name == "Big App"))).scalar_one()
    assert restored.attributes["notes"] == "z" * 40000


async def test_diagram_with_card_link_roundtrips(db):
    """A DrawIO diagram (XML extracted to a .drawio asset) and its card link
    survive export → delete → re-import (regression for the diagram-cards
    UUID bug).

    The cards stay in place here, so their ids never change: this pins the
    junction and the asset round-trip only. The ids *inside* the XML following
    the cards to new primary keys (#1246) is
    ``test_workspace_io_id_remap.py``."""
    from app.models.diagram import Diagram, diagram_cards

    user = await create_user(db, email="dia@test.com", role="admin")
    await create_card_type(db, key="Application", label="Application")
    card = await create_card(db, card_type="Application", name="Linked App", user_id=user.id)
    diagram = Diagram(
        name="My Diagram",
        data={"xml": "<mxGraphModel>hi</mxGraphModel>", "thumbnail": "data:image/png;base64,AA"},
        created_by=user.id,
    )
    db.add(diagram)
    await db.flush()
    diag_id = diagram.id
    await db.execute(diagram_cards.insert().values(diagram_id=diag_id, card_id=card.id))
    await db.flush()

    raw = await build_bundle(db)
    # The DrawIO XML is offloaded as a real .drawio asset.
    _, _, assets = bundle_io.unpack(raw)
    assert any(p.endswith(".drawio") for p in assets)

    await db.execute(delete(diagram_cards))
    await db.execute(delete(Diagram).where(Diagram.id == diag_id))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    restored = (await db.execute(select(Diagram).where(Diagram.id == diag_id))).scalar_one()
    assert restored.data["xml"] == "<mxGraphModel>hi</mxGraphModel>"
    assert restored.data["thumbnail"] == "data:image/png;base64,AA"  # meta preserved
    links = (await db.execute(select(diagram_cards))).all()
    assert any(row.diagram_id == diag_id and row.card_id == card.id for row in links)


async def test_card_logo_roundtrips(db):
    """A card's custom logo — bytes and all — plus the per-type switch that
    governs it survive export → delete → re-import."""
    from app.models.card_logo import CardLogo
    from app.models.card_type import CardType

    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    user = await create_user(db, email="logo@test.com", role="admin")
    await create_card_type(db, key="Application", label="Application", allow_card_logo=True)
    card = await create_card(db, card_type="Application", name="Kafka", user_id=user.id)
    db.add(
        CardLogo(
            card_id=card.id,
            mime_type="image/png",
            size=len(png),
            data=png,
            created_by=user.id,
        )
    )
    await db.flush()

    raw = await build_bundle(db)
    # The image is offloaded to the assets folder, not inlined in a cell.
    _, _, assets = bundle_io.unpack(raw)
    assert any(p.startswith("CardLogos/") for p in assets)

    await db.execute(delete(CardLogo))
    ct = (await db.execute(select(CardType).where(CardType.key == "Application"))).scalar_one()
    ct.allow_card_logo = False
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    # `data` is deferred on the model, so ask for the columns explicitly —
    # the same way the serving endpoint does.
    restored = (
        await db.execute(
            select(CardLogo.data, CardLogo.mime_type).where(CardLogo.card_id == card.id)
        )
    ).one()
    assert restored.data == png
    assert restored.mime_type == "image/png"

    await db.refresh(ct)
    assert ct.allow_card_logo is True, "the per-type switch must transfer too"


async def test_diagram_groups_roundtrip_without_favorites(db):
    """Diagram groups and membership survive export → delete → re-import."""
    from app.models.diagram import Diagram
    from app.models.diagram_favorite import DiagramFavorite
    from app.models.diagram_group import DiagramGroup, diagram_group_members

    user = await create_user(db, email="grp@test.com", role="admin")
    diagram = Diagram(name="Grouped Diagram", data={"xml": "<x/>"}, created_by=user.id)
    group = DiagramGroup(name="Domain A", color="#60a5fa", sort_order=0, created_by=user.id)
    db.add_all([diagram, group])
    await db.flush()
    diag_id, group_id = diagram.id, group.id
    await db.execute(diagram_group_members.insert().values(diagram_id=diag_id, group_id=group_id))
    db.add(DiagramFavorite(user_id=user.id, diagram_id=diag_id))
    await db.flush()

    raw = await build_bundle(db)
    with parse_bundle(raw) as bundle:
        assert "DiagramFavorites" not in bundle.sheets
        assert "DiagramFavorites" not in bundle.manifest["sections"]

    await db.execute(delete(diagram_group_members))
    await db.execute(delete(DiagramFavorite))
    await db.execute(delete(DiagramGroup).where(DiagramGroup.id == group_id))
    await db.execute(delete(Diagram).where(Diagram.id == diag_id))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    restored_group = (
        await db.execute(select(DiagramGroup).where(DiagramGroup.id == group_id))
    ).scalar_one()
    assert restored_group.name == "Domain A"
    assert restored_group.color == "#60a5fa"
    assert restored_group.created_by == user.id

    members = (await db.execute(select(diagram_group_members))).all()
    assert any(m.diagram_id == diag_id and m.group_id == group_id for m in members)

    favs = (await db.execute(select(DiagramFavorite))).scalars().all()
    assert favs == []


async def test_bo_diagram_transfers_without_generic_associations(db):
    from app.models.diagram import diagram_cards
    from app.models.diagram_favorite import DiagramFavorite
    from app.models.diagram_group import DiagramGroup, diagram_group_members

    user = await create_user(db)
    await create_card_type(db, key="DataObject")
    card = await create_card(db, card_type="DataObject", name="Customer")
    saved_data = {
        "snapshot_revision": str(uuid.uuid4()),
        "nodes": {
            str(card.id): {
                "id": str(card.id),
                "name": card.name,
                "subtype": None,
                "isPersonalData": False,
                "isPaymentData": False,
            }
        },
        "edges": {},
        "positions": {str(card.id): {"x": 3, "y": 4}},
        "application_links": {},
    }
    diagram = Diagram(
        id=BO_RELATIONSHIP_DIAGRAM_ID,
        name="BO Relationship",
        kind=BO_RELATIONSHIP_KIND,
        data=saved_data,
    )
    group = DiagramGroup(name="Domain", color="#60a5fa", sort_order=0, created_by=user.id)
    db.add_all([diagram, group])
    await db.flush()
    db.add(DiagramFavorite(user_id=user.id, diagram_id=diagram.id))
    await db.execute(diagram_cards.insert().values(diagram_id=diagram.id, card_id=card.id))
    await db.execute(
        diagram_group_members.insert().values(diagram_id=diagram.id, group_id=group.id)
    )
    await db.flush()

    bundle = parse_bundle(await build_bundle(db))
    assert any(row["kind"] == BO_RELATIONSHIP_KIND for row in bundle.rows("Diagrams"))
    assert "DiagramFavorites" not in bundle.sheets
    for sheet in ("DiagramCards", "DiagramGroupMembers"):
        assert not bundle.rows(sheet)

    await db.execute(delete(DiagramFavorite))
    await db.execute(delete(diagram_cards))
    await db.execute(delete(diagram_group_members))
    diagram.data = {}
    await db.flush()
    bundle.sheets["DiagramFavorites"] = [
        {"id": str(uuid.uuid4()), "diagram_id": str(diagram.id), "user_id__email": user.email}
    ]
    bundle.sheets["DiagramCards"] = [
        {"diagram_id": str(diagram.id), "card_type": card.type, "card_ref": card.name}
    ]
    bundle.sheets["DiagramGroupMembers"] = [
        {"diagram_id": str(diagram.id), "group_id": str(group.id)}
    ]
    result = await apply_selected(
        db,
        bundle,
        user,
        sheets={"Diagrams", "DiagramFavorites", "DiagramCards", "DiagramGroupMembers"},
        dry_run=False,
    )
    assert next(section for section in result.sections if section.sheet == "Diagrams").updated == 1
    favorites = next(section for section in result.sections if section.sheet == "DiagramFavorites")
    assert favorites.skip_reasons == {"instance_local": 1}
    assert favorites.conflict == favorites.failed == 0
    await db.refresh(diagram)
    assert diagram.data["snapshot_revision"]
    assert diagram.data["snapshot_revision"] != saved_data["snapshot_revision"]
    assert {key: value for key, value in diagram.data.items() if key != "snapshot_revision"} == {
        key: value for key, value in saved_data.items() if key != "snapshot_revision"
    }
    assert not (await db.execute(select(DiagramFavorite))).scalars().all()
    assert not (await db.execute(select(diagram_cards))).all()
    assert not (await db.execute(select(diagram_group_members))).all()


async def test_bookmark_column_state_roundtrips(db):
    """A saved view's AG Grid column layout (order/width/pinning) survives an
    export → delete → import round-trip via the generic entity engine."""
    from app.models.bookmark import Bookmark

    user = await create_user(db, email="bm-ws@test.com", role="admin")
    column_state = [
        {"colId": "core_name", "width": 240, "pinned": "left"},
        {"colId": "core_type", "width": 140},
        {"colId": "attr_costTotalAnnual", "width": 160, "hide": True},
    ]
    bm = Bookmark(
        user_id=user.id,
        name="Layout View",
        visibility="shared",
        card_type="Application",
        filters={"types": ["Application"]},
        columns=["core_name", "core_type"],
        column_state=column_state,
    )
    db.add(bm)
    await db.flush()
    bm_id = bm.id

    raw = await build_bundle(db)

    await db.execute(delete(Bookmark).where(Bookmark.id == bm_id))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    restored = (await db.execute(select(Bookmark).where(Bookmark.id == bm_id))).scalar_one()
    assert restored.column_state == column_state
    assert restored.columns == ["core_name", "core_type"]


async def test_bookmark_query_and_provenance_roundtrip(db):
    """A query view's card query (keys only) and its provenance pair survive
    an export → delete → import round-trip by introspection, verbatim."""
    from app.models.bookmark import Bookmark

    user = await create_user(db, email="bm-q@test.com", role="admin")
    query = {
        "type": "Organization",
        "related": [
            {
                "relation": "relOrgToApp",
                "type": "Application",
                "where": {"lifecycle_phase": ["active"]},
            }
        ],
    }
    bm = Bookmark(
        user_id=user.id,
        name="Query View",
        visibility="shared",
        card_type="Organization",
        filters={"types": ["Organization"]},
        query=query,
        created_via="mcp",
        updated_via="mcp",
    )
    db.add(bm)
    await db.flush()
    bm_id = bm.id

    raw = await build_bundle(db)

    await db.execute(delete(Bookmark).where(Bookmark.id == bm_id))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    restored = (await db.execute(select(Bookmark).where(Bookmark.id == bm_id))).scalar_one()
    assert restored.query == query
    assert restored.created_via == "mcp"


async def test_bookmark_query_tags_follow_the_tag_and_an_unknown_one_is_dropped(db):
    """A query view naming a tag lands on the tag's *new* id after the tag is
    re-created on import; a tag id the bundle does not carry is dropped (it
    would refuse the view on open), and a ``where`` left empty goes with it."""
    from app.models.bookmark import Bookmark
    from app.models.tag import Tag, TagGroup

    user = await create_user(db, email="bm-qt@test.com", role="admin")
    group = TagGroup(name="Hosting QT", mode="multi")
    db.add(group)
    await db.flush()
    tag = Tag(tag_group_id=group.id, name="Cloud QT")
    db.add(tag)
    await db.flush()
    unknown = "12345678-1234-4234-8234-123456789abc"
    bm = Bookmark(
        user_id=user.id,
        name="Tagged Query View",
        visibility="shared",
        card_type="Organization",
        filters={"types": ["Organization"]},
        query={
            "type": "Organization",
            "related": [
                {
                    "relation": "relOrgToApp",
                    "type": "Application",
                    "where": {"tags": [str(tag.id), unknown], "lifecycle_phase": ["active"]},
                    "related": [
                        {
                            "relation": "relAppToITC",
                            "type": "ITComponent",
                            "where": {"tags": [unknown]},
                        }
                    ],
                }
            ],
        },
    )
    db.add(bm)
    await db.flush()
    bm_id, old_tag_id = bm.id, tag.id

    raw = await build_bundle(db)

    await db.execute(delete(Bookmark).where(Bookmark.id == bm_id))
    await db.execute(delete(TagGroup).where(TagGroup.id == group.id))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    new_tag = (await db.execute(select(Tag).where(Tag.name == "Cloud QT"))).scalar_one()
    assert new_tag.id != old_tag_id
    restored = (await db.execute(select(Bookmark).where(Bookmark.id == bm_id))).scalar_one()
    assert restored.query == {
        "type": "Organization",
        "related": [
            {
                "relation": "relOrgToApp",
                "type": "Application",
                "where": {"tags": [str(new_tag.id)], "lifecycle_phase": ["active"]},
                "related": [{"relation": "relAppToITC", "type": "ITComponent"}],
            }
        ],
    }


async def test_bookmark_query_cards_follow_the_card_and_an_unknown_one_is_dropped(db):
    """A query view picking a card lands on the card's *new* id after the card
    is re-created on import; a card id the bundle does not carry is dropped,
    and ``include_descendants`` goes with a ``cards`` list left empty."""
    from app.models.bookmark import Bookmark

    user = await create_user(db, email="bm-qc@test.com", role="admin")
    await create_card_type(db, key="Organization", label="Organization")
    await create_card_type(db, key="Application", label="Application")
    org = await create_card(db, card_type="Organization", name="Picked Org QC", user_id=user.id)
    app = await create_card(db, card_type="Application", name="Picked App QC", user_id=user.id)
    unknown = "12345678-1234-4234-8234-123456789abd"
    bm = Bookmark(
        user_id=user.id,
        name="Picked Query View",
        visibility="shared",
        card_type="Organization",
        filters={"types": ["Organization"]},
        query={
            "type": "Organization",
            "where": {"cards": [str(org.id)], "include_descendants": True},
            "related": [
                {
                    "relation": "relOrgToApp",
                    "type": "Application",
                    "where": {"cards": [unknown], "include_descendants": True},
                },
                {
                    "relation": "relOrgToApp",
                    "type": "Application",
                    "where": {"cards": [unknown, str(app.id)]},
                },
            ],
        },
    )
    db.add(bm)
    await db.flush()
    bm_id, old_ids = bm.id, {org.id, app.id}

    raw = await build_bundle(db)

    await db.execute(delete(Bookmark).where(Bookmark.id == bm_id))
    await db.execute(delete(Card).where(Card.id.in_(old_ids)))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    new_org = (await db.execute(select(Card).where(Card.name == "Picked Org QC"))).scalar_one()
    new_app = (await db.execute(select(Card).where(Card.name == "Picked App QC"))).scalar_one()
    assert {new_org.id, new_app.id}.isdisjoint(old_ids)
    restored = (await db.execute(select(Bookmark).where(Bookmark.id == bm_id))).scalar_one()
    assert restored.query == {
        "type": "Organization",
        "where": {"cards": [str(new_org.id)], "include_descendants": True},
        "related": [
            {"relation": "relOrgToApp", "type": "Application"},
            {
                "relation": "relOrgToApp",
                "type": "Application",
                "where": {"cards": [str(new_app.id)]},
            },
        ],
    }


async def test_a_stacked_bookmark_query_follows_the_cards_on_every_line(db):
    """An ``any_of`` view over two card types round-trips with the picks of
    every line on the cards' *new* ids, an unknown pick dropped and its
    negated hop removed, every line kept."""
    from app.models.bookmark import Bookmark

    user = await create_user(db, email="bm-qs@test.com", role="admin")
    await create_card_type(db, key="Organization", label="Organization")
    await create_card_type(db, key="Application", label="Application")
    org = await create_card(db, card_type="Organization", name="Stack Org QS", user_id=user.id)
    app = await create_card(db, card_type="Application", name="Stack App QS", user_id=user.id)
    unknown = "12345678-1234-4234-8234-123456789abe"
    bm = Bookmark(
        user_id=user.id,
        name="Stacked Query View",
        visibility="shared",
        card_type=None,
        filters={"types": ["Application", "Organization"]},
        query={
            "any_of": [
                {
                    "all_of": [
                        {"type": "Application", "where": {"cards": [str(app.id)]}},
                        {
                            "type": "Application",
                            "related": [
                                {
                                    "relation": "relOrgToApp",
                                    "type": "Organization",
                                    "where": {"cards": [unknown]},
                                    "negate": True,
                                }
                            ],
                        },
                    ]
                },
                {"type": "Organization", "where": {"cards": [str(org.id), unknown]}},
            ]
        },
    )
    db.add(bm)
    await db.flush()
    bm_id, old_ids = bm.id, {org.id, app.id}

    raw = await build_bundle(db)

    await db.execute(delete(Bookmark).where(Bookmark.id == bm_id))
    await db.execute(delete(Card).where(Card.id.in_(old_ids)))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    new_org = (await db.execute(select(Card).where(Card.name == "Stack Org QS"))).scalar_one()
    new_app = (await db.execute(select(Card).where(Card.name == "Stack App QS"))).scalar_one()
    assert {new_org.id, new_app.id}.isdisjoint(old_ids)
    restored = (await db.execute(select(Bookmark).where(Bookmark.id == bm_id))).scalar_one()
    assert restored.card_type is None
    assert restored.filters == {"types": ["Application", "Organization"]}
    assert restored.query == {
        "any_of": [
            {
                "all_of": [
                    {"type": "Application", "where": {"cards": [str(new_app.id)]}},
                    {"type": "Application"},
                ]
            },
            {"type": "Organization", "where": {"cards": [str(new_org.id)]}},
        ]
    }


async def test_resource_types_roundtrip(db):
    """A custom link type / file category survives an export → delete →
    import round-trip, keyed by (kind, key)."""
    from app.models.resource_type import ResourceType

    user = await create_user(db, email="rt-ws@test.com", role="admin")
    db.add(
        ResourceType(
            kind="link_type",
            key="runbook",
            label="Runbook",
            icon="menu_book",
            is_enabled=True,
            built_in=False,
            sort_order=150,
            translations={"fr": "Runbook"},
        )
    )
    db.add(
        ResourceType(
            kind="file_category",
            key="invoices",
            label="Invoices",
            icon=None,
            is_enabled=False,
            built_in=False,
            sort_order=200,
            translations={},
        )
    )
    await db.flush()

    raw = await build_bundle(db)

    await db.execute(delete(ResourceType).where(ResourceType.built_in.is_(False)))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    rows = {(r.kind, r.key): r for r in (await db.execute(select(ResourceType))).scalars().all()}
    assert ("link_type", "runbook") in rows
    assert rows[("link_type", "runbook")].icon == "menu_book"
    assert rows[("link_type", "runbook")].translations.get("fr") == "Runbook"
    assert ("file_category", "invoices") in rows
    assert rows[("file_category", "invoices")].is_enabled is False


async def test_data_quality_recomputed_after_import(db):
    """Imported cards run calculations and are scored AFTER their relations
    land — a relation-dependent formula must see the imported relations (not
    an empty landscape), and a card whose mandatory relation is satisfied by
    the bundle must not be penalised for being scored mid-import (discussion
    #667: dashboard completion drift)."""
    user = await create_user(db, email="dq@test.com", role="admin")

    card_types = [
        {c: None for c in exp.CARD_TYPE_COLUMNS}
        | {
            "key": "Widget",
            "label": "Widget",
            "icon": "widgets",
            "color": "#123456",
            "has_hierarchy": False,
            "has_successors": False,
            "subtypes": [],
            "fields_schema": [
                {
                    "section": "Main",
                    "fields": [
                        {"key": "linkCount", "label": "Links", "type": "number", "weight": 1}
                    ],
                }
            ],
            "stakeholder_roles": [],
            "section_config": {},
            "built_in": False,
            "is_hidden": False,
            "sort_order": 0,
            "translations": {},
        }
    ]
    calculations = [
        {
            "name": "link count",
            "description": None,
            "target_type_key": "Widget",
            "target_field_key": "linkCount",
            "formula": "relation_count.widget_link",
            "is_active": True,
            "execution_order": 0,
        }
    ]
    relation_types = [
        {c: None for c in exp.RELATION_TYPE_COLUMNS}
        | {
            "key": "widget_link",
            "label": "links to",
            "reverse_label": "linked from",
            "source_type_key": "Widget",
            "target_type_key": "Widget",
            "cardinality": "n:m",
            "attributes_schema": [],
            "built_in": False,
            "is_hidden": False,
            "sort_order": 0,
            "translations": {},
            "source_visible": True,
            "source_mandatory": True,  # every Widget needs an outgoing link
            "target_visible": True,
            "target_mandatory": False,
        }
    ]

    def _card(name: str) -> dict:
        return {
            "type": "Widget",
            "name": name,
            "parent_path": "",
            "subtype": None,
            "description": f"{name} description",
            "external_id": None,
            "alias": None,
            "approval_status": "DRAFT",
            "status": "ACTIVE",
            "lifecycle": {"active": "2026-01-01"},
            "attributes": {},
        }

    relations = [
        {
            "type": "widget_link",
            "source_type": "Widget",
            "source_ref": "Alpha",
            "target_type": "Widget",
            "target_ref": "Beta",
            "description": None,
            "attributes": {},
        }
    ]
    calc_section = next(s for s in schema.CONFIG_SECTIONS if s.sheet == schema.SHEET_CALCULATIONS)
    raw = _make_bundle(
        {
            schema.SHEET_CARD_TYPES: (exp.CARD_TYPE_COLUMNS, exp.CARD_TYPE_JSON, card_types),
            schema.SHEET_RELATION_TYPES: (
                exp.RELATION_TYPE_COLUMNS,
                exp.RELATION_TYPE_JSON,
                relation_types,
            ),
            schema.SHEET_CALCULATIONS: (
                calc_section.columns,
                calc_section.json_columns,
                calculations,
            ),
            schema.SHEET_CARDS: (exp.CARD_COLUMNS, exp.CARD_JSON, [_card("Alpha"), _card("Beta")]),
            schema.SHEET_RELATIONS: (exp.RELATION_COLUMNS, exp.RELATION_JSON, relations),
        }
    )

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert result.total_conflict == 0, result.as_dict()

    alpha = (await db.execute(select(Card).where(Card.name == "Alpha"))).scalar_one()
    beta = (await db.execute(select(Card).where(Card.name == "Beta"))).scalar_one()

    # The relation-dependent calculation ran AFTER the relation landed —
    # running it during the cards pass would have written 0 for both cards.
    assert alpha.attributes.get("linkCount") == 1
    assert beta.attributes.get("linkCount") == 1

    # Alpha: linkCount field + description + lifecycle + satisfied mandatory
    # relation = 4/4. Scoring during the cards pass would yield 50.0.
    assert alpha.data_quality == 100.0
    # Beta has no outgoing widget_link, so its relations bucket stays open.
    assert beta.data_quality == 75.0

    # The stored score matches a fresh recompute — no drift left behind.
    from app.services.data_quality import calc_data_quality

    assert alpha.data_quality == await calc_data_quality(db, alpha)
    assert beta.data_quality == await calc_data_quality(db, beta)


async def test_compliance_findings_roundtrip(db):
    """Compliance findings + the analysis runs they reference transfer;
    unreferenced (vendor/duplicate/architect) runs stay instance-local."""
    from app.models.turbolens import TurboLensAnalysisRun, TurboLensComplianceFinding

    user = await create_user(db, email="grc@test.com", role="admin")
    await create_card_type(db, key="Application", label="Application")
    card = await create_card(db, card_type="Application", name="Regulated App", user_id=user.id)

    run = TurboLensAnalysisRun(
        analysis_type="compliance", status="completed", results={"n": 1}, created_by=user.id
    )
    vendor_run = TurboLensAnalysisRun(analysis_type="vendor", status="completed", results={})
    db.add_all([run, vendor_run])
    await db.flush()
    finding = TurboLensComplianceFinding(
        run_id=run.id,
        last_seen_run_id=run.id,
        regulation="gdpr",
        regulation_article="Art. 32",
        card_id=card.id,
        requirement="Security of processing",
        status="gap",
        severity="high",
        gap_description="No encryption at rest",
        finding_key="k1",
        decision="accepted",
        reviewed_by=user.id,
    )
    db.add(finding)
    await db.flush()
    run_id, finding_id = run.id, finding.id

    raw = await build_bundle(db)
    bundle = parse_bundle(raw)

    # Only the run referenced by a finding is exported.
    run_rows = bundle.rows("TurbolensAnalysisRuns")
    assert [r["id"] for r in run_rows] == [str(run_id)]
    finding_rows = bundle.rows("ComplianceFindings")
    assert len(finding_rows) == 1
    assert finding_rows[0]["card_id__ref"] == "Regulated App"
    assert finding_rows[0]["reviewed_by__email"] == "grc@test.com"

    # Delete, re-import, and verify a faithful restore.
    await db.execute(
        delete(TurboLensComplianceFinding).where(TurboLensComplianceFinding.id == finding_id)
    )
    await db.execute(delete(TurboLensAnalysisRun).where(TurboLensAnalysisRun.id == run_id))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert result.total_conflict == 0, result.as_dict()

    restored = (
        await db.execute(
            select(TurboLensComplianceFinding).where(TurboLensComplianceFinding.id == finding_id)
        )
    ).scalar_one()
    assert restored.run_id == run_id  # intra-module FK preserved verbatim
    assert restored.card_id == card.id  # card FK resolved by ref
    assert restored.reviewed_by == user.id  # user FK remapped by email
    assert restored.decision == "accepted"
    assert restored.severity == "high"
    restored_run = (
        await db.execute(select(TurboLensAnalysisRun).where(TurboLensAnalysisRun.id == run_id))
    ).scalar_one()
    assert restored_run.results == {"n": 1}

    # Idempotent re-apply.
    result2 = await apply_bundle(db, parse_bundle(raw), user)
    findings_section = next(s for s in result2.sections if s.sheet == "ComplianceFindings")
    assert findings_section.created == 0 and findings_section.skipped == 1


async def test_unresolved_required_user_fk_is_conflict(db):
    """A row whose NOT-NULL user FK can't be matched by email is reported as a
    conflict and skipped — it must not abort the whole import with an
    IntegrityError at flush time."""
    from app.models.bookmark import Bookmark
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    user = await create_user(db, email="importer2@test.com", role="admin")
    bm_section = next(s for s in ENTITY_SECTIONS if s.sheet == "Bookmarks")
    row = {c: None for c in bm_section.header()} | {
        "id": "8a1c2f34-0000-4000-8000-000000000001",
        "name": "Ghost View",
        "visibility": "private",
        "workspace_content": True,
        "is_default": False,
        "odata_enabled": False,
        "user_id__email": "ghost@nowhere.example",  # no Users sheet → unresolvable
    }
    raw = _make_bundle(
        {"Bookmarks": (tuple(bm_section.header()), frozenset(), [row])},
    )

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    bm = next(s for s in result.sections if s.sheet == "Bookmarks")
    assert bm.conflict == 1 and bm.created == 0
    assert any("ghost@nowhere.example" in e for e in bm.errors)
    assert (await db.execute(select(Bookmark).where(Bookmark.name == "Ghost View"))).first() is None


async def test_process_flow_withdrawal_roundtrips(db):
    """A withdrawn process flow keeps its withdrawal metadata across a transfer.

    ``withdrawn_by`` is an instance-local user UUID, so it has to be declared in
    the section's ``user_fk_columns`` and travel as an email — otherwise the
    withdrawal loses its attribution on the target instance and the audit trail
    silently becomes anonymous. The three scalar columns come along via
    introspection.
    """
    from datetime import datetime

    from app.models.process_flow_version import ProcessFlowVersion
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    section = next(s for s in ENTITY_SECTIONS if s.sheet == "ProcessFlowVersions")
    assert "withdrawn_by" in section.user_fk_columns

    user = await create_user(db, email="quality@test.com", role="admin")
    await create_card_type(db, key="BusinessProcess", label="Business Process")
    process = await create_card(
        db, card_type="BusinessProcess", name="Withdrawn Process", user_id=user.id
    )
    now = datetime.now(UTC)
    db.add(
        ProcessFlowVersion(
            process_id=process.id,
            status="withdrawn",
            revision=3,
            bpmn_xml="<bpmn>x</bpmn>",
            approved_by=user.id,
            approved_at=now,
            withdrawn_by=user.id,
            withdrawn_at=now,
            withdrawal_reason="Approved by mistake, wrong revision",
        )
    )
    await db.flush()

    raw = await build_bundle(db)
    await db.execute(delete(ProcessFlowVersion))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    restored = (await db.execute(select(ProcessFlowVersion))).scalars().all()
    assert len(restored) == 1
    v = restored[0]
    assert v.status == "withdrawn"
    assert v.withdrawal_reason == "Approved by mistake, wrong revision"
    assert v.withdrawn_by == user.id
    assert v.withdrawn_at is not None
    # The original approval survives the transfer intact.
    assert v.approved_by == user.id


async def test_bookmark_shares_stay_local_across_reimports(db):
    """A workspace ZIP neither removes existing grants nor restores deleted grants."""
    from app.models.bookmark import Bookmark, bookmark_shares

    owner = await create_user(db, email="owner-bm@test.com", role="admin")
    peer = await create_user(db, email="peer-bm@test.com", role="member")
    bm = Bookmark(user_id=owner.id, name="Shared View", visibility="private")
    db.add(bm)
    await db.flush()
    await db.execute(
        bookmark_shares.insert().values(bookmark_id=bm.id, user_id=peer.id, can_edit=True)
    )
    await db.flush()

    raw = await build_bundle(db)
    with parse_bundle(raw) as bundle:
        assert "BookmarkShares" not in bundle.sheets
        assert "BookmarkShares" not in bundle.manifest["sections"]
        result = await apply_bundle(db, bundle, owner)
    assert result.total_failed == 0, result.as_dict()
    existing = (await db.execute(select(bookmark_shares))).all()
    assert [(r.bookmark_id, r.user_id, r.can_edit) for r in existing] == [(bm.id, peer.id, True)]

    await db.execute(delete(bookmark_shares))
    await db.flush()

    for _ in range(2):
        with parse_bundle(raw) as bundle:
            result = await apply_bundle(db, bundle, owner)
        assert result.total_failed == 0, result.as_dict()
        assert not any(s.sheet == "BookmarkShares" for s in result.sections)
        assert (await db.execute(select(bookmark_shares))).all() == []


async def test_transfer_out_exposes_source_app_version():
    """The import API surfaces the bundle's source app version for the
    advisory version check in the preview UI."""
    from app.api.v1.workspace import _to_out
    from app.models.workspace_transfer import WorkspaceTransfer

    t = WorkspaceTransfer(
        filename="x.zip", status="previewed", source_app_version="1.62.3", format_version="1"
    )
    out = _to_out(t)
    assert out.source_app_version == "1.62.3"


async def test_import_cannot_reintroduce_legacy_permission_keys(db):
    """A bundle exported from a pre-024 instance must not re-poison a repaired one.

    The generic config applier writes ``permissions`` straight onto the model,
    bypassing the Pydantic validators that forgive these keys — so without the
    normaliser an old bundle would put ``card.quality_seal`` back and break the
    target's stakeholder-role editor again, with a key its admin cannot see.

    The stale key is seeded **before** the export so the bundle itself carries
    it, and the row is deleted before the import so the applier has to take its
    create path: asserting on a row the bundle merely failed to change would
    pass without the normaliser doing anything at all.
    """
    from app.models.card_type import CardType
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition

    user = await create_user(db, email="legacy-perms-ws@test.com", role="admin")
    db.add(
        CardType(
            key="Application",
            label="Application",
            icon="apps",
            color="#0f7eb5",
            fields_schema=[],
        )
    )
    await db.flush()
    db.add(
        StakeholderRoleDefinition(
            card_type_key="Application",
            key="responsible",
            label="Responsible",
            color="#ff0000",
            permissions={"card.view": True, "card.quality_seal": True},
        )
    )
    await db.flush()

    raw = await build_bundle(db)
    # Prove the bundle really carries the stale key, so the assertions below
    # test the normaliser rather than an export that quietly dropped it.
    exported = parse_bundle(raw).rows(schema.SHEET_STAKEHOLDER_ROLES)
    assert any("card.quality_seal" in str(r.get("permissions", "")) for r in exported)

    await db.execute(
        delete(StakeholderRoleDefinition).where(StakeholderRoleDefinition.key == "responsible")
    )
    await db.flush()

    bundle = parse_bundle(raw)
    bundle.manifest["app_version"] = "2.214.0"
    result = await apply_bundle(db, bundle, user)
    assert result.total_failed == 0, result.as_dict()

    stored = (
        await db.execute(
            select(StakeholderRoleDefinition.permissions).where(
                StakeholderRoleDefinition.card_type_key == "Application",
                StakeholderRoleDefinition.key == "responsible",
            )
        )
    ).scalar_one()
    assert "card.quality_seal" not in stored
    assert stored == {"card.view": True, "card.edit_costs": False}


_PRE_COSTS_ROLES = {
    "responsible": {"card.view": True, "card.edit": True},
    "observer": {"card.view": True},
    "auditor": {},
}


@pytest.mark.parametrize(
    ("version", "fork", "expected"),
    [
        ("2.205.3", False, True),
        ("2.206.0", False, False),
        ("2.207.1", False, False),
        ("2.206.0", True, True),
        ("2.207.1", True, True),
        ("2.208.0", True, False),
        ("2.208.0", False, False),
        ("test", True, False),
        (None, True, False),
    ],
)
async def test_bundle_cost_permission_transition_depends_on_exporter(version, fork, expected):
    from app.services.workspace_io import schema
    from app.services.workspace_io.applier import _predates_view_costs

    manifest = {"format_version": "1"}
    if version is not None:
        manifest["app_version"] = version
    sheets = {schema.SHEET_COST_ITEM_TYPES: []} if fork else {}
    assert (
        _predates_view_costs(bundle_io.WorkspaceBundle(manifest=manifest, sheets=sheets))
        is expected
    )


@pytest.mark.parametrize("wipe", [True, False])
async def test_an_older_bundle_keeps_the_cost_access_its_roles_had(db, wipe):
    """Before 2.206.0 upstream and 2.208.0 in this fork, roles showed costs (#1412).

    A bundle exported then carries no ``card.view_costs`` — the key did not
    exist — so importing it verbatim would take cost access away from every
    owner. The importer fills the key the way migration 195 did on an upgraded
    install: on for every role, off for Observer.
    """
    stored = await reimported_role_permissions(
        db, _PRE_COSTS_ROLES, app_version="2.205.3", wipe=wipe
    )
    assert stored == {
        "responsible": {"card.view": True, "card.edit": True, "card.view_costs": True},
        "observer": {"card.view": True, "card.view_costs": False},
        "auditor": {"card.view_costs": True},
    }


@pytest.mark.parametrize(
    "app_version",
    ["2.206.0", "2.206.1", "3.0.0", "10.0.0", "0.0.0-dev", "2.205.3-dev", "test", "", None],
)
async def test_a_bundle_that_is_not_older_is_taken_at_its_word(db, app_version):
    # A role created since the key exists has no entry until an admin ticks
    # it, and that means "no costs". Only a bundle that says it is older gets
    # the fill — never one from this release on, nor one that names no version
    # (a content pack, a hand-built bundle).
    stored = await reimported_role_permissions(db, _PRE_COSTS_ROLES, app_version=app_version)
    assert stored == _PRE_COSTS_ROLES


@pytest.mark.parametrize("app_version", ["2.205.99", "2.9.0", "1.999.999", "0.6.0"])
async def test_every_release_before_the_key_counts_as_older(db, app_version):
    # Compared as numbers: "2.9.0" and "1.999.999" are older than 2.206.0.
    stored = await reimported_role_permissions(
        db, {"responsible": {"card.view": True}}, app_version=app_version
    )
    assert stored == {"responsible": {"card.view": True, "card.view_costs": True}}


async def test_an_older_bundle_never_overrides_a_stated_choice(db):
    stored = await reimported_role_permissions(
        db,
        {"responsible": {"card.view_costs": False}, "observer": {"card.view_costs": True}},
        app_version="2.205.3",
    )
    assert stored == {
        "responsible": {"card.view_costs": False},
        "observer": {"card.view_costs": True},
    }


@pytest.mark.parametrize("wipe", [True, False])
@pytest.mark.parametrize("app_version", ["2.206.0", "2.207.1"])
async def test_old_fork_bundle_preserves_stakeholder_cost_access(db, wipe, app_version):
    stored = await reimported_role_permissions(
        db, _PRE_COSTS_ROLES, app_version=app_version, wipe=wipe, fork=True
    )
    assert stored == {
        "responsible": {
            "card.view": True,
            "card.edit": True,
            "card.view_costs": True,
            "card.view_licenses": True,
        },
        "observer": {"card.view": True, "card.view_costs": False, "card.view_licenses": False},
        "auditor": {"card.view_costs": True, "card.view_licenses": True},
    }


async def test_old_fork_bundle_preserves_explicit_cost_choices(db):
    stored = await reimported_role_permissions(
        db,
        {"responsible": {"card.view_costs": False}, "observer": {"card.view_costs": True}},
        app_version="2.207.1",
        fork=True,
    )
    assert stored == {
        "responsible": {"card.view_costs": False, "card.view_licenses": True},
        "observer": {"card.view_costs": True, "card.view_licenses": False},
    }


async def test_old_fork_bundle_preserves_explicit_license_choices(db):
    stored = await reimported_role_permissions(
        db,
        {"responsible": {"card.view_licenses": False}, "observer": {"card.view_licenses": True}},
        app_version="2.207.1",
        fork=True,
    )
    assert stored == {
        "responsible": {"card.view_costs": True, "card.view_licenses": False},
        "observer": {"card.view_costs": False, "card.view_licenses": True},
    }


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2.205.3", (2, 205, 3)),
        ("2.206.0", (2, 206, 0)),
        ("10.20.30", (10, 20, 30)),
        ("2.206.0-rc1", None),
        ("0.0.0-dev", None),
        ("2.205.3 ", None),
        ("2.205.3.1", None),
        ("test", None),
        ("2.206", None),
        ("v2.206.0", None),
        ("", None),
        (None, None),
    ],
)
async def test_bundle_app_version(raw, expected):
    manifest = {"format_version": "1"}
    if raw is not None:
        manifest["app_version"] = raw
    assert bundle_io.WorkspaceBundle(manifest=manifest, sheets={}).app_version == expected


async def test_the_release_that_added_the_key_is_the_one_the_importer_compares_to():
    """``VIEW_COSTS_SINCE`` is a copy of the release that shipped
    ``card.view_costs``. If that release is renumbered (another change takes
    the version first), a bundle from the release in between would be read as
    "not older" and its owner roles would lose cost access on import with every
    other test still green — so the constant is pinned to the changelog."""
    from pathlib import Path

    from app.services.workspace_io.applier import VIEW_COSTS_SINCE

    changelog = (Path(__file__).resolve().parents[3] / "CHANGELOG.md").read_text()
    heading = "## [{}.{}.{}]".format(*VIEW_COSTS_SINCE)
    assert changelog.count(heading) == 1, f"no changelog entry for {heading}"
    section = changelog.split(heading, 1)[1].split("\n## [", 1)[0]
    assert "card.view_costs" in section


async def test_a_bundle_without_a_manifest_version_has_none():
    assert bundle_io.WorkspaceBundle(manifest={}, sheets={}).app_version is None


async def test_import_renames_legacy_app_permission_keys(db):
    """A bundle from a pre-033 instance must not reintroduce the old app names.

    This is the path no migration is watching: the config applier writes
    ``roles.permissions`` straight onto the model, bypassing the RoleCreate /
    RoleUpdate validators, so an old bundle would put ``subscriptions.view``
    back into a repaired database and break its roles admin.

    Renamed, not dropped — the opposite of the card-level keys — because each
    one still maps to a live permission, so discarding it would silently revoke
    access the role actually had. Note the seeded value is ``False``: that is
    what proves the value is carried across rather than the key merely being
    re-added as a grant.
    """
    from app.models.role import Role

    user = await create_user(db, email="legacy-app-perms-ws@test.com", role="admin")
    db.add(
        Role(
            key="auditor",
            label="Auditor",
            permissions={"inventory.view": True, "subscriptions.view": False},
            is_system=False,
        )
    )
    await db.flush()

    raw = await build_bundle(db)
    exported = parse_bundle(raw).rows(schema.SHEET_ROLES)
    assert any("subscriptions.view" in str(r.get("permissions", "")) for r in exported)

    await db.execute(delete(Role).where(Role.key == "auditor"))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    stored = (await db.execute(select(Role.permissions).where(Role.key == "auditor"))).scalar_one()
    assert "subscriptions.view" not in stored
    assert stored == {"inventory.view": True, "stakeholders.view": False}


async def test_import_accepts_multiple_relation_types_per_pair(db):
    """A bundle may carry several relation types on one ordered card-type pair.

    The applier used to re-enforce a one-type-per-pair rule and skip the extra
    rows as conflicts, so a workspace that legitimately modelled "owns" and
    "uses" separately lost one of them on every transfer.
    """
    user = await create_user(db, email="wsmulti@test.com", role="admin")

    card_types = [
        {c: None for c in exp.CARD_TYPE_COLUMNS}
        | {
            "key": "Widget",
            "label": "Widget",
            "icon": "category",
            "color": "#123456",
            "category": "Application & Data",
            "has_hierarchy": False,
            "subtypes": [],
            "fields_schema": [],
            "stakeholder_roles": [],
            "section_config": {},
            "built_in": False,
            "is_hidden": False,
            "sort_order": 0,
            "translations": {},
        }
    ]

    def _rel_type(key: str, label: str, reverse: str) -> dict:
        return {c: None for c in exp.RELATION_TYPE_COLUMNS} | {
            "key": key,
            "label": label,
            "reverse_label": reverse,
            "source_type_key": "Widget",
            "target_type_key": "Widget",
            "cardinality": "n:m",
            "attributes_schema": [],
            "built_in": False,
            "is_hidden": False,
            "sort_order": 0,
            "translations": {},
            "source_visible": True,
            "source_mandatory": False,
            "target_visible": True,
            "target_mandatory": False,
        }

    relation_types = [
        _rel_type("widget_uses", "uses", "is used by"),
        _rel_type("widget_owns", "owns", "is owned by"),
    ]

    raw = _make_bundle(
        {
            schema.SHEET_CARD_TYPES: (exp.CARD_TYPE_COLUMNS, exp.CARD_TYPE_JSON, card_types),
            schema.SHEET_RELATION_TYPES: (
                exp.RELATION_TYPE_COLUMNS,
                exp.RELATION_TYPE_JSON,
                relation_types,
            ),
        }
    )

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert result.total_conflict == 0, result.as_dict()

    stored = set(
        (
            await db.execute(
                select(RelationType.key).where(
                    RelationType.source_type_key == "Widget",
                    RelationType.target_type_key == "Widget",
                )
            )
        )
        .scalars()
        .all()
    )
    assert {"widget_uses", "widget_owns"} <= stored


async def test_card_type_role_permissions_roundtrip(db):
    """Per-card-type RBAC overrides must survive export → import.

    They are part of the metamodel, so cloning an instance has to carry them —
    otherwise the target comes up with the restriction silently lifted.
    """
    user = await create_user(db, email="rp@test.com", role="admin")
    await create_role(db, key="member", label="Member", permissions={"inventory.create": True})
    ct = await create_card_type(db, key="Application", label="Application")
    ct.role_permissions = {"member": {"inventory.create": False}}
    await db.flush()

    raw = await build_bundle(db)

    # Wipe the map, then re-import: the bundle must put it back.
    ct.role_permissions = {}
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    restored = (
        await db.execute(select(CardType).where(CardType.key == "Application"))
    ).scalar_one()
    assert restored.role_permissions == {"member": {"inventory.create": False}}


async def test_card_type_required_builtins_roundtrip(db):
    """The mandatory built-in attributes (#1527) live under the reserved
    ``section_config.__required`` key and must survive export → import, next
    to the layout keys around them."""
    user = await create_user(db, email="rb@test.com", role="admin")
    ct = await create_card_type(db, key="Application", label="Application")
    config = {
        "__required": ["description", "subtype"],
        "__dataQuality": {"stakeholders": 0, "subtype": 5},
        "lifecycle": {"hidden": True},
    }
    ct.section_config = config
    await db.flush()

    raw = await build_bundle(db)

    ct.section_config = {}
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    restored = (
        await db.execute(select(CardType).where(CardType.key == "Application"))
    ).scalar_one()
    assert restored.section_config == config


async def test_a_stakeholder_roles_required_flag_roundtrips(db):
    """A required stakeholder role (#1527) stays required after export →
    import, an unrequired one stays unrequired, and an older bundle without
    the column leaves the stored flag alone."""
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition
    from tests.conftest import create_stakeholder_role_def

    user = await create_user(db, email="rr@test.com", role="admin")
    await create_card_type(db, key="Application", label="Application")
    await create_stakeholder_role_def(db, key="sponsor", label="Sponsor", is_required=True)
    await create_stakeholder_role_def(db, key="owner", label="Owner")

    raw = await build_bundle(db)

    async def flags() -> dict[str, bool]:
        rows = await db.execute(
            select(StakeholderRoleDefinition.key, StakeholderRoleDefinition.is_required).where(
                StakeholderRoleDefinition.card_type_key == "Application"
            )
        )
        return dict(rows.all())

    for srd in (await db.execute(select(StakeholderRoleDefinition))).scalars().all():
        srd.is_required = srd.key == "owner"
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert await flags() == {"sponsor": True, "owner": False}

    # A bundle from before the column: nothing to say about it.
    bundle = parse_bundle(raw)
    for row in bundle.rows("StakeholderRoles"):
        row.pop("is_required", None)
    for srd in (await db.execute(select(StakeholderRoleDefinition))).scalars().all():
        srd.is_required = srd.key == "owner"
    await db.flush()
    result = await apply_bundle(db, bundle, user)
    assert result.total_failed == 0, result.as_dict()
    assert await flags() == {"sponsor": False, "owner": True}


async def test_hierarchy_link_labels_roundtrip(db):
    """The vocabulary AND each card's chosen label must survive a clone (#1100).

    Both live in **bespoke** sections, which the generic introspection engine
    does not cover — the column lists in `exporter.py` are the whole
    obligation, and nothing in CI catches an omission but this test.
    """
    user = await create_user(db, email="hl@test.com", role="admin")
    vocab = [{"key": "commercial", "label": "Commercial", "color": "#2889ff"}]
    ct = await create_card_type(db, key="Organization", label="Organization", has_hierarchy=True)
    ct.hierarchy_labels = vocab
    parent = await create_card(db, card_type="Organization", name="Company A")
    await db.flush()
    child = await create_card(
        db,
        card_type="Organization",
        name="Company B",
        parent_id=parent.id,
        parent_label="commercial",
    )
    await db.flush()

    raw = await build_bundle(db)

    # Wipe both, then re-import: the bundle must put them back. The card is
    # DELETED rather than blanked — the cards section is create-only (it skips
    # a row it can already resolve), so a surviving row would be skipped and
    # the assertion would prove nothing about what the bundle carried.
    ct.hierarchy_labels = []
    await db.execute(delete(Card).where(Card.id == child.id))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    restored_type = (
        await db.execute(select(CardType).where(CardType.key == "Organization"))
    ).scalar_one()
    assert restored_type.hierarchy_labels == vocab

    restored_child = (await db.execute(select(Card).where(Card.name == "Company B"))).scalar_one()
    assert restored_child.parent_label == "commercial"


async def test_card_type_bundle_without_the_column_keeps_the_default(db):
    """A bundle written before the column existed must not blank it.

    `role_permissions` is NOT NULL, so an older export (which carries no such
    column) has to leave the target's value alone rather than write NULL.
    """
    user = await create_user(db, email="old@test.com", role="admin")
    legacy_columns = tuple(c for c in exp.CARD_TYPE_COLUMNS if c != "role_permissions")
    card_types = [
        {c: None for c in legacy_columns}
        | {
            "key": "Widget",
            "label": "Widget",
            "icon": "widgets",
            "color": "#123456",
            "has_hierarchy": False,
            "has_successors": False,
            "subtypes": [],
            "fields_schema": [],
            "stakeholder_roles": [],
            "section_config": {},
            "built_in": False,
            "is_hidden": False,
            "sort_order": 0,
            "translations": {},
        }
    ]
    raw = _make_bundle(
        {
            schema.SHEET_CARD_TYPES: (
                legacy_columns,
                exp.CARD_TYPE_JSON,
                card_types,
            )
        }
    )
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    created = (await db.execute(select(CardType).where(CardType.key == "Widget"))).scalar_one()
    assert created.role_permissions == {}


async def test_process_message_flows_roundtrip(db):
    """A message flow keeps its own id on import; the process and Interface
    card FKs are re-resolved by card ref."""
    from app.models.process_message_flow import ProcessMessageFlow

    user = await create_user(db, email="bpm-flows@test.com", role="admin")
    await create_card_type(db, key="BusinessProcess", label="Business Process")
    await create_card_type(db, key="Interface", label="Interface")
    process = await create_card(db, card_type="BusinessProcess", name="O2C", user_id=user.id)
    iface = await create_card(db, card_type="Interface", name="Order API", user_id=user.id)

    flow = ProcessMessageFlow(
        process_id=process.id,
        bpmn_element_id="MessageFlow_1",
        name="Order",
        source_ref="Task_Send",
        target_ref="Participant_Supplier",
        source_name="Send order",
        target_name="Supplier",
        sequence_order=0,
        interface_id=iface.id,
    )
    db.add(flow)
    await db.flush()
    flow_id = flow.id

    raw = await build_bundle(db)

    await db.execute(delete(ProcessMessageFlow).where(ProcessMessageFlow.id == flow_id))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    restored = (
        await db.execute(select(ProcessMessageFlow).where(ProcessMessageFlow.id == flow_id))
    ).scalar_one()
    assert restored.process_id == process.id
    assert restored.interface_id == iface.id
    assert restored.target_name == "Supplier"


async def test_a_file_attachment_transfers_when_the_bundle_is_read_from_disk(db, tmp_path):
    """The lazy asset store has to work through the real entity engine.

    An import parses the bundle from its path and reads each asset only when
    the applier reaches its row, so this is the path a real import takes —
    ``parse_bundle(bytes)`` would not prove it.
    """
    from app.models.file_attachment import FileAttachment

    user = await create_user(db, email="lazy@test.com", role="admin")
    await create_card_type(db, key="Application", label="Application")
    card = await create_card(db, card_type="Application", name="Payroll", user_id=user.id)

    blob = b"%PDF-1.7\n" + b"contract bytes" * 500
    db.add(
        FileAttachment(
            card_id=card.id,
            name="contract.pdf",
            mime_type="application/pdf",
            size=len(blob),
            data=blob,
            created_by=user.id,
        )
    )
    await db.flush()

    raw = await build_bundle(db)

    # Wipe the attachment so the import has something to create.
    await db.execute(delete(FileAttachment))
    await db.flush()
    assert (await db.execute(select(FileAttachment))).scalars().all() == []

    path = tmp_path / "workspace.zip"
    path.write_bytes(raw)
    with parse_bundle(path) as bundle:
        assert isinstance(bundle.assets, bundle_io.ZipAssetStore)
        result = await apply_bundle(db, bundle, user)
    assert result.total_failed == 0, result.as_dict()

    restored = (await db.execute(select(FileAttachment))).scalars().all()
    assert len(restored) == 1
    assert restored[0].name == "contract.pdf"
    assert restored[0].data == blob  # byte-identical through the lazy store


async def test_import_stores_a_backwards_relation_in_its_type_direction(db):
    """A bundle exported from an instance that still held a relation stored the
    other way round (#1140) lands in the relation type's direction, with its
    attributes unchanged — and a correct row for the same pair is not doubled."""
    user = await create_user(db, email="importer@test.com", role="admin")

    def _card_type(key: str) -> dict:
        return {c: None for c in exp.CARD_TYPE_COLUMNS} | {
            "key": key,
            "label": key,
            "icon": "widgets",
            "color": "#123456",
            "has_hierarchy": False,
            "has_successors": False,
            "subtypes": [],
            "fields_schema": [],
            "stakeholder_roles": [],
            "section_config": {},
            "built_in": False,
            "is_hidden": False,
            "sort_order": 0,
            "translations": {},
        }

    def _card(card_type: str, name: str) -> dict:
        return {
            "type": card_type,
            "name": name,
            "parent_path": "",
            "subtype": None,
            "description": None,
            "external_id": f"ext-{name}",
            "alias": None,
            "approval_status": "DRAFT",
            "status": "ACTIVE",
            "lifecycle": {},
            "attributes": {},
        }

    def _relation(src: tuple[str, str], tgt: tuple[str, str]) -> dict:
        return {
            "type": "gadget_feeds_port",
            "source_type": src[0],
            "source_ref": src[1],
            "target_type": tgt[0],
            "target_ref": tgt[1],
            "description": None,
            "attributes": {"flowDirection": "forward"},
        }

    relation_types = [
        {c: None for c in exp.RELATION_TYPE_COLUMNS}
        | {
            "key": "gadget_feeds_port",
            "label": "feeds",
            "reverse_label": "is fed by",
            "source_type_key": "Gadget",
            "target_type_key": "Port",
            "cardinality": "n:m",
            "attributes_schema": [],
            "built_in": False,
            "is_hidden": False,
            "sort_order": 0,
            "translations": {},
            "source_visible": True,
            "source_mandatory": False,
            "target_visible": True,
            "target_mandatory": False,
        }
    ]
    raw = _make_bundle(
        {
            schema.SHEET_CARD_TYPES: (
                exp.CARD_TYPE_COLUMNS,
                exp.CARD_TYPE_JSON,
                [_card_type("Gadget"), _card_type("Port")],
            ),
            schema.SHEET_RELATION_TYPES: (
                exp.RELATION_TYPE_COLUMNS,
                exp.RELATION_TYPE_JSON,
                relation_types,
            ),
            schema.SHEET_CARDS: (
                exp.CARD_COLUMNS,
                exp.CARD_JSON,
                [_card("Gadget", "G1"), _card("Port", "P1")],
            ),
            schema.SHEET_RELATIONS: (
                exp.RELATION_COLUMNS,
                exp.RELATION_JSON,
                # Backwards first, then the same relation the right way round.
                [
                    _relation(("Port", "P1"), ("Gadget", "G1")),
                    _relation(("Gadget", "G1"), ("Port", "P1")),
                ],
            ),
        }
    )

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    gadget = (await db.execute(select(Card).where(Card.name == "G1"))).scalar_one()
    port = (await db.execute(select(Card).where(Card.name == "P1"))).scalar_one()
    rels = (
        (await db.execute(select(Relation).where(Relation.type == "gadget_feeds_port")))
        .scalars()
        .all()
    )
    assert [(r.source_id, r.target_id) for r in rels] == [(gadget.id, port.id)]
    assert rels[0].attributes == {"flowDirection": "forward"}


async def test_card_reference_survives_export_and_reimport(db):
    """``reference`` was in ``CARD_COLUMNS`` and read by the applier, but the
    exporter never wrote it: a moved or restored card lost its human-readable
    id. Every card column now comes off the card."""
    user = await create_user(db, email="ref@test.com", role="admin")
    await create_card_type(db, key="Application", label="Application")
    await create_card(
        db,
        card_type="Application",
        name="Billing",
        user_id=user.id,
        attributes={"criticality": "high"},
    )
    card = (await db.execute(select(Card).where(Card.name == "Billing"))).scalar_one()
    card.reference = "APP-0042"
    card.alias = "BIL"
    card.external_id = "ext-7"
    # The channel that created it (migration 170) travels too: the applier
    # builds the row from explicit kwargs, so the column constant alone would
    # export it and drop it on import.
    card.created_via = "mcp"
    await db.flush()

    raw = await build_bundle(db)
    row = next(r for r in parse_bundle(raw).rows(schema.SHEET_CARDS) if r["name"] == "Billing")
    assert (row["reference"], row["alias"], row["external_id"]) == ("APP-0042", "BIL", "ext-7")
    assert row["created_via"] == "mcp"

    await db.execute(delete(Card).where(Card.name == "Billing"))
    await db.flush()
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    restored = (await db.execute(select(Card).where(Card.name == "Billing"))).scalar_one()
    assert (restored.reference, restored.alias, restored.external_id) == (
        "APP-0042",
        "BIL",
        "ext-7",
    )
    # ``created_via`` is the exported channel; ``updated_via`` is not exported
    # and is stamped by the import itself — outside any request, ``system``.
    assert (restored.created_via, restored.updated_via) == ("mcp", "system")


async def _billing_bundle_then_a_clash(db, reference_config):
    """A bundle holding Billing as ``APP-0042``, imported after another card has
    taken that reference: what the applier does with the clash depends on the
    type's reference config."""
    user = await create_user(db, email="clash@test.com", role="admin")
    ct = await create_card_type(db, key="Application", label="Application")
    ct.reference_config = reference_config
    await create_card(db, card_type="Application", name="Billing", user_id=user.id)
    billing = (await db.execute(select(Card).where(Card.name == "Billing"))).scalar_one()
    billing.reference = "APP-0042"
    await db.flush()
    raw = await build_bundle(db)

    await db.execute(delete(Card).where(Card.name == "Billing"))
    await create_card(db, card_type="Application", name="Other", user_id=user.id)
    other = (await db.execute(select(Card).where(Card.name == "Other"))).scalar_one()
    other.reference = "APP-0042"
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    restored = (await db.execute(select(Card).where(Card.name == "Billing"))).scalar_one()
    await db.refresh(other)
    assert other.reference == "APP-0042"
    return restored


async def test_a_taken_reference_is_renumbered_from_the_type_series(db):
    """Importing ``APP-0042`` where another card already holds it: an ``auto``
    type gives the imported card the next number of its series, and the card
    that held the reference keeps it."""
    restored = await _billing_bundle_then_a_clash(
        db, {"mode": "auto", "prefix": "APP-", "start": 1, "padding": 4}
    )
    assert restored.reference == "APP-0043"


async def test_a_taken_reference_is_dropped_when_the_type_numbers_nothing(db):
    """The same clash on a type whose references are off: the imported card
    lands without one rather than failing the import."""
    restored = await _billing_bundle_then_a_clash(db, {"mode": "off"})
    assert restored.reference is None


async def test_card_tags_and_relations_carry_full_card_paths(db):
    """The CardTags and Relations rows name each card by its full path, and
    an import into a landscape that lost them puts both back on the right
    cards. Re-importing into the same instance skips every row, so only a
    removal in between proves the refs resolve."""
    from app.models.tag import CardTag, Tag, TagGroup
    from tests.conftest import create_relation_type

    user = await create_user(db, email="paths@test.com", role="admin")
    await create_card_type(db, key="Application", label="Application", has_hierarchy=True)
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_relation_type(db, key="app_to_itc")
    parent = await create_card(db, card_type="Application", name="Sales/EMEA", user_id=user.id)
    child = await create_card(
        db, card_type="Application", name="CRM", parent_id=parent.id, user_id=user.id
    )
    # Another card with the same name elsewhere: only the path tells them apart.
    await create_card(db, card_type="Application", name="CRM", user_id=user.id)
    db_card = await create_card(db, card_type="ITComponent", name="Postgres", user_id=user.id)
    group = TagGroup(name="Scope")
    db.add(group)
    await db.flush()
    tag = Tag(tag_group_id=group.id, name="In scope")
    db.add(tag)
    await db.flush()
    db.add(CardTag(card_id=child.id, tag_id=tag.id))
    db.add(Relation(type="app_to_itc", source_id=child.id, target_id=db_card.id, attributes={}))
    await db.flush()

    raw = await build_bundle(db)
    bundle = parse_bundle(raw)
    (tag_row,) = bundle.rows(schema.SHEET_CARD_TAGS)
    assert (tag_row["card_type"], tag_row["card_ref"]) == ("Application", "Sales\\/EMEA / CRM")
    assert (tag_row["group_name"], tag_row["tag_name"]) == ("Scope", "In scope")
    (rel_row,) = bundle.rows(schema.SHEET_RELATIONS)
    assert (rel_row["source_type"], rel_row["source_ref"]) == ("Application", "Sales\\/EMEA / CRM")
    assert (rel_row["target_type"], rel_row["target_ref"]) == ("ITComponent", "Postgres")

    await db.execute(delete(CardTag))
    await db.execute(delete(Relation))
    await db.flush()
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    tagged = (await db.execute(select(CardTag.card_id))).scalars().all()
    assert tagged == [child.id]
    (rel,) = (await db.execute(select(Relation))).scalars().all()
    assert (rel.source_id, rel.target_id) == (child.id, db_card.id)


async def test_card_type_categories_roundtrip(db):
    """A custom category and a built-in type moved into it survive an export
    → delete → import round trip; a re-import of the same bundle is all-skip."""
    from app.models.card_type_category import CardTypeCategory
    from app.services.card_type_categories import seed_default_categories

    user = await create_user(db, email="cat-ws@test.com", role="admin")
    await seed_default_categories(db)
    db.add(
        CardTypeCategory(
            key="Security",
            label="Security Layer",
            color="#123456",
            sort_order=7,
            built_in=False,
            translations={"fr": "Sécurité"},
        )
    )
    await create_card_type(db, key="Application", built_in=True, category="Security")
    await db.flush()

    raw = await build_bundle(db)
    bundle = parse_bundle(raw)
    assert bundle.rows(schema.SHEET_CARD_TYPE_CATEGORIES)

    await db.execute(delete(CardTypeCategory).where(CardTypeCategory.built_in.is_(False)))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    rows = {c.key: c for c in (await db.execute(select(CardTypeCategory))).scalars().all()}
    restored = rows["Security"]
    assert (restored.label, restored.color, restored.sort_order) == ("Security Layer", "#123456", 7)
    assert restored.translations == {"fr": "Sécurité"}
    assert restored.built_in is False
    app = (await db.execute(select(CardType).where(CardType.key == "Application"))).scalar_one()
    assert app.category == "Security"

    again = await apply_bundle(db, parse_bundle(raw), user)
    section = next(s for s in again.sections if s.sheet == schema.SHEET_CARD_TYPE_CATEGORIES)
    assert (section.created, section.updated) == (0, 0)
    assert section.skipped == 5
    assert section.skip_reasons == {"identical": 5}


async def test_dashboards_roundtrip(db):
    """Dashboards travel as config: a custom one deleted on the target comes
    back whole — roles, JSON widgets, hidden flag — a built-in one an admin
    edited is restored to the bundle's layout, and a re-import is all-skip."""
    from app.models.dashboard import Dashboard
    from app.services.dashboard_service import seed_dashboards

    user = await create_user(db, email="dash-ws@test.com", role="admin")
    await seed_dashboards(db)
    widgets = [
        {
            "id": "kpi-apps",
            "type": "kpi",
            "title": "Apps",
            "config": {"query": {"card_type": "Application"}, "good_direction": "up"},
            "layout": {"x": 0, "y": 0, "w": 3, "h": 2},
        }
    ]
    db.add(
        Dashboard(
            key="sales-a1b2c3",
            name="Sales",
            description="Pipeline",
            icon="trending_up",
            is_hidden=True,
            sort_order=4,
            allowed_roles=["viewer", "member"],
            widgets=widgets,
            translations={},
        )
    )
    await db.flush()
    overview = (await db.execute(select(Dashboard).where(Dashboard.key == "overview"))).scalar_one()
    seeded_overview = list(overview.widgets)

    raw = await build_bundle(db)
    assert {r["key"] for r in parse_bundle(raw).rows(schema.SHEET_DASHBOARDS)} == {
        "overview",
        "workspace",
        "admin",
        "sales-a1b2c3",
    }

    await db.execute(delete(Dashboard).where(Dashboard.key == "sales-a1b2c3"))
    overview.widgets = []
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    section = next(s for s in result.sections if s.sheet == schema.SHEET_DASHBOARDS)
    assert (section.created, section.updated) == (1, 1)
    rows = {d.key: d for d in (await db.execute(select(Dashboard))).scalars().all()}
    sales = rows["sales-a1b2c3"]
    assert (sales.name, sales.description, sales.icon) == ("Sales", "Pipeline", "trending_up")
    assert (sales.is_hidden, sales.sort_order, sales.built_in) == (True, 4, False)
    assert sales.allowed_roles == ["viewer", "member"]
    assert sales.widgets == widgets
    await db.refresh(rows["overview"])
    assert rows["overview"].widgets == seeded_overview
    assert rows["overview"].built_in is True

    again = await apply_bundle(db, parse_bundle(raw), user)
    section = next(s for s in again.sections if s.sheet == schema.SHEET_DASHBOARDS)
    assert (section.created, section.updated) == (0, 0)
    assert section.skip_reasons == {"identical": 4}


async def test_card_type_bundle_without_categories_sheet_adopts_the_category(db):
    """A bundle exported before the registry carries no CardTypeCategories
    sheet; the category its card types name is adopted as a custom row."""
    from app.models.card_type_category import CardTypeCategory

    user = await create_user(db, email="old-cat@test.com", role="admin")
    card_types = [
        {c: None for c in exp.CARD_TYPE_COLUMNS}
        | {
            "key": "Widget",
            "label": "Widget",
            "icon": "widgets",
            "color": "#123456",
            "category": "Legacy Layer",
            "has_hierarchy": False,
            "has_successors": False,
            "subtypes": [],
            "fields_schema": [],
            "stakeholder_roles": [],
            "section_config": {},
            "built_in": False,
            "is_hidden": False,
            "sort_order": 0,
            "translations": {},
            "reference_config": {},
            "role_permissions": {},
        }
    ]
    raw = _make_bundle(
        {schema.SHEET_CARD_TYPES: (exp.CARD_TYPE_COLUMNS, exp.CARD_TYPE_JSON, card_types)}
    )
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    adopted = (
        await db.execute(select(CardTypeCategory).where(CardTypeCategory.key == "Legacy Layer"))
    ).scalar_one()
    assert adopted.label == "Legacy Layer"
    assert adopted.built_in is False
    assert adopted.color == "#999999"


async def test_a_bundle_cannot_repaint_a_built_in_category(db):
    """The four default layers' label, colour and translations are locked on
    every instance: a bundle carrying a recoloured, renamed default leaves them
    alone (``built_in_locked`` when nothing else moved), but a new place in
    the layer order is applied and counted as an update. A bundle row claiming
    ``built_in`` for a new key lands as a custom row."""
    from app.models.card_type_category import CardTypeCategory
    from app.services.card_type_categories import seed_default_categories

    user = await create_user(db, email="lock-cat@test.com", role="admin")
    await seed_default_categories(db)
    await db.flush()
    sec = next(s for s in schema.CONFIG_SECTIONS if s.sheet == schema.SHEET_CARD_TYPE_CATEGORIES)
    rows = [
        # Locked columns only — its sort_order (2) is the target's.
        {
            "key": "Application & Data",
            "label": "Apps",
            "color": "#000000",
            "sort_order": 2,
            "built_in": False,
            "translations": {"fr": "Applis"},
        },
        # A locked repaint plus a move: only the move lands.
        {
            "key": "Technical Architecture",
            "label": "Tech",
            "color": "#222222",
            "sort_order": 9,
            "built_in": False,
            "translations": {},
        },
        {
            "key": "Smuggled",
            "label": "Smuggled",
            "color": "#111111",
            "sort_order": 8,
            "built_in": True,
            "translations": {},
        },
    ]
    raw = _make_bundle({schema.SHEET_CARD_TYPE_CATEGORIES: (sec.columns, sec.json_columns, rows)})
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    section = next(s for s in result.sections if s.sheet == schema.SHEET_CARD_TYPE_CATEGORIES)
    assert section.skip_reasons == {"built_in_locked": 1}
    assert (section.created, section.updated) == (1, 1)

    by_key = {c.key: c for c in (await db.execute(select(CardTypeCategory))).scalars().all()}
    app_data = by_key["Application & Data"]
    assert (app_data.label, app_data.color, app_data.sort_order, app_data.built_in) == (
        "Application & Data",
        "#0f7eb5",
        2,
        True,
    )
    assert app_data.translations["fr"] == "Application et données"
    tech = by_key["Technical Architecture"]
    assert (tech.label, tech.sort_order, tech.built_in) == ("Technical Architecture", 9, True)
    assert tech.color != "#222222"
    assert by_key["Smuggled"].built_in is False
    assert by_key["Smuggled"].sort_order == 8


async def test_a_custom_layer_between_two_defaults_survives_import(db):
    """An admin who placed a custom layer between two defaults gets that order
    back on a target whose defaults are still in seed order — the built-ins'
    ``sort_order`` is transferred even though their other columns are locked."""
    from app.models.card_type_category import CardTypeCategory
    from app.services.card_type_categories import seed_default_categories

    user = await create_user(db, email="order-cat@test.com", role="admin")
    await seed_default_categories(db)
    await db.flush()
    by_key = {c.key: c for c in (await db.execute(select(CardTypeCategory))).scalars().all()}
    db.add(
        CardTypeCategory(
            key="Security",
            label="Security",
            color="#123456",
            sort_order=2,
            built_in=False,
            translations={},
        )
    )
    by_key["Application & Data"].sort_order = 3
    by_key["Technical Architecture"].sort_order = 4
    await db.flush()
    wanted = [
        "Strategy & Transformation",
        "Business Architecture",
        "Security",
        "Application & Data",
        "Technical Architecture",
    ]

    raw = await build_bundle(db)

    # The target: the custom layer gone, the defaults back in seed order.
    await db.execute(delete(CardTypeCategory).where(CardTypeCategory.built_in.is_(False)))
    for index, key in enumerate(wanted[:2] + wanted[3:]):
        by_key[key].sort_order = index
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    section = next(s for s in result.sections if s.sheet == schema.SHEET_CARD_TYPE_CATEGORIES)
    assert (section.created, section.updated) == (1, 2)
    assert "built_in_locked" not in section.skip_reasons
    ordered = (
        (await db.execute(select(CardTypeCategory.key).order_by(CardTypeCategory.sort_order)))
        .scalars()
        .all()
    )
    assert ordered == wanted

    again = await apply_bundle(db, parse_bundle(raw), user)
    section = next(s for s in again.sections if s.sheet == schema.SHEET_CARD_TYPE_CATEGORIES)
    assert (section.created, section.updated) == (0, 0)
    assert section.skip_reasons == {"identical": 5}


# ── The category applier, row by row ────────────────────────────────────────
#
# ``_apply_card_type_categories`` is a bespoke applier (it runs before the card
# types and keeps a built-in row's lock), so every branch of it answers to the
# applier module's own mutation floor: an unusable row, a row carrying only its
# key, a key named twice, a cleared translations cell, and a bundle claiming
# ``built_in`` on a custom row the target already has.


def _category_bundle(columns: tuple[str, ...], rows: list[dict]) -> bytes:
    sec = next(s for s in schema.CONFIG_SECTIONS if s.sheet == schema.SHEET_CARD_TYPE_CATEGORIES)
    return _make_bundle({schema.SHEET_CARD_TYPE_CATEGORIES: (columns, sec.json_columns, rows)})


def _category_section(result):
    return next(s for s in result.sections if s.sheet == schema.SHEET_CARD_TYPE_CATEGORIES)


async def _categories_by_key(db):
    from app.models.card_type_category import CardTypeCategory

    return {c.key: c for c in (await db.execute(select(CardTypeCategory))).scalars().all()}


async def test_category_rows_without_a_key_fail_without_stopping_the_sheet(db):
    """A row with no key (an empty cell or whitespace) is counted ``failed``,
    one per row, and the rows after it are still applied."""
    user = await create_user(db, email="cat-nokey@test.com", role="admin")
    columns = ("key", "label", "color", "sort_order")
    rows = [
        {"key": None, "label": "Nameless", "color": "#123456", "sort_order": 1},
        {"key": "   ", "label": "Blank", "color": "#123456", "sort_order": 2},
        {"key": "Security", "label": "Security", "color": "#abcdef", "sort_order": 3},
    ]
    result = await apply_bundle(db, parse_bundle(_category_bundle(columns, rows)), user)
    section = _category_section(result)
    assert (section.failed, section.created, section.updated) == (2, 1, 0)
    by_key = await _categories_by_key(db)
    assert "Security" in by_key
    assert not any(k.strip() == "" for k in by_key)


async def test_a_category_row_carrying_only_its_key_takes_the_defaults(db):
    """A hand-authored pack may list the key alone: the label is the key, the
    colour the registry's default, the place in the order the next free one,
    the translations empty, and the row is custom."""
    from app.services.card_type_categories import DEFAULT_COLOR, next_sort_order

    user = await create_user(db, email="cat-keyonly@test.com", role="admin")
    await seed_default_categories_for_test(db)
    expected_order = await next_sort_order(db)
    assert expected_order > 0
    result = await apply_bundle(
        db, parse_bundle(_category_bundle(("key",), [{"key": "Security"}])), user
    )
    assert result.total_failed == 0, result.as_dict()
    assert _category_section(result).created == 1
    row = (await _categories_by_key(db))["Security"]
    assert (row.label, row.color, row.sort_order, row.built_in, row.translations) == (
        "Security",
        DEFAULT_COLOR,
        expected_order,
        False,
        {},
    )


async def test_a_category_key_named_twice_in_one_bundle_is_created_once_then_updated(db):
    """The second row for a key the sheet already created updates that row
    instead of inserting a duplicate, and two distinct new keys count as two
    creations."""
    user = await create_user(db, email="cat-twice@test.com", role="admin")
    columns = ("key", "label", "color", "sort_order", "built_in", "translations")
    rows = [
        {"key": "Security", "label": "Security", "color": "#111111", "sort_order": 50},
        {"key": "Security", "label": "Security", "color": "#222222", "sort_order": 50},
        {"key": "Operations", "label": "Operations", "color": "#333333", "sort_order": 51},
    ]
    result = await apply_bundle(db, parse_bundle(_category_bundle(columns, rows)), user)
    assert result.total_failed == 0, result.as_dict()
    section = _category_section(result)
    assert (section.created, section.updated) == (2, 1)
    by_key = await _categories_by_key(db)
    assert by_key["Security"].color == "#222222"
    assert set(by_key) >= {"Security", "Operations"}


async def test_an_empty_translations_cell_clears_a_custom_categorys_translations(db):
    """An export can blank a field: an empty ``translations`` cell on a custom
    row the target holds lands as an empty map, never as NULL."""
    from app.models.card_type_category import CardTypeCategory

    user = await create_user(db, email="cat-trans@test.com", role="admin")
    db.add(
        CardTypeCategory(
            key="Security",
            label="Security",
            color="#111111",
            sort_order=50,
            built_in=False,
            translations={"fr": "Sécurité"},
        )
    )
    await db.flush()
    columns = ("key", "label", "color", "sort_order", "translations")
    rows = [
        {"key": "Security", "label": "Security", "color": "#111111", "sort_order": 50},
    ]
    result = await apply_bundle(db, parse_bundle(_category_bundle(columns, rows)), user)
    assert result.total_failed == 0, result.as_dict()
    assert _category_section(result).updated == 1
    assert (await _categories_by_key(db))["Security"].translations == {}


async def test_a_bundle_cannot_promote_a_custom_category_to_built_in(db):
    """``built_in`` is the target's verdict: a bundle claiming it on a custom
    row the target already has changes nothing (the row is identical), and the
    rows after it are still applied."""
    from app.models.card_type_category import CardTypeCategory

    user = await create_user(db, email="cat-promote@test.com", role="admin")
    db.add(
        CardTypeCategory(
            key="Security", label="Security", color="#111111", sort_order=50, built_in=False
        )
    )
    await db.flush()
    columns = ("key", "label", "color", "sort_order", "built_in", "translations")
    rows = [
        {
            "key": "Security",
            "label": "Security",
            "color": "#111111",
            "sort_order": 50,
            "built_in": True,
            "translations": {},
        },
        {
            "key": "Operations",
            "label": "Operations",
            "color": "#333333",
            "sort_order": 51,
            "built_in": False,
            "translations": {},
        },
    ]
    result = await apply_bundle(db, parse_bundle(_category_bundle(columns, rows)), user)
    assert result.total_failed == 0, result.as_dict()
    section = _category_section(result)
    assert (section.created, section.updated) == (1, 0)
    assert section.skip_reasons == {"identical": 1}
    by_key = await _categories_by_key(db)
    assert by_key["Security"].built_in is False
    assert by_key["Operations"].built_in is False


async def seed_default_categories_for_test(db):
    from app.services.card_type_categories import seed_default_categories

    await seed_default_categories(db)
    await db.flush()


async def test_custom_eol_products_round_trip(db):
    """Custom EOL products and their cycles travel by natural key: a product
    by its slug, a cycle by (slug, cycle). ``eol`` / ``support`` keep their
    exact JSON value — a date string, ``true`` or ``false`` — and a version
    string like "1.10" is not read back as a number."""
    from app.models.eol_custom_cycle import EolCustomCycle
    from app.models.eol_custom_product import EolCustomProduct

    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    user = await create_user(db, email="eol-ws@test.com", role="admin")
    db.add(
        EolCustomProduct(
            key="acme-erp",
            title="Acme ERP",
            description="In-house ERP",
            link="https://acme.example/erp",
            eol_category="server-app",
            release_policy_note="Two years per release.",
            created_by=user.id,
        )
    )
    await db.flush()
    db.add_all(
        [
            EolCustomCycle(
                product_key="acme-erp",
                cycle="1.10",
                release_date="2020-01-01",
                support=True,
                eol="2024-06-30",
                latest="1.10.4",
            ),
            EolCustomCycle(product_key="acme-erp", cycle="2", eol=False, support=None),
        ]
    )
    await db.flush()

    raw = await build_bundle(db)
    cycle_rows = parse_bundle(raw).rows(schema.SHEET_EOL_CUSTOM_CYCLES)
    assert {r["cycle"] for r in cycle_rows} == {"1.10", "2"}

    await db.execute(delete(EolCustomCycle))
    await db.execute(delete(EolCustomProduct))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    product = (await db.execute(select(EolCustomProduct))).scalar_one()
    assert (product.key, product.title, product.link) == (
        "acme-erp",
        "Acme ERP",
        "https://acme.example/erp",
    )
    assert (product.eol_category, product.release_policy_note) == (
        "server-app",
        "Two years per release.",
    )
    cycles = {c.cycle: c for c in (await db.execute(select(EolCustomCycle))).scalars().all()}
    assert set(cycles) == {"1.10", "2"}
    old = cycles["1.10"]
    assert (old.release_date, old.support, old.eol, old.latest) == (
        "2020-01-01",
        True,
        "2024-06-30",
        "1.10.4",
    )
    assert (cycles["2"].eol, cycles["2"].support) == (False, None)

    again = await apply_bundle(db, parse_bundle(raw), user)
    for sheet in (schema.SHEET_EOL_CUSTOM_PRODUCTS, schema.SHEET_EOL_CUSTOM_CYCLES):
        section = next(s for s in again.sections if s.sheet == sheet)
        assert (section.created, section.updated) == (0, 0), sheet


async def test_principles_roundtrip_and_are_numbered_by_the_target(db):
    """Principles travel by title; each instance numbers its own (``P-NNN``).

    The source's reference is not carried (it could collide with a number the
    target already uses), so a re-created principle takes the target's next
    reference and a matched one keeps the reference it already had.
    """
    from app.models.ea_principle import EAPrinciple

    user = await create_user(db, email="pr-ws@test.com", role="admin")
    db.add_all(
        [
            EAPrinciple(title="Reuse first", reference_number="P-001", sort_order=10),
            EAPrinciple(
                title="Cloud first",
                reference_number="P-002",
                sort_order=20,
                rationale="Elastic",
            ),
        ]
    )
    await db.flush()

    raw = await build_bundle(db)
    principles_sheet = parse_bundle(raw).rows(schema.SHEET_PRINCIPLES)
    assert all("reference_number" not in row for row in principles_sheet)

    # "Reuse first" stays (matched by title); "Cloud first" is re-created after
    # a target-side principle took the next number.
    await db.execute(delete(EAPrinciple).where(EAPrinciple.title == "Cloud first"))
    db.add(EAPrinciple(title="Target only", reference_number="P-007", sort_order=5))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    rows = {p.title: p for p in (await db.execute(select(EAPrinciple))).scalars().all()}
    assert rows["Reuse first"].reference_number == "P-001"
    assert rows["Target only"].reference_number == "P-007"
    assert rows["Cloud first"].reference_number == "P-008"
    assert rows["Cloud first"].rationale == "Elastic"


async def _seed_decision_register(db):
    """Two decisions: ADR-902 replaces ADR-901 (with a note), names a user and a
    free-text person, and shares one file's bytes with ADR-901."""
    from datetime import date, datetime

    from app.models.architecture_decision import ArchitectureDecision
    from app.models.architecture_decision_file import (
        ArchitectureDecisionFile,
        ArchitectureDecisionFileContent,
    )
    from app.models.architecture_decision_link import ArchitectureDecisionLink
    from app.models.architecture_decision_person import ArchitectureDecisionPerson

    admin = await create_user(db, email="adr-admin@test.com", role="admin")
    maker = await create_user(db, email="adr-maker@test.com", role="admin")
    old = ArchitectureDecision(
        reference_number="ADR-901", title="Use one broker", status="signed", created_by=admin.id
    )
    new = ArchitectureDecision(
        reference_number="ADR-902",
        title="Use two brokers",
        status="signed",
        created_by=admin.id,
        decided_on=date(2026, 3, 2),
        effective_from=date(2026, 4, 1),
        valid_until=date(2027, 3, 31),
        change_summary="Split the broker",
        recorded_by=maker.id,
        recorded_at=datetime(2026, 3, 3, 9, 30, tzinfo=UTC),
    )
    blob = b"%PDF-1.7\n" + b"minutes" * 300
    content = ArchitectureDecisionFileContent(size=len(blob), data=blob)
    db.add_all([old, new, content])
    await db.flush()
    db.add_all(
        [
            ArchitectureDecisionLink(
                source_id=new.id, target_id=old.id, kind="replaces", note="§3 only"
            ),
            ArchitectureDecisionPerson(
                architecture_decision_id=new.id,
                part="decision_maker",
                user_id=maker.id,
                name="Uma Maker",
                position=0,
            ),
            ArchitectureDecisionPerson(
                architecture_decision_id=new.id,
                part="participant",
                user_id=None,
                name="External Auditor",
                position=1,
            ),
            ArchitectureDecisionFile(
                architecture_decision_id=old.id,
                content_id=content.id,
                name="minutes.pdf",
                mime_type="application/pdf",
                size=len(blob),
            ),
            ArchitectureDecisionFile(
                architecture_decision_id=new.id,
                content_id=content.id,
                name="minutes (copy).pdf",
                mime_type="application/pdf",
                size=len(blob),
                created_by=maker.id,
            ),
        ]
    )
    await db.flush()
    return admin, maker, old, new, content, blob


ADR_SHEETS = ("Adrs", "AdrLinks", "AdrPeople", "AdrFileContents", "AdrFiles")


def _adr_counts(result) -> dict[str, tuple[int, int, int, int]]:
    by_sheet = {s.sheet: s for s in result.sections}
    return {
        sheet: (
            by_sheet[sheet].created,
            by_sheet[sheet].skipped,
            by_sheet[sheet].conflict,
            by_sheet[sheet].failed,
        )
        for sheet in ADR_SHEETS
    }


async def test_decision_register_roundtrips_and_reimports_as_all_skip(db, tmp_path):
    """Links (with their note), people (a user and a free-text name), dates,
    the recorder and a file whose bytes two decisions share survive export →
    delete → re-import from disk; importing the same bundle again changes
    nothing."""
    from datetime import date, datetime

    from app.models.architecture_decision import ArchitectureDecision
    from app.models.architecture_decision_file import (
        ArchitectureDecisionFile,
        ArchitectureDecisionFileContent,
    )
    from app.models.architecture_decision_link import ArchitectureDecisionLink
    from app.models.architecture_decision_person import ArchitectureDecisionPerson

    admin, maker, old, new, content, blob = await _seed_decision_register(db)
    old_id, new_id, content_id = old.id, new.id, content.id

    raw = await build_bundle(db)
    # One asset for the shared bytes, not one per file row.
    _, _, assets = bundle_io.unpack(raw)
    assert sorted(p for p in assets if p.startswith("AdrFileContents/")) == [
        f"AdrFileContents/{content_id}__data.bin"
    ]
    assert assets[f"AdrFileContents/{content_id}__data.bin"] == blob
    # User FKs travel as e-mail addresses, never as this instance's user ids.
    exported = {r["reference_number"]: r for r in parse_bundle(raw).rows("Adrs")}
    assert "recorded_by" not in exported["ADR-902"]
    assert exported["ADR-902"]["recorded_by__email"] == "adr-maker@test.com"
    assert exported["ADR-901"].get("recorded_by__email") is None
    people_rows = parse_bundle(raw).rows("AdrPeople")
    assert sorted((r["name"], r.get("user_id__email")) for r in people_rows) == [
        ("External Auditor", None),
        ("Uma Maker", "adr-maker@test.com"),
    ]
    assert all("user_id" not in r for r in people_rows)

    # Same instance: every row already exists, so it is all-skip.
    same = await apply_bundle(db, parse_bundle(raw), admin)
    assert same.total_failed == 0, same.as_dict()
    assert _adr_counts(same) == {
        "Adrs": (0, 2, 0, 0),
        "AdrLinks": (0, 1, 0, 0),
        "AdrPeople": (0, 2, 0, 0),
        "AdrFileContents": (0, 1, 0, 0),
        "AdrFiles": (0, 2, 0, 0),
    }

    # Wipe the register; the decisions cascade to links, people and files,
    # and the content goes once nothing points at it.
    await db.execute(delete(ArchitectureDecision))
    await db.execute(delete(ArchitectureDecisionFileContent))
    await db.flush()
    db.expunge_all()

    path = tmp_path / "workspace.zip"
    path.write_bytes(raw)
    with parse_bundle(path) as bundle:
        result = await apply_bundle(db, bundle, admin)
    assert result.total_failed == 0, result.as_dict()
    assert _adr_counts(result) == {
        "Adrs": (2, 0, 0, 0),
        "AdrLinks": (1, 0, 0, 0),
        "AdrPeople": (2, 0, 0, 0),
        "AdrFileContents": (1, 0, 0, 0),
        "AdrFiles": (2, 0, 0, 0),
    }

    restored = (
        await db.execute(select(ArchitectureDecision).where(ArchitectureDecision.id == new_id))
    ).scalar_one()
    assert restored.reference_number == "ADR-902"
    assert restored.decided_on == date(2026, 3, 2)
    assert restored.effective_from == date(2026, 4, 1)
    assert restored.valid_until == date(2027, 3, 31)
    assert restored.change_summary == "Split the broker"
    assert restored.recorded_by == maker.id  # remapped by email
    assert restored.recorded_at == datetime(2026, 3, 3, 9, 30, tzinfo=UTC)
    assert restored.created_by == admin.id

    links = (await db.execute(select(ArchitectureDecisionLink))).scalars().all()
    assert [(lk.source_id, lk.target_id, lk.kind, lk.note) for lk in links] == [
        (new_id, old_id, "replaces", "§3 only")
    ]

    people = (
        (
            await db.execute(
                select(ArchitectureDecisionPerson).order_by(ArchitectureDecisionPerson.position)
            )
        )
        .scalars()
        .all()
    )
    assert [
        (p.architecture_decision_id, p.part, p.user_id, p.name, p.position) for p in people
    ] == [
        (new_id, "decision_maker", maker.id, "Uma Maker", 0),
        (new_id, "participant", None, "External Auditor", 1),
    ]

    contents = (
        await db.execute(
            select(
                ArchitectureDecisionFileContent.id,
                ArchitectureDecisionFileContent.size,
                ArchitectureDecisionFileContent.data,
            )
        )
    ).all()
    assert [(c.id, c.size, c.data) for c in contents] == [(content_id, len(blob), blob)]

    files = (
        (await db.execute(select(ArchitectureDecisionFile).order_by(ArchitectureDecisionFile.name)))
        .scalars()
        .all()
    )
    assert [
        (f.architecture_decision_id, f.content_id, f.name, f.mime_type, f.size, f.created_by)
        for f in files
    ] == [
        (new_id, content_id, "minutes (copy).pdf", "application/pdf", len(blob), maker.id),
        (old_id, content_id, "minutes.pdf", "application/pdf", len(blob), None),
    ]

    # And once more: the re-imported register is left exactly as it is.
    again = await apply_bundle(db, parse_bundle(raw), admin)
    assert again.total_failed == 0, again.as_dict()
    assert _adr_counts(again) == {
        "Adrs": (0, 2, 0, 0),
        "AdrLinks": (0, 1, 0, 0),
        "AdrPeople": (0, 2, 0, 0),
        "AdrFileContents": (0, 1, 0, 0),
        "AdrFiles": (0, 2, 0, 0),
    }


async def test_decision_diagram_links_roundtrip_and_reimport_as_all_skip(db):
    """A decision's diagram links travel as ``AdrDiagrams`` rows naming both
    ends by their preserved ids; after wiping decisions and diagrams the import
    restores them, and importing the same bundle again changes nothing."""
    from app.models.architecture_decision import ArchitectureDecision
    from app.models.architecture_decision_diagram import ArchitectureDecisionDiagram
    from app.models.diagram import Diagram
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    sheets = [s.sheet for s in ENTITY_SECTIONS]
    assert sheets.index("Diagrams") < sheets.index("Adrs") < sheets.index("AdrDiagrams")
    assert sheets.index("AdrDiagrams") == sheets.index("AdrFiles") + 1

    admin = await create_user(db, email="adr-dia@test.com", role="admin")
    one = Diagram(name="Context view", data={"xml": "<x/>"}, created_by=admin.id)
    two = Diagram(name="Deployment view", data={"xml": "<y/>"}, created_by=admin.id)
    first = ArchitectureDecision(reference_number="ADR-951", title="First", created_by=admin.id)
    second = ArchitectureDecision(reference_number="ADR-952", title="Second")
    db.add_all([one, two, first, second])
    await db.flush()
    db.add_all(
        [
            ArchitectureDecisionDiagram(architecture_decision_id=first.id, diagram_id=one.id),
            ArchitectureDecisionDiagram(architecture_decision_id=first.id, diagram_id=two.id),
            ArchitectureDecisionDiagram(architecture_decision_id=second.id, diagram_id=two.id),
        ]
    )
    await db.flush()
    expected = sorted(
        [(first.id, one.id), (first.id, two.id), (second.id, two.id)], key=lambda p: str(p)
    )

    async def _pairs():
        rows = (
            await db.execute(
                select(
                    ArchitectureDecisionDiagram.architecture_decision_id,
                    ArchitectureDecisionDiagram.diagram_id,
                )
            )
        ).all()
        return sorted([(r[0], r[1]) for r in rows], key=lambda p: str(p))

    def _counts(result) -> tuple[int, int, int, int]:
        sr = next(s for s in result.sections if s.sheet == "AdrDiagrams")
        return (sr.created, sr.skipped, sr.conflict, sr.failed)

    raw = await build_bundle(db)
    exported = parse_bundle(raw).rows("AdrDiagrams")
    assert sorted((r["architecture_decision_id"], r["diagram_id"]) for r in exported) == sorted(
        (str(a), str(d)) for a, d in expected
    )

    same = await apply_bundle(db, parse_bundle(raw), admin)
    assert same.total_failed == 0, same.as_dict()
    assert _counts(same) == (0, 3, 0, 0)

    await db.execute(delete(ArchitectureDecision))
    await db.execute(delete(Diagram))
    await db.flush()
    db.expunge_all()
    assert await _pairs() == []

    result = await apply_bundle(db, parse_bundle(raw), admin)
    assert result.total_failed == 0, result.as_dict()
    assert _counts(result) == (3, 0, 0, 0)
    assert await _pairs() == expected

    again = await apply_bundle(db, parse_bundle(raw), admin)
    assert again.total_failed == 0, again.as_dict()
    assert _counts(again) == (0, 3, 0, 0)
    assert await _pairs() == expected


async def test_document_pictures_roundtrip_and_the_text_still_finds_them(db, tmp_path):
    """The pictures in a decision's and a SoAW's text travel as assets with
    their kind, type, size, hash, uploader (by e-mail) and ``used_at``. The
    text is copied verbatim: picture ids are preserved like every module PK,
    so each ``src`` resolves to the imported row of its own kind. A picture
    a document holds is not purged afterwards as never used; one no save
    ever stored still is."""
    from datetime import datetime, timedelta
    from hashlib import sha256

    from app.models.architecture_decision import ArchitectureDecision
    from app.models.document_image import DocumentImage
    from app.models.soaw import SoAW
    from app.services import document_image_service as images
    from app.services.document_image_markup import image_ids_of, serialise, src_for
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    admin = await create_user(db, email="pic-admin@test.com", role="admin")
    author = await create_user(db, email="pic-author@test.com", role="member")
    png = b"\x89PNG\r\n\x1a\n" + b"adr-picture" * 40
    jpeg = b"\xff\xd8\xff\xe0" + b"soaw-picture" * 30
    gif = b"GIF89a" + b"never-saved" * 5
    adr_pic = await images.store(db, "adr", png, mime_type="image/png", created_by=author.id)
    soaw_pic = await images.store(db, "soaw", jpeg, mime_type="image/jpeg", created_by=None)
    unused = await images.store(db, "adr", gif, mime_type="image/gif", created_by=admin.id)
    used_at = datetime(2026, 11, 1, 8, 15, tzinfo=UTC)
    assert await images.mark_used(db, [adr_pic.id, soaw_pic.id], now=used_at) == 2
    adr_id, soaw_pic_id, unused_id = adr_pic.id, soaw_pic.id, unused.id

    adr_img = serialise(
        {"src": src_for("adr", str(adr_id)), "alt": "Context", "width": "320"}
        | {"data-align": "center"}
    )
    soaw_img = serialise({"src": src_for("soaw", str(soaw_pic_id)), "data-align": "right"})
    context = f"<p>Before</p>{adr_img}<p>After</p>"
    section_html = f"<p>Scope</p>{soaw_img}"
    decision = ArchitectureDecision(
        reference_number="ADR-960",
        title="Pictured",
        status="draft",
        context=context,
        created_by=admin.id,
    )
    soaw = SoAW(
        name="Pictured plan",
        sections={"1.1": {"content": section_html, "hidden": False}},
        signatories=[],
        created_by=admin.id,
    )
    db.add_all([decision, soaw])
    await db.flush()
    decision_id, soaw_id = decision.id, soaw.id

    # The pictures are applied before the documents that show them.
    order = [s.sheet for s in ENTITY_SECTIONS]
    assert order.index("DocumentImages") < order.index("Adrs") < order.index("Soaws")

    raw = await build_bundle(db)
    _, _, assets = bundle_io.unpack(raw)
    assert sorted(p for p in assets if p.startswith("DocumentImages/")) == sorted(
        f"DocumentImages/{pid}__data.bin" for pid in (adr_id, soaw_pic_id, unused_id)
    )
    assert assets[f"DocumentImages/{adr_id}__data.bin"] == png
    assert assets[f"DocumentImages/{soaw_pic_id}__data.bin"] == jpeg
    exported = {r["id"]: r for r in parse_bundle(raw).rows("DocumentImages")}
    assert "created_by" not in exported[str(adr_id)]
    assert "data" not in exported[str(adr_id)]
    assert exported[str(adr_id)]["created_by__email"] == "pic-author@test.com"
    assert exported[str(soaw_pic_id)].get("created_by__email") is None

    # Same instance: all-skip.
    same = await apply_bundle(db, parse_bundle(raw), admin)
    assert same.total_failed == 0, same.as_dict()
    section = next(s for s in same.sections if s.sheet == "DocumentImages")
    assert (section.created, section.skipped, section.conflict, section.failed) == (0, 3, 0, 0)

    await db.execute(delete(ArchitectureDecision))
    await db.execute(delete(SoAW))
    await db.execute(delete(DocumentImage))
    await db.flush()
    db.expunge_all()

    path = tmp_path / "workspace.zip"
    path.write_bytes(raw)
    with parse_bundle(path) as bundle:
        result = await apply_bundle(db, bundle, admin)
    assert result.total_failed == 0, result.as_dict()
    section = next(s for s in result.sections if s.sheet == "DocumentImages")
    assert (section.created, section.skipped, section.conflict, section.failed) == (3, 0, 0, 0)

    rows = (
        await db.execute(
            select(
                DocumentImage.id,
                DocumentImage.kind,
                DocumentImage.mime_type,
                DocumentImage.size,
                DocumentImage.sha256,
                DocumentImage.data,
                DocumentImage.created_by,
                DocumentImage.used_at,
            )
        )
    ).all()
    assert sorted((tuple(r) for r in rows), key=lambda r: r[2]) == [
        (unused_id, "adr", "image/gif", len(gif), sha256(gif).hexdigest(), gif, admin.id, None),
        (
            soaw_pic_id,
            "soaw",
            "image/jpeg",
            len(jpeg),
            sha256(jpeg).hexdigest(),
            jpeg,
            None,
            used_at,
        ),
        (adr_id, "adr", "image/png", len(png), sha256(png).hexdigest(), png, author.id, used_at),
    ]

    # The text came across byte for byte, and each src finds its picture.
    restored = (
        await db.execute(select(ArchitectureDecision).where(ArchitectureDecision.id == decision_id))
    ).scalar_one()
    assert restored.context == context
    assert image_ids_of(restored.context) == {str(adr_id)}
    found = await images.load(db, "adr", adr_id)
    assert found is not None and found.data == png
    restored_soaw = (await db.execute(select(SoAW).where(SoAW.id == soaw_id))).scalar_one()
    assert restored_soaw.sections["1.1"]["content"] == section_html
    assert image_ids_of(restored_soaw.sections["1.1"]["content"]) == {str(soaw_pic_id)}
    found = await images.load(db, "soaw", soaw_pic_id)
    assert found is not None and found.data == jpeg

    # A picture a document holds survives the unused-picture purge; the one
    # no save ever stored does not.
    later = datetime.now(UTC) + timedelta(days=30)
    assert await images.purge_unused_once(db, now=later) == 1
    left = set((await db.execute(select(DocumentImage.id))).scalars().all())
    assert left == {adr_id, soaw_pic_id}


async def test_a_decision_person_whose_user_has_no_match_keeps_the_stored_name(db):
    """A bundle naming a person by a user the target does not have (and no
    Users sheet to create one) lands the person with the stored name and no
    user, rather than skipping the row."""
    from app.models.architecture_decision_person import ArchitectureDecisionPerson
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    importer = await create_user(db, email="adr-importer@test.com", role="admin")
    sections = {s.sheet: s for s in ENTITY_SECTIONS}
    adr_id = "8a1c2f34-0000-4000-8000-0000000000a1"
    person_id = "8a1c2f34-0000-4000-8000-0000000000b1"
    adr_row = {c: None for c in sections["Adrs"].header()} | {
        "id": adr_id,
        "reference_number": "ADR-950",
        "title": "Ghost-made decision",
        "status": "draft",
        "revision_number": 1,
        "attributes": "{}",
        "created_by__email": "ghost@nowhere.example",
        "recorded_by__email": "ghost@nowhere.example",
    }
    person_row = {c: None for c in sections["AdrPeople"].header()} | {
        "id": person_id,
        "architecture_decision_id": adr_id,
        "part": "decision_maker",
        "name": "Gil Ghost",
        "position": 0,
        "user_id__email": "ghost@nowhere.example",
    }
    raw = _make_bundle(
        {
            "Adrs": (tuple(sections["Adrs"].header()), frozenset(), [adr_row]),
            "AdrPeople": (tuple(sections["AdrPeople"].header()), frozenset(), [person_row]),
        }
    )

    result = await apply_bundle(db, parse_bundle(raw), importer)
    assert result.total_failed == 0, result.as_dict()
    people = next(s for s in result.sections if s.sheet == "AdrPeople")
    assert (people.created, people.conflict) == (1, 0)

    person = (await db.execute(select(ArchitectureDecisionPerson))).scalar_one()
    assert str(person.id) == person_id
    assert str(person.architecture_decision_id) == adr_id
    assert person.user_id is None
    assert person.name == "Gil Ghost"
    assert person.part == "decision_maker"


async def test_a_revision_chain_sharing_one_reference_roundtrips(db):
    """Revision 1 (signed) and revision 2 (a draft pointing back at it) carry
    one reference; both survive export → wipe → import, and a second import
    is all-skip."""
    from datetime import datetime

    from app.models.architecture_decision import ArchitectureDecision

    admin = await create_user(db, email="chain-admin@test.com", role="admin")
    rev1 = ArchitectureDecision(
        reference_number="ADR-930",
        title="Broker",
        status="signed",
        signed_at=datetime(2026, 2, 1, 10, tzinfo=UTC),
        created_by=admin.id,
    )
    db.add(rev1)
    await db.flush()
    rev2 = ArchitectureDecision(
        reference_number="ADR-930",
        title="Broker",
        status="draft",
        revision_number=2,
        parent_id=rev1.id,
        change_summary="Second broker",
        created_by=admin.id,
    )
    db.add(rev2)
    await db.flush()
    rev1_id, rev2_id = rev1.id, rev2.id

    raw = await build_bundle(db)
    exported = parse_bundle(raw).rows("Adrs")
    assert sorted((r["reference_number"], r["revision_number"]) for r in exported) == [
        ("ADR-930", 1),
        ("ADR-930", 2),
    ]
    assert "related_decisions" not in exported[0]

    await db.execute(delete(ArchitectureDecision))
    await db.flush()
    db.expunge_all()

    result = await apply_bundle(db, parse_bundle(raw), admin)
    assert result.total_failed == 0, result.as_dict()
    adrs = next(s for s in result.sections if s.sheet == "Adrs")
    assert (adrs.created, adrs.skipped, adrs.conflict) == (2, 0, 0)
    rows = (
        (
            await db.execute(
                select(ArchitectureDecision).order_by(ArchitectureDecision.revision_number)
            )
        )
        .scalars()
        .all()
    )
    assert [
        (r.id, r.reference_number, r.revision_number, r.status, r.parent_id, r.change_summary)
        for r in rows
    ] == [
        (rev1_id, "ADR-930", 1, "signed", None, None),
        (rev2_id, "ADR-930", 2, "draft", rev1_id, "Second broker"),
    ]

    again = await apply_bundle(db, parse_bundle(raw), admin)
    adrs = next(s for s in again.sections if s.sheet == "Adrs")
    assert (adrs.created, adrs.skipped) == (0, 2)


def _legacy_adr_bundle(sections, rows):
    """A bundle as an instance before the decision register exported it: the
    Adrs sheet still carries ``related_decisions`` and none of the new columns."""
    header = tuple(
        c
        for c in sections["Adrs"].header()
        if c
        not in {
            "decided_on",
            "effective_from",
            "valid_until",
            "change_summary",
            "recorded_by__email",
            "recorded_at",
        }
    ) + ("related_decisions",)
    return _make_bundle({"Adrs": (header, frozenset({"related_decisions"}), rows)})


async def test_an_older_bundle_turns_related_decisions_into_links_and_dates(db):
    """A pre-register bundle: each ``related_decisions`` entry naming a decision
    of the bundle becomes a ``relates`` link (dict, dangling and self entries
    dropped), a signed decision takes its dates from ``signed_at``, the dry run
    counts what the apply does, and a re-import changes nothing."""
    from datetime import date

    from app.models.architecture_decision import ArchitectureDecision
    from app.models.architecture_decision_link import ArchitectureDecisionLink
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    importer = await create_user(db, email="legacy-importer@test.com", role="admin")
    sections = {s.sheet: s for s in ENTITY_SECTIONS}
    a_id = "8a1c2f34-0000-4000-8000-0000000000c1"
    b_id = "8a1c2f34-0000-4000-8000-0000000000c2"
    c_id = "8a1c2f34-0000-4000-8000-0000000000c3"

    def row(adr_id, ref, status, related, signed_at=None):
        return {
            "id": adr_id,
            "reference_number": ref,
            "title": f"Legacy {ref}",
            "status": status,
            "revision_number": 1,
            "attributes": {},
            "signatories": [],
            "signed_at": signed_at,
            "related_decisions": related,
        }

    raw = _legacy_adr_bundle(
        sections,
        [
            row(
                a_id,
                "ADR-801",
                "signed",
                ["adr-802", c_id, "ADR-801", {"type": "assessment", "id": b_id}, "ADR-999"],
                signed_at="2026-03-04T23:30:00+00:00",
            ),
            row(b_id, "ADR-802", "draft", [a_id]),
            row(c_id, "ADR-803", "draft", None),
        ],
    )

    preview = await diff_bundle(db, parse_bundle(raw), importer)
    links_preview = next(s for s in preview.sections if s.sheet == "AdrLinks")
    assert (links_preview.created, links_preview.skipped) == (3, 0)
    assert (await db.execute(select(ArchitectureDecision))).scalars().all() == []

    result = await apply_bundle(db, parse_bundle(raw), importer)
    assert result.total_failed == 0, result.as_dict()
    adrs = next(s for s in result.sections if s.sheet == "Adrs")
    links_sr = next(s for s in result.sections if s.sheet == "AdrLinks")
    assert (adrs.created, links_sr.created) == (3, links_preview.created)

    links = (
        await db.execute(
            select(
                ArchitectureDecisionLink.source_id,
                ArchitectureDecisionLink.target_id,
                ArchitectureDecisionLink.kind,
            )
        )
    ).all()
    assert sorted((str(s), str(t), k) for s, t, k in links) == sorted(
        [
            (a_id, b_id, "relates"),
            (a_id, c_id, "relates"),
            (b_id, a_id, "relates"),
        ]
    )
    by_ref = {
        r.reference_number: r
        for r in (await db.execute(select(ArchitectureDecision))).scalars().all()
    }
    signed = by_ref["ADR-801"]
    assert (signed.decided_on, signed.effective_from) == (date(2026, 3, 4), date(2026, 3, 4))
    assert (by_ref["ADR-802"].decided_on, by_ref["ADR-802"].effective_from) == (None, None)

    again = await apply_bundle(db, parse_bundle(raw), importer)
    links_sr = next(s for s in again.sections if s.sheet == "AdrLinks")
    adrs = next(s for s in again.sections if s.sheet == "Adrs")
    assert (adrs.created, adrs.skipped, links_sr.created) == (0, 3, 0)
    assert len((await db.execute(select(ArchitectureDecisionLink))).all()) == 3


async def test_an_older_bundle_keeps_dates_already_set_and_links_only_what_it_created(db):
    """A decision already on the target is not given links by an older bundle,
    and a signed decision's own dates are kept."""
    from datetime import date, datetime

    from app.models.architecture_decision import ArchitectureDecision
    from app.models.architecture_decision_link import ArchitectureDecisionLink
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    importer = await create_user(db, email="legacy-importer2@test.com", role="admin")
    sections = {s.sheet: s for s in ENTITY_SECTIONS}
    existing = ArchitectureDecision(reference_number="ADR-811", title="Here already")
    db.add(existing)
    await db.flush()
    new_id = "8a1c2f34-0000-4000-8000-0000000000d2"
    header_row = {c: None for c in sections["Adrs"].header()}
    rows = [
        header_row
        | {
            "id": str(existing.id),
            "reference_number": "ADR-811",
            "title": "Here already",
            "status": "draft",
            "revision_number": 1,
            "attributes": {},
            "related_decisions": ["ADR-812"],
        },
        header_row
        | {
            "id": new_id,
            "reference_number": "ADR-812",
            "title": "Arrives",
            "status": "signed",
            "revision_number": 1,
            "attributes": {},
            "signed_at": "2026-05-06T08:00:00+00:00",
            "decided_on": "2026-01-01",
            "related_decisions": "not json",
        },
    ]
    header = tuple(sections["Adrs"].header()) + ("related_decisions",)
    raw = _make_bundle({"Adrs": (header, frozenset({"related_decisions", "attributes"}), rows)})

    result = await apply_bundle(db, parse_bundle(raw), importer)

    assert result.total_failed == 0, result.as_dict()
    assert (await db.execute(select(ArchitectureDecisionLink))).all() == []
    arrived = (
        await db.execute(
            select(ArchitectureDecision).where(ArchitectureDecision.reference_number == "ADR-812")
        )
    ).scalar_one()
    assert (arrived.decided_on, arrived.effective_from) == (date(2026, 1, 1), date(2026, 5, 6))
    assert arrived.signed_at == datetime(2026, 5, 6, 8, tzinfo=UTC)


def _legacy_adr_row(sections, adr_id, ref, status, related, signed_at=None):
    """One ``Adrs`` row of an older bundle (every current column blank)."""
    return {c: None for c in sections["Adrs"].header()} | {
        "id": adr_id,
        "reference_number": ref,
        "title": f"Legacy {ref}",
        "status": status,
        "revision_number": 1,
        "attributes": {},
        "signatories": [],
        "signed_at": signed_at,
        "related_decisions": related,
    }


async def test_a_selective_apply_of_an_older_adrs_sheet_files_its_links_on_a_new_section(db):
    """Applying only the ``Adrs`` sheet of an older bundle still turns
    ``related_decisions`` into links, and counts them on an ``AdrLinks``
    section the run adds, since no ``AdrLinks`` section ran."""
    from app.models.architecture_decision_link import ArchitectureDecisionLink
    from app.services.workspace_io.applier import apply_selected
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    importer = await create_user(db, email="legacy-selective@test.com", role="admin")
    sections = {s.sheet: s for s in ENTITY_SECTIONS}
    a_id = "8a1c2f34-0000-4000-8000-0000000000e1"
    b_id = "8a1c2f34-0000-4000-8000-0000000000e2"
    raw = _legacy_adr_bundle(
        sections,
        [
            _legacy_adr_row(sections, a_id, "ADR-821", "draft", ["ADR-822"]),
            _legacy_adr_row(sections, b_id, "ADR-822", "draft", None),
        ],
    )

    result = await apply_selected(db, parse_bundle(raw), importer, sheets={"Adrs"}, dry_run=False)

    assert result.total_failed == 0, result.as_dict()
    assert [s.sheet for s in result.sections] == ["Adrs", "AdrLinks"]
    assert result.sections[1].created == 1
    links = (
        await db.execute(
            select(
                ArchitectureDecisionLink.source_id,
                ArchitectureDecisionLink.target_id,
                ArchitectureDecisionLink.kind,
            )
        )
    ).all()
    assert [(str(s), str(t), k) for s, t, k in links] == [(a_id, b_id, "relates")]


async def test_an_older_bundle_does_not_relink_a_pair_its_links_sheet_already_created(db):
    """A bundle carrying both an ``AdrLinks`` sheet and ``related_decisions``:
    a pair the sheet already linked keeps the sheet's link and kind, and the
    legacy column adds only the pair the sheet did not."""
    from app.models.architecture_decision_link import ArchitectureDecisionLink
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    importer = await create_user(db, email="legacy-both@test.com", role="admin")
    sections = {s.sheet: s for s in ENTITY_SECTIONS}
    a_id = "8a1c2f34-0000-4000-8000-0000000000f1"
    b_id = "8a1c2f34-0000-4000-8000-0000000000f2"
    c_id = "8a1c2f34-0000-4000-8000-0000000000f3"
    adr_header = tuple(sections["Adrs"].header()) + ("related_decisions",)
    link_header = tuple(sections["AdrLinks"].header())
    link_row = {c: None for c in link_header} | {
        "id": "8a1c2f34-0000-4000-8000-0000000000f9",
        "source_id": a_id,
        "target_id": b_id,
        "kind": "amends",
    }
    raw = _make_bundle(
        {
            "Adrs": (
                adr_header,
                frozenset({"related_decisions", "attributes", "signatories"}),
                [
                    _legacy_adr_row(sections, a_id, "ADR-831", "draft", ["ADR-832", "ADR-833"]),
                    _legacy_adr_row(sections, b_id, "ADR-832", "draft", None),
                    _legacy_adr_row(sections, c_id, "ADR-833", "draft", None),
                ],
            ),
            "AdrLinks": (link_header, frozenset(), [link_row]),
        }
    )

    result = await apply_bundle(db, parse_bundle(raw), importer)

    assert result.total_failed == 0, result.as_dict()
    links_sr = next(s for s in result.sections if s.sheet == "AdrLinks")
    assert links_sr.created == 2
    links = (
        await db.execute(
            select(
                ArchitectureDecisionLink.source_id,
                ArchitectureDecisionLink.target_id,
                ArchitectureDecisionLink.kind,
            )
        )
    ).all()
    assert sorted((str(s), str(t), k) for s, t, k in links) == [
        (a_id, b_id, "amends"),
        (a_id, c_id, "relates"),
    ]


async def test_an_older_bundle_dates_only_the_signed_decisions_it_created_in_utc(db):
    """Only a decision the import created, signed, with a ``signed_at`` takes
    its dates, and the date is the UTC one whatever the server's zone: a
    decision already here, a draft with a ``signed_at`` and a signed one
    without it keep their empty dates."""
    import os
    import time
    from datetime import date, datetime

    from app.models.architecture_decision import ArchitectureDecision
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    importer = await create_user(db, email="legacy-dates@test.com", role="admin")
    sections = {s.sheet: s for s in ENTITY_SECTIONS}
    here = ArchitectureDecision(
        reference_number="ADR-840",
        title="Signed here",
        status="signed",
        signed_at=datetime(2026, 2, 2, 9, tzinfo=UTC),
    )
    db.add(here)
    await db.flush()
    raw = _legacy_adr_bundle(
        sections,
        [
            _legacy_adr_row(
                sections,
                "8a1c2f34-0000-4000-8000-0000000000a1",
                "ADR-841",
                "signed",
                None,
                signed_at="2026-03-05T08:30:00+09:00",
            ),
            _legacy_adr_row(
                sections,
                "8a1c2f34-0000-4000-8000-0000000000a2",
                "ADR-842",
                "draft",
                None,
                signed_at="2026-03-04T10:00:00+00:00",
            ),
            _legacy_adr_row(
                sections, "8a1c2f34-0000-4000-8000-0000000000a3", "ADR-843", "signed", None
            ),
        ],
    )

    saved_tz = os.environ.get("TZ")
    # Windows lacks tzset. The input itself crosses the UTC date boundary.
    if hasattr(time, "tzset"):
        os.environ["TZ"] = "Asia/Tokyo"
        time.tzset()
    try:
        result = await apply_bundle(db, parse_bundle(raw), importer)
    finally:
        if hasattr(time, "tzset"):
            if saved_tz is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = saved_tz
            time.tzset()

    assert result.total_failed == 0, result.as_dict()
    by_ref = {
        r.reference_number: (r.decided_on, r.effective_from)
        for r in (await db.execute(select(ArchitectureDecision))).scalars().all()
    }
    assert by_ref == {
        "ADR-840": (None, None),
        "ADR-841": (date(2026, 3, 4), date(2026, 3, 4)),
        "ADR-842": (None, None),
        "ADR-843": (None, None),
    }


async def test_custom_languages_roundtrip(db):
    """A custom language and its strings survive export → delete → import:
    the two blobs travel as JSON assets (they are far over a cell's 32 767
    characters), the transient AI-job state does not travel, and a second
    import of the same bundle changes nothing."""
    import json

    from app.models.custom_locale import CustomLocale, CustomLocaleString

    user = await create_user(db, email="lang-ws@test.com", role="admin")
    loc = CustomLocale(
        code="he",
        name="עברית",
        english_name="Hebrew",
        rtl=True,
        enabled=True,
        translate_job={"status": "running", "total": 3},
        source="community",
        source_sha256="ab" * 32,
        source_commit="cd" * 20,
    )
    db.add(loc)
    await db.flush()
    strings = {f"k{i}": "שָׁלוֹם " * 20 for i in range(400)}
    meta = {k: {"h": "0123456789ab", "o": "ai"} for k in strings}
    db.add(CustomLocaleString(locale_id=loc.id, namespace="common", strings=strings, meta=meta))
    await db.flush()
    assert len(json.dumps(strings, ensure_ascii=False)) > 32767

    raw = await build_bundle(db)
    _, _, assets = bundle_io.unpack(raw)
    assert any(k.startswith("CustomLocaleStrings/") for k in assets)
    rows = parse_bundle(raw).rows("CustomLocales")
    assert [r["code"] for r in rows] == ["he"]
    assert "translate_job" not in rows[0]

    await db.execute(delete(CustomLocaleString))
    await db.execute(delete(CustomLocale))
    await db.flush()
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    restored = (await db.execute(select(CustomLocale))).scalar_one()
    await db.refresh(restored)
    assert (restored.id, restored.code, restored.name, restored.rtl, restored.enabled) == (
        loc.id,
        "he",
        "עברית",
        True,
        True,
    )
    assert restored.translate_job is None
    # Where it came from travels: the target can tell an update from it.
    assert (restored.source, restored.source_sha256, restored.source_commit) == (
        "community",
        "ab" * 32,
        "cd" * 20,
    )
    row = (await db.execute(select(CustomLocaleString))).scalar_one()
    await db.refresh(row)
    assert (row.namespace, row.locale_id) == ("common", loc.id)
    assert row.strings == strings
    assert row.meta == meta

    again = await apply_bundle(db, parse_bundle(raw), user)
    by_sheet = {s.sheet: s for s in again.sections}
    assert by_sheet["CustomLocales"].created == 0
    assert by_sheet["CustomLocaleStrings"].created == 0
    assert by_sheet["CustomLocaleStrings"].skipped == 1


async def test_a_custom_language_the_target_already_has_is_matched_by_code(db):
    """Two instances that each created ``nl``: the import keeps the target's
    language, adds the namespaces it lacks, skips the ones it has, and a
    second import changes nothing — no IntegrityError for the whole bundle."""
    from app.models.custom_locale import CustomLocale, CustomLocaleString

    user = await create_user(db, email="lang-match@test.com", role="admin")
    source = CustomLocale(code="nl", name="Nederlands", english_name="Dutch", enabled=True)
    db.add(source)
    await db.flush()
    db.add_all(
        [
            CustomLocaleString(
                locale_id=source.id, namespace="common", strings={"a": "bron"}, meta={}
            ),
            CustomLocaleString(locale_id=source.id, namespace="nav", strings={"b": "nav"}, meta={}),
        ]
    )
    await db.flush()
    raw = await build_bundle(db)

    await db.execute(delete(CustomLocaleString))
    await db.execute(delete(CustomLocale))
    await db.flush()
    target = CustomLocale(code="nl", name="Vlaams", english_name="Flemish")
    db.add(target)
    await db.flush()
    db.add(
        CustomLocaleString(locale_id=target.id, namespace="common", strings={"a": "doel"}, meta={})
    )
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0 and result.total_conflict == 0, result.as_dict()
    by_sheet = {s.sheet: s for s in result.sections}
    assert (by_sheet["CustomLocales"].created, by_sheet["CustomLocales"].skipped) == (0, 1)
    assert (by_sheet["CustomLocaleStrings"].created, by_sheet["CustomLocaleStrings"].skipped) == (
        1,
        1,
    )
    locales = (await db.execute(select(CustomLocale))).scalars().all()
    assert [(loc.id, loc.name) for loc in locales] == [(target.id, "Vlaams")]
    rows = {
        r.namespace: r
        for r in (
            await db.execute(select(CustomLocaleString).execution_options(populate_existing=True))
        ).scalars()
    }
    assert {ns: (r.locale_id, r.strings) for ns, r in rows.items()} == {
        "common": (target.id, {"a": "doel"}),
        "nav": (target.id, {"b": "nav"}),
    }

    again = await apply_bundle(db, parse_bundle(raw), user)
    by_sheet = {s.sheet: s for s in again.sections}
    assert by_sheet["CustomLocaleStrings"].created == 0
    assert by_sheet["CustomLocaleStrings"].skipped == 2


async def test_a_bundle_cannot_create_a_built_in_code(db):
    """A hand-edited bundle that names a language ``de`` is refused, with its
    strings — it would otherwise overwrite the German text of every label."""
    from app.models.custom_locale import CustomLocale, CustomLocaleString

    user = await create_user(db, email="lang-de@test.com", role="admin")
    loc = CustomLocale(code="nl", name="Nederlands", english_name="Dutch")
    db.add(loc)
    await db.flush()
    db.add(CustomLocaleString(locale_id=loc.id, namespace="common", strings={"a": "x"}, meta={}))
    await db.flush()
    raw = await build_bundle(db)
    await db.execute(delete(CustomLocaleString))
    await db.execute(delete(CustomLocale))
    await db.flush()

    bundle = parse_bundle(raw)
    for row in bundle.rows("CustomLocales"):
        row["code"] = "de"
    result = await apply_bundle(db, bundle, user)
    by_sheet = {s.sheet: s for s in result.sections}
    assert by_sheet["CustomLocales"].conflict == 1
    assert "built_in_code" in by_sheet["CustomLocales"].errors[0]
    assert by_sheet["CustomLocaleStrings"].conflict == 1
    assert "refused" in by_sheet["CustomLocaleStrings"].errors[0]
    assert (await db.execute(select(CustomLocale))).first() is None
    assert (await db.execute(select(CustomLocaleString))).first() is None


def test_rewrite_parents_without_a_matched_parent_changes_nothing():
    from app.services.workspace_io.entities import _rewrite_parents
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    section = next(s for s in ENTITY_SECTIONS if s.sheet == "CustomLocaleStrings")
    kwargs = {"locale_id": "a", "namespace": "common"}
    assert _rewrite_parents(section, kwargs, {}) is None
    assert kwargs == {"locale_id": "a", "namespace": "common"}
    assert _rewrite_parents(section, kwargs, {"CustomLocales": {"a": "b"}}) is None
    assert kwargs["locale_id"] == "b"
    assert "refused" in _rewrite_parents(section, kwargs, {"CustomLocales": {"b": None}})


async def test_refused_and_duplicate_language_rows_are_each_handled(db):
    """Two refused rows count two conflicts and do not stop a valid one after
    them; two bundle rows for one (language, namespace) land once; two new
    namespaces of one language both land."""
    import uuid as uuid_mod

    from app.models.custom_locale import CustomLocale, CustomLocaleString

    user = await create_user(db, email="lang-many@test.com", role="admin")
    keep = CustomLocale(code="nl", name="Nederlands", english_name="Dutch")
    db.add(keep)
    await db.flush()
    db.add(CustomLocaleString(locale_id=keep.id, namespace="common", strings={"a": "x"}, meta={}))
    await db.flush()
    raw = await build_bundle(db)
    await db.execute(delete(CustomLocaleString))
    await db.execute(delete(CustomLocale))
    await db.flush()

    bundle = parse_bundle(raw)
    (good,) = bundle.rows("CustomLocales")
    bad_de = {**good, "id": str(uuid_mod.uuid4()), "code": "de"}
    bad_fr = {**good, "id": str(uuid_mod.uuid4()), "code": "fr"}
    bundle.sheets["CustomLocales"] = [bad_de, bad_fr, good]
    (row,) = bundle.rows("CustomLocaleStrings")
    twin = {**row, "id": str(uuid_mod.uuid4())}
    nav = {**row, "id": str(uuid_mod.uuid4()), "namespace": "nav"}
    grc = {**row, "id": str(uuid_mod.uuid4()), "namespace": "grc"}
    bundle.sheets["CustomLocaleStrings"] = [row, twin, nav, grc]

    result = await apply_bundle(db, bundle, user)
    by_sheet = {s.sheet: s for s in result.sections}
    assert by_sheet["CustomLocales"].conflict == 2
    assert by_sheet["CustomLocales"].created == 1
    assert by_sheet["CustomLocaleStrings"].created == 3
    assert by_sheet["CustomLocaleStrings"].skipped == 1
    namespaces = sorted(
        r.namespace for r in (await db.execute(select(CustomLocaleString))).scalars()
    )
    assert namespaces == ["common", "grc", "nav"]


async def test_relation_lifecycle_and_its_type_switch_round_trip(db):
    """A relation's own dates and its type's lifecycle switch are exported and
    land on the rows the import creates."""
    user = await create_user(db, email="lc@test.com", role="admin")
    await create_card_type(db, key="Organization", label="Organization")
    await create_card_type(db, key="Application", label="Application")
    db.add(
        RelationType(
            key="orgRunsApp",
            label="runs",
            source_type_key="Organization",
            target_type_key="Application",
            built_in=False,
            lifecycle_enabled=True,
        )
    )
    org = await create_card(db, card_type="Organization", name="Org DE", user_id=user.id)
    app = await create_card(db, card_type="Application", name="ERP", user_id=user.id)
    db.add(
        Relation(
            type="orgRunsApp",
            source_id=org.id,
            target_id=app.id,
            lifecycle={"active": "2027-01-01", "endOfLife": "2031-12-31"},
        )
    )
    await db.flush()

    raw = await build_bundle(db)
    exported = parse_bundle(raw)
    [rel_row] = [r for r in exported.rows(schema.SHEET_RELATIONS) if r["type"] == "orgRunsApp"]
    assert "lifecycle" in rel_row
    [rt_row] = [r for r in exported.rows(schema.SHEET_RELATION_TYPES) if r["key"] == "orgRunsApp"]
    assert rt_row["lifecycle_enabled"] is True

    # Remove both, so the import has to create them.
    await db.execute(delete(Relation).where(Relation.type == "orgRunsApp"))
    await db.execute(delete(RelationType).where(RelationType.key == "orgRunsApp"))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    rt = (
        await db.execute(select(RelationType).where(RelationType.key == "orgRunsApp"))
    ).scalar_one()
    assert rt.lifecycle_enabled is True
    rel = (await db.execute(select(Relation).where(Relation.type == "orgRunsApp"))).scalar_one()
    assert rel.lifecycle == {"active": "2027-01-01", "endOfLife": "2031-12-31"}

    # A second import changes nothing: the relation is already present.
    again = await apply_bundle(db, parse_bundle(raw), user)
    rel_section = next(s for s in again.sections if s.sheet == schema.SHEET_RELATIONS)
    assert rel_section.created == 0


async def test_a_bundle_without_relation_dates_imports_them_empty(db):
    """A bundle written before relations carried dates (no ``lifecycle``
    value, an empty ``lifecycle_enabled`` cell) lands always in effect with
    the switch off — never a NULL in either NOT NULL column."""
    user = await create_user(db, email="old@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    await create_card(db, card_type="Widget", name="A", user_id=user.id)
    await create_card(db, card_type="Widget", name="B", user_id=user.id)
    # Already here with the switch on: an empty cell must leave it on, not
    # write NULL over it.
    db.add(
        RelationType(
            key="widget_tracked",
            label="tracks",
            source_type_key="Widget",
            target_type_key="Widget",
            built_in=False,
            lifecycle_enabled=True,
        )
    )
    await db.flush()
    legacy_type = {c: None for c in exp.RELATION_TYPE_COLUMNS} | {
        "source_type_key": "Widget",
        "target_type_key": "Widget",
        "cardinality": "n:m",
        "attributes_schema": [],
        "built_in": False,
        "is_hidden": False,
        "sort_order": 0,
        "translations": {},
        "source_visible": True,
        "source_mandatory": False,
        "target_visible": True,
        "target_mandatory": False,
    }
    relation_types = [
        legacy_type | {"key": "widget_tracked", "label": "tracks"},
        legacy_type | {"key": "widget_old", "label": "links"},
    ]
    legacy_columns = tuple(c for c in exp.RELATION_COLUMNS if c != "lifecycle")
    relations = [
        {
            "type": "widget_old",
            "source_type": "Widget",
            "source_ref": "A",
            "target_type": "Widget",
            "target_ref": "B",
            "description": None,
            "attributes": {},
        }
    ]
    raw = _make_bundle(
        {
            schema.SHEET_RELATION_TYPES: (
                # The switch's column first: an empty cell at the END of a row
                # is not read back at all (the row is shorter), so only here is
                # it read as a present, empty value — the case the applier must
                # not write as NULL.
                (
                    "lifecycle_enabled",
                    *(c for c in exp.RELATION_TYPE_COLUMNS if c != "lifecycle_enabled"),
                ),
                exp.RELATION_TYPE_JSON,
                relation_types,
            ),
            schema.SHEET_RELATIONS: (legacy_columns, exp.RELATION_JSON, relations),
        }
    )
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert result.total_conflict == 0, result.as_dict()
    rt = (
        await db.execute(select(RelationType).where(RelationType.key == "widget_old"))
    ).scalar_one()
    assert rt.lifecycle_enabled is False
    tracked = (
        await db.execute(select(RelationType).where(RelationType.key == "widget_tracked"))
    ).scalar_one()
    assert tracked.lifecycle_enabled is True
    rel = (await db.execute(select(Relation).where(Relation.type == "widget_old"))).scalar_one()
    await db.refresh(rel)
    assert rel.lifecycle == {}


async def test_bundle_relation_dates_are_validated_like_every_relation_write(db):
    """A hand-edited bundle or a content pack goes through the same validator
    as the API: an unpadded date is stored zero-padded (so the Python and SQL
    "in effect" twins agree), and a value that is not a lifecycle object is
    dropped — the relation still lands, always in effect, and the row is named
    in the section's errors."""
    user = await create_user(db, email="lcv@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    for name in ("A", "B", "C"):
        await create_card(db, card_type="Widget", name=name, user_id=user.id)
    db.add(
        RelationType(
            key="widget_dated",
            label="links",
            source_type_key="Widget",
            target_type_key="Widget",
            built_in=False,
        )
    )
    await db.flush()

    def rel(source, target, lifecycle):
        return {
            "type": "widget_dated",
            "source_type": "Widget",
            "source_ref": source,
            "target_type": "Widget",
            "target_ref": target,
            "description": None,
            "attributes": {},
            "lifecycle": lifecycle,
        }

    relations = [
        rel("A", "B", {"active": "2027-1-5", "endOfLife": None}),
        rel("B", "A", "next year"),
        rel("A", "C", {"golive": "2027-01-01"}),
        rel("C", "A", ["2027-01-01"]),
    ]
    raw = _make_bundle(
        {schema.SHEET_RELATIONS: (exp.RELATION_COLUMNS, exp.RELATION_JSON, relations)}
    )
    result = await apply_bundle(db, parse_bundle(raw), user)
    section = next(s for s in result.sections if s.sheet == schema.SHEET_RELATIONS)
    assert section.created == 4, result.as_dict()
    assert section.failed == 0
    assert len(section.errors) == 3, section.errors
    assert all("lifecycle dropped" in e for e in section.errors)
    assert any("'B' -> 'A'" in e for e in section.errors)
    # Each error names the row by its type and both ends, then says why.
    assert (
        "relation 'widget_dated' ('B' -> 'A'): lifecycle dropped — "
        "lifecycle must be an object of phase → date"
    ) in section.errors

    cards = {c.name: c.id for c in (await db.execute(select(Card))).scalars()}
    stored = {
        (r.source_id, r.target_id): r.lifecycle
        for r in (
            await db.execute(select(Relation).where(Relation.type == "widget_dated"))
        ).scalars()
    }
    assert stored == {
        (cards["A"], cards["B"]): {"active": "2027-01-05"},
        (cards["B"], cards["A"]): {},
        (cards["A"], cards["C"]): {},
        (cards["C"], cards["A"]): {},
    }


async def test_empty_text_in_a_not_null_column_survives_export_and_import(db):
    """#1435: a cost line saved without a description failed the whole import.

    The workbook reads an empty string back as an empty cell, so a NOT NULL
    text column holding ``""`` reached the insert as NULL. Every entity section
    now reads that cell back as ``""``, not only the two discussion sections.
    """
    from app.models.ppm_cost_line import PpmCostLine
    from app.models.todo import Todo

    user = await create_user(db, email="ppm@test.com", role="admin")
    await create_card_type(db, key="Initiative", label="Initiative")
    initiative = await create_card(db, card_type="Initiative", name="Move", user_id=user.id)
    line = PpmCostLine(
        initiative_id=initiative.id, description="", category="capex", planned=0, actual=20000
    )
    todo = Todo(card_id=initiative.id, description="", created_by=user.id)
    db.add_all([line, todo])
    await db.flush()
    line_id, todo_id = line.id, todo.id

    raw = await build_bundle(db)
    await db.execute(delete(PpmCostLine))
    await db.execute(delete(Todo))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    db.expire_all()
    restored_line = (
        await db.execute(select(PpmCostLine).where(PpmCostLine.id == line_id))
    ).scalar_one()
    assert restored_line.description == ""
    assert restored_line.actual == 20000
    restored_todo = (await db.execute(select(Todo).where(Todo.id == todo_id))).scalar_one()
    assert restored_todo.description == ""

    # Re-importing the same bundle stays a no-op.
    await db.refresh(user)  # expire_all() above dropped the role the import reads
    again = await apply_bundle(db, parse_bundle(raw), user)
    assert again.total_failed == 0, again.as_dict()
    for sheet in ("PpmCostLines", "Todos"):
        section = next(s for s in again.sections if s.sheet == sheet)
        assert (section.created, section.updated, section.skipped) == (0, 0, 1), sheet


async def test_an_entity_sheet_without_a_not_null_column_takes_its_default(db):
    """A bundle written before a column existed carries no cell for it: the
    column takes its default, not ``""`` and not NULL."""
    from app.models.todo import Todo

    user = await create_user(db, email="legacy@test.com", role="admin")
    todo_id = "7a0c1f7e-2b7e-4d55-9a61-0d3f6f1c2a11"
    columns = ("id", "description", "is_system")
    raw = _make_bundle(
        {
            "Todos": (
                columns,
                frozenset(),
                [{"id": todo_id, "description": "Call the vendor", "is_system": False}],
            )
        }
    )
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    created = (await db.execute(select(Todo).where(Todo.description == "Call the vendor"))).one()
    assert created[0].status == "open"


async def test_review_outcomes_roundtrip_with_their_user_by_email(db, tmp_path):
    """A decision's and a SoAW's review outcome survive export → delete →
    re-import; ``outcome_by`` travels as an e-mail address, never as this
    instance's user id, and a deleted user's name snapshot stays."""
    from datetime import datetime

    from app.models.architecture_decision import ArchitectureDecision
    from app.models.soaw import SoAW

    admin = await create_user(db, email="outcome-admin@test.com", role="admin")
    signer = await create_user(db, email="outcome-signer@test.com", role="admin")
    at = datetime(2026, 11, 20, 9, 30, tzinfo=UTC)
    rejected = ArchitectureDecision(
        reference_number="ADR-971",
        title="Rejected one",
        status="draft",
        created_by=admin.id,
        outcome="rejected",
        outcome_at=at,
        outcome_by=signer.id,
        outcome_by_name="Sig (then)",
        outcome_note="Too costly",
    )
    orphaned = ArchitectureDecision(
        reference_number="ADR-972",
        title="Withdrawn by someone gone",
        status="draft",
        created_by=admin.id,
        outcome="withdrawn",
        outcome_at=at,
        outcome_by=None,
        outcome_by_name="Former colleague",
    )
    soaw = SoAW(
        name="Sent back plan",
        sections={},
        signatories=[],
        created_by=admin.id,
        outcome="changes_requested",
        outcome_at=at,
        outcome_by=signer.id,
        outcome_by_name="Sig (then)",
        outcome_note="Scope?",
    )
    db.add_all([rejected, orphaned, soaw])
    await db.flush()
    rejected_id, orphaned_id, soaw_id = rejected.id, orphaned.id, soaw.id

    raw = await build_bundle(db)
    adrs = {r["reference_number"]: r for r in parse_bundle(raw).rows("Adrs")}
    assert "outcome_by" not in adrs["ADR-971"]
    assert adrs["ADR-971"]["outcome_by__email"] == "outcome-signer@test.com"
    assert adrs["ADR-972"].get("outcome_by__email") is None
    (soaw_row,) = [r for r in parse_bundle(raw).rows("Soaws") if r["name"] == "Sent back plan"]
    assert soaw_row["outcome_by__email"] == "outcome-signer@test.com"

    await db.execute(delete(ArchitectureDecision))
    await db.execute(delete(SoAW))
    await db.flush()
    db.expunge_all()

    path = tmp_path / "workspace.zip"
    path.write_bytes(raw)
    with parse_bundle(path) as bundle:
        result = await apply_bundle(db, bundle, admin)
    assert result.total_failed == 0, result.as_dict()

    got = await db.get(ArchitectureDecision, rejected_id)
    assert (got.outcome, got.outcome_at, got.outcome_by) == ("rejected", at, signer.id)
    assert (got.outcome_by_name, got.outcome_note) == ("Sig (then)", "Too costly")
    gone = await db.get(ArchitectureDecision, orphaned_id)
    assert (gone.outcome, gone.outcome_by, gone.outcome_by_name, gone.outcome_note) == (
        "withdrawn",
        None,
        "Former colleague",
        None,
    )
    restored = await db.get(SoAW, soaw_id)
    assert (restored.outcome, restored.outcome_by, restored.outcome_note) == (
        "changes_requested",
        signer.id,
        "Scope?",
    )

    # Same instance again: all-skip.
    again = await apply_bundle(db, parse_bundle(raw), admin)
    assert again.total_failed == 0, again.as_dict()
    sections = {s.sheet: s for s in again.sections}
    assert (sections["Adrs"].created, sections["Soaws"].created) == (0, 0)


# ── a calculation's switches ─────────────────────────────────────────────────


def _calc_section():
    return next(s for s in schema.CONFIG_SECTIONS if s.sheet == schema.SHEET_CALCULATIONS)


def _calc_row(**overrides) -> dict:
    return {
        "name": "days left",
        "description": None,
        "target_type_key": "Widget",
        "target_field_key": "daysLeft",
        "formula": "DAYS_BETWEEN(TODAY(), data.endDate)",
        "is_active": True,
        "execution_order": 0,
    } | overrides


async def _calculation(db, name="days left"):
    from app.models.calculation import Calculation

    return (
        await db.execute(
            select(Calculation)
            .where(Calculation.name == name)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()


def _calc_bundle(rows: list[dict], columns: tuple[str, ...] | None = None) -> bytes:
    section = _calc_section()
    return _make_bundle(
        {schema.SHEET_CALCULATIONS: (columns or section.columns, section.json_columns, rows)}
    )


async def test_a_calculations_switches_survive_a_round_trip(db):
    """ "Treat blank numbers as zero" was never carried (the column list
    predated it), so an imported roll-up failed on the target; the nightly
    switch travels the same way."""
    from app.models.calculation import Calculation

    user = await create_user(db, email="calc-switches@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    for name, on in (("days left", True), ("plain", False)):
        db.add(
            Calculation(
                name=name,
                target_type_key="Widget",
                target_field_key=name.replace(" ", ""),
                formula="1",
                is_active=True,
                blanks_as_zero=on,
                recalculate_daily=on,
            )
        )
    await db.flush()

    raw = await build_bundle(db)
    await db.execute(delete(Calculation))
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()

    switches = {
        c.name: (c.blanks_as_zero, c.recalculate_daily)
        for c in (await db.execute(select(Calculation))).scalars()
    }
    assert switches == {"days left": (True, True), "plain": (False, False)}
    # Re-importing the same bundle changes nothing.
    again = await apply_bundle(db, parse_bundle(raw), user)
    calcs = next(s for s in again.sections if s.sheet == schema.SHEET_CALCULATIONS)
    assert (calcs.created, calcs.updated, calcs.skipped) == (0, 0, 2)


async def test_an_empty_switch_cell_creates_the_calculation_switched_off(db):
    """A hand-written content pack lists the column and leaves the cell empty:
    the calculation is created with the column's default, not refused."""
    user = await create_user(db, email="calc-blank-create@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    raw = _calc_bundle([_calc_row(blanks_as_zero=None, recalculate_daily=True)])
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    calc = await _calculation(db)
    assert (calc.blanks_as_zero, calc.recalculate_daily) == (False, True)


async def test_an_empty_switch_cell_keeps_what_the_calculation_has(db):
    """… and on an existing calculation an empty cell is no statement at all:
    it cannot clear a NOT NULL column, so the switches stay as they are."""
    from app.models.calculation import Calculation

    user = await create_user(db, email="calc-blank-update@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    db.add(
        Calculation(
            **_calc_row(description="old"),
            blanks_as_zero=True,
            recalculate_daily=True,
        )
    )
    await db.flush()

    # The empty cell must not be the row's last: the workbook reader drops
    # trailing empty cells, which would make this "a column the sheet does
    # not carry" — a different rule, tested below.
    raw = _calc_bundle([_calc_row(blanks_as_zero=None, recalculate_daily=True, description="old")])
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    calcs = next(s for s in result.sections if s.sheet == schema.SHEET_CALCULATIONS)
    assert (calcs.updated, calcs.skipped) == (0, 1)
    calc = await _calculation(db)
    assert (calc.blanks_as_zero, calc.recalculate_daily) == (True, True)


async def test_an_empty_cell_still_clears_a_column_that_may_be_empty(db):
    """The rule is about NOT NULL columns only: an export keeps its ability
    to blank a description."""
    from app.models.calculation import Calculation

    user = await create_user(db, email="calc-blank-clear@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    db.add(Calculation(**_calc_row(description="old"), recalculate_daily=True))
    await db.flush()

    raw = _calc_bundle([_calc_row(description=None, recalculate_daily=False)])
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    calc = await _calculation(db)
    assert calc.description is None
    assert calc.recalculate_daily is False  # a value in the cell is still written


async def test_a_bundle_older_than_the_switches_leaves_them_alone(db):
    from app.models.calculation import Calculation

    user = await create_user(db, email="calc-old-bundle@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    db.add(Calculation(**_calc_row(), blanks_as_zero=True, recalculate_daily=True))
    await db.flush()

    old_columns = tuple(
        c for c in _calc_section().columns if c not in ("blanks_as_zero", "recalculate_daily")
    )
    result = await apply_bundle(db, parse_bundle(_calc_bundle([_calc_row()], old_columns)), user)
    assert result.total_failed == 0, result.as_dict()
    calc = await _calculation(db)
    assert (calc.blanks_as_zero, calc.recalculate_daily) == (True, True)


def _calcs_section_result(result):
    return next(s for s in result.sections if s.sheet == schema.SHEET_CALCULATIONS)


async def test_an_import_stores_an_active_calculation_with_a_refused_formula_switched_off(db):
    user = await create_user(db, email="calc-refused@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    rows = [
        _calc_row(name="forbidden", target_field_key="a", formula="len(relations)"),
        _calc_row(name="broken", target_field_key="b", formula="data.x +"),
        _calc_row(name="fine", target_field_key="c", formula="data.x"),
    ]
    result = await apply_bundle(db, parse_bundle(_calc_bundle(rows)), user)
    assert result.total_failed == 0, result.as_dict()

    assert (await _calculation(db, "forbidden")).is_active is False
    assert (await _calculation(db, "broken")).is_active is False
    assert (await _calculation(db, "fine")).is_active is True
    errors = _calcs_section_result(result).errors
    assert len(errors) == 2
    assert errors[0].startswith("Calculation 'forbidden' was imported switched off: ")
    assert errors[1].startswith("Calculation 'broken' was imported switched off: ")
    assert "syntax error" in errors[1]
    assert "syntax error" not in errors[0]


async def test_a_formula_cell_that_is_not_text_is_left_to_the_database_as_before(db):
    """The refused-formula check must not raise its own AttributeError on a number."""
    from sqlalchemy.exc import DBAPIError

    user = await create_user(db, email="calc-number@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    rows = [_calc_row(name="number", formula=42)]
    with pytest.raises(DBAPIError):
        await apply_bundle(db, parse_bundle(_calc_bundle(rows)), user)


async def test_an_import_switches_off_an_existing_calculation_when_the_row_has_no_is_active(db):
    from app.models.calculation import Calculation

    user = await create_user(db, email="calc-refused-upd@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    db.add(Calculation(**_calc_row()))
    await db.flush()

    columns = tuple(c for c in _calc_section().columns if c != "is_active")
    raw = _calc_bundle([_calc_row(formula="len(relations)")], columns)
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert (await _calculation(db)).is_active is False
    errors = _calcs_section_result(result).errors
    assert len(errors) == 1 and "was imported switched off" in errors[0]


async def test_an_import_keeps_an_existing_calculation_off_when_only_the_formula_is_refused(db):
    from app.models.calculation import Calculation

    user = await create_user(db, email="calc-refused-off@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    db.add(Calculation(**_calc_row(is_active=False)))
    await db.flush()

    raw = _calc_bundle([_calc_row(formula="len(relations)", is_active=False)])
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert (await _calculation(db)).is_active is False
    assert _calcs_section_result(result).errors == []


async def test_an_import_checks_the_stored_formula_when_the_row_carries_none(db):
    from app.models.calculation import Calculation

    user = await create_user(db, email="calc-refused-stored@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    db.add(Calculation(**_calc_row(formula="len(relations)")))
    await db.flush()

    columns = tuple(c for c in _calc_section().columns if c != "formula")
    raw = _calc_bundle([_calc_row(description="new text")], columns)
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert (await _calculation(db)).is_active is False
    assert len(_calcs_section_result(result).errors) == 1


async def test_a_new_calculation_without_is_active_is_created_off_with_no_error_line(db):
    user = await create_user(db, email="calc-refused-new@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    columns = tuple(c for c in _calc_section().columns if c != "is_active")
    raw = _calc_bundle([_calc_row(formula="len(relations)")], columns)
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert (await _calculation(db)).is_active is False
    assert _calcs_section_result(result).errors == []


async def test_a_refused_formula_is_reported_again_on_a_reimport(db):
    user = await create_user(db, email="calc-refused-again@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    raw = _calc_bundle([_calc_row(formula="len(relations)")])
    await apply_bundle(db, parse_bundle(raw), user)
    again = await apply_bundle(db, parse_bundle(raw), user)
    assert (await _calculation(db)).is_active is False
    # The bundle row still says active, so it is reported again.
    assert len(_calcs_section_result(again).errors) == 1


async def test_an_import_keeps_an_inactive_calculation_off_when_the_row_has_no_is_active(db):
    from app.models.calculation import Calculation

    user = await create_user(db, email="calc-refused-inactive@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    db.add(Calculation(**_calc_row(is_active=False)))
    await db.flush()

    columns = tuple(c for c in _calc_section().columns if c != "is_active")
    raw = _calc_bundle([_calc_row(formula="len(relations)")], columns)
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert (await _calculation(db)).is_active is False
    assert _calcs_section_result(result).errors == []


async def test_a_new_active_calculation_without_a_formula_fails_as_before(db):
    user = await create_user(db, email="calc-no-formula@test.com", role="admin")
    await create_card_type(db, key="Widget", label="Widget")
    columns = tuple(c for c in _calc_section().columns if c != "formula")
    raw = _calc_bundle([_calc_row()], columns)
    # The store refuses the NOT NULL column, as it did before the formula check existed;
    # the check itself must not raise first (no formula to read).
    with pytest.raises(IntegrityError, match="formula"):
        await apply_bundle(db, parse_bundle(raw), user)


async def test_workspace_omits_registry_and_preserves_destination_ldv_default(db):
    from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping

    actor = await create_user(db)
    await create_card_type(db)
    db.add(EnterpriseObject(key="Device", name="Device"))
    await db.flush()
    mapping = EnterpriseObjectCardMapping(
        enterprise_object_key="Device", card_type_key="Application", is_ldv_default=True
    )
    db.add(mapping)
    await db.flush()
    with parse_bundle(await build_bundle(db)) as exported:
        serialized = json.dumps(exported.sheets)
        for forbidden in (
            "EnterpriseObjects",
            "EnterpriseObjectCardMappings",
            "enterprise_object_key",
            "is_ldv_default",
            str(mapping.id),
        ):
            assert forbidden not in serialized
        result = await apply_bundle(db, exported, actor, commit=False)
        assert result.total_failed == 0
    await db.refresh(mapping)
    assert mapping.is_ldv_default is True
    assert (
        await db.scalar(select(EnterpriseObject.key).where(EnterpriseObject.key == "Device"))
        == "Device"
    )


@pytest.mark.parametrize("configured", [False, True])
@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("selective", [False, True])
@pytest.mark.parametrize("payload", ["legacy", "edited", "mixed"])
async def test_local_settings_survive_every_import(
    db, monkeypatch, configured, dry_run, selective, payload
):
    import copy

    from app.services.email_backends import runtime as mail_runtime
    from app.services.workspace_io import applier

    user = await create_user(db, role="admin")
    local = (
        {
            "currency": "EUR",
            "sso": {"enabled": False, "role_map": [{"value": "Local", "role": "admin"}]},
            "ai": {"providerUrl": "local", "apiKey": "enc:local", "enabledTypes": []},
            "mcp": {"enabled": False},
            "registrationEnabled": False,
            "updateCheck": {"latestVersion": "local"},
            "extensionStoreCheck": {"knownKeys": ["local"]},
            "lastAnnouncedVersion": "local",
            "announcedFromVersion": "older-local",
            "relationLifecycleSweptThrough": "2026-01-01",
            "calculationDailySweptThrough": "2026-01-02",
            "archimate4DefaultsApplied": True,
            "ext.jira.secret.token": "enc:local",
        }
        if configured
        else {}
    )
    email = {"smtp_host": "local", "smtp_password": "enc:local"} if configured else {}
    row = AppSettings(
        id="default", general_settings=copy.deepcopy(local), email_settings=dict(email)
    )
    db.add(row)
    await db.flush()
    runtime_calls = []
    monkeypatch.setattr(mail_runtime, "apply_email_settings_to_runtime", runtime_calls.append)
    monkeypatch.setattr(
        applier, "apply_email_settings_to_runtime", runtime_calls.append, raising=False
    )
    incoming = {
        "sso": {"enabled": True, "role_map": [{"value": "Source", "role": "admin"}]},
        "ai": {"enabled": True, "providerUrl": "source", "apiKey": "plain"},
        "mcp": {"enabled": True},
        "registrationEnabled": True,
        "updateCheck": {"latestVersion": "source"},
        "extensionStoreCheck": {"knownKeys": ["source"]},
        "lastAnnouncedVersion": "source",
        "announcedFromVersion": "older-source",
        "relationLifecycleSweptThrough": "2027-01-01",
        "calculationDailySweptThrough": "2027-01-02",
        "archimate4DefaultsApplied": False,
        "ext.jira.secret.token": "plain",
    }
    if payload != "legacy":
        incoming["ai"] = "edited scalar"
    expected = copy.deepcopy(local)
    if payload == "mixed":
        incoming.update(currency="CHF", nested=[1, ["enc:hidden", 2]])
        incoming["ai"] = {
            "providerUrl": "source",
            "enabledTypes": ["Application"],
            "portfolioInsightsEnabled": True,
        }
        expected.update(currency="CHF", nested=[1, [2]])
        expected["ai"] = {
            **local.get("ai", {}),
            "enabledTypes": ["Application"],
            "portfolioInsightsEnabled": True,
        }
    bundle = bundle_io.WorkspaceBundle(
        manifest={},
        sheets={
            schema.SHEET_SETTINGS: [
                {"key": "email_settings", "value": "invalid JSON intentionally ignored"},
                {"key": "general_settings", "value": json.dumps(incoming)},
            ]
        },
        assets={},
    )
    original = copy.deepcopy(bundle.sheets)
    if selective:
        result = await apply_selected(
            db, bundle, user, sheets={schema.SHEET_SETTINGS}, dry_run=dry_run
        )
    elif dry_run:
        result = await diff_bundle(db, bundle, user)
    else:
        result = await apply_bundle(db, bundle, user)
    await db.refresh(row)
    assert row.general_settings == (local if dry_run else expected)
    assert row.email_settings == email
    assert runtime_calls == []
    assert bundle.sheets == original
    sr = next(section for section in result.sections if section.sheet == schema.SHEET_SETTINGS)
    assert sr.updated + sr.skipped == 2
    assert sr.skip_reasons.get("instance_local") == (1 if payload == "mixed" else 2)
    assert sr.conflict == 0


@pytest.mark.parametrize("as_path", [False, True])
@pytest.mark.parametrize("dry_run", [False, True])
async def test_excluded_mail_overflow_is_never_decoded(db, tmp_path, monkeypatch, as_path, dry_run):
    import openpyxl

    from app.services.email_backends import runtime as mail_runtime
    from app.services.workspace_io import applier

    user = await create_user(db, role="admin")
    runtime_calls = []
    monkeypatch.setattr(mail_runtime, "apply_email_settings_to_runtime", runtime_calls.append)
    monkeypatch.setattr(
        applier, "apply_email_settings_to_runtime", runtime_calls.append, raising=False
    )
    wb = openpyxl.Workbook(write_only=True)
    bundle_io.write_sheet(
        wb,
        schema.SHEET_SETTINGS,
        ["key", "value"],
        [
            {"key": "email_settings", "value": bundle_io.OVERFLOW_PREFIX + "overflow/mail.txt"},
            {"key": "general_settings", "value": json.dumps({"currency": "CHF"})},
        ],
    )
    output = io.BytesIO()
    wb.save(output)
    raw = bundle_io.pack(
        {"format_version": "1"}, output.getvalue(), {"overflow/mail.txt": b"\xff\xfe"}
    )
    path = tmp_path / "legacy.zip"
    path.write_bytes(raw)
    with parse_bundle(path if as_path else raw) as bundle:
        result = await apply_selected(
            db, bundle, user, sheets={schema.SHEET_SETTINGS}, dry_run=dry_run
        )
    sr = next(section for section in result.sections if section.sheet == schema.SHEET_SETTINGS)
    assert (sr.updated, sr.skipped, sr.conflict) == (1, 1, 0)
    assert sr.skip_reasons == {"instance_local": 1}
    assert runtime_calls == []
    stored = (await db.execute(select(AppSettings))).scalar_one_or_none()
    if dry_run:
        assert stored is None
    else:
        assert stored.general_settings == {"currency": "CHF"}
        assert stored.email_settings == {}


async def test_encrypted_ai_preference_not_exported(db):
    db.add(
        AppSettings(
            id="default", general_settings={"ai": {"enabledTypes": "enc:x"}}, email_settings={}
        )
    )
    await db.flush()
    with parse_bundle(await build_bundle(db)) as source:
        general = next(
            row for row in source.rows(schema.SHEET_SETTINGS) if row["key"] == "general_settings"
        )
        assert json.loads(general["value"]) == {}


def _policy_type_row(columns, **overrides):
    return dict.fromkeys(columns) | {
        "key": "Widget",
        "label": "Widget",
        "icon": "widgets",
        "color": "#123456",
        "has_hierarchy": False,
        "has_successors": False,
        "allow_card_logo": False,
        "subtypes": [],
        "hierarchy_labels": [],
        "fields_schema": [],
        "stakeholder_roles": [],
        "section_config": {},
        "built_in": False,
        "is_hidden": False,
        "sort_order": 0,
        "translations": {},
        **overrides,
    }


def _card_type_errors(result) -> list[str]:
    [section] = [s for s in result.sections if s.sheet == schema.SHEET_CARD_TYPES]
    return section.errors


async def test_the_approval_policy_roundtrips(db):
    """Export → change on the target → re-import restores both columns; a
    second import of the same bundle is all-skip."""
    user = await create_user(db, email="policy@test.com", role="admin")
    await create_card_type(
        db,
        key="Application",
        label="Application",
        approval_requires_fields=True,
        approval_min_data_quality=70,
    )
    raw = await build_bundle(db)

    ct = (await db.execute(select(CardType).where(CardType.key == "Application"))).scalar_one()
    ct.approval_requires_fields = False
    ct.approval_min_data_quality = None
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert _card_type_errors(result) == []
    await db.refresh(ct)
    assert ct.approval_requires_fields is True
    assert ct.approval_min_data_quality == 70

    again = await apply_bundle(db, parse_bundle(raw), user)
    [section] = [s for s in again.sections if s.sheet == schema.SHEET_CARD_TYPES]
    assert section.updated == 0 and section.created == 0


async def test_a_bundle_without_the_policy_columns_keeps_the_target_s(db):
    """An export from before #1494 says nothing about approval: a new type is
    off, an existing type keeps its policy."""
    user = await create_user(db, email="legacy-policy@test.com", role="admin")
    await create_card_type(
        db,
        key="Gadget",
        label="Gadget",
        approval_requires_fields=True,
        approval_min_data_quality=55,
    )
    legacy = tuple(
        c
        for c in exp.CARD_TYPE_COLUMNS
        if c not in ("approval_requires_fields", "approval_min_data_quality")
    )
    raw = _make_bundle(
        {
            schema.SHEET_CARD_TYPES: (
                legacy,
                exp.CARD_TYPE_JSON,
                [_policy_type_row(legacy), _policy_type_row(legacy, key="Gadget", label="G")],
            )
        }
    )
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    widget = (await db.execute(select(CardType).where(CardType.key == "Widget"))).scalar_one()
    assert widget.approval_requires_fields is False
    assert widget.approval_min_data_quality is None
    gadget = (await db.execute(select(CardType).where(CardType.key == "Gadget"))).scalar_one()
    await db.refresh(gadget)
    assert gadget.label == "G"
    assert gadget.approval_requires_fields is True
    assert gadget.approval_min_data_quality == 55


async def test_blank_policy_cells_never_write_null_into_the_switch(db):
    user = await create_user(db, email="blank-policy@test.com", role="admin")
    raw = _make_bundle(
        {
            schema.SHEET_CARD_TYPES: (
                exp.CARD_TYPE_COLUMNS,
                exp.CARD_TYPE_JSON,
                [_policy_type_row(exp.CARD_TYPE_COLUMNS)],
            )
        }
    )
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert _card_type_errors(result) == []
    widget = (await db.execute(select(CardType).where(CardType.key == "Widget"))).scalar_one()
    assert widget.approval_requires_fields is False
    assert widget.approval_min_data_quality is None


async def test_spreadsheet_spellings_of_the_policy_are_read(db):
    user = await create_user(db, email="spelled-policy@test.com", role="admin")
    raw = _make_bundle(
        {
            schema.SHEET_CARD_TYPES: (
                exp.CARD_TYPE_COLUMNS,
                exp.CARD_TYPE_JSON,
                [
                    _policy_type_row(
                        exp.CARD_TYPE_COLUMNS,
                        approval_requires_fields="TRUE",
                        approval_min_data_quality=80.0,
                    )
                ],
            )
        }
    )
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    widget = (await db.execute(select(CardType).where(CardType.key == "Widget"))).scalar_one()
    assert widget.approval_requires_fields is True
    assert widget.approval_min_data_quality == 80


async def test_an_invalid_policy_value_is_dropped_with_a_report_line(db):
    user = await create_user(db, email="bad-policy@test.com", role="admin")
    await create_card_type(
        db,
        key="Widget",
        label="Widget",
        approval_requires_fields=True,
        approval_min_data_quality=60,
    )
    raw = _make_bundle(
        {
            schema.SHEET_CARD_TYPES: (
                exp.CARD_TYPE_COLUMNS,
                exp.CARD_TYPE_JSON,
                [
                    _policy_type_row(
                        exp.CARD_TYPE_COLUMNS,
                        approval_requires_fields="perhaps",
                        approval_min_data_quality=250,
                    )
                ],
            )
        }
    )
    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    assert _card_type_errors(result) == [
        "card type 'Widget': approval_requires_fields 'perhaps' is not a boolean; ignored",
        "card type 'Widget': approval_min_data_quality 250 is not a whole number "
        "from 1 to 100; ignored",
    ]
    widget = (await db.execute(select(CardType).where(CardType.key == "Widget"))).scalar_one()
    await db.refresh(widget)
    assert widget.approval_requires_fields is True
    assert widget.approval_min_data_quality == 60


async def test_a_work_items_external_reference_survives_export_and_import(db):
    """Discussion 1525: ``external_url`` / ``external_ref`` on a work package and
    a task are plain columns of covered entity sections, so they travel by
    introspection."""
    from app.models.ppm_task import PpmTask
    from app.models.ppm_wbs import PpmWbs

    user = await create_user(db, email="ppm-ref@test.com", role="admin")
    await create_card_type(db, key="Initiative", label="Initiative")
    initiative = await create_card(db, card_type="Initiative", name="Move", user_id=user.id)
    wbs = PpmWbs(
        initiative_id=initiative.id,
        title="Build",
        external_url="https://jira.example.com/browse/ERP-1",
        external_ref="ERP-1",
    )
    db.add(wbs)
    await db.flush()
    task = PpmTask(
        initiative_id=initiative.id,
        title="Configure",
        wbs_id=wbs.id,
        external_url="https://planner.example.com/task/9",
        external_ref=None,
    )
    db.add(task)
    await db.flush()
    wbs_id, task_id = wbs.id, task.id

    raw = await build_bundle(db)
    await db.execute(delete(PpmTask))
    await db.execute(delete(PpmWbs))
    await db.flush()

    result = await apply_bundle(db, parse_bundle(raw), user)
    assert result.total_failed == 0, result.as_dict()
    db.expire_all()
    await db.refresh(user)
    restored_wbs = (await db.execute(select(PpmWbs).where(PpmWbs.id == wbs_id))).scalar_one()
    assert (restored_wbs.external_url, restored_wbs.external_ref) == (
        "https://jira.example.com/browse/ERP-1",
        "ERP-1",
    )
    restored_task = (await db.execute(select(PpmTask).where(PpmTask.id == task_id))).scalar_one()
    assert (restored_task.external_url, restored_task.external_ref) == (
        "https://planner.example.com/task/9",
        None,
    )

    again = await apply_bundle(db, parse_bundle(raw), user)
    assert again.total_failed == 0, again.as_dict()
    for sheet in ("PpmWbs", "PpmTasks"):
        section = next(s for s in again.sections if s.sheet == sheet)
        assert (section.created, section.updated, section.skipped) == (0, 0, 1), sheet


async def _transfer(db, actor, sheets, *, selected, preview=False):
    bundle = bundle_io.WorkspaceBundle(manifest={}, sheets=sheets)
    if selected:
        return await apply_selected(db, bundle, actor, sheets=set(sheets), dry_run=preview)
    return await (diff_bundle if preview else apply_bundle)(db, bundle, actor)


@pytest.mark.parametrize("selected", [False, True])
async def test_wildcard_viewer_is_only_accepted_as_an_explicit_role(db, selected):
    actor = await create_user(db)
    viewer = await create_role(db, key="viewer", permissions={"*": True})
    sheets = {
        schema.SHEET_ROLES: [{"key": "viewer", "label": "Viewer"}],
        schema.SHEET_USERS: [
            {"email": "explicit@example.org", "role": "viewer"},
            {"email": "missing@example.org"},
            {"email": "unknown@example.org", "role": "unknown"},
        ],
    }
    for preview in [True, False]:
        report = await _transfer(db, actor, sheets, selected=selected, preview=preview)
        users = next(s for s in report.sections if s.sheet == schema.SHEET_USERS)
        assert (users.created, users.conflict) == (1, 2)
        assert any("missing@example.org" in error and "Viewer" in error for error in users.errors)
        assert any("unknown@example.org" in error and "Viewer" in error for error in users.errors)
        await db.refresh(viewer)
        assert viewer.permissions == {"*": True} and not viewer.is_default
        if preview:
            assert list(await db.scalars(select(User))) == [actor]
    [created] = list(await db.scalars(select(User).where(User.id != actor.id)))
    assert created.email == "explicit@example.org" and created.role == "viewer"
    assert not created.is_active


@pytest.mark.parametrize("selected", [False, True])
@pytest.mark.parametrize("viewer_state", ["missing", "archived"])
async def test_viewer_fallback(db, selected, viewer_state):
    from app.models.stakeholder import Stakeholder
    from tests.conftest import create_stakeholder_role_def

    actor = await create_user(db)
    member = await create_role(db, key="member", permissions={"inventory.view": True})
    viewer = await create_role(db, key="viewer", permissions={"inventory.view": True})
    default = await create_role(db, key="staff", is_default=True)
    retired = await create_role(db, key="retired")
    retired.is_archived = True
    await create_card_type(db)
    await create_stakeholder_role_def(db)
    card = await create_card(db)
    await db.flush()
    holder_id = uuid.uuid4()
    sheets = {
        schema.SHEET_ROLES: [
            {
                "key": "viewer",
                "label": "Viewer",
                "is_archived": True,
                "is_system": False,
                "permissions": {"*": True},
            },
            {"key": "member", "label": "Member", "is_default": True, "is_archived": True},
            {"key": "retired", "label": "Retired", "is_archived": False},
        ],
        schema.SHEET_USERS: [
            {"email": "valid@example.org", "role": "member"},
            {"email": "unknown@example.org", "role": "unknown"},
            {"email": "retired@example.org", "role": "retired"},
            {"email": "missing@example.org"},
            {"email": actor.email, "role": "viewer"},
        ],
        "Stakeholders": [
            {
                "id": str(holder_id),
                "user_id__email": "unknown@example.org",
                "card_id__ref": card.name,
                "card_id__type": card.type,
                "role": "responsible",
            },
        ],
    }
    preview = await _transfer(db, actor, sheets, selected=selected, preview=True)
    assert next(s for s in preview.sections if s.sheet == schema.SHEET_USERS).created == 4
    assert list(await db.scalars(select(User))) == [actor]
    if viewer_state == "archived":
        viewer.is_archived = True
    else:
        await db.delete(viewer)
    await db.flush()
    for dry_run in [True, False]:
        result = await _transfer(db, actor, sheets, selected=selected, preview=dry_run)
        users = next(s for s in result.sections if s.sheet == schema.SHEET_USERS)
        assert users.created == 1 and users.conflict == 3
        assert any("unknown@example.org" in e and "Viewer" in e for e in users.errors)
        holders = next(s for s in result.sections if s.sheet == "Stakeholders")
        assert any("unknown@example.org" in e for e in holders.errors)
        assert await db.get(Stakeholder, holder_id) is None
        if dry_run:
            assert list(await db.scalars(select(User))) == [actor]
    [created] = (await db.scalars(select(User).where(User.id != actor.id))).all()
    assert (created.email, created.role, created.is_active) == (
        "valid@example.org",
        "member",
        False,
    )
    assert actor.role == "admin"
    assert default.is_default and not member.is_default and not member.is_archived
    assert retired.is_archived
    if viewer_state == "archived":
        await db.refresh(viewer)
        assert viewer.is_archived and viewer.is_system
        viewer.is_archived = False
    else:
        assert await db.scalar(select(Role).where(Role.key == "viewer")) is None
        viewer = await create_role(db, key="viewer", permissions={"inventory.view": True})
    await db.flush()
    for _ in range(2):
        result = await _transfer(db, actor, sheets, selected=selected)
        assert result.total_failed == result.total_conflict == 0, result.as_dict()
    users = list(await db.scalars(select(User).where(User.role == "viewer")))
    assert len(users) == 3 and not any(u.is_active for u in users)
    assert (
        viewer.is_system
        and not viewer.is_archived
        and viewer.permissions == {"inventory.view": True}
    )
    assert (await db.get(Stakeholder, holder_id)).user_id == next(
        u.id for u in users if u.email == "unknown@example.org"
    )


@pytest.mark.parametrize("selected", [False, True])
async def test_approval_transfer_respects_local_overrides(db, selected):
    from app.core.permissions import (
        BPM_ADMIN_PERMISSIONS,
        MEMBER_PERMISSIONS,
        PROCESS_OWNER_CARD_PERMISSIONS,
        TECH_APP_OWNER_CARD_PERMISSIONS,
    )
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition
    from tests.conftest import create_stakeholder_role_def

    actor = await create_user(db)
    await create_card_type(db, built_in=True)
    await create_card_type(db, key="ITComponent", built_in=True)
    await create_card_type(db, key="BusinessProcess", built_in=True)
    global_key = "inventory.approval_status"
    card_key = "card.approval_status"
    revoked = await create_stakeholder_role_def(
        db, key="technicalApplicationOwner", permissions={card_key: False}
    )
    await create_role(db, key="member", permissions={global_key: False})
    old_member = {**MEMBER_PERMISSIONS, "inventory.quality_seal": True}
    old_member.pop(global_key)
    sheets = {
        schema.SHEET_ROLES: [
            {"key": "member", "label": "Member", "permissions": old_member},
            {
                "key": "bpm_admin",
                "label": "BPM Admin",
                "permissions": {**BPM_ADMIN_PERMISSIONS, global_key: True},
            },
            {"key": "custom", "label": "Custom", "permissions": {global_key: True}},
        ],
        schema.SHEET_STAKEHOLDER_ROLES: [
            {
                "key": "processOwner",
                "card_type_key": "BusinessProcess",
                "label": "Owner",
                "permissions": {**PROCESS_OWNER_CARD_PERMISSIONS, card_key: True},
            },
            {
                "key": "technicalApplicationOwner",
                "card_type_key": "Application",
                "label": "A",
                "permissions": TECH_APP_OWNER_CARD_PERMISSIONS.copy(),
            },
            {
                "key": "technicalComponentOwner",
                "card_type_key": "ITComponent",
                "label": "I",
                "permissions": {**TECH_APP_OWNER_CARD_PERMISSIONS, card_key: False},
            },
            {
                "key": "processDesign",
                "card_type_key": "BusinessProcess",
                "label": "Designer",
                "permissions": {card_key: True, "card.view": True},
            },
        ],
    }
    for preview in [True, False, False]:
        result = await _transfer(db, actor, sheets, selected=selected, preview=preview)
        assert any("processDesign" in e for s in result.sections for e in s.errors)
        assert result.total_failed == 0
    roles = {r.key: r.permissions for r in await db.scalars(select(Role))}
    assert not roles["member"][global_key] and not roles["bpm_admin"][global_key]
    assert roles["custom"][global_key]
    assignments = {
        r.key: r.permissions for r in await db.scalars(select(StakeholderRoleDefinition))
    }
    assert not assignments["processOwner"][card_key]
    assert not assignments["processDesign"].get(card_key)
    assert assignments["technicalComponentOwner"][card_key]
    await db.refresh(revoked)
    assert revoked.permissions[card_key] is False


@pytest.mark.parametrize("marker", [None, False, True])
@pytest.mark.parametrize("selected", [False, True])
async def test_rescore_marker_is_local_even_on_reimport(db, marker, selected):
    actor = await create_user(db)
    await create_card_type(db)
    card = await create_card(db, data_quality=37)
    keys = [
        "dataQualityCanonicalRescoreDoneV8",
        "dataQualityCanonicalRescoreDoneV99",
        "approvalDefaultsApplied231",
    ]
    local = dict.fromkeys(keys, marker) if marker is not None else {}
    settings = AppSettings(id="default", general_settings=local.copy())
    db.add(settings)
    await db.flush()
    with parse_bundle(await build_bundle(db)) as exported:
        [row] = [r for r in exported.rows(schema.SHEET_SETTINGS) if r["key"] == "general_settings"]
        assert not set(keys).intersection(json.loads(row["value"]))
    sheets = {
        schema.SHEET_SETTINGS: [
            {"key": "general_settings", "value": dict.fromkeys(keys, not marker)}
        ]
    }
    for preview in [True, False, False]:
        await _transfer(db, actor, sheets, selected=selected, preview=preview)
        await db.refresh(settings)
        await db.refresh(card)
        assert settings.general_settings == local
        assert (card.data_quality == 37) is (preview or selected)


@pytest.fixture
async def mapped_workspace(db):
    from app.models.archimate_relation_mapping import ArchimateRelationMapping
    from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
    from app.services.archimate.mapping_profiles import save_elements

    actor = await create_user(db)
    ct = await create_card_type(
        db,
        subtypes=[
            {"key": "SaaS", "label": "SaaS"},
            {"key": "Legacy", "label": "On-premises"},
            {"key": "old", "label": "Unmapped"},
        ],
    )
    await create_card_type(db, key="ITComponent")
    rt = await create_relation_type(db)
    db.add(EnterpriseObject(key="Node", name="Node"))
    for key in ["service", "role"]:
        db.add(EnterpriseObject(key=key, name=key, archimate_version="4.0"))
    await db.flush()
    db.add(
        EnterpriseObjectCardMapping(
            enterprise_object_key="Node",
            card_type_key=ct.key,
            card_subtype_key="Legacy",
            is_ldv_default=True,
        )
    )
    db.add(
        ArchimateRelationMapping(
            relation_type_id=rt.id,
            archimate_version="4.0",
            relationship="access",
            inverse=True,
            access_mode="crud",
        )
    )
    await save_elements(db, ct.key, {None: "service", "SaaS": "role"})
    await db.flush()
    return actor, ct, rt.id


async def test_archimate_mapping_round_trips(db, mapped_workspace):
    from app.services.archimate import drawio4, mapping_profiles

    actor, ct, rid = mapped_workspace
    with parse_bundle(await build_bundle(db)) as exported:
        await mapping_profiles.save_elements(db, ct.key, {None: None, "SaaS": None})
        relation = await mapping_profiles.relation_row(db, rid)
        relation.relationship = "triggering"
        relation.inverse = False
        relation.access_mode = None
        await db.flush()
        for again in [False, True]:
            report = await apply_bundle(db, exported, actor)
            assert report.total_failed == 0
            assert await drawio4.load_element_mappings(db) == {
                ("Application", None): "service",
                ("Application", "SaaS"): "role",
            }
            assert all("archimate_element" not in sub for sub in ct.subtypes)
            assert mapping_profiles.relation_values(
                await mapping_profiles.relation_row(db, rid)
            ) == {
                "archimate_relationship": "access",
                "archimate_inverse": True,
                "archimate_access_mode": "crud",
            }
            for section in report.sections:
                if section.sheet in {schema.SHEET_CARD_TYPES, schema.SHEET_RELATION_TYPES}:
                    assert section.updated == int(not again)


@pytest.mark.parametrize("selected", [False, True])
@pytest.mark.parametrize("mode", ["absent", "blank", "invalid"])
async def test_local_subtypes_and_versioned_overrides(db, mapped_workspace, selected, mode):
    from app.models.enterprise_object import EnterpriseObjectCardMapping
    from app.services.archimate import drawio4

    actor, ct, _ = mapped_workspace
    row = {"key": "Application", "subtypes": [{"key": "SaaS"}, {"key": "Microservice"}]}
    if mode == "blank":
        row["archimate_element"] = None
        row["subtypes"][0]["archimate_element"] = None
    if mode == "invalid":
        row["archimate_element"] = "role"
        row["subtypes"][0]["archimate_element"] = "unknown"
    original = {("Application", None): "service", ("Application", "SaaS"): "role"}
    for preview in [True, False, False]:
        result = await _transfer(
            db, actor, {schema.SHEET_CARD_TYPES: [row]}, selected=selected, preview=preview
        )
        errors = _card_type_errors(result)
        assert any("Application" in e and "Legacy" in e for e in errors)
        assert any("unknown" in e for e in errors) is (mode == "invalid")
        await db.refresh(ct)
        assert [s["key"] for s in ct.subtypes] == (
            ["SaaS", "Legacy", "old"] if preview else ["SaaS", "Microservice", "Legacy"]
        )
        assert await drawio4.load_element_mappings(db) == (
            {} if mode == "blank" and not preview else original
        )
        native = await db.scalar(
            select(EnterpriseObjectCardMapping).where(
                EnterpriseObjectCardMapping.archimate_version == "3.2"
            )
        )
        assert native.is_ldv_default and native.card_subtype_key == "Legacy"


@pytest.mark.parametrize(
    ("changes", "expected", "warn"),
    [
        ({}, ("access", True, "crud"), False),
        (
            {"archimate_inverse": None, "archimate_access_mode": None},
            ("access", True, "Access"),
            False,
        ),
        ({"archimate_inverse": False}, ("access", False, "crud"), False),
        ({"archimate_relationship": "triggering"}, ("triggering", True, None), False),
        ({"archimate_relationship": None}, (None, False, None), False),
        (
            {"archimate_relationship": "unknown", "archimate_inverse": False},
            ("access", True, "crud"),
            True,
        ),
        (
            {"archimate_access_mode": "invalid", "archimate_inverse": False},
            ("access", True, "crud"),
            True,
        ),
        (
            {"archimate_inverse": "invalid", "archimate_access_mode": "Read"},
            ("access", True, "crud"),
            True,
        ),
    ],
)
async def test_transfer_relation_mapping_is_atomic(db, mapped_workspace, changes, expected, warn):
    from app.services.archimate.mapping_profiles import relation_row

    actor, _, rid = mapped_workspace
    for preview in [True, False]:
        report = await _transfer(
            db,
            actor,
            {
                schema.SHEET_RELATION_TYPES: [{"key": "app_to_itc", **changes}],
            },
            selected=True,
            preview=preview,
        )
        assert any(s.errors for s in report.sections) is warn
        row = await relation_row(db, rid)
        assert (row.relationship, row.inverse, row.access_mode) == (
            ("access", True, "crud") if preview else expected
        )


async def test_selective_policy_updates_are_independent(db):
    actor = await create_user(db)
    ct = await create_card_type(db, approval_requires_fields=True, approval_min_data_quality=70)
    for switch, threshold, expected in [(None, None, None), ("bad", 65, 65)]:
        for preview in [True, False]:
            result = await _transfer(
                db,
                actor,
                {
                    schema.SHEET_CARD_TYPES: [
                        {
                            "key": "Application",
                            "approval_requires_fields": switch,
                            "approval_min_data_quality": threshold,
                        }
                    ]
                },
                selected=True,
                preview=preview,
            )
            assert bool(_card_type_errors(result)) is (switch == "bad")
            await db.refresh(ct)
            assert ct.approval_requires_fields
            if not preview:
                assert ct.approval_min_data_quality == expected


@pytest.mark.parametrize("case", ["legacy", "bad_url", "number_url", "number_ref"])
async def test_work_item_transfer_missing_or_invalid_external_reference(db, case):
    from app.models.ppm_task import PpmTask
    from app.models.ppm_wbs import PpmWbs

    actor = await create_user(db)
    await create_card_type(db, key="Initiative")
    initiative = await create_card(db, card_type="Initiative", user_id=actor.id)
    data = {
        "initiative_id": initiative.id,
        "title": "Plan",
        "external_url": "https://example.org/",
        "external_ref": "Test",
    }
    package = PpmWbs(**data)
    db.add(package)
    await db.flush()
    db.add(PpmTask(**data, wbs_id=package.id))
    await db.flush()
    with parse_bundle(await build_bundle(db)) as exported:
        sheets = {"PpmTasks", "PpmWbs"}
        for sheet in sheets:
            [row] = exported.rows(sheet)
            if case == "legacy":
                row.pop("external_url")
                row.pop("external_ref")
            elif case == "number_ref":
                row["external_ref"] = 123
            else:
                row["external_url"] = "file:///example" if case == "bad_url" else 42
        await db.execute(delete(PpmTask))
        await db.execute(delete(PpmWbs))
        await db.flush()
        for preview in [True, False]:
            result = await apply_selected(db, exported, actor, sheets=sheets, dry_run=preview)
            for section in result.sections:
                if section.sheet in sheets:
                    assert bool(section.errors) is (case != "legacy")
        for model in [PpmWbs, PpmTask]:
            rows = list(await db.scalars(select(model)))
            assert len(rows) == 1
            assert all(row.external_url is None and row.external_ref is None for row in rows)


async def test_retains_omitted_40_only_subtype_and_clears_present_override(db, mapped_workspace):
    from app.services.archimate import drawio4

    actor, ct, _ = mapped_workspace
    row = {"key": "Application", "archimate_element": "service", "subtypes": [{"key": "New"}]}
    for _ in range(2):
        report = await _transfer(db, actor, {schema.SHEET_CARD_TYPES: [row]}, selected=True)
        assert any("SaaS" in e for e in _card_type_errors(report))
        assert [s["key"] for s in ct.subtypes] == ["New", "SaaS", "Legacy"]
        assert (await drawio4.load_element_mappings(db))[("Application", "SaaS")] == "role"
    row["subtypes"] = [{"key": "SaaS"}]
    await _transfer(db, actor, {schema.SHEET_CARD_TYPES: [row]}, selected=True)
    assert await drawio4.load_element_mappings(db) == {("Application", None): "service"}


async def test_unmapped_successor_in_legacy_sheet_stays_unmapped(db):
    from app.services.archimate import drawio4, mapping_profiles

    actor = await create_user(db)
    report = await _transfer(
        db,
        actor,
        {
            schema.SHEET_CARD_TYPES: [{"key": "Widget", "label": "Widget"}],
            schema.SHEET_RELATION_TYPES: [
                {
                    "key": "WidgetSuccessor",
                    "label": "Next",
                    "reverse_label": "Previous",
                    "source_type_key": "Widget",
                    "target_type_key": "Widget",
                }
            ],
        },
        selected=True,
    )
    assert report.total_failed == 0
    assert await db.scalar(select(RelationType.key)) == "WidgetSuccessor"
    assert await drawio4.load_element_mappings(db) == {}
    assert await mapping_profiles.relation_rows(db) == {}


@pytest.mark.parametrize("selected", [False, True])
async def test_empty_subtypes_column_keeps_local_mapped_definitions(db, mapped_workspace, selected):
    actor, ct, _ = mapped_workspace
    sheets = {schema.SHEET_CARD_TYPES: [{"key": "Application", "subtypes": None}]}
    for preview in [True, False, False]:
        result = await _transfer(db, actor, sheets, selected=selected, preview=preview)
        assert any("Legacy" in e for e in _card_type_errors(result))
        await db.refresh(ct)
        expected = ["SaaS", "Legacy", "old"] if preview else ["SaaS", "Legacy"]
        assert [sub["key"] for sub in ct.subtypes] == expected


async def test_legacy_default_cannot_replace_destination_viewer(db):
    from app.services.permission_service import active_default_role_key

    actor = await create_user(db)
    viewer = await create_role(db, key="viewer", label="Viewer", permissions={})
    key = "inventory.approval_status"
    sheets = {
        schema.SHEET_ROLES: [
            {
                "key": "member",
                "label": "Member",
                "is_default": True,
                "is_system": True,
                "permissions": {key: True, "inventory.view": True, "*": True},
            },
            {"key": "viewer", "label": "Reader", "is_archived": True, "permissions": {key: True}},
        ]
    }
    for preview in [True, False]:
        result = await _transfer(db, actor, sheets, selected=True, preview=preview)
        assert any("member" in e and key in e for s in result.sections for e in s.errors)
        await db.refresh(viewer)
        assert viewer.is_default is not preview
        assert viewer.permissions == {} and viewer.is_system and not viewer.is_archived
    assert await active_default_role_key(db) == "viewer"
    member = await db.scalar(select(Role).where(Role.key == "member"))
    assert not member.is_default and not member.is_system
    assert member.permissions == {"inventory.view": True}


@pytest.mark.parametrize(
    "sheet",
    [
        schema.SHEET_CARDS,
        schema.SHEET_CARD_TAGS,
        schema.SHEET_RELATIONS,
        schema.SHEET_CALCULATIONS,
        "CardCosts",
    ],
)
async def test_each_selected_finalizing_sheet_rescores_existing_cards(db, sheet):
    actor = await create_user(db)
    await create_card_type(db)
    existing = await create_card(db, data_quality=37)
    for preview in [True, False]:
        await _transfer(db, actor, {sheet: []}, selected=True, preview=preview)
        await db.refresh(existing)
        assert (existing.data_quality == 37) is preview


@pytest.mark.parametrize("selected", [False, True])
async def test_local_admin_and_explicit_approval_denials_survive_legacy_roles(db, selected):
    actor = await create_user(db)
    admin = await create_role(db)
    permission = "inventory.approval_status"
    await create_role(db, key="revoked", permissions={permission: False})
    await create_role(db, key="broken", permissions={"inventory.view": True})
    sheets = {
        schema.SHEET_ROLES: [
            {"key": "admin", "label": "Admin", "is_system": False, "permissions": {}},
            {"key": "broken", "label": "Broken", "permissions": ["invalid"]},
            {"key": "revoked", "label": "Reviewer", "permissions": {permission: True}},
            {"key": "custom", "label": "Reviewer", "permissions": {permission: True}},
        ]
    }
    for preview in [True, False, False]:
        result = await _transfer(db, actor, sheets, selected=selected, preview=preview)
        assert any("broken" in e and "permissions" in e for s in result.sections for e in s.errors)
        roles = {r.key: r.permissions for r in await db.scalars(select(Role))}
        assert roles["broken"] == {"inventory.view": True}
        assert admin.is_system and roles["admin"] == {"*": True}
        assert roles["revoked"] == {permission: False}
        if not preview:
            assert roles["custom"] == {permission: True}


async def test_ops_export_excludes_destination_markers(db):
    from app.api.v1.ops import ops_export

    db.add(
        AppSettings(
            id="default",
            general_settings={
                "dataQualityCanonicalRescoreDoneV9": True,
                "dataQualityCanonicalRescoreDoneV10": False,
                "approvalDefaultsApplied231": True,
                "instanceId": "TEA-AAAA-BBBB-CCCC",
            },
        )
    )
    await db.flush()
    response = await ops_export(db)
    with parse_bundle(response.body) as exported:
        [row] = [r for r in exported.rows(schema.SHEET_SETTINGS) if r["key"] == "general_settings"]
        assert json.loads(row["value"]) == {"instanceId": "TEA-AAAA-BBBB-CCCC"}


async def test_explicit_legacy_subtype_override_and_new_access_mapping(db, mapped_workspace):
    from app.services.archimate import drawio4, mapping_profiles

    actor, _, _ = mapped_workspace
    sheets = {
        schema.SHEET_CARD_TYPES: [
            {"key": "Application", "subtypes": [{"key": "SaaS", "archimate_element": "service"}]},
        ],
        schema.SHEET_RELATION_TYPES: [
            {
                "key": "new_link",
                "label": "Link",
                "reverse_label": "Link",
                "source_type_key": "Application",
                "target_type_key": "ITComponent",
                "archimate_relationship": "access",
                "archimate_inverse": True,
                "archimate_access_mode": "ReadWrite",
            }
        ],
    }
    for preview in [True, False, False]:
        result = await _transfer(db, actor, sheets, selected=True, preview=preview)
        assert result.total_failed == 0
        assert await drawio4.load_element_mappings(db) == {
            ("Application", None): "service",
            ("Application", "SaaS"): "role" if preview else "service",
        }
        rid = await db.scalar(select(RelationType.id).where(RelationType.key == "new_link"))
        if preview:
            assert rid is None
        else:
            relation = await mapping_profiles.relation_row(db, rid)
            assert (relation.relationship, relation.access_mode, relation.inverse) == (
                "access",
                "ReadWrite",
                True,
            )


@pytest.mark.parametrize("selected", [False, True])
async def test_malformed_new_role_permissions_never_grant_access(db, selected):
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition

    actor = await create_user(db)
    await create_card_type(db, built_in=True)
    sheets = {
        schema.SHEET_ROLES: [
            {"key": "malformed", "label": "Unknown", "permissions": ["*"]},
        ],
        schema.SHEET_STAKEHOLDER_ROLES: [
            {
                "card_type_key": "Application",
                "key": "technicalApplicationOwner",
                "label": "Technical owner",
                "permissions": ["card.approval_status"],
            },
        ],
    }
    for preview in [True, False, False]:
        result = await _transfer(db, actor, sheets, selected=selected, preview=preview)
        assert result.total_failed == 0
        assert sum("invalid permissions" in e for s in result.sections for e in s.errors) == 2
        for model in (Role, StakeholderRoleDefinition):
            permissions = await db.scalar(select(model.permissions))
            assert permissions == (None if preview else {})


@pytest.mark.parametrize("permissions", [[], ["inventory.view"], {"admin.users": "false"}])
@pytest.mark.parametrize("selected", [False, True])
@pytest.mark.parametrize("include_roles", [False, True])
async def test_malformed_local_viewer_cannot_be_fallback(db, permissions, selected, include_roles):
    actor = await create_user(db)
    viewer = await create_role(db, key="viewer", permissions={})
    viewer.permissions = permissions
    await db.flush()
    sheets = {
        schema.SHEET_ROLES: [{"key": "member", "label": "Member"}],
        schema.SHEET_USERS: [{"email": "missing@example.org"}],
    }
    if not include_roles:
        del sheets[schema.SHEET_ROLES]
    for preview in [True, False]:
        report = await _transfer(db, actor, sheets, selected=selected, preview=preview)
        users = next(s for s in report.sections if s.sheet == schema.SHEET_USERS)
        assert (users.created, users.conflict) == (0, 1)
        await db.refresh(viewer)
        assert not viewer.is_default and viewer.permissions == permissions


async def test_workspace_restores_explicit_historical_approval(db):
    actor = await create_user(db, role="admin")
    await create_card_type(db, section_config={"__required": ["description"]})
    rows = [
        {"type": "Application", "name": "Approved before transfer", "approval_status": "APPROVED"},
        {"type": "Application", "name": "No historical status"},
    ]
    bundle = bundle_io.WorkspaceBundle(manifest={}, sheets={schema.SHEET_CARDS: rows})
    result = await apply_selected(db, bundle, actor, sheets={schema.SHEET_CARDS}, dry_run=False)
    assert result.total_failed == 0, result.as_dict()
    assert dict((await db.execute(select(Card.name, Card.approval_status))).all()) == {
        "Approved before transfer": "APPROVED",
        "No historical status": "DRAFT",
    }


async def test_automation_rules_round_trip(db):
    from app.models.automation_rule import AutomationRule

    user = await create_user(db, email="rules-rt@test.com", role="admin")
    definition = {"trigger": {"kind": "card.created"}, "conditions": None, "options": {}}
    definition["actions"] = [{"kind": "stop"}]
    rule = AutomationRule(
        name="Travels",
        description="why",
        subject_type="Application",
        definition=definition,
        template_key="tpl",
        created_by=user.id,
    )
    db.add(rule)
    await db.flush()
    rule_id = rule.id
    raw = await build_bundle(db)
    await db.delete(rule)
    await db.flush()

    await apply_bundle(db, parse_bundle(raw), user)

    got = (await db.execute(select(AutomationRule))).scalar_one()
    assert (got.id, got.name, got.description, got.template_key) == (
        rule_id,
        "Travels",
        "why",
        "tpl",
    )
    assert (got.definition, got.enabled, got.created_by) == (definition, False, user.id)
