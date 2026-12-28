import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "job-outreach" / "scripts"))
import hiring_note
from cv_markdown import parse

WINTER = date(2026, 1, 14)
FULL = {
    "Name": "Sam Rivera",
    "City, country": "Lisbon, Portugal",
    "Time zone (UTC offset)": "UTC+0",
    "Work authorization": "citizen of Portugal",
    "How I can be hired": "contractor through my own business",
    "How I can be paid": "bank transfer",
    "Working hours": "10:00 to 19:00, Monday to Friday",
    "Paid trial": "yes",
}


class HiringNoteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def profile(self, changes=None):
        fields = dict(FULL)
        fields.update(changes or {})
        path = self.tmp / "profile.md"
        path.write_text("".join(f"- {k}: {v}\n" for k, v in fields.items()), encoding="utf-8")
        return str(path)

    def build(self, changes=None, their_zone="UTC+1"):
        return hiring_note.build(self.profile(changes), their_zone, label="Berlin", day=WINTER)

    def test_all_facts(self):
        got = self.build()
        self.assertEqual(got["note"],
                         "How you can hire me: contractor through my own business. How you can pay me: bank transfer.\n"
                         "I overlap with your team 11 am to 5 pm Berlin time. I can start with a paid trial.")
        for text in ("# Sam Rivera", "Lisbon, Portugal", "not legal or tax advice", "Contractor through my own business.",
                     "10:00 to 19:00, Monday to Friday (UTC+0).", "Citizen of Portugal.", "## Paid trial"):
            self.assertIn(text, got["page"])
        self.assertEqual(got["missing"], [])
        self.assertEqual(parse(got["page"])[1], "Sam Rivera")

    def test_unfilled_facts_are_left_out(self):
        for blank in ("", "TODO", "todo: ask", "bank (TODO check)", "(for example bank transfer)",
                      "maybe (for example a payment service)"):
            got = self.build({"How I can be paid": blank})
            self.assertNotIn("pay me", got["note"] + got["page"], blank)
            self.assertNotIn("TODO", got["note"] + got["page"], blank)
            self.assertNotIn("for example", got["note"] + got["page"], blank)
            self.assertEqual(got["missing"], ["How I can be paid"], blank)
            self.assertIn("How you can hire me", got["note"])

    def test_paid_trial_only_when_yes(self):
        for answer in ("no", "not yet", ""):
            got = self.build({"Paid trial": answer})
            self.assertNotIn("trial", (got["note"] + got["page"]).lower(), answer)
        self.assertIn("paid trial, one week.", self.build({"Paid trial": "Yes, one week."})["note"])

    def test_no_their_zone_means_no_overlap(self):
        got = self.build(their_zone="")
        self.assertNotIn("overlap", got["note"] + got["page"])
        self.assertIn("I can start with a paid trial.", got["note"])

    def test_no_time_zone_drops_hours(self):
        got = self.build({"Time zone (UTC offset)": ""})
        self.assertNotIn("Working hours", got["page"])
        self.assertNotIn("overlap", got["note"])

    def test_bare_offset_is_labelled(self):
        self.assertIn("(UTC+3).", self.build({"Time zone (UTC offset)": "+3"})["page"])

    def test_nothing_to_say(self):
        empty = {k: "" for k in ("How I can be hired", "How I can be paid", "Working hours", "Paid trial")}
        got = self.build(empty)
        self.assertEqual((got["note"], got["page"]), ("", ""))

    def test_the_blank_template_says_nothing(self):
        blank = ROOT / "skills" / "job-outreach" / "templates" / "profile.template.md"
        got = hiring_note.build(str(blank), "UTC+1", day=WINTER)
        self.assertEqual((got["note"], got["page"]), ("", ""))

    def test_cli(self):
        page = self.tmp / "hiring.md"
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = hiring_note.main(["--profile", self.profile(), "--their-zone", "UTC+1", "--date", "2026-01-14",
                                     "--page", str(page), "--format", "json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["page"] + "\n", page.read_text(encoding="utf-8"))
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(hiring_note.main(["--profile", str(self.tmp / "none.md")]), 2)
        self.assertIn("error:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
