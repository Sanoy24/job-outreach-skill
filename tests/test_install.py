import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import install  # noqa: E402


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name, "home")
        self.home.mkdir()
        # Detection must not depend on what is installed on the test machine.
        patcher = mock.patch.object(install.shutil, "which", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = install.main(list(argv), home=self.home)
        return code, out.getvalue(), err.getvalue()

    def test_installs_user_wide(self):
        code, out, _ = self.run_main("--agent", "codex,claude")
        self.assertEqual(code, 0)
        for rel in [".agents/skills/job-outreach", ".claude/skills/job-outreach"]:
            dest = self.home / rel
            self.assertTrue((dest / "SKILL.md").is_file(), rel)
            self.assertTrue((dest / "workflows" / "find.md").is_file(), rel)
            self.assertTrue((dest / "scripts" / "fetch_boards.py").is_file(), rel)
        self.assertEqual(out.count("installed:"), 2)

    def test_shared_folder_written_once(self):
        code, out, _ = self.run_main("--agent", "codex", "--agent", "agents")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("installed:"), 1)
        self.assertIn("OpenAI Codex, Shared", out)

    def test_all_excludes_alias_and_uses_project_dirs(self):
        project = Path(self.tmp.name, "repo")
        code, _, _ = self.run_main("--agent", "all", "--project", str(project))
        self.assertEqual(code, 0)
        for rel in [".claude/skills", ".agents/skills", ".gemini/skills", ".github/skills",
                    ".cursor/skills", ".opencode/skills"]:
            self.assertTrue((project / rel / "job-outreach" / "SKILL.md").is_file(), rel)
        self.assertFalse((self.home / ".claude").exists())

    def test_update_replaces_own_install(self):
        self.run_main("--agent", "gemini")
        stale = self.home / ".gemini/skills/job-outreach/stale.txt"
        stale.write_text("old", encoding="utf-8")
        code, out, _ = self.run_main("--agent", "gemini")
        self.assertEqual(code, 0)
        self.assertIn("updated:", out)
        self.assertFalse(stale.exists())

    def test_refuses_foreign_folder(self):
        foreign = self.home / ".cursor/skills/job-outreach"
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_text("---\nname: something-else\n---\n", encoding="utf-8")
        code, _, err = self.run_main("--agent", "cursor")
        self.assertEqual(code, 1)
        self.assertIn("not touching it", err)
        self.assertIn("something-else", (foreign / "SKILL.md").read_text(encoding="utf-8"))

    def test_unmanaged_copy_needs_force_and_is_backed_up(self):
        mine = self.home / ".claude/skills/job-outreach"
        mine.mkdir(parents=True)
        (mine / "SKILL.md").write_text("---\nname: job-outreach\n---\nmy custom rules\n", encoding="utf-8")
        code, _, err = self.run_main("--agent", "claude")
        self.assertEqual(code, 1)
        self.assertIn("--force", err)
        self.assertIn("my custom rules", (mine / "SKILL.md").read_text(encoding="utf-8"))

        code, out, _ = self.run_main("--agent", "claude", "--force")
        self.assertEqual(code, 0)
        self.assertIn("replaced (backup:", out)
        backups = list(mine.parent.glob("job-outreach.backup-*"))
        self.assertEqual(len(backups), 1)
        self.assertIn("my custom rules", (backups[0] / "SKILL.md").read_text(encoding="utf-8"))
        self.assertTrue((mine / install.MARKER).is_file())
        self.assertIn("updated:", self.run_main("--agent", "claude")[1])  # now managed, no --force needed

    def test_uninstall(self):
        self.run_main("--agent", "opencode")
        dest = self.home / ".config/opencode/skills/job-outreach"
        self.assertTrue(dest.exists())
        code, out, _ = self.run_main("--agent", "opencode", "--uninstall")
        self.assertEqual(code, 0)
        self.assertFalse(dest.exists())
        self.assertIn("not installed", self.run_main("--agent", "opencode", "--uninstall")[1])

    def test_dry_run_writes_nothing(self):
        code, out, _ = self.run_main("--agent", "copilot", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("[dry run] installed:", out)
        self.assertFalse((self.home / ".copilot").exists())

    def test_auto_detects_from_home_markers(self):
        (self.home / ".gemini").mkdir()
        (self.home / ".codex").mkdir()
        code, out, _ = self.run_main("--agent", "auto")
        self.assertEqual(code, 0)
        self.assertTrue((self.home / ".gemini/skills/job-outreach").is_dir())
        self.assertTrue((self.home / ".agents/skills/job-outreach").is_dir())
        self.assertFalse((self.home / ".claude").exists())

    def test_errors(self):
        self.assertEqual(self.run_main("--agent", "vim")[0], 2)
        self.assertEqual(self.run_main("--agent", "auto")[0], 2)  # nothing detected
        code, out, _ = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("Supported agents", out)


if __name__ == "__main__":
    unittest.main()
