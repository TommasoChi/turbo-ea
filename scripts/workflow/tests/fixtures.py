"""Temporary local Git fixtures shared across recorder tests."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

W = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(W))


def git(root, *args):
    return subprocess.check_output(
        [
            "git",
            "-c",
            "core.hooksPath=" + os.devnull,
            "-c",
            "commit.gpgsign=false",
            "-c",
            "user.name=Monitor Test",
            "-c",
            "user.email=test@example.invalid",
            *args,
        ],
        cwd=root,
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        encoding="utf-8",
        stderr=subprocess.PIPE,
    ).strip()


def clone(base, name="codex"):
    root = base / name
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / ".gitignore").write_text(
        "/.workflow/*\n!/.workflow/README.md\n!/.workflow/spec-to-pr.png\n",
        encoding="utf-8",
    )
    target = root / "scripts/workflow"
    target.mkdir(parents=True)
    for script in W.glob("*.py"):
        shutil.copyfile(script, target / script.name)
    git(root, "add", ".gitignore", "scripts")
    git(root, "commit", "-qm", "base")
    return root


def linked(root, name="feat/task"):
    path = root.parent / (root.name + " with spaces")
    git(root, "worktree", "add", "-qb", name, str(path))
    return path


class Repo(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = clone(self.base)
        self.work = linked(self.root)
