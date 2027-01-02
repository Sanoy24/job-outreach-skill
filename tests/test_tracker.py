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

class HiringFactsTest(unittest.TestCase):
    HEADER = "Company,Country,Hires,Pays how,Source,Date\n"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.table = Path(tmp.name) / "hiring_facts.csv"

    def read(self, rows, header=HEADER):
        self.table.write_text(header + rows, encoding="utf-8")
        return tracker.read_hiring_facts(self.table)

    def test_new_and_older_trackers_have_no_facts(self):
        self.assertEqual(tracker.read_hiring_facts(SKILL / "templates" / "hiring_facts.csv"), ([], []))
        self.assertEqual(tracker.read_hiring_facts(self.table), ([], []))

    def test_hires_is_normalised_and_pay_may_be_empty(self):
        facts, skipped = self.read("Acme,Kenya, No ,,their email,2026-12-20\n,,,,,\n")
        self.assertEqual([(f["Company"], f["Hires"], f["Pays how"]) for f in facts], [("Acme", "no", "")])
        self.assertEqual(skipped, [])

    def test_rows_without_proof_are_reported_not_used(self):
        facts, skipped = self.read("Acme,Kenya,yes,,,2026-12-20\n"
                                   "Bolt,Kenya,yes,,their email,\n"
                                   "Coil,Kenya,maybe,,their email,20261220\n"
                                   "Dune,Kenya,no,,their email,2026-02-30\n"
                                   "Echo\n")
        self.assertEqual(facts, [])
        self.assertEqual([(s["Company"], s["Problem"]) for s in skipped[:4]], [
            ("Acme", "no Source"),
            ("Bolt", "no Date"),
            ("Coil", "Hires is not yes or no, Date is not YYYY-MM-DD"),
            ("Dune", "Date is not YYYY-MM-DD"),
        ])
        self.assertEqual(skipped[4]["Problem"], "no Country, no Hires, no Source, no Date")

    def test_a_missing_column_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "Source"):
            self.read("", header="Company,Country,Hires,Pays how,Date\n")

    def test_lookup_ignores_case_and_puts_the_newest_first(self):
        facts, _ = self.read("Acme,Kenya,no,,old email,2025-01-05\n"
                             "ACME,kenya,yes,contractor,careers page,2026-12-20\n"
                             "Acme,Peru,no,,their email,2026-12-21\n")
        found = tracker.company_facts(facts, " acme ", "KENYA")
        self.assertEqual([f["Source"] for f in found], ["careers page", "old email"])
        self.assertEqual(tracker.company_facts(facts, "Bolt", "Kenya"), [])

    def test_a_board_slug_matches_the_company_name_but_not_a_longer_one(self):
        fact = {"Company": "Acme Inc", "Country": "Kenya", "Date": "2026-12-20"}
        for name in ("acme-inc", "ACME, Inc.", "acme_inc"):
            self.assertEqual(tracker.company_facts([fact], name, "Kenya"), [fact], name)
        short = {**fact, "Company": "Acme"}
        for name in ("Acme Robotics", "acme-robotics"):
            self.assertEqual(tracker.company_facts([short], name, "Kenya"), [], name)

    def test_adding_a_fact_creates_the_table_and_keeps_old_rows(self):
        first = {"Company": "Acme", "Country": "Kenya", "Hires": "No",
                 "Source": "email from their recruiter at Acme, 2026-12-20", "Date": "2026-12-20"}
        tracker.add_hiring_fact(self.table, first)
        tracker.add_hiring_fact(self.table, {**first, "Hires": "yes", "Pays how": "contractor", "Date": "2026-12-21"})
        facts, skipped = tracker.read_hiring_facts(self.table)
        self.assertEqual([(f["Hires"], f["Pays how"], f["Source"]) for f in facts],
                         [("no", "", first["Source"]), ("yes", "contractor", first["Source"])])
        self.assertEqual(skipped, [])
        self.assertTrue(self.table.read_text(encoding="utf-8").startswith(self.HEADER))

    def test_a_fact_without_proof_is_not_saved(self):
        with self.assertRaisesRegex(ValueError, "no Source, Date is not YYYY-MM-DD"):
            tracker.add_hiring_fact(self.table, {"Company": "Acme", "Country": "Kenya", "Hires": "no", "Date": "today"})
        self.assertFalse(self.table.exists())

    def test_add_fact_from_the_command_line(self):
        args = ["--tracker", str(self.table.parent), "--add-fact", "--company", "Acme", "--country", "Kenya",
                "--hires", "no", "--source", "https://acme.example/careers", "--date", "2026-12-20"]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(tracker.main(args), 0)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(tracker.main(args[:-2]), 2)
        self.assertEqual(len(tracker.read_hiring_facts(self.table)[0]), 1)

    def test_export_keeps_only_dated_facts_with_a_public_link(self):
        ok = "https://acme.example/careers"
        self.table.write_text(
            "Company,Country,Hires,Pays how,Source,Date,Notes\n"
            f"Acme,Kenya,Yes,contractor,{ok},2026-12-20,\n"
            f"Nodate,Kenya,no,,{ok},,\n"
            "Nolink,Kenya,no,,their careers page,2026-12-20,\n"
            f"Extra,Kenya,no,,seen at {ok},2026-12-20,\n"
            f"Mail,Kenya,no,,{ok},2026-12-20,ask jo@mail.example\n"
            f"Recruit,Kenya,no,,{ok},2026-12-20,their Recruiter said\n"
            f"Emailed,Kenya,no,,{ok},2026-12-20,emailed them\n"
            f"Msg,Kenya,no,{'messaged me'},{ok},2026-12-20,\n"
            f"Called,Kenya,no,,{ok},2026-12-20,call with them\n"
            "Private,Kenya,no,,https://mail.google.com/x,2026-12-20,\n"
            "Person,Kenya,no,,https://www.linkedin.com/in/someone,2026-12-20,\n"
            "Local,Kenya,no,,http://localhost/x,2026-12-20,\n", encoding="utf-8")
        out = self.table.with_name("proposed.csv")
        printed = io.StringIO()
        with redirect_stdout(printed):
            self.assertEqual(tracker.main(["--tracker", str(self.table.parent), "--export-facts", str(out)]), 0)
        self.assertEqual(out.read_text(encoding="utf-8"),
                         "Company,Country,Hires,Pays how,Source,Date,Proof\n"
                         f"Acme,Kenya,yes,contractor,{ok},2026-12-20,{ok}\n")
        self.assertEqual(printed.getvalue().count("dropped: "), 11)
        self.assertIn("CONTRIBUTING.md", printed.getvalue())

    def test_export_never_overwrites_and_writes_nothing_when_nothing_can_be_shared(self):
        self.table.write_text(self.HEADER + "Acme,Kenya,no,,their email,2026-12-20\n", encoding="utf-8")
        before = self.table.read_bytes()
        args = ["--tracker", str(self.table.parent), "--export-facts"]
        out = self.table.with_name("proposed.csv")
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(tracker.main([*args, str(out)]), 0)
            self.assertEqual(tracker.main([*args, str(self.table)]), 2)
        self.assertFalse(out.exists())
        self.assertEqual(self.table.read_bytes(), before)

    def test_the_shipped_shared_list_holds_only_usable_rows(self):
        header = tracker.SHARED_FACTS.read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(header.split(","), tracker.SHARED_COLUMNS)
        self.assertEqual(tracker.read_shared_facts()[1], [])


class LinkAndDateTest(unittest.TestCase):
    def test_job_ids_in_the_address_keep_two_jobs_apart(self):
        for name in ("jk", "currentJobId", "token", "gh_jid"):
            a, b = (tracker.normalize_url(f"https://jobs.example/view?{name}={n}&utm_source=x") for n in (1, 2))
            self.assertNotEqual(a, b, name)

    def test_a_date_without_zeros_or_with_slashes_is_read(self):
        self.assertEqual({str(tracker.parse_day(t)) for t in ("2027-1-5", "2027/01/05", "2027-01-05 (moved)")},
                         {"2027-01-05"})
        for text in ("12/30/2026", "", "2027-13-01", "soon"):
            self.assertIsNone(tracker.parse_day(text), text)


if __name__ == "__main__":
    unittest.main()
