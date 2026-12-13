"""Regression cases for the rendered multilingual manual."""

import tempfile
import unittest
from pathlib import Path

from check_doc_links import check_site


class ManualLinks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write("index.html", '<a href="it/guide/">Italiano</a>')
        self.write("guide/index.html", '<h2 id="report">Report</h2>')
        self.write(
            "it/guide/index.html", '<div id="_2"><h2 id="report">Rapporto</h2></div>'
        )

    def write(self, name, html):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")

    def check(self):
        return list(check_site(self.root, "https://manual.example/"))

    def test_old_local_alias_stable_anchor_and_relative_links(self):
        self.write(
            "it/index.html",
            """
            <a href="guide/#_2">Old</a>
            <a href="/it/guide/?mode=print#report">Stable</a>
            <a href="https://manual.example/it/guide/index.html#report">Absolute</a>
            <a href="https://elsewhere.example/missing#other">External</a>
            <a href="mailto:guide@example.org">Mail</a>
            <a href="#caf%C3%A9">Unicode</a><a name="café"></a>
            <a href="../api/openapi.json">Download</a>
        """,
        )
        self.write("api/openapi.json", "{}")
        self.assertEqual(self.check(), [])

    def test_english_anchor_cannot_mask_a_missing_translation(self):
        self.write("it/guide/index.html", '<h2 id="rapporto">Rapporto</h2>')
        self.write("it/index.html", '<a href="guide/#report">Rapporto</a>')
        (error,) = self.check()
        self.assertIn("it/index.html", error)
        self.assertIn("#report", error)

    def test_missing_page_and_local_fragment(self):
        self.write(
            "it/guide/index.html",
            '<a href="../missing/">Lost</a><a href="#lost">Lost</a>',
        )
        errors = self.check()
        self.assertEqual(len(errors), 2)
        self.assertIn("missing/", " ".join(errors))
        self.assertIn("#lost", " ".join(errors))

    def test_duplicate_anchor_in_article(self):
        self.write(
            "it/guide/index.html",
            '<article><a id="report"></a><h2 id="report">Report</h2></article>',
        )
        (error,) = self.check()
        self.assertIn("report", error)
        self.assertIn("duplicate", error)

    def test_empty_site_fails(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertTrue(list(check_site(Path(empty), "https://manual.example/")))


if __name__ == "__main__":
    unittest.main()
