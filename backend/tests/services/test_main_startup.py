"""The boot sequence in ``app.main`` without a database: ``_migrate_and_seed``
over a fake engine and session (reset, fresh, at head, behind head, the
persisted settings and every demo seeder), and ``lifespan`` (the secret-key
gate, the AI auto-configuration and the cancellation of every background
task on shutdown)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from contextlib import asynccontextmanager, nullcontext, suppress
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app import main
from app.models import Base

SENTINEL = object()


# ── Fakes ─────────────────────────────────────────────────────────────────


class FakeConn:
    def __init__(self, engine):
        self.engine = engine
        self.dialect = engine.dialect

    async def run_sync(self, fn):
        if fn == Base.metadata.create_all:
            self.engine.ddl.append("create_all")
            return None
        if fn == Base.metadata.drop_all:
            self.engine.ddl.append("drop_all")
            return None
        if "has_table" in fn.__code__.co_names:
            return self.engine.has_alembic
        return fn(SENTINEL)  # the stamp / upgrade lambdas, patched below

    async def execute(self, _stmt):
        version = self.engine.version
        return SimpleNamespace(first=lambda: (version,) if version is not None else None)


class FakeEngine:
    def __init__(self, *, has_alembic=False, version=None):
        self.dialect = SimpleNamespace(server_version_info=(16, 0))
        self.has_alembic = has_alembic
        self.version = version
        self.ddl: list[str] = []

    @asynccontextmanager
    async def begin(self):
        yield FakeConn(self)

    @asynccontextmanager
    async def connect(self):
        yield FakeConn(self)


class FakeSession:
    """Answers every ``scalar_one_or_none`` from a FIFO of scripted rows."""

    def __init__(self, rows):
        self.rows = list(rows)
        self.added: list = []
        self.commits = 0

    async def execute(self, _stmt):
        row = self.rows.pop(0) if self.rows else None
        return SimpleNamespace(scalar_one_or_none=lambda: row)

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.commits += 1


@pytest.fixture
def boot(monkeypatch):
    """Patch everything ``_migrate_and_seed`` reaches for; returns the knobs."""
    for name in ("RESET_DB", "SEED_DEMO", "SEED_BPM", "SEED_PPM", "SEED_SECURITY"):
        monkeypatch.setattr(main.settings, name, False)
    monkeypatch.setattr(main.settings, "APP_TITLE", "Turbo EA")
    stamp, upgrade = MagicMock(), MagicMock()
    monkeypatch.setattr(main, "_alembic_stamp_sync", stamp)
    monkeypatch.setattr(main, "_alembic_upgrade_sync", upgrade)
    monkeypatch.setattr("alembic.config.Config", lambda _path: SimpleNamespace(attributes={}))
    monkeypatch.setattr(
        "alembic.script.ScriptDirectory.from_config",
        classmethod(lambda cls, cfg: SimpleNamespace(get_current_head=lambda: "head123")),
    )
    session = FakeSession([])

    @asynccontextmanager
    async def factory():
        yield session

    monkeypatch.setattr("app.database.async_session", factory)
    patched = {}
    for target in (
        "app.services.seed.seed_metamodel",
        "app.services.extensions.instance_id.ensure_instance_id",
        "app.services.email_backends.runtime.apply_email_settings_to_runtime",
    ):
        patched[target] = AsyncMock() if "runtime" not in target else MagicMock()
        monkeypatch.setattr(target, patched[target])
    init = AsyncMock(return_value=["job-task"])
    monkeypatch.setattr("app.services.extensions.startup.initialize_extensions", init)
    deactivate = AsyncMock(return_value=0)
    monkeypatch.setattr(
        "app.services.calculation_rules_startup.deactivate_forbidden_calculations", deactivate
    )
    return SimpleNamespace(
        session=session,
        stamp=stamp,
        upgrade=upgrade,
        patched=patched,
        init=init,
        deactivate=deactivate,
        mp=monkeypatch,
    )


def _engine(monkeypatch, **kw) -> FakeEngine:
    engine = FakeEngine(**kw)
    monkeypatch.setattr(main, "engine", engine)
    return engine


# ── _migrate_and_seed ─────────────────────────────────────────────────────


class TestMigrateAndSeed:
    async def test_reset_drops_recreates_and_stamps(self, boot):
        boot.mp.setattr(main.settings, "RESET_DB", True)
        engine = _engine(boot.mp)
        assert await main._migrate_and_seed("report") == ["job-task"]
        assert engine.ddl == ["drop_all", "create_all"]
        assert boot.stamp.call_count == 1 and boot.upgrade.call_count == 0
        assert boot.patched["app.services.seed.seed_metamodel"].await_count == 1
        assert boot.init.await_args.args == ("report",)

    @pytest.mark.parametrize(("has_alembic", "version"), [(False, None), (True, None)])
    async def test_a_fresh_database_is_created_and_stamped(self, boot, has_alembic, version):
        engine = _engine(boot.mp, has_alembic=has_alembic, version=version)
        await main._migrate_and_seed(None)
        assert engine.ddl == ["create_all"]
        assert boot.stamp.call_count == 1 and boot.upgrade.call_count == 0

    async def test_at_head_only_creates_new_tables(self, boot):
        engine = _engine(boot.mp, has_alembic=True, version="head123")
        await main._migrate_and_seed(None)
        assert engine.ddl == ["create_all"]
        assert boot.stamp.call_count == 0 and boot.upgrade.call_count == 0

    async def test_behind_head_upgrades_first(self, boot):
        engine = _engine(boot.mp, has_alembic=True, version="old")
        await main._migrate_and_seed(None)
        assert engine.ddl == ["create_all"]
        assert boot.upgrade.call_count == 1 and boot.stamp.call_count == 0

    async def test_a_failed_upgrade_stops_the_boot(self, boot, caplog):
        _engine(boot.mp, has_alembic=True, version="old")
        boot.upgrade.side_effect = RuntimeError("bad migration")
        with caplog.at_level(logging.ERROR), pytest.raises(RuntimeError, match="bad migration"):
            await main._migrate_and_seed(None)
        assert "Alembic migration failed" in caplog.text
        assert boot.init.await_count == 0

    async def test_stored_formulas_are_checked_between_the_seed_and_the_extensions(self, boot):
        _engine(boot.mp, has_alembic=True, version="head123")
        seen: list[tuple[str, int]] = []

        def note(name):
            async def _run(*_args, **_kwargs):
                seen.append((name, boot.session.commits))
                return 0 if name == "deactivate" else ["job-task"]

            return _run

        boot.patched["app.services.seed.seed_metamodel"].side_effect = note("seed")
        boot.deactivate.side_effect = note("deactivate")
        boot.init.side_effect = note("extensions")

        await main._migrate_and_seed(None)

        assert boot.deactivate.await_args.args == (boot.session,)
        # the pass runs on a session of its own and that session is committed before the
        # extensions start
        assert seen == [("seed", 0), ("deactivate", 0), ("extensions", 1)]

    async def test_switched_off_calculations_are_warned_about(self, boot, caplog):
        _engine(boot.mp, has_alembic=True, version="head123")
        boot.deactivate.return_value = 2
        with caplog.at_level(logging.WARNING):
            await main._migrate_and_seed(None)
        assert "Switched off 2 calculation(s) with a refused formula" in caplog.text

    async def test_nothing_switched_off_is_not_warned_about(self, boot, caplog):
        _engine(boot.mp, has_alembic=True, version="head123")
        with caplog.at_level(logging.WARNING):
            await main._migrate_and_seed(None)
        assert "Switched off" not in caplog.text

    async def test_a_failing_formula_check_is_logged_and_the_boot_goes_on(self, boot, caplog):
        _engine(boot.mp, has_alembic=True, version="head123")
        boot.deactivate.side_effect = RuntimeError("db gone")
        with caplog.at_level(logging.ERROR):
            assert await main._migrate_and_seed(None) == ["job-task"]
        assert "Could not check stored calculation formulas" in caplog.text
        assert boot.init.await_count == 1

    async def test_persisted_settings_reach_the_runtime(self, boot):
        _engine(boot.mp, has_alembic=True, version="head123")
        boot.session.rows = [
            SimpleNamespace(
                email_settings={"smtp_host": "mail"}, general_settings={"app_title": "  ACME EA "}
            )
        ]
        await main._migrate_and_seed(None)
        runtime = boot.patched[
            "app.services.email_backends.runtime.apply_email_settings_to_runtime"
        ]
        assert runtime.call_args.args == ({"smtp_host": "mail"},)
        assert main.settings.APP_TITLE == "ACME EA"

    async def test_demo_seeding_runs_every_seeder_and_creates_the_admin(self, boot, capsys):
        _engine(boot.mp, has_alembic=True, version="head123")
        boot.mp.setattr(main.settings, "SEED_DEMO", True)
        seeders = {
            "app.services.seed_demo.seed_demo_data": {
                "cards": 1,
                "relations": 2,
                "tag_groups": 3,
                "adrs": 4,
                "soaws": 5,
            },
            "app.services.seed_demo_bpm.seed_bpm_demo_data": {"skipped": True, "reason": "done"},
            "app.services.seed_demo_ppm.seed_ppm_demo_data": {
                "status_reports": 1,
                "wbs_items": 2,
                "tasks": 3,
                "budget_lines": 4,
                "cost_lines": 5,
                "risks": 6,
            },
            "app.services.seed_demo_extras.seed_extras_demo_data": {
                "comments": 1,
                "stakeholders": 2,
                "events": 3,
                "diagrams": 4,
                "saved_reports": 5,
                "surveys": 6,
            },
            "app.services.seed_demo_licensing.seed_licensing_demo_data": {"cards": 4},
            "app.services.seed_demo_automations.seed_demo_automations": {
                "rules": 5,
                "runs": 8,
                "invalid": [],
            },
            "app.services.seed_demo_automations.seed_demo_automation_templates": {
                "rules": 4,
                "invalid": [],
            },
            "app.services.seed_demo_automations.seed_demo_automation_surveys": {
                "rules": 1,
                "invalid": [],
            },
            "app.services.seed_demo_security.seed_security_demo_data": {
                "compliance_findings": 1,
                "analysis_runs": 2,
            },
            "app.services.seed_demo_logos.seed_logo_demo_data": {
                "brand_logos": 1,
                "house_logos": 2,
            },
            "app.services.seed_demo_workspace.seed_workspace_demo_data": {
                "portals": 1,
                "diagram_groups": 2,
                "published_diagrams": 3,
                "card_favorites": 4,
                "diagram_favorites": 5,
            },
            "app.services.seed_demo_collab.seed_collab_demo_data": {
                "threads": 4,
                "replies": 3,
                "mentions": 2,
                "versions": 1,
            },
        }
        mocks = {t: AsyncMock(return_value=r) for t, r in seeders.items()}
        for target, mock in mocks.items():
            boot.mp.setattr(target, mock)
        # rows: settings (none) · admin lookup (none → created) · PPM settings row
        ppm_row = SimpleNamespace(general_settings={})
        boot.session.rows = [None, None, ppm_row]

        await main._migrate_and_seed(None)

        assert all(m.await_count == 1 for m in mocks.values())
        admin = next(o for o in boot.session.added if getattr(o, "email", None))
        assert admin.email == "admin@turboea.demo" and admin.role == "admin"
        assert ppm_row.general_settings == {"ppmEnabled": True}
        out = capsys.readouterr().out
        assert "[seed_demo] Seeded 1 cards, 2 relations" in out
        assert "[seed_bpm] Skipped: done" in out
        assert "[seed_ppm] Enabled PPM module" in out
        assert "[seed] Created demo admin user" in out
        assert "[seed_workspace] Seeded 1 web portals" in out
        assert "[seed_licensing] Seeded licenses on 4 cards" in out
        assert "[seed_automations] Seeded 5 paused rules, 8 example runs" in out
        assert "[seed_automations] Seeded 4 paused rules from templates; not valid: []" in out
        assert "[seed_automations] Seeded 1 paused survey rules; not valid: []" in out
        assert "[seed_collab] Seeded 4 discussion threads, 3 replies, 2 mentions, 1 versions" in out

    async def test_bpm_only_seeding_keeps_an_existing_admin(self, boot, capsys):
        _engine(boot.mp, has_alembic=True, version="head123")
        boot.mp.setattr(main.settings, "SEED_BPM", True)
        bpm = AsyncMock(
            return_value={
                "cards": 1,
                "relations": 2,
                "diagrams": 3,
                "elements": 4,
                "assessments": 5,
            }
        )
        boot.mp.setattr("app.services.seed_demo_bpm.seed_bpm_demo_data", bpm)
        boot.session.rows = [None, "an-admin-id"]
        await main._migrate_and_seed(None)
        assert bpm.await_count == 1 and boot.session.added == []
        assert "[seed_bpm] Seeded 1 processes" in capsys.readouterr().out

    async def test_a_skipped_collaboration_seed_says_why(self, boot, capsys):
        _engine(boot.mp, has_alembic=True, version="head123")
        boot.mp.setattr(main.settings, "SEED_DEMO", True)
        skipped = {"skipped": True, "reason": "demo decisions not found"}
        for target in (
            "app.services.seed_demo.seed_demo_data",
            "app.services.seed_demo_bpm.seed_bpm_demo_data",
            "app.services.seed_demo_ppm.seed_ppm_demo_data",
            "app.services.seed_demo_extras.seed_extras_demo_data",
            "app.services.seed_demo_security.seed_security_demo_data",
            "app.services.seed_demo_logos.seed_logo_demo_data",
            "app.services.seed_demo_workspace.seed_workspace_demo_data",
            "app.services.seed_demo_licensing.seed_licensing_demo_data",
            "app.services.seed_demo_automations.seed_demo_automations",
            "app.services.seed_demo_automations.seed_demo_automation_templates",
            "app.services.seed_demo_automations.seed_demo_automation_surveys",
        ):
            boot.mp.setattr(target, AsyncMock(return_value={"skipped": True, "reason": "done"}))
        collab = AsyncMock(return_value=skipped)
        boot.mp.setattr("app.services.seed_demo_collab.seed_collab_demo_data", collab)
        boot.session.rows = [None, "an-admin-id"]
        await main._migrate_and_seed(None)
        assert collab.await_count == 1
        out = capsys.readouterr().out
        assert "[seed_collab] Skipped: demo decisions not found" in out
        assert "[seed_collab] Seeded" not in out

    async def test_each_skipped_demo_seeder_names_itself(self, boot, capsys):
        _engine(boot.mp, has_alembic=True, version="head123")
        boot.mp.setattr(main.settings, "SEED_DEMO", True)
        for target in (
            "app.services.seed_demo.seed_demo_data",
            "app.services.seed_demo_bpm.seed_bpm_demo_data",
            "app.services.seed_demo_ppm.seed_ppm_demo_data",
            "app.services.seed_demo_extras.seed_extras_demo_data",
            "app.services.seed_demo_security.seed_security_demo_data",
            "app.services.seed_demo_logos.seed_logo_demo_data",
            "app.services.seed_demo_workspace.seed_workspace_demo_data",
            "app.services.seed_demo_collab.seed_collab_demo_data",
        ):
            boot.mp.setattr(target, AsyncMock(return_value={"skipped": True, "reason": "done"}))
        for target, reason in (
            ("app.services.seed_demo_licensing.seed_licensing_demo_data", "no demo cards"),
            ("app.services.seed_demo_automations.seed_demo_automations", "already seeded"),
            (
                "app.services.seed_demo_automations.seed_demo_automation_templates",
                "templates seeded",
            ),
            (
                "app.services.seed_demo_automations.seed_demo_automation_surveys",
                "survey rules seeded",
            ),
        ):
            boot.mp.setattr(target, AsyncMock(return_value={"skipped": True, "reason": reason}))
        boot.session.rows = [None, "an-admin-id"]
        await main._migrate_and_seed(None)
        out = capsys.readouterr().out
        assert "[seed_licensing] Skipped: no demo cards\n" in out
        assert "[seed_automations] Skipped: already seeded\n" in out
        assert "[seed_automations] Skipped: templates seeded\n" in out
        assert "[seed_automations] Skipped: survey rules seeded\n" in out
        assert "[seed_licensing] Skipped: already seeded" not in out

    async def test_a_collaboration_skip_without_a_reason_says_unknown(self, boot, capsys):
        _engine(boot.mp, has_alembic=True, version="head123")
        boot.mp.setattr(main.settings, "SEED_DEMO", True)
        for target in (
            "app.services.seed_demo.seed_demo_data",
            "app.services.seed_demo_bpm.seed_bpm_demo_data",
            "app.services.seed_demo_ppm.seed_ppm_demo_data",
            "app.services.seed_demo_extras.seed_extras_demo_data",
            "app.services.seed_demo_security.seed_security_demo_data",
            "app.services.seed_demo_logos.seed_logo_demo_data",
            "app.services.seed_demo_workspace.seed_workspace_demo_data",
            "app.services.seed_demo_licensing.seed_licensing_demo_data",
            "app.services.seed_demo_automations.seed_demo_automations",
            "app.services.seed_demo_automations.seed_demo_automation_templates",
            "app.services.seed_demo_automations.seed_demo_automation_surveys",
        ):
            boot.mp.setattr(target, AsyncMock(return_value={"skipped": True, "reason": "done"}))
        collab = AsyncMock(return_value={"skipped": True})
        boot.mp.setattr("app.services.seed_demo_collab.seed_collab_demo_data", collab)
        boot.session.rows = [None, "an-admin-id"]
        await main._migrate_and_seed(None)
        # the seeder runs on the boot's own session
        assert collab.await_args.args == (boot.session,)
        out = capsys.readouterr().out
        assert "[seed_collab] Skipped: unknown\n" in out

    async def test_the_survey_rule_seeder_gets_a_session_and_a_bare_skip_says_unknown(
        self, boot, capsys
    ):
        _engine(boot.mp, has_alembic=True, version="head123")
        boot.mp.setattr(main.settings, "SEED_DEMO", True)
        for target in (
            "app.services.seed_demo.seed_demo_data",
            "app.services.seed_demo_bpm.seed_bpm_demo_data",
            "app.services.seed_demo_ppm.seed_ppm_demo_data",
            "app.services.seed_demo_extras.seed_extras_demo_data",
            "app.services.seed_demo_security.seed_security_demo_data",
            "app.services.seed_demo_logos.seed_logo_demo_data",
            "app.services.seed_demo_workspace.seed_workspace_demo_data",
            "app.services.seed_demo_collab.seed_collab_demo_data",
            "app.services.seed_demo_licensing.seed_licensing_demo_data",
            "app.services.seed_demo_automations.seed_demo_automations",
        ):
            boot.mp.setattr(target, AsyncMock(return_value={"skipped": True, "reason": "done"}))
        boot.mp.setattr(
            "app.services.seed_demo_automations.seed_demo_automation_templates",
            AsyncMock(return_value={"skipped": True}),
        )
        surveys = AsyncMock(return_value={"skipped": True, "reason": "done"})
        boot.mp.setattr("app.services.seed_demo_automations.seed_demo_automation_surveys", surveys)
        boot.session.rows = [None, "an-admin-id"]
        await main._migrate_and_seed(None)
        assert surveys.await_args.args == (boot.session,)
        assert "[seed_automations] Skipped: unknown\n" in capsys.readouterr().out


# ── lifespan ──────────────────────────────────────────────────────────────


@pytest.fixture
async def quiet_lifespan(monkeypatch):
    """Every long-running piece of the lifespan replaced by a parked task."""
    monkeypatch.setattr(main.settings, "SECRET_KEY", "a-strong-secret-key-of-32-chars!!")
    monkeypatch.setattr(main.settings, "AI_AUTO_CONFIGURE", False)
    cancelled: list[str] = []

    def parked(name):
        async def _run():
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.append(name)
                raise

        return _run

    @asynccontextmanager
    async def no_lock(_engine):
        yield

    monkeypatch.setattr(main, "startup_lock", no_lock)
    ext_task = asyncio.create_task(parked("extension-job")())
    monkeypatch.setattr(main, "_migrate_and_seed", AsyncMock(return_value=[ext_task]))
    monkeypatch.setattr(main, "_ensure_initial_kpi_snapshot", AsyncMock())
    monkeypatch.setattr(main, "_ensure_initial_dashboard_kpi_snapshot", AsyncMock())
    monkeypatch.setattr(main, "_auto_configure_ai", AsyncMock())
    mark_interrupted = AsyncMock()
    monkeypatch.setattr(main, "_mark_interrupted_translation_jobs", mark_interrupted)
    mark_runs = AsyncMock()
    monkeypatch.setattr(main, "_mark_interrupted_automation_runs", mark_runs)
    for name in (
        "_purge_archived_cards_loop",
        "_purge_mutation_batches_loop",
        "_purge_automation_runs_loop",
        "_purge_document_images_loop",
        "_purge_audit_log_loop",
        "_kpi_snapshot_loop",
        "_cost_rollover_loop",
        "_calculation_fill_loop",
        "_calculation_daily_sweep_loop",
        "_promote_recurring_tasks_loop",
        "_license_refresh_loop",
        "_update_check_loop",
        "_extension_store_check_loop",
        "_ops_access_maintenance_loop",
        "_relation_lifecycle_sweep_loop",
        "_automations_intake_loop",
        "_automations_tick_loop",
        "_ensure_ollama_model",
    ):
        monkeypatch.setattr(main, name, parked(name))
    one_shots = {
        "_one_shot_data_quality_rescore": AsyncMock(),
        "_one_shot_upgrade_announcement": AsyncMock(),
    }
    for name, mock in one_shots.items():
        monkeypatch.setattr(main, name, mock)
    return SimpleNamespace(
        cancelled=cancelled,
        one_shots=one_shots,
        mp=monkeypatch,
        mark_interrupted=mark_interrupted,
        mark_runs=mark_runs,
    )


class TestLifespan:
    async def test_marks_interrupted_translation_jobs_once_at_startup(self, quiet_lifespan):
        async with main.lifespan(main.app):
            quiet_lifespan.mark_interrupted.assert_awaited_once_with()

    async def test_fails_the_automation_runs_a_restart_cut_off_before_the_scheduler_starts(
        self, quiet_lifespan
    ):
        async with main.lifespan(main.app):
            quiet_lifespan.mark_runs.assert_awaited_once_with()

    @pytest.mark.parametrize("fails", [False, True])
    async def test_starts_every_task_and_cancels_them_on_shutdown(self, quiet_lifespan, fails):
        with pytest.raises(RuntimeError, match="lifespan failed") if fails else nullcontext():
            async with main.lifespan(main.app):
                await asyncio.sleep(0)  # let the one-shot tasks run
                if fails:
                    raise RuntimeError("lifespan failed")
        assert sorted(quiet_lifespan.cancelled) == [
            "_automations_intake_loop",
            "_automations_tick_loop",
            "_calculation_daily_sweep_loop",
            "_calculation_fill_loop",
            "_cost_rollover_loop",
            "_extension_store_check_loop",
            "_kpi_snapshot_loop",
            "_license_refresh_loop",
            "_ops_access_maintenance_loop",
            "_promote_recurring_tasks_loop",
            "_purge_archived_cards_loop",
            "_purge_audit_log_loop",
            "_purge_automation_runs_loop",
            "_purge_document_images_loop",
            "_purge_mutation_batches_loop",
            "_relation_lifecycle_sweep_loop",
            "_update_check_loop",
            "extension-job",
        ]
        assert all(m.await_count == 1 for m in quiet_lifespan.one_shots.values())
        assert main._auto_configure_ai.await_count == 0

    @pytest.mark.parametrize("fail_on_cancel", [False, True])
    async def test_failed_job_does_not_interrupt_shutdown_or_mask_lifespan_error(
        self, quiet_lifespan, caplog, fail_on_cancel
    ):
        job_error = RuntimeError("extension failed")

        async def broken_job():
            if fail_on_cancel:
                with suppress(asyncio.CancelledError):
                    await asyncio.Event().wait()
            raise job_error

        main._migrate_and_seed.return_value.insert(0, asyncio.create_task(broken_job()))
        with pytest.raises(ValueError, match="lifespan failed"):
            async with main.lifespan(main.app):
                await asyncio.sleep(0)
                raise ValueError("lifespan failed")

        assert any(
            r.levelno == logging.ERROR and r.exc_info and r.exc_info[1] is job_error
            for r in caplog.records
        )
        assert "extension-job" in quiet_lifespan.cancelled
        assert "_automations_intake_loop" in quiet_lifespan.cancelled
        assert "_ops_access_maintenance_loop" in quiet_lifespan.cancelled

    async def test_ai_auto_configuration_runs_and_the_pull_is_cancelled(self, quiet_lifespan):
        quiet_lifespan.mp.setattr(main.settings, "AI_AUTO_CONFIGURE", True)
        async with main.lifespan(main.app):
            pass
        assert main._auto_configure_ai.await_count == 1
        assert "_ensure_ollama_model" in quiet_lifespan.cancelled

    async def test_the_default_secret_key_is_refused_outside_development(self, quiet_lifespan):
        quiet_lifespan.mp.setattr(
            main.settings, "SECRET_KEY", next(iter(main._DEFAULT_SECRET_KEYS))
        )
        quiet_lifespan.mp.setattr(main.settings, "ENVIRONMENT", "production")
        with pytest.raises(RuntimeError, match="SECRET_KEY must be set"):
            async with main.lifespan(main.app):
                pass
        assert main._migrate_and_seed.await_count == 0

    async def test_the_default_secret_key_only_warns_in_development(self, quiet_lifespan, caplog):
        quiet_lifespan.mp.setattr(
            main.settings, "SECRET_KEY", next(iter(main._DEFAULT_SECRET_KEYS))
        )
        quiet_lifespan.mp.setattr(main.settings, "ENVIRONMENT", "development")
        with caplog.at_level(logging.WARNING):
            async with main.lifespan(main.app):
                pass
        assert "Using default SECRET_KEY" in caplog.text
        assert main._migrate_and_seed.await_count == 1


@pytest.mark.parametrize("reset", [True, False])
@pytest.mark.parametrize("version", [(14, 15), None])
async def test_postgres_preflight_precedes_schema_changes(boot, reset, version):
    engine = _engine(boot.mp)
    engine.dialect.server_version_info = version
    boot.mp.setattr(main.settings, "RESET_DB", reset)
    with pytest.raises(RuntimeError, match="PostgreSQL 15"):
        await main._migrate_and_seed(None)
    assert engine.ddl == []
    boot.stamp.assert_not_called()
    boot.upgrade.assert_not_called()


async def test_the_startup_step_fails_the_automation_runs_a_restart_cut_off(
    db, patched_async_session
):
    from app.services.automations import repository as automations_repo

    rule = await automations_repo.insert_rule(
        db,
        data={
            "name": "R",
            "description": "",
            "subject_type": "Application",
            "enabled": True,
            "definition": {},
        },
        user_id=None,
    )
    run_id = await automations_repo.open_run(
        db,
        rule_id=rule["id"],
        execution_id=uuid.uuid4(),
        subject_id=None,
        subject_type=None,
        subject_name=None,
        trigger_kind="schedule",
    )
    await main._mark_interrupted_automation_runs()
    assert (await automations_repo.get_run(db, run_id))["state"] == "failed"
