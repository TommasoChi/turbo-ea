"""Episodes — when a rule may fire for a card again.

«Fire once per card» means once per **episode**: a rule fires when a card
starts matching its conditions and not again until that card has stopped
matching and matches once more. A re-approved card that breaks again is a
new episode; a second edit of a card that never left the broken state is
not.

The alternative — remembering the exact values the conditions read, which
is what the fingerprint did — got both halves wrong. A card that broke,
was re-approved and broke again reads the same values, so it would never
be told again; a threshold rule («data quality below 60») re-fired every
time the score moved between two failing values.

The fingerprint survives as the **non-once** rule's episode token: a
scheduled rule that raises a risk and deliberately re-raises it when the
numbers move relies on value identity, and nothing about that changes.

Pure: no database and no other service imports.
"""

from __future__ import annotations

import hashlib
import uuid
from typing import Any

#: How much of an episode token rides in a fire key. Sixteen hex characters
#: of a uuid4 (64 bits) — collisions inside one rule and card are not a
#: concern, and the width matches the fingerprint prefix.
TOKEN_CHARS = 16


def new_episode() -> str:
    """A fresh episode token."""
    return uuid.uuid4().hex[:TOKEN_CHARS]


def episode_for(*, once: bool, fingerprint: str, fire: dict[str, Any] | None) -> str:
    """The token that goes into this run's fire key.

    A rule that does NOT fire once per card keeps the fingerprint, so a
    scan that finds the same values re-derives the same key and its
    actions stay idempotent. A once-per-card rule takes the token of the
    episode it is in — the held fire's, so a re-run or a simulate inside
    the same episode dedupes against what that episode already created,
    and a fresh one when the card has just started matching.
    """
    if not once:
        return fingerprint[:TOKEN_CHARS]
    held = (fire or {}).get("episode")
    return str(held) if held else new_episode()


def fire_key(rule_id: str, subject_id: str, episode: str) -> str:
    """The reference an action dedupes on: a todo's external reference, a
    risk's source reference, a decision's attribute."""
    return f"{rule_id}:{subject_id}:{episode[:TOKEN_CHARS]}"


def short_ref(key: str) -> str:
    """A 40-char deterministic form of a fire key for columns that cannot
    hold the full one (a risk's source reference)."""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:40]


def should_release(
    *,
    once: bool,
    dry_run: bool,
    subject_id: str | None,
    held: bool,
    has_change_rows: bool,
    in_scan: bool,
) -> bool:
    """Does a subject that did NOT match end its episode?

    ``held`` says whether a fire is on record for this (rule, subject) —
    releasing one that was never taken is a pointless delete on every card
    of every scan, so the caller passes what it already knows.

    A **change** condition (``change.approval_status`` and friends) is
    unknowable outside a live update: a scan sees a card, not an edit, so
    every scanned subject reads as non-matching. Releasing on that would
    wipe the episode of every card the rule is watching, every night.
    """
    if dry_run or not once or not subject_id or not held:
        return False
    return not (in_scan and has_change_rows)


def release_candidates(
    rules: list[dict],
    *,
    fired_rule_ids: set[str],
    card_type: str,
    dispatched: set[str],
) -> list[dict]:
    """The rules whose episode for this card is worth re-checking after a
    delivery: they hold a fire on it, they fire once per card, they are
    about this card's type, and this delivery did not already run them
    (a dispatched rule releases itself inside ``run_rule``).
    """
    out = []
    for rule in rules:
        if str(rule.get("id")) not in fired_rule_ids or str(rule.get("id")) in dispatched:
            continue
        definition = rule.get("definition") or {}
        if definition.get("subject_type") != card_type:
            continue
        if not (definition.get("options") or {}).get("once_per_subject", True):
            continue
        out.append(rule)
    return out
