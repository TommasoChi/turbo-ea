"""A survey as a rule subject: a flat dict of the ``model.SURVEY_FIELDS``."""

from __future__ import annotations

from datetime import UTC, date

from . import conditions, gateway, model


def to_subject(survey: gateway.SurveyData, today: date) -> conditions.Subject:
    answered = survey.answered
    requests = survey.requests
    card = {
        "id": survey.id,
        "type": model.SURVEY_SUBJECT,
        "name": survey.name,
        "target_type": survey.target_type,
        "sent_days_ago": (today - survey.sent_at.astimezone(UTC).date()).days,
        "requests": requests,
        "answered": answered,
        "pending": requests - answered,
        # Rounded down: one answer short is not complete.
        "completion": 100 * answered // requests if requests else 100,
        "people": survey.people,
    }
    return conditions.Subject(card=card, today=today)
