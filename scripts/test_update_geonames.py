"""Offline checks for the monthly GeoNames refresh."""

import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import update_geonames as geo


class GeoNamesUpdate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pin = self.root / "geonamescache.version"
        self.pin.write_text("3.0.2\n", encoding="ascii")
        self.target = self.root / "gazetteer.tsv.gz"
        self.data = b"C\tDE\n" * 240 + b"P\t123\n" * 32000
        self.target.write_bytes(gzip.compress(self.data, mtime=1))

    def refresh(self, data, version="3.0.3"):
        wheel = self.root / f"geonamescache-{version}-py3-none-any.whl"
        with ZipFile(wheel, "w") as archive:
            for name in ("countries.json", "cities15000.json"):
                archive.writestr(f"geonamescache/data/{name}", "{}")

        def generate(directory, output):
            self.assertTrue((directory / "cities15000.json").is_file())
            self.assertTrue((directory / "countries.json").is_file())
            output.write_bytes(gzip.compress(data, mtime=2))

        with patch.object(geo, "generate", side_effect=generate) as run:
            geo.refresh(wheel, self.target, self.pin)
        return run

    def test_same_version_skips_generation(self):
        self.refresh(b"", "3.0.2").assert_not_called()

    def test_same_contents_keep_existing_archive_and_pin(self):
        original = self.target.read_bytes()
        self.refresh(self.data)
        self.assertEqual(self.target.read_bytes(), original)
        self.assertEqual(self.pin.read_text().strip(), "3.0.2")

    def test_new_data_updates_both_files(self):
        data = self.data + b"P\t456\n"
        self.refresh(data)
        self.assertEqual(gzip.decompress(self.target.read_bytes()), data)
        self.assertEqual(self.pin.read_text().strip(), "3.0.3")

    def test_partial_data_cannot_replace_the_gazetteer(self):
        with self.assertRaises(ValueError):
            self.refresh(b"C\tDE\nP\t123\n")
        self.assertEqual(gzip.decompress(self.target.read_bytes()), self.data)
        self.assertEqual(self.pin.read_text().strip(), "3.0.2")
