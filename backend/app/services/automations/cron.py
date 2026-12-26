"""A 5-field cron matcher — stdlib, minute precision, UTC.

Only "does this expression match this minute" is needed: the scheduler
ticks every minute and asks. Supports ``*``, lists, ranges and steps in
every field, with the vixie OR rule between day-of-month and day-of-week
when both are restricted.
"""

from __future__ import annotations

from datetime import datetime

_RANGES = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
_NAMES = {
    3: {
        "jan": 1,
        "feb": 2,
        "mar": 3,
        "apr": 4,
        "may": 5,
        "jun": 6,
        "jul": 7,
        "aug": 8,
        "sep": 9,
        "oct": 10,
        "nov": 11,
        "dec": 12,
    },
    4: {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6},
}


class CronError(ValueError):
    pass


def _atom(token: str, idx: int) -> int:
    token = token.lower()
    if token in _NAMES.get(idx, {}):
        return _NAMES[idx][token]
    try:
        return int(token)
    except ValueError as e:
        raise CronError(f"invalid cron token {token!r}") from e


def _field(expr: str, idx: int) -> set[int]:
    lo, hi = _RANGES[idx]
    out: set[int] = set()
    # int() also reads "٣", and str digit tests accept "²", which int() refuses.
    if not expr.isascii():
        raise CronError(f"non-ASCII cron field {expr!r}")
    for part in expr.split(","):
        step = 1
        if "/" in part:
            part, step_s = part.split("/", 1)
            step = int(step_s) if step_s.isdecimal() else 0
            if step <= 0:
                raise CronError(f"invalid step in {expr!r}")
        if part == "*":
            start, end = lo, hi
        elif "-" in part:
            a, b = part.split("-", 1)
            start, end = _atom(a, idx), _atom(b, idx)
        else:
            start = end = _atom(part, idx)
            if "/" in expr and step > 1:
                end = hi
        if start < lo or end > hi or start > end:
            raise CronError(f"value out of range in {expr!r}")
        out.update(range(start, end + 1, step))
    if idx == 4 and 7 in out:  # Sunday as 7
        out.add(0)
    return out


def parse(expr: str) -> tuple[set[int], set[int], set[int], set[int], set[int], bool, bool]:
    parts = (expr or "").split()
    if len(parts) != 5:
        raise CronError("a cron expression has five fields")
    minute, hour, dom, month, dow = (_field(p, i) for i, p in enumerate(parts))
    return minute, hour, dom, month, dow, parts[2] == "*", parts[4] == "*"


def validate(expr: str) -> str | None:
    """``None`` when valid, else the problem."""
    try:
        parse(expr)
    except CronError as e:
        return str(e)
    return None


def at_most_daily(expr: str) -> bool:
    """One minute of one hour: no two firings of a valid ``expr`` are under 24 hours apart."""
    minute, hour = parse(expr)[:2]
    return len(minute) == len(hour) == 1


def matches(expr: str, at: datetime) -> bool:
    minute, hour, dom, month, dow, dom_star, dow_star = parse(expr)
    if at.minute not in minute or at.hour not in hour or at.month not in month:
        return False
    py_dow = (at.weekday() + 1) % 7  # Monday=0 → cron Sunday=0
    dom_ok = at.day in dom
    dow_ok = py_dow in dow
    if dom_star and dow_star:
        return True
    if dom_star:
        return dow_ok
    if dow_star:
        return dom_ok
    return dom_ok or dow_ok
