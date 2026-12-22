import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import release_notes  # noqa: E402

SAMPLE = """# Changelog

## [Unreleased]

## [2.1.0] - 2026-12-22

### Added
- Thing one.

## [2.0.0] - 2026-12-21

### Changed
- Thing two.
"""


class SectionTest(unittest.TestCase):
    def test_extracts_one_version(self):
        self.assertEqual(release_notes.section(SAMPLE, "2.1.0"), "### Added\n- Thing one.")
        self.assertEqual(release_notes.section(SAMPLE, "2.0.0"), "### Changed\n- Thing two.")

    def test_missing_or_empty(self):
        self.assertIsNone(release_notes.section(SAMPLE, "9.9.9"))
        self.assertIsNone(release_notes.section(SAMPLE, "Unreleased"))

    def test_every_released_version_has_notes(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        import re
        versions = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", text, re.MULTILINE)
        self.assertTrue(versions)
        for v in versions:
            self.assertIsNotNone(release_notes.section(text, v), v)

    def test_cli(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(release_notes.main(["v9.9.9"]), 1)
        self.assertIn("no entry", err.getvalue())


if __name__ == "__main__":
    unittest.main()
