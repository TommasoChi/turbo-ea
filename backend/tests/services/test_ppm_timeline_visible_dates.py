"""Dates a card shows on its schedule: a stored value that is not a date reads as none."""

from __future__ import annotations

from datetime import date

from app.models.card import Card
from app.models.card_type import CardType
from app.services.ppm_timeline import visible_date_fields


def test_an_unparsable_stored_date_reads_none_and_the_others_are_kept():
    schema = [
        {
            "section": "Plan",
            "fields": [
                {"key": "start", "type": "date"},
                {"key": "end", "type": "date"},
                {"key": "empty", "type": "date"},
            ],
        }
    ]
    card_type = CardType(key="Initiative", label="Initiative", fields_schema=schema)
    card = Card(attributes={"start": "2026-01-02", "end": "not-a-date", "empty": ""}, subtype=None)
    values = visible_date_fields(card, card_type, ["start", "end", "empty"])
    assert values == {"start": date(2026, 1, 2), "end": None, "empty": None}
