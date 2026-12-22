from app.services.automations import batching


def test_writes_in_sums_everything_but_notifications_and_webhooks():
    counters = {
        "cards_updated": 3,
        "relations_created": 2,
        "todos_created": 4,
        "risks_created": 1,
        "notified": 9,
        "queued": 7,
        "digests": 2,
        "webhooks": 5,
        "survey_cards": 30,
        "surveys": 1,
    }
    # Queuing a card for the scan's survey is not a write; the survey is.
    assert batching.writes_in(counters) == 11
    assert batching.writes_in({}) == 0
    assert batching.writes_in(None) == 0
    assert batching.writes_in({"cards_updated": "x", "todos_created": -1}) == 0


def test_budget_rotates_exactly_when_the_next_run_could_cross_it():
    b = batching.BatchBudget(budget=10)
    assert b.would_exceed(50) is False  # an empty batch always takes the first run
    b.add(6)
    assert b.would_exceed(4) is False  # 10 fits exactly
    assert b.would_exceed(5) is True  # 11 would not
    b.reset()
    assert b.used == 0
    assert b.would_exceed(5) is False


def test_budget_default_sits_under_the_batch_cap():
    assert 0 < batching.BATCH_WRITE_BUDGET < 500


def test_label_joins_rule_and_trigger_and_clips():
    assert batching.label({"name": "Stale owner"}, "schedule") == "Stale owner · schedule"
    assert batching.label({"definition": {"name": "From def"}}, "manual") == "From def · manual"
    assert batching.label({}, "") == "automations"
    long = batching.label({"name": "x" * 200}, "reconcile")
    assert len(long) == batching.LABEL_MAX
    assert long.endswith("…")


def test_needs_batch_is_false_for_notify_and_webhook_only_rules():
    assert batching.needs_batch({"actions": [{"kind": "notify"}]}) is False
    assert batching.needs_batch({"actions": [{"kind": "webhook"}, {"kind": "stop"}]}) is False
    assert batching.needs_batch({"actions": []}) is False
    # A survey reminder is a notification: it lands in no batch either.
    assert batching.needs_batch({"actions": [{"kind": "remind_survey"}]}) is False
    assert batching.needs_batch(None) is False


def test_needs_batch_is_true_once_any_action_writes():
    assert batching.needs_batch({"actions": [{"kind": "notify"}, {"kind": "set_field"}]}) is True
    assert batching.needs_batch({"actions": [{"kind": "create_todo"}]}) is True
    # An unknown kind counts as a write — a batch nobody needed is the cheaper mistake.
    assert batching.needs_batch({"actions": [{"kind": "something_new"}]}) is True


def test_survey_reminder_counters_are_not_writes():
    counters = {"reminder_surveys": 40, "reminded": 3, "reminder_requests": 7, "fields_set": 2}
    assert batching.writes_in(counters) == 2
