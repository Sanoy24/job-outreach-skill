import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import validate


class ValidateTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(validate, "errors", [])
        self.errors = patcher.start()
        self.addCleanup(patcher.stop)

    def test_this_repository_is_valid(self):
        for check in (validate.check_skill, validate.check_commands, validate.check_templates, validate.check_versions):
            check()
        self.assertEqual(self.errors, [])

    def test_frontmatter(self):
        self.assertEqual(validate.parse_frontmatter("---\nname: x\ndescription: a: b\n---\nbody", "f"),
                         {"name": "x", "description": "a: b"})
        self.assertEqual(validate.parse_frontmatter("no frontmatter", "f"), {})
        self.assertEqual(self.errors, ["f: missing YAML frontmatter"])

    def test_table_columns(self):
        text = "## Targets\n\n| Column | Use |\n|---|---|\n| Company | x |\n| Role | y |\n\n## Log\n\n| Column |\n| Date |\n"
        self.assertEqual(validate.table_columns(text, "Targets"), ["Company", "Role"])
        self.assertEqual(validate.table_columns(text, "Log"), ["Date"])


if __name__ == "__main__":
    unittest.main()
