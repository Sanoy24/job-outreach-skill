import io
import json
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parent.parent / "skills" / "job-outreach"
sys.path.insert(0, str(SKILL / "scripts"))
import brief

TARGETS = "Company,Role,Status,Follow-up,Contact\n"
ACTIONS = "What,Target,Due,Waiting for,Done\n"
TODAY = "2026-12-28"


class BriefTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.write("targets.csv", TARGETS)

    def write(self, name, text):
        (self.folder / name).write_text(text, encoding="utf-8")

    def run_main(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = brief.main(["--tracker", str(self.folder), "--today", TODAY, *extra])
        return code, out.getvalue() + err.getvalue()

    def data(self):
        code, out = self.run_main("--format", "json")
        self.assertEqual(code, 0, out)
        return json.loads(out)

    def test_nothing_to_do(self):
        self.write("targets.csv", TARGETS + "Acme,Developer,Closed,2026-12-01,\n")
        self.write("actions.csv", ACTIONS + "Later,,2027-01-10,,\nDone one,,2026-12-01,,2026-12-02\n")
        self.assertEqual(self.run_main(), (0, "Nothing to do today.\n"))
        self.assertTrue(self.data()["nothing_to_do"])

    def test_only_due_follow_ups_overdue_first(self):
        self.write("targets.csv", TARGETS + "Today Co,Dev,Sent,2026-12-28,\nLater Co,Dev,Sent,2026-12-29,\n"
                   "Old Co,Dev,Followed up,2026-12-20,\nReplied Co,Dev,Replied,2026-12-01,\nNo Date Co,Dev,Sent,,\n")
        items = self.data()["follow_ups"]["items"]
        self.assertEqual([(i["company"], i["days_late"]) for i in items], [("Old Co", 8), ("Today Co", 0)])

    def test_todos_and_stuck_are_kept_apart(self):
        self.write("actions.csv", ACTIONS + "Undated,,,,\nOld,Acme,2026-12-01,,\nChase Ada,,2026-12-27,their reply,\n"
                   "Wait for review,,,your review,\nNot yet,,2027-01-05,their reply,\n")
        brief_data = self.data()
        self.assertEqual([i["text"] for i in brief_data["actions"]["items"]], ["Acme: Old", "Undated"])
        self.assertEqual([i["text"] for i in brief_data["stuck"]["items"]],
                         ["Chase Ada (waiting for their reply)", "Wait for review (waiting for your review)"])
        self.assertEqual([(i["target"], i["waiting_for"]) for k in ("actions", "stuck") for i in brief_data[k]["items"]],
                         [("Acme", ""), ("", ""), ("", "their reply"), ("", "your review")])

    def test_todo_about_a_follow_up_is_shown_once_under_it(self):
        self.write("targets.csv", TARGETS + "Acme,Developer,Sent,2026-12-01,\nAcme,Designer,Followed up,2026-12-02,\n"
                   "Globex,Dev,Sent,2026-12-03,\n")
        self.write("actions.csv", ACTIONS + "Nudge them,Acme - Designer,,,\nChase Ada,acme,,their reply,\n"
                   "Write to Globex,,,,\nOther firm,Acme Labs,,,\nUnrelated,Initech,,,\n")
        data = self.data()
        under = {(f["company"], f["role"]): [a["text"] for a in f["actions"]] for f in data["follow_ups"]["items"]}
        self.assertEqual(under, {("Acme", "Developer"): ["acme: Chase Ada (waiting for their reply)"],
                                 ("Acme", "Designer"): ["Acme - Designer: Nudge them"],
                                 ("Globex", "Dev"): ["Write to Globex"]})
        self.assertEqual([i["text"] for i in data["actions"]["items"]], ["Acme Labs: Other firm", "Initech: Unrelated"])
        self.assertEqual(data["stuck"]["items"], [])
        self.assertEqual([f["status"] for f in data["follow_ups"]["items"]], ["Sent", "Followed up", "Sent"])
        self.assertIn("to-do: Write to Globex", self.run_main()[1])

    def test_todo_stays_when_its_follow_up_is_past_the_cap(self):
        self.write("targets.csv", TARGETS + "".join(f"Sent {n},Dev,Sent,2026-12-0{n},\n" for n in range(1, 6)))
        self.write("actions.csv", ACTIONS + "Call,Sent 5,,,\n")
        self.assertEqual([i["text"] for i in self.data()["actions"]["items"]], ["Sent 5: Call"])

    def test_long_lists_are_capped_and_fit_one_screen(self):
        self.write("targets.csv", TARGETS + "".join(f"Sent {n},Dev,Sent,2026-12-01,\n" for n in range(9))
                   + "".join(f"Open {n},Dev,To research,,\n" for n in range(9)))
        self.write("actions.csv", ACTIONS + "".join(f"Do {n},,,,\nWait {n},,,them,\n" for n in range(9)))
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertEqual([line.strip() for line in out.splitlines() if "more" in line],
                         ["+5 more", "+6 more", "+7 more", "+6 more"])
        self.assertLessEqual(len(out.splitlines()), 25)

    def test_json_shape(self):
        self.write("targets.csv", TARGETS + "Acme,Developer,Ready,,form only\n")
        data = self.data()
        self.assertEqual(set(data), {"today", "nothing_to_do", "follow_ups", "actions", "stuck", "jobs",
                                     "second_chances", "recordings", "taken_down", "minutes_shown",
                                     "unreadable_follow_ups"})
        self.assertEqual(data["today"], TODAY)
        job = data["jobs"]["items"][0]
        self.assertEqual(set(job), {"text", "due", "days_late", "minutes", "company", "role", "next", "link"})
        self.assertEqual(data["minutes_shown"], job["minutes"])

    def test_tracker_without_actions_table_shows_last_next_on_one_line(self):
        self.write("log.csv", 'Date,What happened,Next\n2026-12-01,a,Old\n2026-12-20,b,"Call Ada\x1b[2J;\nSend it"\n')
        items = self.data()["actions"]["items"]
        self.assertEqual([i["text"] for i in items], ["Last log's Next: Call Ada[2J; Send it"])

    def next_items(self, text):
        self.write("log.csv", f"Date,What happened,Next\n2026-12-20,a,{text}\n")
        return [(i["text"], i["due"], i["days_late"]) for i in self.data()["actions"]["items"]]

    def test_last_next_dated_later_is_not_shown(self):
        self.assertEqual(self.next_items("2027-01-02: Acme follow-up"), [])
        self.assertEqual(self.next_items("2027-01-02 - Acme follow-up"), [])

    def test_last_next_dated_today_or_earlier_is_due_then(self):
        self.assertEqual(self.next_items("2026-12-26: Acme follow-up"),
                         [("Last log's Next: Acme follow-up", "2026-12-26", 2)])
        self.assertEqual(self.next_items("2026-12-28 - Acme follow-up"),
                         [("Last log's Next: Acme follow-up", "2026-12-28", 0)])

    def test_last_next_without_a_date_at_its_start_has_none(self):
        for text in ("Call Acme on 2027-01-02", "2027-13-40: Acme follow-up"):
            self.assertEqual(self.next_items(text), [(f"Last log's Next: {text}", "", None)])

    def test_older_tracker_with_nothing_else(self):
        self.assertEqual(self.run_main()[1], "Nothing to do today.\n")

    def test_profile_time_zone_sets_today(self):
        self.write("profile.md", "- City, country: Nairobi, Kenya\n- Time zone (UTC offset): UTC+3\n")
        self.assertIsInstance(brief.local_today(self.folder), date)

    def closed(self, *rows):
        self.write("targets.csv", "Company,Role,Status,Close reason\n" + "".join(f"{row}\n" for row in rows))

    def again(self, data):
        return [(i["company"], i["role"], i["reason"]) for i in data["second_chances"]["items"]]

    def years(self, count):
        self.write("profile.md", f"Total professional experience in years: {count}\n")

    def experience_closed(self, eligibility):
        self.write("targets.csv", "Company,Role,Status,Close reason,Eligibility\n"
                   f"Acme,Senior Developer,Closed,experience,\nAcme,Developer,To research,,{eligibility}\n")

    def test_company_closed_for_experience_comes_back_with_a_new_job(self):
        self.years(4)
        self.experience_closed('"pass. Remote, 3+ years"')
        data = self.data()
        self.assertEqual(self.again(data), [("Acme", "Developer", "experience")])
        self.assertEqual(data["jobs"]["items"], [])  # listed once
        self.assertIn("without your yes", self.run_main()[1])

    def test_experience_needs_years_the_user_has(self):
        self.years(4)
        for said, back in (("requires 8 years", False), ("8+ years", False), ("3-6 years of experience", True),
                           ("requires 3 years", True), ("pass. Remote", False), ("", False)):
            self.experience_closed(f'"{said}"')
            self.assertEqual(bool(self.again(self.data())), back, said)

    def test_experience_stays_closed_when_the_users_years_are_unknown(self):
        self.experience_closed("3+ years")
        self.assertEqual(self.again(self.data()), [])

    def test_experience_reads_the_years_in_a_new_posting(self):
        self.closed("Acme,Senior Developer,Closed,experience", "Acme,Lead,Closed,role-filled")

        def found(*texts):
            postings = [("Acme", f"Job {n}", "", text) for n, text in enumerate(texts)]
            return [i["role"] for i in brief.second_chances(brief.read_rows(str(self.folder / "targets.csv")),
                                                            postings, date(2026, 12, 28), 4)]

        self.assertEqual(found("You have 8+ years of experience.", "At least three years of experience."), ["Job 1"])
        self.assertEqual(found("1+ years of Go. Minimum eight years of experience."), [])

    def test_years_asked(self):
        for text, asked in (("5+ yrs", 5), ("Experience: 3 to 5 years", 3), ("We are 10 years old.", None),
                            ("Requires five years.\n2+ years of SQL", 5), ("", None)):
            self.assertEqual(brief.years_asked(text), asked, text)

    def test_close_date_is_said_when_saved(self):
        self.write("targets.csv", "Company,Role,Status,Close reason,Close date\n"
                   "Acme,A,Closed,timing,2026-11-02\nAcme,B,Ready,,\n")
        self.assertIn("closed before on 2026-11-02:", self.data()["second_chances"]["items"][0]["text"])

    def test_no_job_no_second_chance(self):
        self.closed("Acme,Developer,Closed,role-filled")
        self.assertEqual(self.again(self.data()), [])

    def test_location_and_declined_never_come_back(self):
        self.closed("Acme,Senior Developer,Closed,experience", "Acme,Lead,Closed,location",
                    "Acme,Developer,To research,", "Globex,Dev,Closed,user-declined", "Globex,Designer,Ready,")
        postings = [("Acme", "Junior Developer", ""), ("Globex", "Writer", "")]
        self.assertEqual(brief.build(self.folder, date(2026, 12, 28), postings)["second_chances"]["items"], [])

    def test_unknown_or_lasting_reasons_stay_closed(self):
        self.closed("Acme,A,Closed,", "Globex,A,Closed,no-reply", "Initech,A,Closed,other", "Umbrella,A,Closed,moved")
        postings = [(c, "B", "") for c in ("Acme", "Globex", "Initech", "Umbrella")]
        self.assertEqual(brief.build(self.folder, date(2026, 12, 28), postings)["second_chances"]["items"], [])
        self.write("targets.csv", TARGETS + "Acme,A,Closed,,\n")  # an older tracker
        self.assertEqual(brief.build(self.folder, date(2026, 12, 28), postings)["second_chances"]["items"], [])

    def test_new_board_posting_brings_a_company_back_once(self):
        self.closed("Acme,Developer,Closed,timing")
        postings = [("acme", "Engineer", "https://example.com/1"), ("Acme", "Tester", ""), ("Other", "Dev", "")]
        data = brief.build(self.folder, date(2026, 12, 28), postings)
        self.assertEqual(self.again(data), [("acme", "Engineer", "timing")])
        self.assertEqual(data["second_chances"]["items"][0]["link"], "https://example.com/1")

    def test_a_company_already_in_progress_is_not_a_second_chance(self):
        self.closed("Acme,A,Closed,role-filled", "Acme,B,Sent,", "Acme,C,Ready,")
        self.assertEqual(self.again(self.data()), [])

    def intro(self, folder, script="I build small tools."):
        path = self.folder / "applications" / folder
        path.mkdir(parents=True)
        (path / "intro.md").write_text(f"# Intro\n- Limit: 60 seconds\n\n## Script\n{script}\n", encoding="utf-8")
        return (path / "intro.md").as_posix()

    def recording(self):
        data = self.data()
        self.assertEqual(len(data["recordings"]["items"]), 1)
        return data["recordings"]["items"][0]

    def test_three_waiting_applications_are_one_sitting(self):
        self.write("targets.csv", TARGETS + "Acme,Developer,Ready,,form only\nGlobex Labs,Data Engineer,To research,,\n"
                   "Initech,QA (Remote),,,\n")
        paths = [self.intro(name) for name in ("acme-developer", "Globex-Labs-data-engineer", "initech-qa-remote")]
        item = self.recording()
        self.assertEqual(item["text"], "Record 3 intros in one sitting: Acme, Globex Labs, Initech")
        self.assertEqual(item["command"].count("intro.md"), 3)
        for path in paths:
            self.assertIn(path, item["command"])
        self.assertIn("recordings.html", item["command"])
        self.assertTrue(item["command"].endswith(" --open"))
        self.assertEqual(item["minutes"], 10)  # 3 short scripts and 3 minutes a take
        self.assertEqual(item["fix_first"], "")
        data = self.data()
        self.assertEqual(data["jobs"]["items"], [])  # listed once
        self.assertFalse(data["nothing_to_do"])
        self.assertIn(item["command"], self.run_main()[1])

    def test_sent_and_closed_targets_are_not_recorded(self):
        self.write("targets.csv", TARGETS + "Acme,Developer,Sent,2027-01-05,\nGlobex,Dev,Closed,,\n")
        self.intro("acme-developer")
        self.intro("globex-dev")
        self.intro("nobody-writer")
        data = self.data()
        self.assertEqual(data["recordings"], {"items": [], "more": 0})
        self.assertTrue(data["nothing_to_do"])
        self.assertEqual(self.run_main()[1], "Nothing to do today.\n")

    def headed(self, folder, heading):
        path = Path(self.intro(folder))
        path.write_text(path.read_text(encoding="utf-8").replace("# Intro\n", f"# Intro: {heading}\n"),
                        encoding="utf-8")
        return path.as_posix()

    def test_replied_and_interview_targets_are_recorded(self):
        self.write("targets.csv", TARGETS + "Acme Corporation,Developer,Interview,,\nGlobex,Dev,Replied,,\n"
                   "Initech,Dev,Replied,,\n")
        path = self.headed("acme", "Acme Corporation, Developer")
        self.write("actions.csv", ACTIONS + "Send intro,Globex,,your video,\n")
        item = self.recording()
        self.assertEqual([(s["company"], s["ready"]) for s in item["scripts"]],
                         [("Acme Corporation", True), ("Globex", False)])
        self.assertIn(path, item["command"])
        self.assertEqual(self.data()["stuck"]["items"], [])

    def test_an_intro_already_sent_after_a_reply_is_not_listed_again(self):
        self.write("targets.csv", TARGETS + "Acme,Developer,Interview,,\nGlobex,Dev,Replied,,\n"
                   "Initech,Dev,Ready,,\n")
        for name in ("acme-developer", "globex-dev", "initech-dev"):
            self.intro(name)
        done = "".join(f"Send intro,{c},,your recording,2026-12-20\n" for c in ("Acme", "Globex", "Initech"))
        self.write("actions.csv", ACTIONS + done)
        self.assertEqual([s["company"] for s in self.recording()["scripts"]], ["Initech"])  # not sent yet
        self.write("actions.csv", ACTIONS + done + "New intro,Globex,,your video,\n")
        self.assertEqual([s["company"] for s in self.recording()["scripts"]], ["Globex", "Initech"])

    def test_heading_with_only_the_company_needs_one_open_target(self):
        self.write("targets.csv", TARGETS + "Acme Corporation,Developer,Interview,,\n"
                   "Acme Corporation,Designer,Closed,,\nGlobex Labs,Dev,Ready,,\nGlobex Labs,QA,Ready,,\n")
        self.headed("acme", "Acme Corporation")
        self.headed("globex", "Globex Labs")
        self.assertEqual([s["company"] for s in self.recording()["scripts"]], ["Acme Corporation"])

    def test_script_that_is_not_ready_is_named_and_the_rest_grouped(self):
        self.write("targets.csv", TARGETS + "Acme,Developer,Ready,,\nGlobex,Dev,Ready,,\nInitech,Dev,Ready,,\n"
                   "Umbrella,Dev,Ready,,\n")
        good = self.intro("acme-developer")
        long = self.intro("globex-dev", "word " * 200)
        self.intro("initech-dev", "I cut costs by 40 percent.")
        self.intro("umbrella-dev", "")
        item = self.recording()
        self.assertEqual(item["text"], "Record 1 intro: Acme")
        self.assertIn("Globex: too long", item["fix_first"])
        self.assertIn("Initech: unsourced: 40", item["fix_first"])
        self.assertIn("Umbrella: empty", item["fix_first"])
        self.assertIn(good, item["command"])
        self.assertNotIn(long, item["command"])
        self.assertIn("fix first: Globex", self.run_main()[1])

    def test_action_waiting_for_a_recording_is_not_shown_twice(self):
        self.write("targets.csv", TARGETS + "Acme,Developer,Ready,,\nGlobex,Dev,Ready,,\nInitech,Dev,Sent,2027-01-05,\n")
        self.intro("acme-developer")
        self.write("actions.csv", ACTIONS + "Send intro,Acme,2026-12-26,your recording,\nAdd intro,Globex,,Your video,\n"
                   "Send clip,Initech,,your voice note,\nPrepare,Acme,,their video call,\n")
        data = self.data()
        item = self.recording()
        self.assertEqual([(s["company"], s["ready"], s["problem"]) for s in item["scripts"]],
                         [("Acme", True, ""), ("Globex", False, "no script yet")])
        self.assertEqual((item["due"], item["days_late"]), ("2026-12-26", 2))
        self.assertEqual([(i["target"], i["waiting_for"]) for i in data["stuck"]["items"]],
                         [("Initech", "your voice note"), ("Acme", "their video call")])

    def test_action_naming_a_sent_role_does_not_bring_in_another_role(self):
        self.write("targets.csv", TARGETS + "Acme,Developer,Sent,2027-01-05,\nAcme,Designer,Ready,,\n")
        self.write("actions.csv", ACTIONS + "Add intro,Acme - Developer,,your recording,\n")
        data = self.data()
        self.assertEqual(data["recordings"]["items"], [])
        self.assertEqual(len(data["stuck"]["items"]), 1)

    def test_a_folder_that_is_not_a_tracker_is_an_error(self):
        (self.folder / "targets.csv").unlink()
        self.assertEqual(self.run_main()[0], 2)


def answer(company, answer, status="Sent", role="Dev", link="", reason="why", new_link=""):
    return {"company": company, "role": role, "status": status, "link": link, "answer": answer,
            "reason": reason, "new_link": new_link}


class SecondFollowUpTest(unittest.TestCase):
    """Only an email straight to a founder gets a second follow-up, and only one."""

    def test_who_gets_one(self):
        for status, contact, notes, expected in (
            ("Followed up", "Founder email: Sam Rivera, co-founder, sam@x.example", "", True),
            ("Followed up", "Sam Rivera and Ada Okafor, co-founders, sam@x.example", "", True),
            ("Followed up", "Sam Rivera, founder, sam@x.example", "Second follow-up sent 2026-12-20", False),
            ("Sent", "Founder email: Sam Rivera, sam@x.example", "", False),  # the first follow-up is still to come
            ("Followed up", "Form only; founder's address: Sam Rivera, co-founder, sam@x.example", "", False),
            ("Followed up", "Ada Okafor, recruiter, ada@x.example", "", False),
            ("Followed up", "Sam Rivera, founder, LinkedIn", "", False),
        ):
            with self.subTest(contact, status=status, notes=notes):
                self.assertEqual(brief.second_follow_up({"Status": status, "Contact": contact, "Reply / notes": notes}), expected)

    def test_shown_unless_the_posting_is_gone(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "targets.csv").write_text(TARGETS + "Acme,Dev,Followed up,2026-12-20,Founder email: sam@x.example\n", encoding="utf-8")
            for said, expected in (("still up", True), ("gone", False)):
                data = brief.build(Path(tmp), date.fromisoformat(TODAY), alive=[answer("Acme", said, "Followed up")])
                self.assertEqual(data["follow_ups"]["items"][0]["second_follow_up"], expected)
                self.assertEqual("one second follow-up" in brief.render_text(data, brief.Ui(io.StringIO(), color=False)), expected)


class PostingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.targets = ("Company,Role,Status,Follow-up,Link\n"
                        "Acme,Dev,Sent,2026-12-20,https://acme.example/dev\n")
        (self.folder / "targets.csv").write_text(self.targets, encoding="utf-8")

    write, run_main = BriefTest.write, BriefTest.run_main

    def build(self, *alive):
        data = brief.build(self.folder, date.fromisoformat(TODAY), alive=alive)
        return data, brief.render_text(data, brief.Ui(io.StringIO(), color=False))

    def test_a_gone_posting_changes_the_suggested_follow_up(self):
        data, text = self.build(answer("acme", "gone", link="https://acme.example/dev", reason="answers 410"))
        item = data["follow_ups"]["items"][0]
        self.assertEqual((item["posting"], item["posting_reason"]), ("gone", "answers 410"))
        self.assertIn("ask if it was filled", item["suggestion"])
        self.assertIn("only on your yes", text)
        self.assertIn("posting gone: answers 410", text)
        self.assertEqual(data["taken_down"]["items"], [])  # told once

    def test_reposted_and_changed_are_shown(self):
        new = "https://acme.example/dev-2?" + "x" * 120
        data, text = self.build(answer("Acme", "reposted", link="https://acme.example/dev", new_link=new))
        self.assertEqual(data["follow_ups"]["items"][0]["new_link"], new)
        self.assertIn(new, text)  # never cut
        _, text = self.build(answer("Acme", "changed", link="https://acme.example/dev", reason="pay was 1, now 2"))
        self.assertIn("posting changed: pay was 1, now 2", text)

    def test_still_up_and_unchecked_change_nothing(self):
        plain = self.build()[1]
        for said in ("still up", "could not check"):
            self.assertEqual(self.build(answer("Acme", said, link="https://acme.example/dev"))[1], plain)

    def test_gone_without_a_due_follow_up_is_listed(self):
        data, text = self.build(answer("Beta", "gone", status="Interview"),
                                answer("Acme", "gone", link="https://acme.example/other"))  # another opening
        self.assertEqual([i["company"] for i in data["taken_down"]["items"]], ["Beta", "Acme"])
        self.assertEqual(data["follow_ups"]["items"][0]["posting"], "")
        self.assertIn("ask your contact", text)
        self.assertFalse(data["nothing_to_do"])

    def test_after_a_no_it_is_not_asked_again_until_something_changes(self):
        link = "https://jobs.example.com/1"
        header = "Company,Role,Status,Follow-up,Link,Notes\n"
        row = f"Acme,Dev,Sent,2026-12-20,{link},\n"
        other = f"Beta,Dev,Replied,,{link}2,\n"
        self.write("targets.csv", header + row + other)
        gone = [answer("Acme", "gone", link=link), answer("Beta", "gone", status="Replied", link=link + "2")]
        for company in ("Acme", "Beta"):
            code, out = self.run_main("--keep-open", company, "Dev")
            self.assertEqual(code, 0, out)

        data, text = self.build(*gone)
        item = data["follow_ups"]["items"][0]
        self.assertTrue(item["kept_open"])
        self.assertTrue(data["taken_down"]["items"][0]["kept_open"])
        self.assertIn("posting gone", text)
        self.assertIn("kept open, as you said", text)
        self.assertNotIn("only on your yes", text)

        self.write("targets.csv", header + row.replace(",\n", ",they wrote back\n") + other)
        data = self.build(*gone)[0]
        self.assertFalse(data["follow_ups"]["items"][0]["kept_open"])
        self.assertIn("only on your yes", data["follow_ups"]["items"][0]["suggestion"])
        self.assertTrue(data["taken_down"]["items"][0]["kept_open"])  # its row did not change

    def test_a_posting_that_comes_back_is_asked_about_when_it_goes_again(self):
        link = "https://jobs.example.com/1"
        self.write("targets.csv", f"Company,Role,Status,Follow-up,Link\nAcme,Dev,Sent,2026-12-20,{link}\n")
        self.assertEqual(self.run_main("--keep-open", "Acme", "Dev")[0], 0)
        brief.forget_returned(self.folder, [answer("Acme", "could not check", link=link)])
        self.assertTrue(self.build(answer("Acme", "gone", link=link))[0]["follow_ups"]["items"][0]["kept_open"])
        brief.forget_returned(self.folder, [answer("Acme", "still up", link=link)])
        self.assertFalse(self.build(answer("Acme", "gone", link=link))[0]["follow_ups"]["items"][0]["kept_open"])

    def test_keep_open_needs_one_sent_application(self):
        self.write("targets.csv", "Company,Role,Status,Link\nAcme,Dev,Sent,https://a.example/1\n"
                   "Acme,Dev,Sent,https://a.example/2\nBeta,Dev,Ready,\n")
        for extra, word in ((("Acme", "Dev"), "--link"), (("Beta", "Dev"), "no sent application")):
            code, out = self.run_main("--keep-open", *extra)
            self.assertEqual(code, 2, out)
            self.assertIn(word, out)
        self.assertFalse((self.folder / brief.KEPT).exists())
        self.assertEqual(self.run_main("--keep-open", "Acme", "Dev", "--link", "https://a.example/2")[0], 0)
        self.assertIn("https://a.example/2", (self.folder / brief.KEPT).read_text(encoding="utf-8"))

    def test_check_postings_flag_and_a_check_that_fails(self):
        def gone(url):
            raise urllib.error.HTTPError(url, 410, "Gone", None, None)

        def run(*extra):
            out = io.StringIO()
            with redirect_stdout(out):
                code = brief.main(["--tracker", str(self.folder), "--today", TODAY, *extra], get_page=gone)
            self.assertEqual(code, 0)
            return out.getvalue()

        self.assertNotIn("posting gone", run())  # offline unless asked
        self.assertIn("posting gone", run("--check-postings"))
        with mock.patch.object(brief, "check_applications", side_effect=RuntimeError("boom")):
            text = run("--check-postings")
            data = json.loads(run("--check-postings", "--format", "json"))
        self.assertIn("could not be checked: boom", text)
        self.assertIn("Acme: Dev", text)
        self.assertIn("boom", data["posting_check_note"])
        self.assertEqual((self.folder / "targets.csv").read_text(encoding="utf-8"), self.targets)


class UnreadableDateTest(unittest.TestCase):
    def test_a_follow_up_date_that_cannot_be_read_is_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "targets.csv").write_text(
                "Company,Role,Status,Follow-up\nFerncroft,Dev,Sent,12/30/2026\nPaylane,Dev,Sent,\n", encoding="utf-8")
            data = brief.build(Path(tmp), date(2027, 1, 2))
            self.assertEqual(data["unreadable_follow_ups"], ["Ferncroft: Dev (12/30/2026)"])
            self.assertFalse(data["nothing_to_do"])
            self.assertIn("Ferncroft: Dev (12/30/2026)", brief.render_text(data, brief.Ui()))


if __name__ == "__main__":
    unittest.main()
