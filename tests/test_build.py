import io
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build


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


class PrivateFileTest(unittest.TestCase):
    def test_a_file_that_is_not_in_git_stays_out(self):
        private = build.SKILL_DIR / "data" / "zz-test-only.local.csv"
        private.write_text("x", encoding="utf-8")
        self.addCleanup(private.unlink)
        with redirect_stderr(io.StringIO()) as err:
            files = build.skill_files()
        self.assertNotIn(private, files)
        self.assertIn(build.SKILL_DIR / "SKILL.md", files)
        self.assertIn("zz-test-only", err.getvalue())


if __name__ == "__main__":
    unittest.main()
