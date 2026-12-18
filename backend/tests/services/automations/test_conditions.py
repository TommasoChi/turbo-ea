"""Condition evaluation over a wire-shaped subject, and fingerprints."""

from __future__ import annotations

from datetime import date, timedelta

from app.services.automations import conditions, model

TODAY = date(2026, 9, 5)

MM = model.Metamodel(
    card_types={
        "Application": {
            "subtypes": ["businessApplication"],
            "fields": {
                "costTotalAnnual": "cost",
                "hostingType": "single_select",
                "regions": "multiple_select",
                "goLive": "date",
                "isCritical": "boolean",
            },
        }
    },
    relation_types={
        "relAppToCapability": {"source": "Application", "target": "BusinessCapability"}
    },
    stakeholder_roles={"Application": ["owner", "architect"]},
    tags={"t-finance": "g", "t-gold": "g2"},
)


def subject(**overrides) -> conditions.Subject:
    card = {
        "id": "app-1",
        "type": "Application",
        "name": "Billing Platform",
        "subtype": "businessApplication",
        "description": None,
        "parent_id": None,
        "approval_status": "APPROVED",
        "data_quality": 72.5,
        "created_at": "2025-01-10T09:00:00Z",
        "updated_at": "2026-09-01T09:00:00Z",
        "lifecycle": {"active": "2024-01-01", "phaseOut": "2026-06-01", "endOfLife": "2026-12-01"},
        "attributes": {
            "costTotalAnnual": 250000,
            "hostingType": "cloud",
            "regions": ["eu", "us"],
            "goLive": "2026-10-15",
            "isCritical": True,
        },
    }
    card.update(overrides.pop("card", {}))
    kwargs = dict(
        card=card,
        tags=["t-finance"],
        stakeholders=[{"user_id": "u-1", "role": "architect"}],
        relations=[
            {"type": "relAppToCapability", "source_id": "app-1", "target_id": "cap-1"},
            {"type": "relAppToCapability", "source_id": "app-1", "target_id": "cap-2"},
        ],
        changes={},
        today=TODAY,
    )
    kwargs.update(overrides)
    return conditions.Subject(**kwargs)


def row(field, op, value=None):
    r = {"field": field, "op": op}
    if value is not None:
        r["value"] = value
    return r


def ev(r, s=None):
    return conditions.evaluate_row(r, s or subject(), MM)


class TestRead:
    def test_current_phase_is_the_phase_the_card_page_shows(self):
        assert (
            conditions.current_phase({"active": "2024-01-01", "phaseOut": "2026-06-01"}, TODAY)
            == "phaseOut"
        )
        # every date in the future: the earliest set phase, as the card page shows it
        assert conditions.current_phase({"plan": "2027-01-01"}, TODAY) == "plan"
        assert conditions.current_phase(None, TODAY) is None
        # an unreadable date is not "reached", but the phase is set: core falls back to it
        assert conditions.current_phase({"active": "bogus"}, TODAY) == "active"

    def test_current_phase_is_the_one_the_card_page_shows(self):
        # dates out of order: the most advanced phase already reached wins, not the latest date
        out_of_order = {"active": "2026-08-01", "phaseOut": "2026-03-01", "endOfLife": "2027-01-01"}
        assert conditions.current_phase(out_of_order, TODAY) == "phaseOut"
        assert (
            conditions.current_phase({"plan": "2026-01-01", "phaseIn": "2026-01-01"}, TODAY)
            == "phaseIn"
        )

    def test_read_paths(self):
        s = subject()
        assert conditions.read_field("lifecycle.phase", s) == "phaseOut"
        assert conditions.read_field("lifecycle.endOfLife", s) == date(2026, 12, 1)
        assert conditions.read_field("attributes.costTotalAnnual", s) == 250000
        assert conditions.read_field("stakeholders.owner", s) == []
        assert conditions.read_field("stakeholders.architect", s) == ["u-1"]
        assert conditions.read_field("relations.relAppToCapability", s) == ["cap-1", "cap-2"]
        assert conditions.read_field("created_at", s) == date(2025, 1, 10)
        assert conditions.read_field("nope", s) is None


class TestOperators:
    def test_text(self):
        assert ev(row("name", "contains", "billing"))
        assert ev(row("name", "starts_with", "BILL"))
        assert not ev(row("name", "is", "Billing"))
        assert ev(row("name", "is_not", "Billing"))
        assert ev(row("description", "is_empty"))
        assert not ev(row("description", "is_not_empty"))

    def test_number_and_boolean(self):
        assert ev(row("attributes.costTotalAnnual", "gt", 100000))
        assert not ev(row("attributes.costTotalAnnual", "lt", 100000))
        assert ev(row("attributes.costTotalAnnual", "between", [200000, 300000]))
        assert ev(row("data_quality", "lte", 72.5))
        assert ev(row("attributes.isCritical", "is_true"))
        assert not ev(row("attributes.isCritical", "is_false"))
        missing = subject(card={"attributes": {}})
        assert ev(row("attributes.costTotalAnnual", "is_empty"), missing)
        assert not ev(row("attributes.costTotalAnnual", "gt", 0), missing)

    def test_dates_relative_to_today(self):
        assert ev(row("attributes.goLive", "within_next_days", 60))
        assert not ev(row("attributes.goLive", "within_next_days", 30))
        assert ev(row("lifecycle.endOfLife", "within_next_days", 180))
        assert ev(row("lifecycle.endOfLife", "more_than_days_ahead", 30))
        assert ev(row("created_at", "more_than_days_ago", 365))
        assert ev(row("updated_at", "within_past_days", 7))
        assert ev(row("attributes.goLive", "after", "2026-10-01"))
        assert ev(row("attributes.goLive", "on", "2026-10-15"))
        assert not ev(row("lifecycle.plan", "before", "2030-01-01"))  # empty never matches

    def test_select_and_sets(self):
        assert ev(row("attributes.hostingType", "is", "cloud"))
        assert ev(row("attributes.hostingType", "is_one_of", ["cloud", "onprem"]))
        assert ev(row("attributes.hostingType", "is_not_one_of", ["onprem"]))
        assert ev(row("attributes.regions", "contains_any", ["us", "apac"]))
        assert ev(row("attributes.regions", "contains_all", ["eu", "us"]))
        assert not ev(row("attributes.regions", "contains_all", ["eu", "apac"]))
        assert ev(row("attributes.regions", "contains_none", ["apac"]))
        assert ev(row("lifecycle.phase", "is", "phaseOut"))
        assert ev(row("lifecycle.phase", "is_one_of", ["phaseOut", "endOfLife"]))
        assert ev(row("subtype", "is", "businessApplication"))
        assert ev(row("parent_id", "is_empty"))

    def test_tags_roles_relations(self):
        assert ev(row("tags", "has_any", ["t-finance"]))
        assert ev(row("tags", "has_none", ["t-gold"]))
        assert not ev(row("tags", "has_all", ["t-finance", "t-gold"]))
        assert ev(row("tags", "is_not_empty"))
        assert ev(row("stakeholders.owner", "has_nobody"))
        assert ev(row("stakeholders.architect", "has_anyone"))
        assert ev(row("stakeholders.architect", "has_user", "u-1"))
        assert ev(row("stakeholders.architect", "not_has_user", "u-9"))
        assert ev(row("relations.relAppToCapability", "has_any"))
        assert ev(row("relations.relAppToCapability", "count_gte", 2))
        assert not ev(row("relations.relAppToCapability", "count_eq", 1))
        assert ev(row("relations.relAppToCapability", "has_none"), subject(relations=[]))

    def test_a_future_only_date_counts_as_entering_that_phase(self):
        # as on the card page: with every date ahead, the earliest set phase is current
        s = subject(changes={"lifecycle": {"old": {}, "new": {"plan": "2027-01-01"}}})
        assert ev(row("change.lifecycle.phase", "entered_phase", "plan"), s)

    def test_changes(self):
        s = subject(
            changes={
                "attributes": {
                    "old": {"costTotalAnnual": 80000, "hostingType": "onprem"},
                    "new": {"costTotalAnnual": 250000, "hostingType": "cloud"},
                },
                "name": {"old": "Billing", "new": "Billing Platform"},
                "lifecycle": {
                    "old": {"active": "2024-01-01"},
                    "new": {"active": "2024-01-01", "phaseOut": "2026-06-01"},
                },
            }
        )
        assert ev(row("change.attributes.costTotalAnnual", "changed"), s)
        assert ev(row("change.attributes.costTotalAnnual", "crossed_above", 100000), s)
        assert not ev(row("change.attributes.costTotalAnnual", "crossed_above", 50000), s)
        assert ev(row("change.attributes.costTotalAnnual", "increased_above", 50000), s)
        assert not ev(row("change.attributes.costTotalAnnual", "decreased_below", 300000), s)
        assert ev(row("change.attributes.hostingType", "changed_from", "onprem"), s)
        assert ev(row("change.attributes.hostingType", "changed_to", "cloud"), s)
        assert ev(row("change.name", "changed"), s)
        assert ev(row("change.lifecycle.phase", "entered_phase", "phaseOut"), s)
        assert ev(row("change.lifecycle.phase", "left_phase", "active"), s)
        assert not ev(row("change.attributes.regions", "changed"), s)
        assert not ev(row("change.attributes.costTotalAnnual", "changed"), subject())


class TestSurveySubject:
    def test_a_survey_row_reads_flat_fields_only(self):
        survey = {"id": "s-1", "type": model.SURVEY_SUBJECT, "name": "Q3", "completion": 40}
        s = subject(card=survey)
        assert conditions.read_field("completion", s) == 40
        assert conditions.read_field("id", s) is None
        assert conditions.evaluate_row(row("completion", "lt", 100), s, MM)
        assert not conditions.evaluate_row(row("completion", "gte", 100), s, MM)


class TestGroups:
    def test_all_any_and_nesting(self):
        s = subject()
        g = {
            "mode": "all",
            "members": [
                row("attributes.costTotalAnnual", "gt", 100000),
                {
                    "mode": "any",
                    "members": [
                        row("stakeholders.owner", "has_anyone"),
                        row("tags", "has_any", ["t-finance"]),
                    ],
                },
            ],
        }
        assert conditions.evaluate(g, s, MM)
        g["members"][1]["members"][1] = row("tags", "has_any", ["t-gold"])
        assert not conditions.evaluate(g, s, MM)
        assert conditions.evaluate({"mode": "all", "members": []}, s, MM)
        assert not conditions.evaluate({"mode": "any", "members": [row("name", "is_empty")]}, s, MM)


class TestFingerprint:
    def test_stable_and_input_sensitive(self):
        g = {
            "mode": "all",
            "members": [
                row("lifecycle.endOfLife", "within_next_days", 180),
                row("stakeholders.owner", "has_nobody"),
            ],
        }
        a = conditions.fingerprint(g, subject())
        assert a == conditions.fingerprint(g, subject(today=date(2026, 9, 6)))
        moved = subject(card={"lifecycle": {"endOfLife": "2027-03-01"}})
        assert conditions.fingerprint(g, moved) != a
        owned = subject(stakeholders=[{"user_id": "u-2", "role": "owner"}])
        assert conditions.fingerprint(g, owned) != a
        assert len(a) == 32


class TestEol:
    def _linked(self, days):
        return {
            "status": "approaching",
            "source": "api",
            "eol_product": "postgresql",
            "eol_cycle": "13",
            "eol_date": (TODAY + timedelta(days=days)).isoformat(),
            "support_date": None,
            "latest": "13.22",
        }

    def test_read_paths(self):
        s = subject(eol=self._linked(30))
        assert conditions.read_field("eol.status", s) == "approaching"
        assert conditions.read_field("eol.source", s) == "api"
        assert conditions.read_field("eol.linked", s) is True
        assert conditions.read_field("eol.date", s) == TODAY + timedelta(days=30)
        assert conditions.read_field("eol.support_date", s) is None
        bare = subject(eol={})
        assert conditions.read_field("eol.status", bare) is None
        assert conditions.read_field("eol.linked", bare) is None
        assert conditions.read_field("eol.date", bare) is None

    def test_operators(self):
        s = subject(eol=self._linked(30))
        assert ev(row("eol.status", "is_one_of", ["eol", "approaching"]), s)
        assert not ev(row("eol.status", "is", "eol"), s)
        assert ev(row("eol.date", "within_next_days", 90), s)
        assert not ev(row("eol.date", "within_next_days", 10), s)
        assert ev(row("eol.linked", "is_true"), s)
        assert ev(row("eol.source", "is", "api"), s)
        manual = subject(eol={**self._linked(-5), "status": "eol", "source": "manual"})
        assert ev(row("eol.status", "is", "eol"), manual)
        assert ev(row("eol.linked", "is_false"), manual)
        nothing = subject(eol={})
        assert ev(row("eol.status", "is_empty"), nothing)
        assert not ev(row("eol.status", "is_one_of", ["eol"]), nothing)
        # A type with no end of life never matches.
        cap = subject(card={**subject().card, "type": "BusinessCapability"}, eol=self._linked(1))
        assert not ev(row("eol.status", "is", "approaching"), cap)
