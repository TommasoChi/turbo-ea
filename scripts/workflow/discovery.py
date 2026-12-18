"""Validate the current linked Git worktree before accessing its journal."""

import os
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Checkout:
    root: Path
    admin: Path
    marker: tuple[int, int, int]
    run_ref: str


def safe_path(path: Path) -> Path:
    """Check each component before traversing it, including Windows junctions."""
    if (
        not path.is_absolute()
        or str(path).startswith(("//", "\\\\"))
        or ".." in path.parts
    ):
        raise ValueError("local absolute path required")
    if os.name == "nt":
        import ctypes

        if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 4:
            raise ValueError("network drive")
    for p in (*reversed(path.parents), path):
        try:
            s = p.lstat()
        except FileNotFoundError:
            break
        if (
            stat.S_ISLNK(s.st_mode)
            or getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError("redirected path")
    return path


def _git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return (
        subprocess.check_output(
            ["git", "--no-optional-locks", *args],
            cwd=root,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            env=env,
        )
        .decode("utf-8")
        .rstrip("\r\n")
    )


def _identity(root):
    safe_path(root)
    if not safe_path(root / ".git").is_file():
        raise ValueError("linked checkout required")
    info = _git(
        root,
        "rev-parse",
        "--path-format=absolute",
        "--git-common-dir",
        "--git-dir",
        "--show-toplevel",
    ).splitlines()
    common, admin, top = map(Path, info)
    if top != root or admin.parent != common / "worktrees" or common.name != ".git":
        raise ValueError("wrong checkout")
    backlink = safe_path(admin / "gitdir").read_text(encoding="utf-8").rstrip("\r\n")
    if Path(os.path.abspath(admin / backlink)) != root / ".git":
        raise ValueError("invalid registration")
    return common.parent, admin


def _entries(primary):
    raw = _git(primary, "worktree", "list", "--porcelain", "-z")
    for record in raw.split("\0\0"):
        if not record:
            continue
        entry = dict(item.partition(" ")[::2] for item in record.split("\0"))
        if "bare" in entry or "prunable" in entry or "HEAD" not in entry:
            continue
        root = Path(entry["worktree"])
        if root != primary:
            yield root, entry


def linked_checkout(cwd: Path) -> Checkout:
    primary, admin = _identity(cwd)
    safe_path(primary)
    for root, entry in _entries(primary):
        if root == cwd:
            info = (root / ".git").stat()
            birth = getattr(info, "st_birthtime_ns", None) or info.st_ctime_ns
            marker = (info.st_dev, info.st_ino, birth)
            if "detached" in entry:
                ref = "detached:" + entry["HEAD"]
            else:
                ref = entry.get("branch", "").removeprefix("refs/heads/")
                if not ref:
                    raise ValueError("missing branch")
            return Checkout(root, admin, marker, ref)
    raise ValueError("registered linked checkout required")


def journal_path(checkout: Checkout) -> Path:
    if linked_checkout(checkout.root) != checkout:
        raise ValueError("checkout changed")
    return safe_path(checkout.root / ".workflow" / "workflow.csv")
