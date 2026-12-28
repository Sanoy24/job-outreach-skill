import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "skills" / "job-outreach"
sys.path.insert(0, str(SKILL / "scripts"))
import tracker

OLD_LOG = (
    "Date,What happened,Lessons / decisions,Next\n"
    "2026-12-01,Found two,,Old item that is superseded\n"
    '2026-12-20,Sent one,,"Follow up with Acme on 2026-12-27; Draft the note for Ada at Globex. Update the CV, e.g. Python."\n'
)
TARGETS = "Company,Role,Status\nAcme,Backend Engineer,Sent\nGlobex,Developer,Ready\n"


class ActionsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.table = self.folder / "actions.csv"

    def old_tracker(self):
        (self.folder / "log.csv").write_text(OLD_LOG, encoding="utf-8")
        (self.folder / "targets.csv").write_text(TARGETS, encoding="utf-8")

    def run_main(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tracker.main(["--tracker", str(self.folder), *extra])
        return code, out.getvalue() + err.getvalue()

    def test_new_tracker_has_the_table(self):
        template = SKILL / "templates" / "actions.csv"
        self.assertEqual(template.read_text(encoding="utf-8").strip().split(","), tracker.ACTION_COLUMNS)
        self.assertEqual(tracker.read_actions(template), [])

    def test_older_tracker_without_the_table_has_no_actions(self):
        self.old_tracker()
        self.assertEqual(tracker.read_actions(self.table), [])

    def test_only_open_rows_are_read(self):
        self.table.write_text("What,Target,Due,Waiting for,Done\nCall Ada,Acme,,their reply,\nSent it,,,,2026-12-20\n",
                              encoding="utf-8")
        self.assertEqual([a["What"] for a in tracker.read_actions(self.table)], ["Call Ada"])

    def test_nothing_is_written_without_move(self):
        self.old_tracker()
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("Nothing written", out)
        self.assertFalse(self.table.exists())

    def test_move_writes_the_last_next_text_once(self):
        self.old_tracker()
        self.assertEqual(self.run_main("--move")[0], 0)
        self.assertEqual([(a["What"], a["Target"], a["Due"]) for a in tracker.read_actions(self.table)], [
            ("Follow up with Acme on 2026-12-27", "Acme", "2026-12-27"),
            ("Draft the note for Ada at Globex", "Globex", ""),
            ("Update the CV, e.g. Python", "", ""),
        ])
        self.run_main("--move")
        self.assertEqual(len(tracker.read_actions(self.table)), 3)
        self.assertEqual((self.folder / "log.csv").read_text(encoding="utf-8"), OLD_LOG)

    def test_existing_rows_and_column_order_are_kept(self):
        self.old_tracker()
        before = "Done,What,Notes\n,Call Ada,mine"
        self.table.write_text(before, encoding="utf-8")
        self.run_main("--move")
        self.assertTrue(self.table.read_text(encoding="utf-8").startswith(before + "\n"))
        self.assertEqual(len(tracker.read_actions(self.table)), 4)

    def test_a_folder_that_is_not_a_tracker_is_an_error(self):
        code, out = self.run_main("--move")
        self.assertEqual(code, 2)
        self.assertIn("log.csv", out)
        self.assertFalse(self.table.exists())


if __name__ == "__main__":
    unittest.main()
