"""Refresh the dashboard's offline GeoNames data from a stable, same-major wheel."""

import gzip
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / "scripts/geonamescache.version"
TARGET = ROOT / "backend/app/services/data/gazetteer.tsv.gz"


def generate(directory: Path, output: Path) -> None:
    subprocess.run(
        ["node", ROOT / "frontend/scripts/gen-gazetteer.mjs", directory, output],
        check=True,
    )


def refresh(wheel: Path, target: Path, pin: Path) -> None:
    match = re.fullmatch(r"geonamescache-(\d+\.\d+\.\d+)-.+\.whl", wheel.name)
    if not match:
        raise ValueError(f"Unexpected GeoNames wheel: {wheel.name}")
    version = match[1]
    if version == pin.read_text(encoding="ascii").strip():
        print(f"GeoNames is current (geonamescache {version})")
        return

    # Read just the two data files, without installing or importing the wheel.
    with ZipFile(wheel) as archive:
        for name in ("cities15000.json", "countries.json"):
            (wheel.parent / name).write_bytes(
                archive.read(f"geonamescache/data/{name}")
            )

    candidate = wheel.parent / "candidate.tsv.gz"
    generate(wheel.parent, candidate)
    old = gzip.decompress(target.read_bytes())
    candidate_bytes = candidate.read_bytes()
    new = gzip.decompress(candidate_bytes)
    if old == new:
        print(f"GeoNames data unchanged in geonamescache {version}")
        return

    # A truncated export can still be valid JSON. Check cities and countries separately.
    for prefix, label in ((b"P\t", "cities"), (b"C\t", "countries")):
        before = sum(row.startswith(prefix) for row in old.splitlines())
        after = sum(row.startswith(prefix) for row in new.splitlines())
        if not after or after < before * 0.9:
            raise ValueError(
                f"Review GeoNames {label} before updating: {before} -> {after}"
            )

    target.write_bytes(candidate_bytes)
    pin.write_text(version + "\n", encoding="ascii")


def main() -> None:
    current = PIN.read_text(encoding="ascii").strip()
    next_major = int(current.split(".")[0]) + 1
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "download",
                "--no-deps",
                "--only-binary=:all:",
                "--dest",
                tmp,
                f"geonamescache>={current},<{next_major}",
            ],
            check=True,
        )
        (wheel,) = Path(tmp).glob("*.whl")
        refresh(wheel, TARGET, PIN)


if __name__ == "__main__":
    main()
