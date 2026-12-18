"""Main-session entry point for the local workflow journal."""

import argparse
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from discovery import Checkout, _git, journal_path, linked_checkout, safe_path
from journal import (
    FIELDS,
    INPUTS,
    History,
    Locked,
    Oversized,
    append_locked,
    load_locked,
    lock,
    read_events,
    require,
    validate_input,
    validate_ref,
)


@dataclass(frozen=True)
class Receipt:
    journal: str
    run: str
    seq: int


class Refused(ValueError):
    """Only these fixed warnings may be printed by the CLI."""


def _check_ignored(root, *paths):
    relative = [p.relative_to(root).as_posix() for p in paths]
    try:
        ignored = _git(root, "check-ignore", "--", *relative).splitlines()
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 1:
            raise
        ignored = []
    missing = set(relative) - set(ignored)
    if missing:
        labels = sorted(
            "workflow-*" + p.suffix if p.stem.startswith("workflow-") else p.name
            for p in paths
            if p.relative_to(root).as_posix() in missing
        )
        raise Refused("File tracciati o non ignorati da Git: " + ", ".join(labels))


def check(checkout: Checkout):
    """Probe the same file names as record and archive without creating them."""
    path = journal_path(checkout)
    probe = uuid4()
    _check_ignored(
        checkout.root,
        path,
        path.with_suffix(".lock"),
        path.with_name(f"workflow-{probe}.tmp"),
        path.with_name(f"workflow-{probe}.csv"),
    )
    return {"ignored": True}


def _verify_target(checkout, path, other):
    # The journal lock does not prevent Git changes during replay or file sync.
    require(journal_path(checkout) == path)
    _check_ignored(checkout.root, path, path.with_suffix(".lock"), other)


@contextmanager
def _writing(checkout, filename):
    path = journal_path(checkout)
    other = path.with_name(filename)
    _check_ignored(checkout.root, path, path.with_suffix(".lock"), other)
    path.parent.mkdir(exist_ok=True)
    with lock(path, write=True):
        require(journal_path(checkout) == path)
        yield path, other


def record(checkout: Checkout, event: dict[str, str]) -> Receipt:
    validate_input(event)
    with _writing(checkout, f"workflow-{uuid4()}.tmp") as (path, tmp):
        try:
            raw, history = load_locked(path)
        except FileNotFoundError:
            if "journal" in event or event["kind"] != "run-start":
                raise Refused("Registro assente. Avviare una nuova esecuzione.")
            raw, history = b"", History()

        previous = history.events.get(event["event"])
        journal = history.journal or str(uuid4())
        if history.journal and event.get("journal") != journal:
            first = next(iter(history.events.values()))
            if "journal" in event or previous is not first:
                raise Refused("UUID del registro mancante o diverso.")
        receipt = Receipt(journal, event["run"], int(event["seq"]))
        if previous:
            expected = {k: v for k, v in previous.items() if k in INPUTS and v}
            require(event | {"journal": journal} == expected)
            require(previous["ref"] == checkout.run_ref or event["kind"] == "abandon")
            return receipt

        ref = checkout.run_ref
        if history.active:
            if event["kind"] == "run-start":
                raise Refused(
                    "Esecuzione già attiva. Chiuderla prima di iniziarne un’altra."
                )
            if event["kind"] == "abandon":
                ref = history.ref
            elif ref != history.ref:
                raise Refused(
                    "Branch cambiato. Abbandonare prima la vecchia esecuzione."
                )
        validate_ref(ref)
        stamp = (
            datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
        )
        row = (
            dict.fromkeys(FIELDS, "")
            | event
            | {"schema": "1", "journal": journal, "ref": ref, "utc": stamp}
        )
        row["done"] = history.apply(row)
        _check_ignored(checkout.root, tmp)
        append_locked(path, tmp, raw, row, lambda: _verify_target(checkout, path, tmp))
        return receipt


def archive(checkout, journal, confirm):
    """Confirmation attests to Owner consent and stopped producers, even at capacity."""
    require(confirm and str(UUID(journal)) == journal)
    with _writing(checkout, f"workflow-{journal}.csv") as (path, destination):
        _, history = load_locked(path)
        require(journal == history.journal)
        _verify_target(checkout, path, destination)
        safe_path(destination)
        if os.name == "nt":
            # Windows rename fails when the destination already exists.
            path.rename(destination)
        else:
            os.link(path, destination)
            try:
                path.unlink()
            except OSError:
                destination.unlink()
                raise
        return {"journal": journal, "archived": True}


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if hasattr(namespace, self.dest):
            raise Refused("Parametro ripetuto.")
        setattr(namespace, self.dest, values)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused("Parametri non validi. Consultare --help.")


def main(argv: list[str]) -> int:
    parser = Parser(prog="recorder.py", allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="Verifica le esclusioni Git senza scrivere")
    commands.add_parser("last", help="Mostra l’ultimo evento validato senza scrivere")
    add = commands.add_parser("record", allow_abbrev=False, help="Registra un evento")
    for field in sorted(INPUTS):
        add.add_argument(
            "--" + field.replace("_", "-"),
            required=field in {"run", "seq", "event", "kind"},
            action=Once,
            default=argparse.SUPPRESS,
        )
    move = commands.add_parser(
        "archive", allow_abbrev=False, help="Archivia il registro"
    )
    move.add_argument(
        "--journal", required=True, action=Once, default=argparse.SUPPRESS
    )
    move.add_argument(
        "--confirm",
        action="store_true",
        required=True,
        help="Confermo il consenso dell’Owner e l’arresto di chi scrive",
    )
    try:
        args = vars(parser.parse_args(argv))
        action = args.pop("action")
        checkout = linked_checkout(Path.cwd())
        require(
            safe_path(checkout.root / "scripts/workflow/recorder.py") == Path(__file__)
        )
        if action == "last":
            try:
                last = read_events(journal_path(checkout))[-1]
            except FileNotFoundError:
                raise Refused("Registro assente.") from None
            result = {key: last[key] for key in ("journal", "run", "kind")}
            result["seq"] = int(last["seq"])
        elif action == "check":
            result = check(checkout)
        elif action == "archive":
            result = archive(checkout, **args)
        else:
            result = asdict(record(checkout, args))
        print(json.dumps(result))
        return 0
    except Refused as exc:
        warning = str(exc)
    except Oversized:
        warning = "Limite di 5 MiB superato. Chiedere all’Owner di autorizzare l’archiviazione."
    except Locked:
        warning = "Registro occupato. Riprovare."
    except (OSError, ValueError, subprocess.SubprocessError):
        warning = "Verificare worktree, registro, campi e sequenza."
    print("Monitoraggio non aggiornato.", warning, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
