"""Episodes — when a rule may fire for a card again.

The rules these pin are the ones the fingerprint got wrong: a card that
broke, was re-approved and broke again reads the same values (so a
value-keyed memory would never tell anyone again), and a threshold rule
whose score moves between two failing values has not started a new episode
(so a value-keyed memory told everyone twice).
"""

from __future__ import annotations

from app.services.automations import episodes


class TestEpisodeToken:
    def test_a_rule_that_does_not_fire_once_per_card_keeps_the_fingerprint(self):
        # Its actions dedupe on value identity — a scan that reads the same
        # numbers must re-derive the same key and change nothing.
        fp = "0123456789abcdef" * 2
        assert episodes.episode_for(once=True, fingerprint=fp, fire=None) != fp[:16]
        assert episodes.episode_for(once=False, fingerprint=fp, fire=None) == fp[:16]

    def test_a_held_card_stays_in_the_episode_it_is_in(self):
        # A forced re-run inside one episode must dedupe against what that
        # episode already created, so it takes the stored token.
        fire = {"episode": "aaaabbbbccccdddd", "fingerprint": "zz"}
        assert episodes.episode_for(once=True, fingerprint="ff", fire=fire) == "aaaabbbbccccdddd"

    def test_a_new_episode_gets_a_token_of_its_own(self):
        first = episodes.episode_for(once=True, fingerprint="ff", fire=None)
        second = episodes.episode_for(once=True, fingerprint="ff", fire=None)
        # Same conditions, same values, different episodes — which is exactly
        # what lets a re-broken card raise a second risk.
        assert first != second
        assert len(first) == episodes.TOKEN_CHARS

    def test_fire_key_carries_the_episode_and_short_ref_is_stable(self):
        key = episodes.fire_key("rule-1", "card-1", "aaaabbbbccccdddd")
        assert key == "rule-1:card-1:aaaabbbbccccdddd"
        # Existing actions must still deduplicate against the reference stored on them.
        stored = "f2c2fe14dc5aef6066cc85bcbd2d042a1739221f"
        assert episodes.short_ref(key) == stored
        next_key = episodes.fire_key("rule-1", "card-1", "aaaabbbbccccddde")
        assert episodes.short_ref(next_key) != stored


class TestShouldRelease:
    base = dict(
        once=True, dry_run=False, subject_id="c1", held=True, has_change_rows=False, in_scan=False
    )

    def test_a_held_card_that_stopped_matching_is_released(self):
        assert episodes.should_release(**self.base)

    def test_a_card_nobody_holds_costs_no_delete(self):
        assert not episodes.should_release(**{**self.base, "held": False})

    def test_a_rule_that_fires_every_time_holds_nothing_to_release(self):
        assert not episodes.should_release(**{**self.base, "once": False})

    def test_a_simulation_never_releases(self):
        assert not episodes.should_release(**{**self.base, "dry_run": True})

    def test_a_scan_never_releases_a_change_condition(self):
        # A scan sees a card, not an edit, so every card reads as
        # non-matching; releasing on that would wipe the episode of every
        # card the rule watches, every night.
        assert not episodes.should_release(
            **{**self.base, "has_change_rows": True, "in_scan": True}
        )

    def test_a_live_update_does_release_a_change_condition(self):
        assert episodes.should_release(**{**self.base, "has_change_rows": True, "in_scan": False})


class TestReleaseCandidates:
    def rule(self, rid, *, subject_type="Application", once=True):
        return {
            "id": rid,
            "definition": {
                "subject_type": subject_type,
                "options": {"once_per_subject": once},
            },
        }

    def test_only_rules_holding_this_card_are_re_checked(self):
        rules = [self.rule("a"), self.rule("b")]
        out = episodes.release_candidates(
            rules, fired_rule_ids={"a"}, card_type="Application", dispatched=set()
        )
        assert [r["id"] for r in out] == ["a"]

    def test_a_rule_this_delivery_already_ran_releases_itself(self):
        rules = [self.rule("a")]
        assert not episodes.release_candidates(
            rules, fired_rule_ids={"a"}, card_type="Application", dispatched={"a"}
        )

    def test_another_type_and_fire_every_time_rules_are_skipped(self):
        rules = [self.rule("a", subject_type="ITComponent"), self.rule("b", once=False)]
        assert not episodes.release_candidates(
            rules, fired_rule_ids={"a", "b"}, card_type="Application", dispatched=set()
        )
