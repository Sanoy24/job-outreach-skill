import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "job-outreach" / "scripts"))
import reuse_check as rc

COPIED = "I rebuilt the invoice export so failed rows are retried overnight."
FACT = "I have 3 years of professional experience in Python."


class TrackerCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tracker = Path(tmp.name)

    def write(self, name, text):
        path = self.tracker / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def app(self, folder, text, file="form-answers.md"):
        return self.write(f"applications/{folder}/{file}", text).parent

    def targets(self, *companies):
        self.write("targets.csv", "Company,Role\n" + "".join(f"{c},Engineer\n" for c in companies))

    def run_check(self, path, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = rc.main([str(path), "--format", "json", *args])
        found = json.loads(out.getvalue())["findings"] if out.getvalue() else []
        return code, [(f["level"], f["detail"]) for f in found]


class OtherApplicationsTest(TrackerCase):
    def test_same_company_is_an_error(self):
        self.targets("Ferncroft")
        self.app("ferncroft-data-engineer", f"## Why you?\n\n{COPIED}\n")
        draft = self.app("ferncroft-platform-engineer", f"## A project?\n\nLast year {COPIED.lower()}\n")
        code, found = self.run_check(draft)
        self.assertEqual(code, 1)
        self.assertEqual([level for level, _ in found], ["error"])
        self.assertIn("ferncroft-data-engineer/form-answers.md", found[0][1])
        self.assertIn("i rebuilt the invoice export so failed rows are retried overnight", found[0][1])

    def test_another_company_is_a_warning_naming_where(self):
        self.app("quillstone-backend-engineer", COPIED, "cover-letter.md")
        code, found = self.run_check(self.app("ferncroft-platform-engineer", COPIED))
        self.assertEqual(code, 0)
        self.assertEqual([level for level, _ in found], ["warning"])
        self.assertIn("quillstone-backend-engineer/cover-letter.md", found[0][1])

    def test_many_applications_give_one_capped_finding(self):
        for name in ("alder", "birch", "cedar", "dogwood", "elm"):
            self.app(f"{name}-engineer", COPIED)
        _, found = self.run_check(self.app("ferncroft-engineer", COPIED))
        self.assertEqual(len(found), 1)
        self.assertIn("and 2 more", found[0][1])

    def test_longest_company_name_wins(self):
        self.targets("Acme", "Acme Robotics")
        self.app("acme-robotics-engineer", COPIED)
        code, found = self.run_check(self.app("acme-data-engineer", COPIED))
        self.assertEqual((code, found[0][0]), (0, "warning"))

    def test_company_without_targets(self):
        self.app("acme-robotics-engineer", COPIED)
        self.assertEqual(self.run_check(self.app("acme-data-engineer", COPIED))[0], 0)
        self.assertEqual(self.run_check(self.app("acme-platform-engineer", COPIED))[0], 1)

    def test_draft_elsewhere(self):
        self.app("ferncroft-data-engineer", COPIED)
        draft = self.write("elsewhere/draft.txt", COPIED)
        code, found = self.run_check(draft, "--tracker", str(self.tracker), "--company", "Ferncroft")
        self.assertEqual((code, found[0][0]), (1, "error"))

    def test_skipped_files_are_not_compared(self):
        for file in ("posting.txt", "cv.md", "receipts.md", "hiring.md", "fix.txt"):
            self.app("ferncroft-data-engineer", COPIED, file)
        self.assertEqual(self.run_check(self.app("ferncroft-platform-engineer", COPIED)), (0, []))


class PlainFactTest(TrackerCase):
    def test_repeated_facts_are_not_reported(self):
        for fact in (FACT, "I hold a bachelor's degree in software engineering from Alder University.",
                     "I am based in Port Alder, in the UTC+3 time zone.",
                     "I work as a developer at Northwind Labs Limited."):
            with self.subTest(fact=fact):
                self.app("ferncroft-data-engineer", fact)
                self.assertEqual(self.run_check(self.app("ferncroft-platform-engineer", fact)), (0, []))

    def test_greetings_headings_links_and_sign_offs_are_skipped(self):
        text = ("## Tell us about a hard bug you fixed last year\n\nDear Ada Okafor and the whole hiring team,\n\n"
                "https://example.com/my/long/portfolio/page/about/things\n\n"
                "Thank you for reading my whole application today.\n\nSincerely,\nSam Rivers\n")
        self.app("ferncroft-data-engineer", text, "cover-letter.md")
        self.assertEqual(self.run_check(self.app("ferncroft-platform-engineer", text, "cover-letter.md")), (0, []))

    def test_no_run_across_sentences(self):
        self.app("alder-engineer", "We shipped the parser. Then customers noticed faster imports.")
        draft = self.app("birch-engineer", "The parser then customers noticed. We shipped the parser.")
        self.assertEqual(self.run_check(draft), (0, []))


class OwnApplicationTest(TrackerCase):
    def test_repeat_between_answers_is_one_error(self):
        code, found = self.run_check(self.app("alder-engineer", f"## One\n\n{COPIED}\n\n## Two\n\n{COPIED}\n"))
        self.assertEqual((code, len(found)), (1, 1))

    def test_letter_and_answers(self):
        folder = self.app("alder-engineer", COPIED)
        letter = self.app("alder-engineer", f"Dear Ada,\n\n{COPIED}\n", "cover-letter.md") / "cover-letter.md"
        for path in (folder, letter):
            code, found = self.run_check(path)
            self.assertEqual((code, len(found)), (1, 1))

    def test_text_copy_of_a_draft_is_not_a_repeat(self):
        folder = self.app("alder-engineer", COPIED, "cover-letter.md")
        self.app("alder-engineer", COPIED, "cover-letter.txt")
        for path in (folder, folder / "cover-letter.txt"):
            self.assertEqual(self.run_check(path), (0, []))

    def test_intro_and_short_version_may_repeat(self):
        self.app("alder-engineer", f"## Why you?\n\n{COPIED}\n\n## Why you? (shorter)\n\n{COPIED}\n\n"
                                   f"Short version: {COPIED}\n")
        folder = self.app("alder-engineer", f"# Intro\n\n## Script\n\n{COPIED}\n\n## Sources\n\n- cv\n", "intro.md")
        self.assertEqual(self.run_check(folder), (0, []))
        self.assertEqual(self.run_check(folder / "intro.md"), (0, []))

    def test_only_the_intro_script_is_read(self):
        self.app("alder-engineer", f"## Script\n\nHello there.\n\n## Sources\n\n{COPIED}\n", "intro.md")
        self.assertEqual(self.run_check(self.app("birch-engineer", COPIED)), (0, []))


class AllowedTextTest(TrackerCase):
    NOTE = "Hiring me from abroad takes one contractor agreement and a monthly invoice."

    def test_allowed_text_is_not_reported(self):
        self.app("alder-engineer", self.NOTE)
        draft = self.app("birch-engineer", f"{self.NOTE}\n\n{COPIED}")
        note = self.write("hiring-note.txt", self.NOTE)
        fix = self.write("fix.txt", COPIED)
        self.app("cedar-engineer", COPIED)
        self.assertEqual(len(self.run_check(draft)[1]), 2)
        self.assertEqual(self.run_check(draft, "--allow", str(note), "--allow", str(fix)), (0, []))

    def test_the_part_outside_the_allowed_text_still_counts(self):
        both = f"{self.NOTE[:-1]}, and I rebuilt the invoice export so failed rows are retried."
        self.app("alder-engineer", both)
        _, found = self.run_check(self.app("birch-engineer", both), "--allow", str(self.write("note.txt", self.NOTE)))
        self.assertEqual(len(found), 1)
        self.assertIn('"and I rebuilt the invoice export', found[0][1])
        self.assertNotIn("contractor", found[0][1])

    def test_missing_allow_file(self):
        draft = self.app("alder-engineer", COPIED)
        err = io.StringIO()
        with redirect_stderr(err):
            code = rc.main([str(draft), "--allow", str(self.tracker / "none.txt")])
        self.assertEqual(code, 2)
        self.assertIn("cannot read the --allow file", err.getvalue())


class IntroTest(TrackerCase):
    def test_intro_scripts_of_two_applications_are_not_compared(self):
        self.app("ferncroft-data-engineer", f"## Script\n\n{COPIED}\n", "intro.md")
        draft = self.app("ferncroft-platform-engineer", f"## Script\n\n{COPIED}\n", "intro.md")
        self.assertEqual(self.run_check(draft), (0, []))

    def test_intro_against_other_answers_still_counts(self):
        self.app("ferncroft-data-engineer", COPIED)
        draft = self.app("ferncroft-platform-engineer", f"## Script\n\n{COPIED}\n", "intro.md")
        self.assertEqual(self.run_check(draft)[0], 1)


class NothingToCompareTest(TrackerCase):
    def test_no_tracker_or_empty_one(self):
        draft = self.write("draft.txt", COPIED)
        self.assertEqual(self.run_check(draft), (0, []))
        self.assertEqual(self.run_check(draft, "--tracker", str(self.tracker / "missing")), (0, []))
        (self.tracker / "applications").mkdir()
        self.assertEqual(self.run_check(draft, "--tracker", str(self.tracker)), (0, []))

    def test_empty_or_unreadable_input(self):
        self.assertEqual(self.run_check(self.tracker / "missing.txt")[0], 2)
        self.assertEqual(self.run_check(self.write("draft.txt", " \n"))[0], 2)
        (self.tracker / "applications" / "alder-engineer").mkdir(parents=True)
        self.assertEqual(self.run_check(self.tracker / "applications" / "alder-engineer")[0], 2)

    def test_text_output(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = rc.main([str(self.app("alder-engineer", COPIED))])
        self.assertEqual(code, 0)
        self.assertIn("OK: no problems found.", out.getvalue())


if __name__ == "__main__":
    unittest.main()
