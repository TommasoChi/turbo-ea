"""Automations: rules that act when something happens to a card or on a schedule.

Routes only parse, check who is asking, call the services in ``app.services.automations`` and shape
the answer. A card a caller may not read is never named in an answer (``CardReadScope``, module
mode): a rule's definition shows it as a token, a run that acted on it is not listed.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_card_read_scope, require_permission
from app.core.rate_limit import limiter
from app.database import get_db
from app.models.user import User
from app.schemas.automations import (
    CardRunsOut,
    DraftIn,
    EnabledIn,
    HoldsCleared,
    JobBusyDetail,
    JobOut,
    JobStarted,
    OverviewOut,
    ProblemsDetail,
    RuleIn,
    RuleOut,
    RulePausedDetail,
    RunNowIn,
    RunOut,
    SettingsIn,
    SettingsOut,
    TemplateOut,
    UseTemplateIn,
    WebhookSecretIn,
    WebhookSecretsOut,
)
from app.services import audit_changes as changes_of
from app.services import audit_labels, audit_log
from app.services.automations import (
    jobs,
    model,
    repository,
    rule_service,
    run_scope,
    scan_jobs,
    subjects,
    templates,
    webhook_secrets,
)
from app.services.automations import settings as automation_settings
from app.services.card_read_scope import CardReadScope, require_card_readable
from app.services.permission_service import PermissionService

router = APIRouter(prefix="/automations", tags=["automations"])

REFUSED: dict[int | str, dict[str, Any]] = {
    422: {"model": ProblemsDetail, "description": "The rule has problems"}
}
BUSY: dict[int | str, dict[str, Any]] = {
    409: {"model": JobBusyDetail, "description": "The rule is already being scanned"}
}


# ── Helpers ──────────────────────────────────────────────────────────────────


def _refused(problems: list[model.Problem]) -> HTTPException:
    return HTTPException(422, detail={"problems": [p.as_dict() for p in problems]})


def _require_full_read(scope: CardReadScope) -> None:
    try:
        rule_service.require_full_read_scope(scope)
    except rule_service.RuleInvalid as e:
        raise _refused(e.problems) from None


async def _can_grant_roles(db: AsyncSession, user: User) -> bool:
    return await PermissionService.check_permission(db, user, "automations.grant_roles")


async def _cost_access(db: AsyncSession, user: User) -> rule_service.CostAccess:
    return rule_service.CostAccess(
        view=await PermissionService.check_permission(db, user, "costs.view"),
        edit=await PermissionService.check_permission(db, user, "costs.edit"),
    )


async def _can_manage_surveys(db: AsyncSession, user: User) -> bool:
    return await PermissionService.check_permission(db, user, "surveys.manage")


async def _subject_label(db: AsyncSession, subject_type: str) -> str:
    """What the admin log calls what a rule is about."""
    if subject_type == model.SURVEY_SUBJECT:
        return "Surveys"
    return await audit_labels.card_type_label(db, subject_type)


def _not_found() -> HTTPException:
    return HTTPException(404, "Rule not found")


async def _sees_addresses(db: AsyncSession, user: User) -> bool:
    return await PermissionService.check_permission(db, user, "automations.manage")


async def _rule_answer(
    db: AsyncSession, scope: CardReadScope, row: dict, *, full_urls: bool = True
) -> dict:
    """A write's answer is a manager's: the whole address."""
    (answer,) = await rule_service.present(db, scope, [row], full_urls=full_urls)
    return answer


async def _stored(db: AsyncSession, rule_id: uuid.UUID) -> dict:
    row = await repository.get_rule(db, rule_id)
    if row is None:
        raise _not_found()
    return row


async def _record(db: AsyncSession, user: User, verb: str, rule: dict, **parts: Any) -> None:
    await audit_log.record(
        db,
        action=f"admin.automation.{verb}",
        category="admin",
        actor=user,
        target=("automation", str(rule["id"]), rule["name"]),
        **parts,
    )


async def _record_saved(
    db: AsyncSession, user: User, saved: dict, before: dict | None, **context: str
) -> None:
    """The log entry of a create or an edit: what a person would name as changed."""
    card_type = await _subject_label(db, saved["subject_type"])
    if before is None:
        await _record(db, user, "created", saved, context={"card_type": card_type, **context})
        return
    changes: dict[str, dict[str, Any]] = {}
    for key in ("name", "description"):
        if before[key] != saved[key]:
            changes[key] = {
                "old": audit_labels.clip_text(before[key]),
                "new": audit_labels.clip_text(saved[key]),
            }
    labels = await rule_service.definition_labels(db, saved["subject_type"])
    if before["subject_type"] != saved["subject_type"]:
        changes["card_type"] = {
            "old": await _subject_label(db, before["subject_type"]),
            "new": card_type,
        }
        labels = {**await rule_service.definition_labels(db, before["subject_type"]), **labels}
    items = changes_of.cap_items(
        changes_of.automation_rule_items(
            before["definition"], saved["definition"], labels, model.audit_codes()
        )
    )
    await _record(db, user, "updated", saved, changes=changes, items=items)
    if before["enabled"] != saved["enabled"]:
        await _record_enabled(db, user, saved)


async def _record_enabled(db: AsyncSession, user: User, rule: dict) -> None:
    await _record(db, user, "enabled" if rule["enabled"] else "disabled", rule)


# ── Reads ────────────────────────────────────────────────────────────────────


@router.get("/vocabulary")
async def get_vocabulary(
    card_type: str = Query(alias="type"),
    user: User = Depends(require_permission("automations.view")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    mm = await subjects.metamodel()
    if card_type not in mm.card_types and card_type != model.SURVEY_SUBJECT:
        raise HTTPException(404, "Card type not found")
    return model.vocabulary(mm, card_type, can_grant_roles=await _can_grant_roles(db, user))


@router.get("/overview", response_model=OverviewOut)
async def get_overview(
    user: User = Depends(require_permission("automations.view")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    rules = await repository.list_rules(db)
    counts = await repository.run_counts(
        db, scope=scope, surveys=await _can_manage_surveys(db, user)
    )
    return {
        "rules": len(rules),
        "enabled": sum(1 for r in rules if r["enabled"]),
        "executions_30d": counts["executions"],
        "failed_30d": counts["failed"],
    }


@router.get("/rules", response_model=list[RuleOut])
async def list_rules(
    user: User = Depends(require_permission("automations.view")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    full_urls = await _sees_addresses(db, user)
    return await rule_service.present(
        db, scope, await repository.list_rules(db), full_urls=full_urls
    )


@router.get("/rules/{rule_id}", response_model=RuleOut)
async def get_rule(
    rule_id: uuid.UUID,
    user: User = Depends(require_permission("automations.view")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await _stored(db, rule_id)
    return await _rule_answer(db, scope, row, full_urls=await _sees_addresses(db, user))


# ── Rules: write ─────────────────────────────────────────────────────────────


async def _save(
    db: AsyncSession,
    user: User,
    scope: CardReadScope,
    payload: dict,
    rule_id: uuid.UUID | None,
    template_key: str | None = None,
) -> tuple[dict, dict | None]:
    try:
        return await rule_service.save(
            db,
            payload=payload,
            template_key=template_key,
            rule_id=rule_id,
            user_id=user.id,
            can_grant_roles=await _can_grant_roles(db, user),
            scope=scope,
            costs=await _cost_access(db, user),
            can_manage_surveys=await _can_manage_surveys(db, user),
        )
    except rule_service.RuleInvalid as e:
        raise _refused(e.problems) from None
    except rule_service.RuleNotFound:
        raise _not_found() from None


@router.post("/rules", response_model=RuleOut, status_code=201, responses=REFUSED)
@limiter.limit("60/minute")
async def create_rule(
    request: Request,
    body: RuleIn,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict:
    saved, _ = await _save(db, user, scope, body.model_dump(), None)
    await _record_saved(db, user, saved, None)
    if saved["enabled"]:
        await _record_enabled(db, user, saved)
    await db.commit()
    return await _rule_answer(db, scope, saved)


@router.put("/rules/{rule_id}", response_model=RuleOut, responses=REFUSED)
@limiter.limit("60/minute")
async def update_rule(
    request: Request,
    rule_id: uuid.UUID,
    body: RuleIn,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict:
    saved, before = await _save(db, user, scope, body.model_dump(), rule_id)
    await _record_saved(db, user, saved, before)
    await db.commit()
    return await _rule_answer(db, scope, saved)


@router.delete("/rules/{rule_id}", status_code=204)
@limiter.limit("60/minute")
async def delete_rule(
    request: Request,
    rule_id: uuid.UUID,
    user: User = Depends(require_permission("automations.manage")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    rule = await _stored(db, rule_id)
    await repository.delete_rule(db, rule_id)
    await _record(
        db,
        user,
        "deleted",
        rule,
        context={"card_type": await _subject_label(db, rule["subject_type"])},
    )
    await db.commit()
    return Response(status_code=204)


@router.post("/rules/{rule_id}/enabled", response_model=RuleOut, responses=REFUSED)
@limiter.limit("60/minute")
async def set_rule_enabled(
    request: Request,
    rule_id: uuid.UUID,
    body: EnabledIn,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        saved = await rule_service.set_enabled(
            db,
            rule_id,
            body.enabled,
            user_id=user.id,
            can_grant_roles=await _can_grant_roles(db, user),
            scope=scope,
            costs=await _cost_access(db, user),
            can_manage_surveys=await _can_manage_surveys(db, user),
        )
    except rule_service.RuleInvalid as e:
        raise _refused(e.problems) from None
    except rule_service.RuleNotFound:
        raise _not_found() from None
    await _record_enabled(db, user, saved)
    await db.commit()
    return await _rule_answer(db, scope, saved)


@router.delete("/rules/{rule_id}/holds", response_model=HoldsCleared, responses=REFUSED)
@limiter.limit("60/minute")
async def clear_rule_holds(
    request: Request,
    rule_id: uuid.UUID,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    rule = await _stored(db, rule_id)
    try:
        rule_service.require_full_read_scope(scope)
        rule_service.require_role_grant(
            rule_service.as_rule(rule), can_grant_roles=await _can_grant_roles(db, user)
        )
        rule_service.require_survey_access(
            rule_service.as_rule(rule),
            can_manage=await _can_manage_surveys(db, user),
            scope=scope,
        )
    except rule_service.RuleInvalid as e:
        raise _refused(e.problems) from None
    cleared = await repository.clear_holds(db, rule_id)
    await _record(db, user, "holds_cleared", rule, context={"cards": cleared})
    await db.commit()
    return {"cleared": cleared}


# ── Templates ───────────────────────────────────────────────────────────────


@router.get("/templates", response_model=list[TemplateOut])
async def list_templates(
    user: User = Depends(require_permission("automations.view")),
) -> list[dict]:
    out = []
    for t in templates.TEMPLATES:
        rule = templates.build(t, name=t.name, description=t.description, texts={})
        problems, _ = await rule_service.check(rule, can_grant_roles=True)
        out.append(
            {
                "key": t.key,
                "category": t.category,
                "name": t.name,
                "description": t.description,
                "definition": {k: rule[k] for k in rule_service.DEFINITION_KEYS},
                "subject_type": rule["subject_type"],
                "texts": templates.slots(t),
                "usable": all(p.code in model.TEMPLATE_SETUP_CODES for p in problems),
                "problems": [p.as_dict() for p in problems],
            }
        )
    return out


@router.post(
    "/templates/{template_key}/use", response_model=RuleOut, status_code=201, responses=REFUSED
)
@limiter.limit("60/minute")
async def use_template(
    request: Request,
    template_key: str,
    body: UseTemplateIn,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict:
    template = templates.BY_KEY.get(template_key)
    if template is None:
        raise HTTPException(404, "Template not found")
    try:
        rule = templates.build(
            template, name=body.name, description=body.description, texts=body.texts
        )
    except templates.UnknownSlotError as e:
        raise _refused([model.unknown_text_slot(e.slot)]) from None
    # ``save`` alone would keep a rule with problems as a paused one.
    found, _ = await rule_service.check(rule, can_grant_roles=await _can_grant_roles(db, user))
    if problems := [p for p in found if p.code not in model.TEMPLATE_SETUP_CODES]:
        raise _refused(problems)
    payload = RuleIn(**rule, enabled=False).model_dump()
    saved, _ = await _save(db, user, scope, payload, None, template_key)
    await _record_saved(db, user, saved, None, template=template.name)
    await db.commit()
    return await _rule_answer(db, scope, saved)


# ── Test runs and Run now: background jobs ──────────────────────────────────


def _job_busy(job_id: str, user: User) -> HTTPException:
    running = jobs.registry.get(job_id)
    kind = running.kind if running else scan_jobs.KIND_TEST_RUN
    own = running is not None and running.owner == str(user.id)
    return HTTPException(
        409, detail={"error": "job_busy", "job_id": job_id if own else None, "job_kind": kind}
    )


def _started(job: jobs.Job) -> dict[str, str]:
    return {"job_id": job.id, "rule_id": job.rule_id, "kind": job.kind, "state": job.state}


def _test_slot(user: User, rule_id: uuid.UUID | None) -> str:
    """One test run per person and rule, never in the way of Run now or a scheduled scan."""
    return f"test:{user.id}:{rule_id or 'draft'}"


def _start_job(rule: dict, user: User, scope: CardReadScope, **options: Any) -> jobs.Job:
    try:
        return scan_jobs.start(rule, owner=str(user.id), scope=scope, **options)
    except jobs.JobBusy as e:
        raise _job_busy(e.job_id, user) from None


@router.post(
    "/rules/test-run", response_model=JobStarted, status_code=202, responses={**REFUSED, **BUSY}
)
@limiter.limit("30/minute")
async def test_run_draft(
    request: Request,
    body: DraftIn,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    stored = await _stored(db, body.rule_id) if body.rule_id else None
    try:
        rule = await rule_service.draft_for_scan(
            db,
            body.model_dump(exclude={"rule_id"}),
            scope=scope,
            costs=await _cost_access(db, user),
            can_manage_surveys=await _can_manage_surveys(db, user),
            stored=stored,
        )
    except rule_service.RuleInvalid as e:
        raise _refused(e.problems) from None
    job = _start_job(
        rule,
        user,
        scope,
        kind=scan_jobs.KIND_TEST_RUN,
        slot=_test_slot(user, body.rule_id),
        rule_id=str(body.rule_id or ""),
    )
    return _started(job)


@router.post(
    "/rules/{rule_id}/test-run",
    response_model=JobStarted,
    status_code=202,
    responses={**REFUSED, **BUSY},
)
@limiter.limit("30/minute")
async def test_run_saved_rule(
    request: Request,
    rule_id: uuid.UUID,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    row = await _stored(db, rule_id)
    try:
        await rule_service.ensure_runnable(
            row,
            can_grant_roles=True,
            costs=await _cost_access(db, user),
            can_manage_surveys=await _can_manage_surveys(db, user),
            scope=scope,
        )
    except rule_service.RuleInvalid as e:
        raise _refused(e.problems) from None
    job = _start_job(
        row,
        user,
        scope,
        kind=scan_jobs.KIND_TEST_RUN,
        slot=_test_slot(user, rule_id),
        rule_id=str(rule_id),
    )
    return _started(job)


@router.post(
    "/rules/{rule_id}/run",
    response_model=JobStarted,
    status_code=202,
    responses={
        **REFUSED,
        409: {
            "model": JobBusyDetail | RulePausedDetail,
            "description": (
                "The rule is already being scanned; or it is off, answering "
                '{"detail": {"error": "rule_paused"}}'
            ),
        },
    },
)
@limiter.limit("30/minute")
async def run_rule_now(
    request: Request,
    rule_id: uuid.UUID,
    body: RunNowIn | None = None,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    again = body.again if body else False
    row = await _stored(db, rule_id)
    if not row["enabled"]:
        raise HTTPException(409, detail={"error": "rule_paused"})
    try:
        rule_service.require_full_read_scope(scope)
        await rule_service.ensure_runnable(
            row,
            can_grant_roles=await _can_grant_roles(db, user),
            costs=await _cost_access(db, user),
            can_manage_surveys=await _can_manage_surveys(db, user),
            scope=scope,
        )
    except rule_service.RuleInvalid as e:
        raise _refused(e.problems) from None
    try:
        job = scan_jobs.reserve(
            row,
            kind=scan_jobs.KIND_RUN,
            slot=str(rule_id),
            owner=str(user.id),
            rule_id=str(rule_id),
        )
    except jobs.JobBusy as e:
        raise _job_busy(e.job_id, user) from None
    try:
        card_type = await _subject_label(db, row["subject_type"])
        await _record(
            db, user, "run_started", row, context={"card_type": card_type, "again": again}
        )
        await db.commit()
    except BaseException:
        jobs.registry.fail(job.id, "not_started")
        raise
    return _started(scan_jobs.launch(job, row, scope=scope, again=again))


@router.get("/jobs/{job_id}", response_model=JobOut)
async def get_job(
    job_id: uuid.UUID,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    job = jobs.registry.get(str(job_id))
    if job is None or job.owner != str(user.id):
        raise HTTPException(404, "Job not found")
    payload = job.as_dict()
    (payload["result"],) = await run_scope.scrub(db, scope, payload.get("result"))
    return payload


# ── Activity ─────────────────────────────────────────────────────────────────


async def _runs_out(db: AsyncSession, scope: CardReadScope, runs: list[dict]) -> list[dict]:
    summaries = await run_scope.scrub(db, scope, *(r["summary"] for r in runs))
    return [{**run, "summary": s} for run, s in zip(runs, summaries, strict=True)]


@router.get("/runs", response_model=list[RunOut])
async def list_runs(
    rule_id: uuid.UUID | None = None,
    subject_id: uuid.UUID | None = None,
    state: Literal["running", "done", "failed"] | None = None,
    limit: int = Query(200, ge=1, le=500),
    user: User = Depends(require_permission("automations.view")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    runs = await repository.list_runs(
        db,
        rule_id=rule_id,
        subject_id=subject_id,
        state=state,
        limit=limit,
        scope=scope,
        surveys=await _can_manage_surveys(db, user),
    )
    return await _runs_out(db, scope, runs)


@router.get("/runs/{automation_run_id}", response_model=RunOut)
async def get_run(
    automation_run_id: uuid.UUID,
    user: User = Depends(require_permission("automations.view")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict:
    run = await repository.get_run(
        db, automation_run_id, scope=scope, surveys=await _can_manage_surveys(db, user)
    )
    if run is None:
        raise HTTPException(404, "Run not found")
    (shown,) = await _runs_out(db, scope, [run])
    return shown


@router.get("/cards/{card_id}/runs", response_model=CardRunsOut)
async def get_card_runs(
    card_id: uuid.UUID,
    user: User = Depends(require_permission("automations.view")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await require_card_readable(db, user, card_id, mode="module")
    return await repository.card_runs(db, card_id, now=datetime.now(UTC))


# ── Settings ─────────────────────────────────────────────────────────────────


def _settings_out(current: automation_settings.AutomationSettings) -> dict[str, Any]:
    return {
        "fallback_user_id": current.fallback_user_id,
        "max_cards_per_scan": current.max_cards_per_scan,
        "notify_window_minutes": current.notify_window_minutes,
        "webhook_allow_hosts": list(current.webhook_allow_hosts),
    }


@router.get("/settings", response_model=SettingsOut)
async def get_settings(
    user: User = Depends(require_permission("automations.manage")),
) -> dict[str, Any]:
    return _settings_out(await automation_settings.load())


@router.put(
    "/settings",
    response_model=SettingsOut,
    responses={422: {"model": ProblemsDetail, "description": "A setting has a problem"}},
)
@limiter.limit("30/minute")
async def put_settings(
    request: Request,
    body: SettingsIn,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _require_full_read(scope)
    before = await automation_settings.load(db)
    wanted = str(body.fallback_user_id) if body.fallback_user_id else None
    if wanted != before.fallback_user_id and not await _can_grant_roles(db, user):
        raise _refused([model.fallback_grant_problem()])
    try:
        values: dict[str, Any] = {
            "fallback_user_id": wanted,
            "max_cards_per_scan": body.max_cards_per_scan,
        }
        if body.notify_window_minutes is not None:
            values["notify_window_minutes"] = body.notify_window_minutes
        if body.webhook_allow_hosts is not None:
            # Before ``save``, whose ``ValueError`` here means the fallback person alone.
            hosts, problems = automation_settings.clean_hosts(body.webhook_allow_hosts)
            if problems:
                raise _refused(problems)
            values["webhook_allow_hosts"] = hosts
        after = await automation_settings.save(values, db=db)
    except ValueError:
        raise _refused([model.fallback_user_problem()]) from None
    changes: dict[str, dict[str, Any]] = {}
    if before.fallback_user_id != after.fallback_user_id:
        names = await _user_names(db, before.fallback_user_id, after.fallback_user_id)
        changes["fallback_user"] = {
            "old": names.get(before.fallback_user_id),
            "new": names.get(after.fallback_user_id),
        }
    for name in ("max_cards_per_scan", "notify_window_minutes"):
        old, new = getattr(before, name), getattr(after, name)
        if old != new:
            changes[name] = {"old": old, "new": new}
    if before.webhook_allow_hosts != after.webhook_allow_hosts:
        changes["webhook_allow_hosts"] = {
            "old": list(before.webhook_allow_hosts),
            "new": list(after.webhook_allow_hosts),
        }
    if changes:
        await audit_log.record(
            db,
            action="admin.automation.settings_changed",
            category="admin",
            actor=user,
            changes=changes,
        )
    await db.commit()
    return _settings_out(after)


async def _user_names(db: AsyncSession, *ids: str | None) -> dict[str | None, str]:
    wanted = [uuid.UUID(i) for i in ids if i]
    if not wanted:
        return {}
    rows = await db.execute(select(User.id, User.display_name).where(User.id.in_(wanted)))
    return {str(i): name for i, name in rows.all()}


# ── Webhook signing secrets: written, never read back ───────────────────────


async def _record_secret(db: AsyncSession, user: User, action: str, name: str) -> None:
    await audit_log.record(
        db,
        action=action,
        category="admin",
        actor=user,
        target=("automation_webhook_secret", name, name),
    )


@router.get("/webhook-secrets", response_model=WebhookSecretsOut)
async def list_webhook_secrets(
    user: User = Depends(require_permission("automations.manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, list[str]]:
    return {"names": await webhook_secrets.names(db)}


@router.put(
    "/webhook-secrets/{name}",
    response_model=WebhookSecretsOut,
    responses={422: {"model": ProblemsDetail, "description": "The secret has a problem"}},
)
@limiter.limit("30/minute")
async def put_webhook_secret(
    request: Request,
    name: str,
    body: WebhookSecretIn,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> dict[str, list[str]]:
    _require_full_read(scope)
    try:
        added = await webhook_secrets.put(db, name, body.value.get_secret_value())
    except webhook_secrets.SecretRefusedError as e:
        raise _refused([e.problem]) from None
    action = (
        "admin.automation.webhook_secret_added"
        if added
        else "admin.automation.webhook_secret_replaced"
    )
    await _record_secret(db, user, action, name)
    names = await webhook_secrets.names(db)
    await db.commit()
    return {"names": names}


@router.delete("/webhook-secrets/{name}", status_code=204)
@limiter.limit("30/minute")
async def delete_webhook_secret(
    request: Request,
    name: str,
    user: User = Depends(require_permission("automations.manage")),
    scope: CardReadScope = Depends(get_card_read_scope),
    db: AsyncSession = Depends(get_db),
) -> Response:
    _require_full_read(scope)
    if not await webhook_secrets.delete(db, name):
        raise HTTPException(404, "Secret not found")
    await _record_secret(db, user, "admin.automation.webhook_secret_deleted", name)
    await db.commit()
    return Response(status_code=204)
