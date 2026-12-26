"""A survey read as a rule subject."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone

from app.services.automations import conditions, gateway, survey_subject

TODAY = date(2026, 12, 22)


def _data(**kw) -> gateway.SurveyData:
    base = {
        "id": "s-1",
        "name": "Q4",
        "target_type": "Application",
        "sent_at": datetime(2026, 12, 21, 23, 59, tzinfo=UTC),
        "requests": 4,
        "answered": 1,
        "people": 2,
    }
    return gateway.SurveyData(**{**base, **kw})


def test_sent_yesterday_at_2359_is_one_day_ago():
    subject = survey_subject.to_subject(_data(), TODAY)
    assert subject.card == {
        "id": "s-1",
        "type": "__surveys__",
        "name": "Q4",
        "target_type": "Application",
        "sent_days_ago": 1,
        "requests": 4,
        "answered": 1,
        "pending": 3,
        "completion": 25,
        "people": 2,
    }
    assert subject.today == TODAY
    assert conditions.read_field("completion", subject) == 25


def test_days_are_utc_calendar_days():
    ahead = timezone(timedelta(hours=2))
    sent = datetime(2026, 12, 22, 1, 0, tzinfo=ahead)  # still the 21st in UTC
    assert survey_subject.to_subject(_data(sent_at=sent), TODAY).card["sent_days_ago"] == 1


def test_a_survey_that_asked_nobody_is_complete():
    assert survey_subject.to_subject(_data(requests=0, answered=0), TODAY).card["completion"] == 100


def test_one_answer_short_is_never_complete():
    card = survey_subject.to_subject(_data(requests=200, answered=199), TODAY).card
    assert card["completion"] == 99
