import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "job-outreach" / "scripts"))
import reply_rates as rr
import shortlist as sl
import tracker

TODAY = date(2026, 12, 24)
HEADER = "Company,Role,Contact,Lead proof,Status,Eligibility,Segment,Hook,Link,Posted,Sent,Follow-up,Reply / notes,Ghost check\n"


def row(company="Acme", role="Backend Engineer", status="To research", **cells) -> dict[str, str]:
    base = {"Company": company, "Role": role, "Status": status, "Contact": "Ada, CTO, LinkedIn", "Lead proof": "Checkout",
            "Eligibility": "pass", "Posted": "2026-12-20", "Segment": "Fintech"}
    return {**base, **{k.replace("_", " "): v for k, v in cells.items()}}


class ChecksTest(unittest.TestCase):
    def test_open_to_you(self):
        for text, status in {
            "✓ remote worldwide": "ok", "Remote EMEA, pass": "ok", "pass: UTC+0": "ok", "✗ US only": "no", "Fail: 7+ years": "no",
            "not eligible, US only": "no", "? time zone not stated": "unclear", "": "unclear", "3 years, UTC+3": "unclear",
        }.items():
            with self.subTest(text):
                self.assertEqual(sl.check_open(text).status, status)

    def test_real_uses_the_worse_of_saved_verdict_and_age(self):
        for saved, posted, status in (
            ("", "2026-12-20", "ok"), ("", "2026-08-01", "warn"), ("", "2023-01-01", "no"), ("", "", "unclear"),
            ("✓ posted 4 days ago", "2026-08-01", "warn"), ("✓ fresh", "", "ok"), ("! reposted once", "2026-12-20", "warn"),
            ("✗ likely ghost: open 1 year", "2026-12-20", "no"),
        ):
            with self.subTest(saved=saved, posted=posted):
                self.assertEqual(sl.check_real(row(Posted=posted, Ghost_check=saved), TODAY).status, status)

    def test_way_in_shows_the_person_not_the_address(self):
        self.assertEqual(sl.check_way_in("Ada Okafor, CTO, ada@x.example"), sl.Check("ok", "Ada Okafor, CTO"))
        self.assertEqual(sl.check_way_in("ada@x.example"), sl.Check("ok", "ada@x.example"))
        self.assertEqual(sl.check_way_in("Form only"), sl.Check("warn", "form only"))
        self.assertEqual(sl.check_way_in("").status, "unclear")

    def test_next_step(self):
        for cells, expected in (
            ({}, "draft it"), ({"Lead_proof": ""}, "pick a proof point"), ({"Contact": ""}, "find who to contact"),
            ({"Eligibility": ""}, "check it is open to you"), ({"Posted": "2026-08-01"}, "check it is still open"),
            ({"status": "Ready"}, "apply, then send"), ({"status": "Ready", "Contact": "Form only"}, "apply"),
        ):
            with self.subTest(cells):
                self.assertEqual(sl.judge(row(**cells), TODAY).next, expected)


    def test_an_unclear_answer_is_asked_before_applying(self):
        pick = sl.judge(row(status="Ready", Eligibility="? hiring countries not stated"), TODAY)
        self.assertEqual(pick.next, "ask if they can hire you, before applying")

    def test_a_ready_job_with_nobody_looked_up_needs_a_person_first(self):
        self.assertEqual(sl.judge(row(status="Ready", Contact=""), TODAY).next, "find who to contact")

    def test_late(self):
        for posted, late in (("2026-12-10", False), ("2026-12-09", True), ("2026-08-01", False), ("", False)):
            with self.subTest(posted):  # 2026-08-01 is already "aging", which says more
                self.assertEqual(sl.judge(row(Posted=posted), TODAY).late, late)
        pick = sl.judge(row(status="Ready", Contact="Form only", Posted="2026-12-01"), TODAY)
        self.assertTrue(pick.next.startswith("apply, but look once more"))
        self.assertEqual((pick.real.status, pick.real.text.endswith(", late")), ("warn", True))


class ShortlistTest(unittest.TestCase):
    def test_order_and_what_is_left_out(self):
        rows = [row("Unknown", Contact="", Eligibility=""), row("Older", Posted="2026-12-01"), row("Newer"),
                row("ReadyForm", status="Ready", Contact="Form only"), row("Us", Eligibility="fail: US only"),
                row("Old", Posted="2022-01-01"), row("Done", status="Sent"), row("Shut", status="Closed")]
        picks, left_out = sl.shortlist(rows, TODAY)
        self.assertEqual([p.company for p in picks], ["ReadyForm", "Newer", "Older", "Unknown"])
        self.assertEqual({p.company: p.left_out for p in left_out}, {"Us": "not open to you", "Old": "likely ghost"})


class ReplyRatesTest(unittest.TestCase):
    ROWS = [row("A", status="Sent", Sent="2026-12-15", **{"Follow-up": "2026-12-20"}),
            row("B", status="Closed", Sent="2026-11-01", Contact="b@x.example", **{"Reply / notes": "rejected after interview"}),
            row("C", status="Closed", Sent="2026-11-01", Contact="Form only", **{"Reply / notes": "form only, no reply"}),
            row("D", status="Replied", Sent="2026-12-10", Segment="AI"), row("E", status="Closed", Eligibility="fail"),
            row("F")]

    def test_totals(self):
        report = rr.build_report(self.ROWS, TODAY)
        self.assertEqual((report.found, report.closed_before_sending, report.sent, report.replied, report.interviews,
                          report.overdue), (6, 1, 4, 2, 1, 1))

    def test_groups(self):
        report = rr.build_report(self.ROWS, TODAY)
        self.assertEqual([(r.name, r.replied, r.sent, r.waiting) for r in report.segments], [("Fintech", 1, 3, 1), ("AI", 1, 1, 0)])
        self.assertEqual({r.name: r.sent for r in report.channels}, {"LinkedIn": 2, "email": 1, "form only": 1})

    def test_timing_and_eligibility(self):
        rows = [row("A", status="Sent", Sent="2026-12-23"), row("B", status="Sent", Sent="2026-12-24", Posted="2026-12-10"),
                row("C", status="Replied", Sent="2026-12-24", Posted="2026-12-09", Eligibility="? not stated"),
                row("D", status="Sent", Sent="2026-12-24", Posted="", Eligibility="\u2717 US only")]
        report = rr.build_report(rows, TODAY)
        self.assertEqual({r.name: (r.replied, r.sent) for r in report.timing},
                         {"within 3 days": (0, 1), "4 to 14 days": (0, 1), "over 14 days": (1, 1), "dates not known": (0, 1)})
        self.assertEqual({r.name: r.sent for r in report.eligibility},
                         {"confirmed open to you": 2, "not confirmed": 1, "not open to you": 1})

    def test_period(self):
        self.assertEqual(rr.build_report(self.ROWS, TODAY, since_days=14).sent, 2)

    def test_rejections_are_counted_apart(self):
        rows = [*self.ROWS, row("G", status="Closed", Sent="2026-12-01", **{"Reply / notes": "offer declined", "Close reason": "user-declined"})]
        report = rr.build_report(rows, TODAY)
        self.assertEqual((report.replied, report.rejected), (3, 1))
        self.assertIn("3 replied (1 of them rejections)", rr.render_text(report, rr.Ui(io.StringIO()), None))

    def sent(self, count, interviews=0, day="2026-12-01"):
        return [row(str(i), status="Interview" if i < interviews else "Sent", Sent=day) for i in range(count)]

    def test_no_interviews_from_new_applications_says_nothing_yet(self):
        o = rr.build_report(self.sent(54, day="2026-12-20"), TODAY).outlook
        self.assertEqual((o.verdict, o.settled, o.needed), ("too early", 0, 65))
        text = rr.render_text(rr.build_report(self.sent(54, day="2026-12-20"), TODAY), rr.Ui(io.StringIO()), None)
        self.assertIn("no application is 14 days old yet", text)

    def test_outlook_changes_with_enough_settled_applications(self):
        for count, interviews, verdict in ((64, 0, "too early"), (65, 0, "low"), (20, 1, "too early"), (20, 3, "usual"),
                                           (200, 2, "low"), (200, 9, "usual")):
            with self.subTest(count=count, interviews=interviews):
                self.assertEqual(rr.build_report(self.sent(count, interviews), TODAY).outlook.verdict, verdict)

    def test_outlook_is_all_time_and_names_rows_without_a_date(self):
        report = rr.build_report([*self.sent(70), row("X", status="Sent")], TODAY, since_days=7)
        self.assertEqual((report.sent, report.outlook.settled, report.outlook.no_date, report.outlook.verdict), (0, 70, 1, "low"))
        text = rr.render_text(report, rr.Ui(io.StringIO()), 7)
        self.assertIn("Lower than usual", text)
        self.assertIn("1 sent without a date", text)

    def test_recruiter_started_rows_are_shown_apart(self):
        inbound = row("G", status="Replied", Sent="2026-12-10", Contact="Ada, recruiter, email, they wrote first; not verified")
        report = rr.build_report([*self.ROWS, inbound], TODAY)
        self.assertEqual((report.found, report.sent, report.replied), (6, 4, 2))
        self.assertEqual(report.inbound, ["G: Backend Engineer (Replied)"])
        self.assertEqual(sum(r.sent for r in report.channels), 4)
        self.assertIn("G: Backend Engineer", rr.render_text(report, rr.Ui(io.StringIO()), None))
        self.assertEqual(rr.build_report([inbound], TODAY, since_days=5).inbound, [])

    def test_answered_rows_with_nothing_sent_are_shown_apart(self):
        unsent = [row("G", status="Replied"), row("H", status="Interview", Sent="")]
        report = rr.build_report([*self.ROWS, *unsent], TODAY)
        self.assertEqual((report.found, report.sent, report.replied, report.interviews), (6, 4, 2, 1))
        self.assertEqual(report.inbound, ["G: Backend Engineer (Replied)", "H: Backend Engineer (Interview)"])
        dated = rr.build_report([row("I", status="Replied", Sent="2026-12-10")], TODAY)
        self.assertEqual((dated.sent, dated.replied, dated.inbound), (1, 1, []))

    def test_percentage_only_with_enough_sent(self):
        self.assertIn("too few", rr.render_text(rr.build_report(self.ROWS, TODAY), rr.Ui(io.StringIO()), None))
        many = [row(str(i), status="Replied" if i < 3 else "Sent", Sent="2026-12-10") for i in range(12)]
        text = rr.render_text(rr.build_report(many, TODAY), rr.Ui(io.StringIO()), None)
        self.assertIn("25%", text)
        self.assertNotIn("too few", text)

    def test_founder_emails_are_compared_with_form_only(self):
        def text(founder, form):
            rows = [row(f"F{i}", status="Replied" if i < 3 else "Sent", Sent="2026-12-10", Contact="Founder email: sam@x.example")
                    for i in range(founder)]
            rows += [row(f"O{i}", status="Sent", Sent="2026-12-10", Contact="Form only") for i in range(form)]
            return rr.render_text(rr.build_report(rows, TODAY), rr.Ui(io.StringIO()), None)
        self.assertNotIn("Founder emails", text(0, 12))
        self.assertIn("3 of 4 replied; form only: 0 of 12. Too few to judge", text(4, 12))
        self.assertIn("3 of 12 replied; form only: 0 of 0. Too few to judge", text(12, 0))
        self.assertIn("3 of 12 replied; form only: 0 of 10 (25% and 0%)", text(12, 10))


class TrackedTest(unittest.TestCase):
    def test_a_closed_scam_row_does_not_hide_the_real_posting(self):
        text = ("Company,Role,Status,Link,Sent,Reply / notes\n"
                "Acme,Backend Engineer,Closed,https://acme.example/jobs/1,,! warning sign: upfront_fee \"pay\"\n"
                "Brightloom,Backend Engineer,Closed,,,not open to you\n"
                "Quillstone,Backend Engineer,Sent,,2026-12-10,! warning sign: private_chat\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "targets.csv"
            path.write_text(text, encoding="utf-8")
            links, pairs = tracker.read_tracked(str(path))
        self.assertEqual(links, set())
        self.assertEqual(pairs, {("brightloom", "backend engineer"), ("quillstone", "backend engineer")})


class ChannelTest(unittest.TestCase):
    def test_contact_channel(self):
        for contact, channel in {
            "": "", "Form only": "form only", "Ada, CTO, ada@x.example": "email", "Ada, LinkedIn DM": "LinkedIn",
            "Founder email: Sam, co-founder, sam@x.example": "founder email",
            "Form only; founder's address: Sam, sam@x.example": "form only",
            "Lena, warm intro via LinkedIn": "warm intro", "Ada Okafor": "other",
        }.items():
            with self.subTest(contact):
                self.assertEqual(tracker.contact_channel(contact), channel)


class CliTest(unittest.TestCase):
    def run_cli(self, module, text: str, *args: str) -> tuple[int, str, str]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "targets.csv"
            path.write_text(text, encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = module.main(["--targets", str(path), "--today", TODAY.isoformat(), *args])
        return code, out.getvalue(), err.getvalue()

    def test_shortlist_text_and_json(self):
        table = HEADER + "Acme,Dev,Form only,Checkout,Ready,pass,,,https://x.example/1,2026-12-20,,,,\nBeta,Ops,,,To research,✗ US only,,,,,,,,\n"
        code, out, _ = self.run_cli(sl, table)
        self.assertEqual(code, 0)
        self.assertIn("1. Acme: Dev", out)
        self.assertIn("Next: apply  https://x.example/1", out)
        self.assertIn("left out, not open to you: Beta (US only)", out)
        data = json.loads(self.run_cli(sl, table, "--format", "json")[1])
        self.assertEqual((data["shortlist"][0]["next"], data["left_out"][0]["why"]), ("apply", "not open to you"))

    def test_a_tracker_without_the_ghost_check_column_works(self):
        old = "Company,Role,Contact,Status,Eligibility,Posted\nAcme,Dev,Form only,Ready,pass,2026-12-20\n"
        self.assertIn("Next: apply", self.run_cli(sl, old)[1])

    def test_empty_table(self):
        self.assertIn("Nothing on the shortlist", self.run_cli(sl, HEADER)[1])
        self.assertIn("no rates yet", self.run_cli(rr, HEADER)[1])

    def test_wrong_file(self):
        for module in (sl, rr):
            code, _, err = self.run_cli(module, "a,b\n1,2\n")
            self.assertEqual(code, 2)
            self.assertIn("not a Targets table", err)


class NegatedWordsTest(unittest.TestCase):
    def test_a_note_that_denies_a_ghost_job_is_not_one(self):
        self.assertNotEqual(sl.check_real(row(**{"Ghost check": "not a ghost, posted last week"}), TODAY).status, "no")
        self.assertEqual(sl.check_real(row(**{"Ghost check": "likely ghost"}), TODAY).status, "no")

    def test_a_reply_without_an_interview_is_not_an_interview(self):
        def interview(note):
            return rr.got_interview(row(status="Replied", **{"Reply / notes": note}))
        self.assertFalse(interview("rejected without an interview"))
        self.assertFalse(interview("They said no, no interview"))
        self.assertTrue(interview("Interview on Monday"))
        self.assertTrue(interview("had the interview, no second interview"))


if __name__ == "__main__":
    unittest.main()
