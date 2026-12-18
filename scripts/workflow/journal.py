"""Version 1 event format and local, bounded, atomic CSV storage."""

import csv
import io
import os
import re
import stat
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID

from discovery import safe_path

# CSV v1 wire identifiers only. No dashboard installation or configuration required.
_PHASE_STEPS = {
    "spec": "goal spec-draft spec-review spec-approval",
    "plan": "plan-draft plan-review plan-approval",
    "development": "select-task mcp backend frontend task-review corrections fix-task task-commit more-tasks",
    "functional": "translate manual tests e2e appearance align",
    "quality": "simplify code-review guidance protected fix vapt",
    "preparation": "version learning final-commit",
    "security": "security-review receipt push verify pr-opened",
}
STEPS = {
    (phase, step) for phase, group in _PHASE_STEPS.items() for step in group.split()
}
FIELDS = [
    "schema",
    "journal",
    "run",
    "seq",
    "event",
    "utc",
    "kind",
    "ref",
    "phase",
    "step",
    "status",
    "task",
    "label",
    "ordinal",
    "total",
    "done",
    "invocation",
    "role",
    "area",
    "model",
    "skill",
    "skill_state",
    "suite",
    "attempt",
    "passed",
    "failed",
    "decision",
]
INPUTS = set(FIELDS) - {"schema", "utc", "ref", "done"}
MAX_BYTES = 5 * 1024 * 1024
TERMINAL = {"cancel", "pr-opened", "abandon"}
_REQUIRED = {
    "run-start": "",
    "phase": "phase step status",
    "task-start": "task ordinal label total",
    "task-complete": "task",
    "lane": "task area status",
    "agent-start": "invocation role area",
    "agent-stop": "invocation status",
    "skill": "invocation skill skill_state",
    "tests": "invocation suite attempt passed failed",
    "wait": "decision",
    "question": "label",
    "resume": "status",
    "retry": "phase step",
    **dict.fromkeys(TERMINAL, ""),
}
_OPTIONAL = {"run-start": "total", "agent-start": "task model", "retry": "task"}
_STATUSES = {"pending", "running", "complete", "failed", "skipped"}
_ENUMS = {
    "skill_state": {"expected", "reported", "unavailable"},
    "decision": {"spec", "plan", "appearance", "protected", "learning", "other"},
    "area": {"mcp", "backend", "frontend", "other"},
}
_IDS = {
    "run",
    "event",
    "task",
    "invocation",
    "area",
    "role",
    "model",
    "skill",
    "suite",
    "attempt",
}


class Locked(OSError):
    """Writer or reader already holds the journal."""


class Oversized(ValueError):
    """The journal would exceed its local storage limit."""


def require(condition):
    if not condition:
        raise ValueError("invalid event")


def validate_input(data):
    kind = data.get("kind")
    require(all(isinstance(v, str) and v for v in data.values()))
    require(kind in _REQUIRED)
    required = {"run", "seq", "event", "kind", *_REQUIRED[kind].split()}
    allowed = required | {"journal", *_OPTIONAL.get(kind, "").split()}
    if kind == "wait" or (
        kind in {"phase", "retry"} and data.get("step") == "spec-draft"
    ):
        allowed.add("label")
    require(required <= data.keys() <= allowed)
    for key in _IDS & data.keys():
        parts = data[key].split(":", 1) if key == "skill" else [data[key]]
        for part in parts:
            require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}", part))
    for key in {"seq", "total", "ordinal", "passed", "failed"} & data.keys():
        require(re.fullmatch(r"0|[1-9][0-9]{0,8}", data[key]))
        if key in {"seq", "ordinal"}:
            require(data[key] != "0")
    for key in _ENUMS.keys() & data.keys():
        require(data[key] in _ENUMS[key])
    if "journal" in data:
        require(str(UUID(data["journal"])) == data["journal"])
    if "phase" in data:
        require((data["phase"], data["step"]) in STEPS)
    if "status" in data:
        statuses = {
            "resume": {"running", "correcting"},
            "agent-stop": {"complete", "failed"},
        }
        require(data["status"] in statuses.get(kind, _STATUSES))
    if kind == "lane":
        require(data["area"] != "other")
    if kind == "retry" and data["phase"] == "development":
        require("task" in data)
    if "label" in data:
        label = data["label"]
        is_question = kind in {"wait", "question"}
        limit = 160 if is_question else 100
        value = label.removesuffix("?") if is_question else label
        require(label[0].isalnum() and len(label) <= limit and label.isprintable())
        require(all(c.isalnum() or c in " .,()-_’'" for c in value))


def validate_ref(ref):
    require(ref and len(ref) <= 255 and ref.isprintable())
    if ref.startswith("detached:"):
        require(re.fullmatch(r"detached:[0-9a-f]{40}(?:[0-9a-f]{24})?", ref))
    else:
        require(ref[0] not in "@=+-/" and not any(c in ref for c in " :\\~^?*["))
        require(".." not in ref and "//" not in ref and "@{" not in ref)


class History:
    """Replay the same invariants when reading and when validating the next row."""

    def __init__(self):
        self.journal = None
        self.runs = set()
        self.events = {}
        self.active = None

    def apply(self, row):
        if self.journal is None:
            self.journal = row["journal"]
        require(self.journal == row["journal"] and row["event"] not in self.events)
        kind = row["kind"]
        if kind == "run-start":
            require(self.active is None and row["run"] not in self.runs)
            self.active = row["run"]
            self.runs.add(self.active)
            self.seq = 0
            self.ref = row["ref"]
            self.total = row["total"]
            self.tasks = set()
            self.ordinals = set()
            self.completed = set()
            self.invocations = set()
            self.stopped = set()
            self.attempts = set()
            self.waiting = False
        require(self.active == row["run"] and self.ref == row["ref"])
        self.seq += 1
        require(int(row["seq"]) == self.seq)
        task = row["task"]
        inv = row["invocation"]
        if kind == "task-start":
            require(task not in self.tasks and row["ordinal"] not in self.ordinals)
            require(not self.total or self.total == row["total"])
            self.total = row["total"]
            require(int(row["ordinal"]) <= int(self.total))
            self.tasks.add(task)
            self.ordinals.add(row["ordinal"])
        elif task:
            require(task in self.tasks)
            if kind == "retry":
                self.completed.discard(task)
            require(task not in self.completed)
            if kind == "task-complete":
                self.completed.add(task)
        if kind == "agent-start":
            require(inv not in self.invocations)
            self.invocations.add(inv)
        elif inv:
            require(inv in self.invocations)
            if kind == "agent-stop":
                require(inv not in self.stopped)
                self.stopped.add(inv)
            if kind == "tests":
                key = inv, row["suite"], row["attempt"]
                require(key not in self.attempts)
                self.attempts.add(key)
        if kind == "wait":
            require(not self.waiting)
            self.waiting = True
            self.has_question = bool(row["label"])
        if kind == "question":
            require(self.waiting and not self.has_question)
            self.has_question = True
        if kind == "resume":
            require(self.waiting)
            self.waiting = False
        if self.waiting:
            require(kind != "retry")
        if kind in TERMINAL:
            self.active = None
        self.events[row["event"]] = row
        return str(len(self.completed)) if self.total else ""


def _regular(path):
    try:
        info = safe_path(path).stat()
    except FileNotFoundError:
        return False
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    return True


@contextmanager
def lock(path: Path, *, write=False):
    """Nonblocking OS lock. Readers never create a file or directory."""
    sibling = path.with_suffix(".lock")
    exists = _regular(sibling)
    if not write and not exists:
        yield
        return
    with sibling.open("a+b" if write else "rb") as stream:
        fd = stream.fileno()
        try:
            if os.name == "nt":
                import msvcrt

                stream.seek(0)
                msvcrt.locking(fd, msvcrt.LK_NBLCK if write else msvcrt.LK_NBRLCK, 1)
            else:
                import fcntl

                mode = fcntl.LOCK_EX if write else fcntl.LOCK_SH
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
        except OSError as exc:
            raise Locked from exc
        yield


def load_locked(path):
    if not _regular(path):
        raise FileNotFoundError
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise Oversized
    history = History()
    reader = csv.reader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True)
    try:
        require(next(reader, None) == FIELDS and reader.line_num == 1)
        for number, values in enumerate(reader, 2):
            require(reader.line_num == number)
            row = dict(zip(FIELDS, values, strict=True))
            require(row["schema"] == "1" and row["journal"])
            require(datetime.fromisoformat(row["utc"]).utcoffset() == timedelta(0))
            require(
                re.fullmatch(
                    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}(?:\.[0-9]{1,6})?(?:Z|\+00:00)",
                    row["utc"],
                )
            )
            validate_ref(row["ref"])
            validate_input({k: v for k, v in row.items() if k in INPUTS and v})
            require(row["done"] == history.apply(row))
    except csv.Error as exc:
        raise ValueError("invalid CSV") from exc
    require(history.events)
    return raw, history


def read_events(path: Path) -> list[dict[str, str]]:
    with lock(path):
        _, history = load_locked(path)
    return list(history.events.values())


def append_locked(path, temporary, raw, row, verify_target):
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, FIELDS, lineterminator="\n")
    if not raw:
        writer.writeheader()
    elif not raw.endswith(b"\n"):
        text.write("\n")
    writer.writerow(row)
    data = raw + text.getvalue().encode("utf-8")
    if len(data) > MAX_BYTES:
        raise Oversized
    stream = safe_path(temporary).open("xb")
    try:
        with stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        verify_target()
        os.replace(temporary, safe_path(path))
    finally:
        temporary.unlink(missing_ok=True)
