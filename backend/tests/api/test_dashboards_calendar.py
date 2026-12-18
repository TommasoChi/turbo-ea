"""Integration tests for ``GET /dashboards/calendar`` — the calendar chart's
distinct cards updated per UTC day, read from the event log: zero-fill, the
window's edges, the type filter, hidden types, the read scope, the gate."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.permissions import VIEWER_PERMISSIONS
from app.models.card_type import CardType
from app.models.event import Event
from app.services import dashboard_calendar
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_user,
)

URL = "/api/v1/dashboards/calendar"
# The day every expectation is built on. The endpoint's clock is pinned to it
# (``_pin_the_clock``), so a run crossing midnight UTC reads the same window.
TODAY = datetime.now(UTC).date()
FIRST = TODAY - timedelta(days=6)  # the first day of a 7-day window


class _Frozen(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.combine(TODAY, time(12), tzinfo=UTC)


@pytest.fixture(autouse=True)
def _pin_the_clock(monkeypatch):
    monkeypatch.setattr(dashboard_calendar, "datetime", _Frozen)


def _at(day, hour=0, minute=0, second=0):
    return datetime.combine(day, time(hour, minute, second), tzinfo=UTC)


def _rows(values: dict[int, int], days: int = 7) -> list[dict]:
    """The zero-filled rows of a ``days`` window, ``values`` by day index."""
    first = TODAY - timedelta(days=days - 1)
    return [
        {"key": (first + timedelta(days=i)).isoformat(), "value": values.get(i, 0)}
        for i in range(days)
    ]


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="viewer", label="Viewer", permissions=VIEWER_PERMISSIONS)
    await create_role(db, key="nobody", label="Nobody", permissions={"inventory.view": True})
    await create_card_type(db, key="Application", label="Application")
    await create_card_type(db, key="Secret", label="Secret")
    await create_card_type(db, key="Gone", label="Gone", is_hidden=True)
    a1 = await create_card(db, card_type="Application", name="A1")
    a2 = await create_card(db, card_type="Application", name="A2")
    a3 = await create_card(db, card_type="Application", name="A3", status="ARCHIVED")
    s1 = await create_card(db, card_type="Secret", name="S1")
    g1 = await create_card(db, card_type="Gone", name="G1")
    day3 = FIRST + timedelta(days=3)
    events = [
        # A1: twice on the first day (counts once), and last thing today.
        (a1.id, _at(FIRST)),
        (a1.id, _at(FIRST, 12)),
        (a1.id, _at(TODAY, 23, 59, 59)),
        # One second before the window, and the midnight after it: neither counts.
        (a1.id, _at(FIRST) - timedelta(seconds=1)),
        (a2.id, _at(TODAY + timedelta(days=1))),
        (a2.id, _at(TODAY, 10)),
        # An archived card's update counts; a hidden type's never does.
        (a3.id, _at(day3, 8)),
        (s1.id, _at(day3, 9)),
        (g1.id, _at(day3, 10)),
        # An event naming no card is no card's update.
        (None, _at(day3, 11)),
    ]
    for card_id, stamp in events:
        db.add(Event(card_id=card_id, event_type="card.updated", data={}, created_at=stamp))
    await db.flush()
    return {
        "admin": await create_user(db, email="admin@cal.test", role="admin"),
        "viewer": await create_user(db, email="viewer@cal.test", role="viewer"),
        "nobody": await create_user(db, email="nobody@cal.test", role="nobody"),
    }


class TestCalendar:
    async def test_distinct_cards_per_day_zero_filled_within_the_window(self, client, env):
        r = await client.get(URL, params={"days": 7}, headers=auth_headers(env["viewer"]))
        assert r.status_code == 200, r.text
        assert r.json() == {
            "dimension": "date",
            "dimension_2": None,
            "rows": _rows({0: 1, 3: 2, 6: 2}),
            # A1, A2, A3 and S1 — distinct over the window, not the rows' sum (5).
            "total": 4,
            "days": 7,
        }

    async def test_a_card_on_two_days_counts_on_both(self, client, db, env):
        a2 = await db.execute(select(Event.card_id).where(Event.created_at == _at(TODAY, 10)))
        a2_id = a2.scalar_one()
        db.add(Event(card_id=a2_id, event_type="card.updated", data={}, created_at=_at(FIRST, 5)))
        await db.flush()
        r = await client.get(URL, params={"days": 7}, headers=auth_headers(env["viewer"]))
        assert r.json()["rows"] == _rows({0: 2, 3: 2, 6: 2})
        assert r.json()["total"] == 4

    async def test_the_default_window_is_92_days(self, client, env):
        r = await client.get(URL, headers=auth_headers(env["viewer"]))
        assert r.status_code == 200
        body = r.json()
        assert body["days"] == 92
        assert len(body["rows"]) == 92
        assert body["rows"][-1]["key"] == TODAY.isoformat()
        # The event a second before the 7-day window is inside this one.
        offset = 92 - 7
        assert body["rows"] == _rows({offset - 1: 1, offset: 1, offset + 3: 2, offset + 6: 2}, 92)
        assert body["total"] == 4

    async def test_one_card_type(self, client, env):
        r = await client.get(
            URL,
            params={"days": 7, "card_type": "Application"},
            headers=auth_headers(env["viewer"]),
        )
        assert r.status_code == 200
        assert r.json()["rows"] == _rows({0: 1, 3: 1, 6: 2})
        assert r.json()["total"] == 3

    async def test_a_type_denied_to_the_reader_is_in_no_count(self, client, db, env):
        ct = (await db.execute(select(CardType).where(CardType.key == "Secret"))).scalar_one()
        ct.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        r = await client.get(URL, params={"days": 7}, headers=auth_headers(env["viewer"]))
        assert r.json()["rows"] == _rows({0: 1, 3: 1, 6: 2})
        assert r.json()["total"] == 3
        r = await client.get(
            URL, params={"days": 7, "card_type": "Secret"}, headers=auth_headers(env["viewer"])
        )
        assert r.json()["total"] == 0
        assert {row["value"] for row in r.json()["rows"]} == {0}
        # The control: an unrestricted reader still counts S1.
        r = await client.get(URL, params={"days": 7}, headers=auth_headers(env["admin"]))
        assert r.json()["total"] == 4

    @pytest.mark.parametrize("card_type", ["Nope", "Gone"])
    async def test_an_unknown_or_hidden_card_type_is_400(self, client, env, card_type):
        r = await client.get(
            URL, params={"card_type": card_type}, headers=auth_headers(env["viewer"])
        )
        assert r.status_code == 400
        assert r.json()["detail"] == "unknown_card_type"

    @pytest.mark.parametrize(("days", "status"), [(6, 422), (367, 422), (7, 200), (366, 200)])
    async def test_days_bounds(self, client, env, days, status):
        r = await client.get(URL, params={"days": days}, headers=auth_headers(env["viewer"]))
        assert r.status_code == status
        if status == 200:
            assert len(r.json()["rows"]) == days

    async def test_needs_the_dashboard_permission(self, client, env):
        r = await client.get(URL, headers=auth_headers(env["nobody"]))
        assert r.status_code == 403

    async def test_requires_authentication(self, client, env):
        assert (await client.get(URL)).status_code == 401


class TestWhatCountsAsAChange:
    """An event filed on a card is not always a change to it."""

    async def _card(self, db):
        return await create_card(db, card_type="Application", name="Quiet")

    @pytest.mark.parametrize("event_type", ["survey.sent", "comment.created", "todo.created"])
    async def test_an_event_that_does_not_change_the_card_is_not_counted(
        self, client, db, env, event_type
    ):
        card = await self._card(db)
        day = FIRST + timedelta(days=1)
        db.add(Event(card_id=card.id, event_type=event_type, data={}, created_at=_at(day, 9)))
        await db.flush()
        r = await client.get(URL, params={"days": 7}, headers=auth_headers(env["viewer"]))
        # The fixture's counts, unchanged: day 1 stays 0 and the total 4.
        assert r.json()["rows"] == _rows({0: 1, 3: 2, 6: 2})
        assert r.json()["total"] == 4

    @pytest.mark.parametrize(
        "event_type", ["relation.created", "tag.added", "stakeholder.added", "card_logo.updated"]
    )
    async def test_a_change_to_the_card_counts(self, client, db, env, event_type):
        card = await self._card(db)
        day = FIRST + timedelta(days=1)
        db.add(Event(card_id=card.id, event_type=event_type, data={}, created_at=_at(day, 9)))
        await db.flush()
        r = await client.get(URL, params={"days": 7}, headers=auth_headers(env["viewer"]))
        assert r.json()["rows"] == _rows({0: 1, 1: 1, 3: 2, 6: 2})
        assert r.json()["total"] == 5

    async def test_a_lookalike_type_is_not_counted(self, client, db, env):
        # ``_`` is escaped in the LIKE: ``card_logo.`` does not match ``cardXlogo.``,
        # and ``stakeholder.`` does not match ``stakeholder_role.``.
        card = await self._card(db)
        day = FIRST + timedelta(days=1)
        for event_type in ("cardXlogo.updated", "stakeholder_role.renamed", "card"):
            db.add(Event(card_id=card.id, event_type=event_type, data={}, created_at=_at(day, 9)))
        await db.flush()
        r = await client.get(URL, params={"days": 7}, headers=auth_headers(env["viewer"]))
        assert r.json()["rows"] == _rows({0: 1, 3: 2, 6: 2})
        assert r.json()["total"] == 4


async def test_calendar_distinct(client, db, env):
    await create_card_type(db, key="Calendar", label="Calendar")
    a = await create_card(db, card_type="Calendar")
    b = await create_card(db, card_type="Calendar", status="ARCHIVED")
    monday = TODAY - timedelta(days=TODAY.weekday() + 7)
    tuesday = monday + timedelta(days=1)
    for card, day in [(a, monday), (a, monday), (a, tuesday), (b, tuesday)]:
        db.add(Event(card_id=card.id, event_type="card.updated", data={}, created_at=_at(day)))
    await db.flush()
    r = await client.get(URL, params={"card_type": "Calendar"}, headers=auth_headers(env["viewer"]))
    assert r.status_code == 200, r.text
    body = r.json()
    counts = {row["key"]: row["value"] for row in body["rows"]}
    assert [counts[monday.isoformat()], counts[tuesday.isoformat()], body["total"]] == [1, 2, 2]
    assert len(body["rows"]) == 92


@pytest.mark.parametrize(
    "event_type",
    [
        "card.costs_updated",
        "card.licenses_updated",
        "card_logo.updated",
        "relation.created",
        "tag.added",
        "stakeholder.added",
        "document.added",
        "file.uploaded",
    ],
)
async def test_archived_card_prefixes_and_current_access(client, db, env, event_type):
    await create_card_type(db, key="Calendar", label="Calendar")
    card = await create_card(db, card_type="Calendar", status="ARCHIVED", subtype="private")
    db.add(Event(card_id=card.id, event_type=event_type, data={}, created_at=_at(TODAY)))
    await db.flush()
    params = {"card_type": "Calendar"}
    headers = auth_headers(env["viewer"])
    assert (await client.get(URL, params=params, headers=headers)).json()["total"] == 1
    ct = (await db.execute(select(CardType).where(CardType.key == "Calendar"))).scalar_one()
    ct.role_permissions = {"viewer": {"inventory.view": {"value": False, "subtypes": ["private"]}}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    body = (await client.get(URL, params=params, headers=headers)).json()
    assert body["total"] == 0
    assert all(row["value"] == 0 for row in body["rows"])
    assert (await client.get(URL, params=params, headers=auth_headers(env["admin"]))).json()[
        "total"
    ] == 1


async def test_hidden_relation_endpoint_affects_daily_and_total(client, db, env):
    await create_card_type(db, key="Calendar", label="Calendar")
    a = await create_card(db, card_type="Calendar")
    b = await create_card(db, card_type="Calendar", subtype="private")
    db.add(
        Event(
            card_id=a.id,
            event_type="relation.created",
            data={"peer_type": "Calendar", "peer_id": str(b.id)},
            created_at=_at(TODAY),
        )
    )
    ct = (await db.execute(select(CardType).where(CardType.key == "Calendar"))).scalar_one()
    ct.role_permissions = {"viewer": {"inventory.view": {"value": False, "subtypes": ["private"]}}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    params = {"card_type": "Calendar"}
    body = (await client.get(URL, params=params, headers=auth_headers(env["viewer"]))).json()
    assert body["total"] == 0
    assert all(row["value"] == 0 for row in body["rows"])
    body = (await client.get(URL, params=params, headers=auth_headers(env["admin"]))).json()
    assert body["total"] == 1
    assert body["rows"][-1]["value"] == 1


async def test_module_scope_and_stakeholder_grant(client, db, env):
    from app.models.stakeholder import Stakeholder
    from tests.conftest import create_stakeholder_role_def

    await create_role(db, key="module", permissions={"reports.ea_dashboard": True})
    user = await create_user(db, email="module@cal.test", role="module")
    await create_card_type(db, key="Calendar", label="Calendar")
    a = await create_card(db, card_type="Calendar", status="ARCHIVED")
    b = await create_card(db, card_type="Calendar")
    for card in (a, b):
        db.add(Event(card_id=card.id, event_type="card.updated", data={}, created_at=_at(TODAY)))
    await db.flush()
    params = {"card_type": "Calendar"}
    headers = auth_headers(user)
    assert (await client.get(URL, params=params, headers=headers)).json()["total"] == 2
    ct = (await db.execute(select(CardType).where(CardType.key == "Calendar"))).scalar_one()
    ct.role_permissions = {"module": {"inventory.view": False}}
    await create_stakeholder_role_def(
        db, card_type_key="Calendar", key="reader", permissions={"card.view": True}
    )
    db.add(Stakeholder(card_id=a.id, user_id=user.id, role="reader"))
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    body = (await client.get(URL, params=params, headers=headers)).json()
    assert body["total"] == 1
    assert body["rows"][-1]["value"] == 1


@pytest.mark.parametrize("offset", [-8, 9])
async def test_utc_rollover_ignores_viewer_zone(client, db, env, offset):
    await create_card_type(db, key="Calendar", label="Calendar")
    a = await create_card(db, card_type="Calendar")
    for stamp in [_at(TODAY) - timedelta(seconds=1), _at(TODAY)]:
        db.add(
            Event(
                card_id=a.id,
                event_type="card.updated",
                data={},
                created_at=stamp.astimezone(timezone(timedelta(hours=offset))),
            )
        )
    await db.flush()
    r = await client.get(
        URL,
        params={"card_type": "Calendar"},
        headers={**auth_headers(env["viewer"]), "X-Timezone": f"UTC{offset:+}"},
    )
    body = r.json()
    assert [row["value"] for row in body["rows"][-2:]] == [1, 1]
    assert body["total"] == 1


async def test_cost_and_license_changes_same_day_are_one_private_aggregate(client, db, env):
    from app.services.card_costs import COST_EVENT
    from app.services.card_licenses import LICENSE_EVENT

    await create_card_type(db, key="Calendar", label="Calendar")
    card = await create_card(db, card_type="Calendar", name="Private budget")
    for event_type in (COST_EVENT, LICENSE_EVENT):
        db.add(
            Event(
                card_id=card.id,
                event_type=event_type,
                data={"amount": 927654, "quantity": 456789},
                created_at=_at(TODAY),
            )
        )
    await db.flush()
    r = await client.get(URL, params={"card_type": "Calendar"}, headers=auth_headers(env["viewer"]))
    body = r.json()
    assert body["total"] == 1
    assert body["rows"][-1]["value"] == 1
    assert all(
        value not in r.text
        for value in (
            str(card.id),
            card.name,
            "927654",
            "456789",
            "amount",
            "quantity",
            COST_EVENT,
            LICENSE_EVENT,
        )
    )


async def test_empty_period_is_zero_filled_without_card_update_timestamp(client, db, env):
    await create_card_type(db, key="Calendar", label="Calendar")
    await create_card(db, card_type="Calendar")
    r = await client.get(URL, params={"card_type": "Calendar"}, headers=auth_headers(env["viewer"]))
    assert r.status_code == 200
    assert r.json() == {
        "dimension": "date",
        "dimension_2": None,
        "rows": _rows({}, 92),
        "total": 0,
        "days": 92,
    }


@pytest.mark.parametrize("role", ["viewer", "admin"])
@pytest.mark.parametrize("type_key", ["peer_type", "source_type", "target_type"])
async def test_hidden_relation_type_is_not_counted(client, db, env, role, type_key):
    await create_card_type(db, key="Calendar", label="Calendar")
    card = await create_card(db, card_type="Calendar")
    db.add(
        Event(
            card_id=card.id,
            event_type="relation.created",
            data={type_key: "Gone", "type": "links"},
            created_at=_at(TODAY),
        )
    )
    await db.flush()
    r = await client.get(URL, params={"card_type": "Calendar"}, headers=auth_headers(env[role]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 0
    assert all(row["value"] == 0 for row in body["rows"])


@pytest.mark.parametrize("role", ["viewer", "admin"])
@pytest.mark.parametrize(
    "payload",
    [
        {"type": "Gone"},
        {"type": "Gone", "peer_type": None, "source_type": None, "target_type": None},
        {
            "type": "Gone",
            "peer_type": "Application",
            "source_type": "Calendar",
            "target_type": "Application",
        },
    ],
)
async def test_relation_name_and_absent_types_do_not_hide_updates(client, db, env, role, payload):
    await create_card_type(db, key="Calendar", label="Calendar")
    card = await create_card(db, card_type="Calendar")
    db.add(
        Event(card_id=card.id, event_type="relation.created", data=payload, created_at=_at(TODAY))
    )
    await db.flush()
    r = await client.get(URL, params={"card_type": "Calendar"}, headers=auth_headers(env[role]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 1
    assert body["rows"][-1]["value"] == 1


async def test_non_relation_metadata_is_not_an_endpoint_type(client, db, env):
    await create_card_type(db, key="Calendar", label="Calendar")
    card = await create_card(db, card_type="Calendar")
    db.add(
        Event(
            card_id=card.id,
            event_type="document.added",
            data={
                "type": "Gone",
                "peer_type": "Gone",
                "source_type": "Gone",
                "target_type": "Gone",
            },
            created_at=_at(TODAY),
        )
    )
    await db.flush()
    r = await client.get(URL, params={"card_type": "Calendar"}, headers=auth_headers(env["viewer"]))
    body = r.json()
    assert body["total"] == 1
    assert body["rows"][-1]["value"] == 1
