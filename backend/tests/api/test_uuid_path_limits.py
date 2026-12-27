"""UUID length enforcement stays inside each route's authorization and error handling."""

from datetime import date
from uuid import UUID

import pytest

from app.api.v1 import ppm
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_diagram,
    create_role,
    create_status_report,
    create_tag_group,
    create_task,
    create_user,
)


@pytest.mark.parametrize(
    ("route", "status", "detail"),
    (
        ("/cards/{}", 404, "Not found"),
        ("/cards/{}/comments", 404, "Card not found"),
        ("/cards/{}/cost-history", 404, "Not found"),
        ("/cards/{}/costs", 404, "Not found"),
        ("/cards/{}/cost-providers", 404, "Not found"),
        ("/cards/{}/licenses", 404, "Not found"),
        ("/cards/{}/documents", 404, "Not found"),
        ("/adr/by-card/{}", 400, "Invalid card id"),
        ("/mentions/cards/{}", 404, "Card not found"),
    ),
)
async def test_uuid_path_boundaries(client, db, admin_user, app_card_type, route, status, detail):
    card = await create_card(db, user_id=admin_user.id)
    headers = auth_headers(admin_user)
    path = "/api/v1" + route
    urn = card.id.urn
    assert len(urn) == 45
    response = await client.get(path.format(urn), headers=headers)
    assert response.status_code == 200, response.text

    # Python discards extra hyphens, so even the 46-character input names this card.
    longer = urn + "-"
    assert UUID(longer) == card.id
    for invalid in (longer, "not-a-uuid"):
        response = await client.get(path.format(invalid), headers=headers)
        assert response.status_code == status
        assert response.json()["detail"] == detail


async def _unexpected_initiative_lookup(*args, **kwargs):
    pytest.fail("A malformed initiative id must be rejected before the first lookup")


async def test_ppm_reports_parse_initiative_before_lookup(client, db, admin_user, monkeypatch):
    await create_card_type(db, key="Initiative", label="Initiative")
    initiative = await create_card(db, card_type="Initiative", user_id=admin_user.id)
    report = await create_status_report(
        db, initiative_id=initiative.id, report_date=date(2026, 1, 1)
    )
    path = "/api/v1/ppm/initiatives/{}/reports"
    headers = auth_headers(admin_user)
    urn = initiative.id.urn
    response = await client.get(path.format(urn), headers=headers)
    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [str(report.id)]

    monkeypatch.setattr(ppm, "_get_initiative_or_404", _unexpected_initiative_lookup)
    for invalid in (urn + "-", "not-a-uuid"):
        response = await client.get(path.format(invalid), headers=headers)
        assert response.status_code == 404
        assert response.json()["detail"] == "Initiative not found"


async def test_authentication_and_permission_checks_precede_uuid_length(client, db):
    role = await create_role(db, key="restricted", permissions={})
    user = await create_user(db, role=role.key)
    longer = UUID(int=1).urn + "-"
    for path in (
        f"/api/v1/adr/by-card/{longer}",
        f"/api/v1/cards/{longer}/documents",
        f"/api/v1/ppm/initiatives/{longer}/reports",
        f"/api/v1/ppm/initiatives/{longer}/tasks",
        f"/api/v1/risks/{longer}",
        f"/api/v1/diagrams/{longer}",
    ):
        anonymous = await client.get(path)
        assert anonymous.status_code == 401
        assert anonymous.json()["detail"] == "Not authenticated"
        forbidden = await client.get(path, headers=auth_headers(user))
        assert forbidden.status_code == 403
        assert forbidden.json()["detail"] == "Insufficient permissions"


@pytest.mark.parametrize(
    "resource",
    (
        "budgets",
        "completion",
        "costs",
        "dependencies",
        "financials",
        "has-costs",
        "risks",
        "rollup",
        "tasks",
        "wbs",
    ),
)
async def test_ppm_initiative_urn_boundaries(client, db, admin_user, monkeypatch, resource):
    await create_card_type(db, key="Initiative", label="Initiative")
    initiative = await create_card(db, card_type="Initiative", user_id=admin_user.id)
    path = "/api/v1/ppm/initiatives/{}/" + resource
    headers = auth_headers(admin_user)
    response = await client.get(path.format(initiative.id.urn), headers=headers)
    assert response.status_code == 200, response.text
    monkeypatch.setattr(ppm, "_get_initiative_or_404", _unexpected_initiative_lookup)
    for invalid in (initiative.id.urn + "-", "not-a-uuid"):
        response = await client.get(path.format(invalid), headers=headers)
        assert response.status_code == 404
        assert response.json()["detail"] == "Initiative not found"


async def test_ppm_task_id_is_checked_before_the_body(client, db, admin_user):
    await create_card_type(db, key="Initiative", label="Initiative")
    initiative = await create_card(db, card_type="Initiative", user_id=admin_user.id)
    task = await create_task(db, initiative_id=initiative.id)
    headers = auth_headers(admin_user)
    path = "/api/v1/ppm/tasks/{}/comments"
    response = await client.get(path.format(task.id.urn), headers=headers)
    assert response.status_code == 200
    assert response.json() == []
    invalid = path.format(task.id.urn + "-")
    for response in (
        await client.get(invalid, headers=headers),
        await client.post(invalid, headers=headers, json={}),
    ):
        assert response.status_code == 400
        assert response.json()["detail"] == "Invalid task_id"


@pytest.mark.parametrize(
    ("route", "detail"),
    (
        ("/risks/{}", "Invalid risk id"),
        ("/risks/{}/mitigation-tasks", "Invalid risk id"),
        ("/mitigation-tasks/{}/occurrences", "Invalid task id"),
    ),
)
async def test_risk_paths_keep_their_bad_request_errors(client, admin_user, route, detail):
    headers = auth_headers(admin_user)
    path = "/api/v1" + route
    urn = UUID(int=1).urn
    missing = await client.get(path.format(urn), headers=headers)
    assert missing.status_code == 404
    for invalid in (urn + "-", "not-a-uuid"):
        response = await client.get(path.format(invalid), headers=headers)
        assert response.status_code == 400
        assert response.json()["detail"] == detail


@pytest.mark.parametrize("suffix", ("", "/versions"))
async def test_existing_diagram_rejects_an_overlong_id(client, db, admin_user, suffix):
    diagram = await create_diagram(db, user_id=admin_user.id)
    headers = auth_headers(admin_user)
    path = "/api/v1/diagrams/{}" + suffix
    response = await client.get(path.format(diagram.id.urn), headers=headers)
    assert response.status_code == 200, response.text
    for invalid in (diagram.id.urn + "-", "not-a-uuid"):
        response = await client.get(path.format(invalid), headers=headers)
        assert response.status_code == 404
        assert response.json()["detail"] == "Diagram not found"


async def test_tag_group_rejects_overlong_id_before_creating_a_tag(client, db, admin_user):
    group = await create_tag_group(db)
    path = "/api/v1/tag-groups/{}/tags"
    headers = auth_headers(admin_user)
    body = {"name": "Active", "color": "#00ff00"}
    invalid = await client.post(path.format(group.id.urn + "-"), headers=headers, json=body)
    assert invalid.status_code == 404
    assert invalid.json()["detail"] == "Tag group not found"
    created = await client.post(path.format(group.id.urn), headers=headers, json=body)
    assert created.status_code == 201
    assert created.json()["name"] == "Active"


async def test_ppm_native_budget_id_keeps_its_bad_request_error(client, admin_user):
    url = f"/api/v1/ppm/initiatives/{UUID(int=1)}/budgets/x/provider-children"
    response = await client.get(url, headers=auth_headers(admin_user))
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid budget_id"


@pytest.mark.parametrize(
    ("route", "body", "detail"),
    (
        ("adr", {"title": "Design"}, "Architecture decision not found"),
        ("soaw", {"name": "Design"}, "Statement of Architecture Work not found"),
    ),
)
async def test_document_urn_boundaries(client, admin_user, route, body, detail):
    headers = auth_headers(admin_user)
    path = f"/api/v1/{route}"
    created = await client.post(path, headers=headers, json=body)
    assert created.status_code == 201, created.text
    document_id = created.json()["id"]
    urn = UUID(document_id).urn
    response = await client.get(f"{path}/{urn}", headers=headers)
    assert response.status_code == 200
    assert response.json()["id"] == document_id
    invalid = await client.get(f"{path}/{urn}-", headers=headers)
    assert invalid.status_code == 404
    assert invalid.json()["detail"] == detail


async def test_adr_unlink_rejects_an_overlong_card_id(client, admin_user):
    headers = auth_headers(admin_user)
    created = await client.post("/api/v1/adr", headers=headers, json={"title": "Design"})
    assert created.status_code == 201
    url = f"/api/v1/adr/{created.json()['id']}/cards/{UUID(int=1).urn}-"
    response = await client.delete(url, headers=headers)
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid card id"


async def test_adr_diagram_id_keeps_distinct_body_and_path_errors(client, db, admin_user):
    diagram = await create_diagram(db, user_id=admin_user.id)
    headers = auth_headers(admin_user)
    created = await client.post("/api/v1/adr", headers=headers, json={"title": "Design"})
    assert created.status_code == 201
    url = f"/api/v1/adr/{created.json()['id']}/diagrams"
    urn = diagram.id.urn
    invalid = await client.post(url, headers=headers, json={"diagram_id": urn + "-"})
    assert invalid.status_code == 422
    assert invalid.json()["detail"][0]["loc"] == ["body", "diagram_id"]
    linked = await client.post(url, headers=headers, json={"diagram_id": urn})
    assert linked.status_code == 201, linked.text
    rejected = await client.delete(f"{url}/{urn}-", headers=headers)
    assert rejected.status_code == 404
    assert rejected.json()["detail"] == "Diagram not found"
    removed = await client.delete(f"{url}/{urn}", headers=headers)
    assert removed.status_code == 204
