import io
import json
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build  # noqa: E402

PROFILE = """# Profile

Total professional experience in years: 3

## Tracker

Where your tracker lives: Google Sheet https://example.com/sheet (tabs Targets and Log)
"""


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = build.main([*argv, "--out", str(self.out)])
        return code, out.getvalue().strip(), err.getvalue()

    def test_default_zip_has_skill_folder_and_no_profile(self):
        code, path, _ = self.run_main()
        self.assertEqual(code, 0)
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
        self.assertIn("job-outreach/SKILL.md", names)
        self.assertTrue(all(n.startswith("job-outreach/") for n in names))
        self.assertFalse(any(n.endswith("profile.md") for n in names))

    def test_personal_plugin_zip(self):
        profile = self.out / "profile.md"
        profile.write_bytes(PROFILE.encode("utf-8"))
        code, path, err = self.run_main("--profile", str(profile))
        self.assertEqual(code, 0)
        self.assertIn("own account only", err)
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            plugin = json.loads(zf.read(".claude-plugin/plugin.json"))
            skill = zf.read("skills/job-outreach/SKILL.md").decode("utf-8")
            bundled = zf.read("skills/job-outreach/profile.md").decode("utf-8")
        self.assertIn(".claude-plugin/plugin.json", names)
        self.assertIn("skills/job-outreach/profile.md", names)
        self.assertIn("commands/find.md", names)
        self.assertEqual(plugin["name"], "job-outreach")
        self.assertIn("## Setup (personal build)", skill)
        self.assertNotIn("## Setup (first session only)", skill)
        self.assertIn("Google Sheet https://example.com/sheet (tabs Targets and Log)", skill)
        self.assertIn("## Workflows", skill)  # the rest of the skill is untouched
        self.assertEqual(bundled, PROFILE)

    def test_tracker_flag_overrides_profile(self):
        profile = self.out / "profile.md"
        profile.write_text(PROFILE, encoding="utf-8")
        code, path, _ = self.run_main("--profile", str(profile), "--tracker", "Notion database X")
        self.assertEqual(code, 0)
        with zipfile.ZipFile(path) as zf:
            skill = zf.read("skills/job-outreach/SKILL.md").decode("utf-8")
        self.assertIn("- Tracker: Notion database X", skill)

    def test_missing_tracker(self):
        profile = self.out / "profile.md"
        profile.write_text("# Profile\n", encoding="utf-8")
        code, _, err = self.run_main("--profile", str(profile))
        self.assertEqual(code, 2)
        self.assertIn("--tracker", err)


if __name__ == "__main__":
    unittest.main()
