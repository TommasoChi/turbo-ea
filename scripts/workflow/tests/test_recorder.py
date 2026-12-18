"""Recording and recovery against disposable linked checkouts."""

import csv
import json
import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fixtures import Repo, W, git


class Interface(unittest.TestCase):
    def test_recorder_help(self):
        help_text = subprocess.run(
            [sys.executable, "-B", str(W / "recorder.py"), "--help"],
            capture_output=True,
            check=False,
            text=True,
        )
        self.assertEqual(help_text.returncode, 0, help_text.stderr)
        self.assertIn("archive", help_text.stdout)


class Recording(Repo):
    def setUp(self):
        super().setUp()
        from discovery import linked_checkout

        self.checkout = linked_checkout(self.work)
        self.path = self.work / ".workflow" / "workflow.csv"
        self.uuid = None

    def send(self, seq, kind, **extra):
        from recorder import record

        args = {"seq": str(seq), "kind": kind, "run": "r", "event": f"e{seq}"}
        if self.uuid:
            args["journal"] = self.uuid
        return record(self.checkout, args | extra)

    def start(self):
        self.uuid = self.send(1, "run-start").journal

    def cli(self, *args, root=None, ok=False):
        result = subprocess.run(
            [sys.executable, "-B", "scripts/workflow/recorder.py", *args],
            cwd=root or self.work,
            env={k: v for k, v in os.environ.items() if k != "AREA_WORKFLOW_HOME"},
            text=True,
            capture_output=True,
            check=False,
        )
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr)
        self.assertNotIn(str(self.base), result.stderr)
        self.assertNotIn("sensitive", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr

    def test_resume_existing_v1_without_monitor(self):
        # Synthetic journal emitted by the former AREA-Workflow recorder.
        original = (
            b"schema,journal,run,seq,event,utc,kind,ref,phase,step,status,task,label,ordinal,total,"
            b"done,invocation,role,area,model,skill,skill_state,suite,attempt,passed,failed,decision\n"
            b"1,32d32523-7320-49cb-a3fb-b78724b173dc,active,1,e1,2026-12-18T07:41:12.064387Z,"
            b"run-start,feat/task,,,,,,,,,,,,,,,,,,,\n"
            b"1,32d32523-7320-49cb-a3fb-b78724b173dc,active,2,e2,2026-12-18T07:41:12.676171Z,"
            b'phase,feat/task,spec,spec-draft,running,,"Prova, dati",,,,,,,,,,,,,,\n'
        )
        self.path.parent.mkdir()
        self.path.write_bytes(original)
        uid = "32d32523-7320-49cb-a3fb-b78724b173dc"
        self.assertEqual(
            self.cli("last", ok=True),
            {"journal": uid, "run": "active", "seq": 2, "kind": "phase"},
        )
        self.assertEqual(self.path.read_bytes(), original)
        self.assertFalse(self.path.with_suffix(".lock").exists())
        args = (
            "record",
            "--journal",
            uid,
            "--run",
            "active",
            "--seq",
            "3",
            "--event",
            "e3",
            "--kind",
            "wait",
            "--decision",
            "other",
            "--label",
            "Confermi la modifica?",
        )
        receipt = self.cli(*args, ok=True)
        self.assertEqual(receipt, {"journal": uid, "run": "active", "seq": 3})
        updated = self.path.read_bytes()
        self.assertTrue(updated.startswith(original))
        self.assertEqual(self.cli(*args, ok=True), receipt)
        self.assertEqual(self.path.read_bytes(), updated)
        self.assertEqual(self.cli("last", ok=True), receipt | {"kind": "wait"})
        self.assertEqual(git(self.work, "status", "--porcelain"), "")

    def test_refuse_launcher_from_another_checkout(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(W / "recorder.py"),
                "record",
                "--seq",
                "1",
                "--event",
                "x",
                "--run",
                "r",
                "--kind",
                "run-start",
            ],
            cwd=self.work,
            capture_output=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.path.exists())

    def test_check_validates_each_operational_path_without_writing(self):
        self.assertEqual(self.cli("check", ok=True), {"ignored": True})
        self.assertFalse(self.path.parent.exists())
        self.cli("check", root=self.root)
        for pattern in (
            "workflow.csv",
            "workflow.lock",
            "workflow-*.tmp",
            "workflow-*.csv",
        ):
            with self.subTest(pattern=pattern):
                (self.work / ".gitignore").write_text(
                    f"/.workflow/*\n!/.workflow/{pattern}\n", encoding="utf-8"
                )
                self.assertIn(pattern.split("*")[-1], self.cli("check"))
                self.assertFalse(self.path.parent.exists())

    def test_check_refuses_tracked_journal_even_if_pattern_ignores_it(self):
        self.path.parent.mkdir()
        self.path.write_bytes(b"sensitive")
        git(self.work, "add", "-f", ".workflow/workflow.csv")
        self.assertIn("workflow.csv", self.cli("check"))
        self.assertEqual(self.path.read_bytes(), b"sensitive")

    def test_spec_topics_use_safe_labels_and_preserve_original_receipt(self):
        from journal import read_events

        self.start()
        args = {"phase": "spec", "step": "spec-draft", "label": "Regole ArchiMate 3.2"}
        receipt = self.send(2, "phase", **args, status="running")
        self.assertEqual(self.send(2, "phase", **args, status="running"), receipt)
        self.send(3, "retry", **args)
        for override in (
            {"label": "C:/private"},
            {"label": "a@b.com"},
            {"label": "x" * 101},
            {"step": "spec-approval"},
        ):
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.send(4, "phase", **(args | override), status="running")
        self.assertEqual(
            [row["label"] for row in read_events(self.path)],
            ["", args["label"], args["label"]],
        )

    def test_wait_question_is_safe_optional_and_cannot_overwrite_a_decision(self):
        self.start()
        question = "Confermi l’uso delle API 3.2 e 4.0?"
        for label in (
            "C:/private?",
            "a@b.com?",
            "x" * 161,
            "test\nno?",
            "<b>?",
            "=SUM(1)?",
        ):
            with self.subTest(label=label), self.assertRaises(ValueError):
                self.send(2, "wait", decision="other", label=label)
        with self.assertRaises(ValueError):
            self.send(2, "question", label=question)
        self.send(2, "wait", decision="other", label=question)
        with self.assertRaises(ValueError):
            self.send(3, "question", label=question)
        self.send(3, "resume", status="running")
        self.send(4, "wait", decision="other")
        self.send(5, "question", label=question)
        with self.assertRaises(ValueError):
            self.send(6, "question", label=question)
        self.send(6, "resume", status="running")

    def test_first_start_retry_and_uuid(self):
        args = [
            "record",
            "--run",
            "r",
            "--seq",
            "1",
            "--kind",
            "run-start",
            "--event",
            "e1",
        ]
        self.cli(*args, root=self.root)
        self.cli(*args, "--ref", "sensitive")
        self.cli(*args, "--schema", "1")
        self.cli(*args, "--done", "1")
        self.assertFalse(self.path.exists())
        receipt = self.cli(*args, ok=True)
        self.assertEqual(receipt, {"run": "r", "seq": 1, "journal": receipt["journal"]})
        self.assertEqual(receipt, self.cli(*args, ok=True))
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            self.send(2, "cancel")
        self.uuid = receipt["journal"]
        with self.assertRaises(ValueError):
            self.send(3, "cancel")
        with self.assertRaises(ValueError):
            self.send(1, "run-start", total="1")
        with self.assertRaises(ValueError):
            self.send(1, "run-start", run="b", event="b1")
        self.assertEqual(self.path.read_bytes(), before)
        self.send(2, "cancel")
        with self.assertRaises(ValueError):
            self.send(3, "abandon")
        with self.assertRaises(ValueError):
            self.send(1, "run-start", event="again")
        self.path.unlink()
        with self.assertRaises(ValueError):
            self.send(1, "run-start")
        self.assertFalse(self.path.exists())
        self.start_new_identity(receipt["journal"])

    def start_new_identity(self, old):
        self.uuid = None
        self.start()
        self.assertNotEqual(old, self.uuid)
        before = self.path.read_bytes()
        for kind in ("cancel", "abandon"):
            with self.assertRaises(ValueError):
                self.send(2, kind, journal=old)
        self.assertEqual(self.path.read_bytes(), before)

    def test_branch_abandonment(self):
        from discovery import linked_checkout
        from journal import read_events

        self.start()
        git(self.work, "switch", "-c", "another")
        with self.assertRaises(ValueError):
            self.send(2, "cancel")
        self.checkout = linked_checkout(self.work)
        with self.assertRaises(ValueError):
            self.send(2, "cancel")
        with self.assertRaises(ValueError):
            self.send(1, "run-start", run="b", event="b1")
        self.send(2, "abandon")
        self.send(1, "run-start", run="b", event="b1")
        self.assertEqual(
            [r["ref"] for r in read_events(self.path)],
            ["feat/task", "feat/task", "another"],
        )
        self.assertEqual(git(self.work, "status", "--porcelain"), "")

    def test_race_and_failed_replace(self):
        from journal import Locked, lock, read_events

        self.start()
        before = self.path.read_bytes()
        with lock(self.path, write=True):
            with self.assertRaises(Locked):
                read_events(self.path)
            with self.assertRaises(Locked):
                self.send(2, "cancel")
        with (
            patch("os.replace", side_effect=OSError("interrupted")),
            self.assertRaises(OSError),
        ):
            self.send(2, "cancel")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(len(list(self.path.parent.iterdir())), 2)
        with ThreadPoolExecutor(2) as pool:
            writes = [
                pool.submit(self.send, 2, k, event=k) for k in ("cancel", "abandon")
            ]
        self.assertEqual(sum(f.exception() is None for f in writes), 1)
        self.assertEqual(len(read_events(self.path)), 2)

    def test_record_rechecks_branch_after_replay(self):
        from journal import load_locked

        self.start()
        before = self.path.read_bytes()

        def switch_after_read(path):
            result = load_locked(path)
            git(self.work, "switch", "-c", "during-read")
            return result

        with (
            patch("recorder.load_locked", side_effect=switch_after_read),
            self.assertRaises(ValueError),
        ):
            self.send(2, "cancel")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(git(self.work, "status", "--porcelain"), "")

    def test_archive_rechecks_ignore_after_replay(self):
        from journal import load_locked
        from recorder import archive

        self.start()
        before = self.path.read_bytes()

        def change_ignore(path):
            result = load_locked(path)
            (self.work / ".gitignore").write_bytes(b"")
            return result

        with (
            patch("recorder.load_locked", side_effect=change_ignore),
            self.assertRaises(ValueError),
        ):
            archive(self.checkout, self.uuid, True)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob("*.csv")), [self.path])

    def test_namespaced_skills_only(self):
        from journal import read_events

        self.start()
        name = "superpowers:test-driven-development"
        with self.assertRaises(ValueError):
            self.send(2, "agent-start", invocation="i", role=name, area="other")
        self.send(2, "agent-start", invocation="i", role="reviewer", area="other")
        for invalid in (
            "https://example.invalid",
            "a::b",
            ":b",
            "a:",
            "a:b:c",
            "x" * 65 + ":b",
            "a:" + "b" * 65,
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.send(
                    3, "skill", invocation="i", skill=invalid, skill_state="reported"
                )
        self.send(3, "skill", invocation="i", skill=name, skill_state="reported")
        self.assertEqual(read_events(self.path)[-1]["skill"], name)

    def test_cli_rejects_duplicate_identity(self):
        self.start()
        before = self.path.read_bytes()
        args = [
            "--journal",
            self.uuid,
            "--run",
            "r",
            "--seq",
            "2",
            "--event",
            "e2",
            "--kind",
            "cancel",
        ]
        for flag in args[::2]:
            with self.subTest(flag=flag):
                self.cli("record", flag, "sensitive", *args)
                self.assertEqual(self.path.read_bytes(), before)
        self.cli(
            "archive", "--journal", "sensitive", "--journal", self.uuid, "--confirm"
        )
        self.assertEqual(self.path.read_bytes(), before)

    def test_ignore_required(self):
        ignore = self.work / ".gitignore"
        original = ignore.read_bytes()
        ignore.write_bytes(b"")
        with self.assertRaises(ValueError):
            self.start()
        self.assertFalse(self.path.exists())
        ignore.write_bytes(original)
        self.start()
        git(self.work, "add", "-f", ".workflow/workflow.csv")
        with self.assertRaises(ValueError):
            self.send(2, "cancel")

    def test_invalid_entries(self):
        from journal import read_events

        self.start()
        before = self.path.read_bytes()
        task = {"ordinal": "1", "total": "1", "task": "t", "label": "Demo"}
        for key, value in [
            ("label", "@sum"),
            ("label", " =cmd"),
            ("label", "+x"),
            ("label", "-x"),
            ("label", "a\nb"),
            ("label", "C:/sensitive"),
            ("label", "https://example.invalid"),
            ("label", "x" * 200),
            ("total", "0"),
            ("ordinal", "2"),
            ("task", "a\tb"),
            ("status", "failed"),
            ("event", ""),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.send(2, "task-start", **(task | {key: value}))
        for kind, flags in [
            ("wait", {"decision": "none"}),
            ("resume", {"status": "running"}),
            ("skill", {"invocation": "i", "skill": "s", "skill_state": "reported"}),
            ("task-complete", {"task": "t"}),
            ("phase", {"phase": "quality", "step": "e2e", "status": "complete"}),
            ("lane", {"task": "t", "area": "frontend", "status": "running"}),
        ]:
            with self.assertRaises(ValueError):
                self.send(2, kind, **flags)
        self.assertEqual(self.path.read_bytes(), before)
        for bad in (
            before.replace(b"\n1,", b"\n2,"),
            before.replace(b"run-start", b"unknown"),
            before + b"\n",
            before + b"\xff",
        ):
            self.path.write_bytes(bad)
            with self.assertRaises(ValueError):
                read_events(self.path)
            with self.assertRaises(ValueError):
                self.send(2, "cancel")
            self.assertEqual(self.path.read_bytes(), bad)

    def test_task_retry_and_late_evidence(self):
        from journal import read_events

        self.start()
        self.send(
            2, "task-start", ordinal="1", total="1", task="t", label="Unità, test"
        )
        self.send(3, "lane", task="t", area="mcp", status="skipped")
        self.send(
            4,
            "agent-start",
            invocation="i",
            task="t",
            role="frontend-dev",
            area="frontend",
            model="gpt-6.1-sol",
        )
        self.send(5, "agent-stop", invocation="i", status="complete")
        self.send(
            6,
            "skill",
            invocation="i",
            skill="interface-design",
            skill_state="unavailable",
        )
        tests = {
            "invocation": "i",
            "suite": "vitest",
            "attempt": "1",
            "passed": "24",
            "failed": "0",
        }
        with self.assertRaises(ValueError):
            self.send(7, "tests", **(tests | {"failed": "-1"}))
        self.send(7, "tests", **tests)
        with self.assertRaises(ValueError):
            self.send(8, "tests", **tests)
        self.send(8, "task-complete", task="t")
        with self.assertRaises(ValueError):
            self.send(9, "task-complete", task="t")
        self.send(9, "retry", phase="development", step="frontend", task="t")
        self.send(10, "phase", phase="development", step="frontend", status="running")
        self.send(11, "task-complete", task="t")
        self.send(12, "wait", decision="appearance")
        self.send(13, "resume", status="running")
        self.send(14, "pr-opened")
        self.assertEqual(self.send(8, "task-complete", task="t").seq, 8)
        rows = read_events(self.path)
        self.assertEqual(
            [r["done"] for r in rows],
            [""] + ["0"] * 6 + ["1", "0", "0", "1", "1", "1", "1"],
        )

    def test_exact_limit_archive(self):
        from journal import Oversized, read_events

        self.start()
        limit = 5 * 1024 * 1024
        # Construct a valid journal just under the limit using long unique aliases.
        with self.path.open(encoding="utf-8", newline="") as src:
            first = next(csv.DictReader(src))
        seq = 1
        with self.path.open("ab") as out:
            while True:
                seq += 1
                token = f"{seq:064d}"
                row = first | {
                    "kind": "agent-start",
                    "seq": str(seq),
                    "event": token,
                    "invocation": token,
                    "area": "frontend",
                    "role": "a" * 64,
                    "model": "b" * 64,
                }
                line = (",".join(row.values()) + "\n").encode()
                if out.tell() + len(line) + 1000 > limit:
                    break
                out.write(line)
            # Keep the last four invocations short enough to vary their lengths.
            cancel = first | {"kind": "cancel", "seq": str(seq + 4), "event": "x"}
            remaining = (
                limit - out.tell() - len((",".join(cancel.values()) + "\n").encode())
            )
            for count in range(4, 0, -1):
                alias = f"i{seq}"
                row = first | {
                    "kind": "agent-start",
                    "seq": str(seq),
                    "event": alias,
                    "invocation": alias,
                    "area": "frontend",
                    "role": "a",
                    "model": "b",
                }
                padding = remaining // count - len(
                    (",".join(row.values()) + "\n").encode()
                )
                for key in ("role", "model", "invocation", "event"):
                    extra = min(64 - len(row[key]), padding)
                    row[key] += "x" * extra
                    padding -= extra
                self.assertEqual(padding, 0)
                data = (",".join(row.values()) + "\n").encode()
                out.write(data)
                remaining -= len(data)
                seq += 1
        before = self.path.read_bytes()
        with self.assertRaises(Oversized):
            self.send(seq, "cancel", event="xx")
        self.assertEqual(self.path.read_bytes(), before)
        self.send(seq, "cancel", event="x")
        self.assertEqual(self.path.stat().st_size, limit)
        before = self.path.read_bytes()
        self.cli(
            "record",
            "--journal",
            self.uuid,
            "--run",
            "b",
            "--seq",
            "1",
            "--kind",
            "run-start",
            "--event",
            "new",
        )
        self.assertEqual(self.path.read_bytes(), before)
        self.path.write_bytes(before + b"x")
        with self.assertRaises(Oversized):
            read_events(self.path)
        self.path.write_bytes(before)
        self.cli("archive", "--journal", self.uuid)
        self.cli("archive", "--journal", self.uuid, "--confirm", ok=True)
        self.assertFalse(self.path.exists())
        archived = next(self.path.parent.glob("*.csv"))
        self.assertEqual(archived.read_bytes(), before)
        for kind in ("cancel", "abandon"):
            with self.assertRaises(ValueError):
                self.send(2, kind)
        self.path.write_bytes(before)
        self.cli("archive", "--journal", self.uuid, "--confirm")
        self.assertEqual(archived.read_bytes(), before)
        self.assertEqual(self.path.read_bytes(), before)
        self.path.unlink()
        self.start_new_identity(self.uuid)
        self.assertEqual(git(self.work, "status", "--porcelain"), "")
