import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "job-outreach" / "scripts"))
import boards
import fetch_boards as fb
import ghost_radar as gr
import leads

TODAY = date(2027, 3, 1)


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


def job(id_="1", title="Backend Engineer", posted=None, company="Acme", location="Remote", text=""):
    return {"company": company, "ats": "ashby", "id": id_, "title": title, "location": location,
            "posted": posted if posted is not None else ago(10), "url": f"https://x/{id_}", "description": text}


class HistoryCase(unittest.TestCase):
    """Builds a board history: write(days_ago, [postings]) saves one snapshot."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, days_ago: int, postings: list[dict]):
        gr.save_snapshot(self.dir, postings, today=TODAY - timedelta(days=days_ago))

    def check(self, posting: dict):
        return gr.check(posting, gr.load_history(self.dir), TODAY)


class AgeAndWordingTest(unittest.TestCase):
    """No history: only age and wording count."""

    def v(self, **kw):
        return gr.check(job(**kw), gr.History(), TODAY)

    def test_fresh(self):
        v = self.v(posted=ago(12))
        self.assertEqual(v.verdict, gr.FRESH)
        self.assertEqual(v.reason, "posted 12 days ago")

    def test_age_bands(self):
        self.assertEqual(self.v(posted=ago(45)).verdict, gr.FRESH)
        self.assertEqual(self.v(posted=ago(85)).verdict, gr.FRESH)
        self.assertEqual(self.v(posted=ago(120)).verdict, gr.AGING)
        v = self.v(posted=ago(400))
        self.assertEqual(v.verdict, gr.AGING)  # under two years, age alone is not enough for a ghost
        self.assertIn("open 1.1 years", v.reason)
        v = self.v(posted=ago(1000))
        self.assertEqual(v.verdict, gr.GHOST)
        self.assertEqual(v.reason, "open 2.7 years: evergreen")

    def test_talent_pool_title_is_a_ghost(self):
        for title in ("General Application", "Join our Talent Community", "Engineering - Future Opportunities",
                      "Don't see the role you want?"):
            self.assertEqual(self.v(title=title).verdict, gr.GHOST, title)

    def test_talent_pool_text(self):
        v = self.v(text="We are always looking for great engineers to join us.")
        self.assertEqual(v.verdict, gr.AGING)
        self.assertIn("always looking", v.reason)
        self.assertEqual(self.v(posted=ago(200), text="This is an evergreen role.").verdict, gr.GHOST)

    def test_resume_on_file_boilerplate_is_not_a_signal(self):
        v = self.v(text="We may keep your resume on file for future opportunities.")
        self.assertEqual(v.verdict, gr.FRESH)

    def test_no_date(self):
        self.assertEqual(self.v(posted="").verdict, gr.UNKNOWN)

    def test_say_age(self):
        self.assertEqual([gr.say_age(d) for d in (1, 9, 30, 95, 365, 548)],
                         ["1 day", "9 days", "4 weeks", "3 months", "1 year", "1.5 years"])


class RepostTest(HistoryCase):
    def test_new_id_for_the_same_role(self):
        self.write(40, [job("old", posted=ago(45))])
        self.write(20, [job("old", posted=ago(45))])
        self.write(0, [job("new", posted=ago(5))])
        v = self.check(job("new", posted=ago(5)))
        self.assertEqual(v.reposts, 1)
        self.assertIn("reposted once under a new ID", v.signals)
        self.assertEqual(v.age_days, 40)  # open since we first saw the old one
        self.assertEqual(v.verdict, gr.AGING)

    def test_reposted_twice_and_old_is_a_ghost(self):
        self.write(200, [job("a", posted=ago(210))])
        self.write(120, [job("b", posted=ago(125))])
        self.write(0, [job("c", posted=ago(3))])
        v = self.check(job("c", posted=ago(3)))
        self.assertEqual(v.verdict, gr.GHOST)
        self.assertTrue(v.reason.startswith("open 6 months; reposted twice under a new ID"), v.reason)

    def test_posted_date_reset_on_the_same_id(self):
        self.write(90, [job("1", posted=ago(95))])
        self.write(0, [job("1", posted=ago(2))])
        v = self.check(job("1", posted=ago(2)))
        self.assertEqual(v.reposts, 1)
        self.assertTrue(any("date reset from" in s for s in v.signals))
        self.assertEqual(v.age_days, 90)
        self.assertEqual(v.verdict, gr.AGING)

    def test_listed_before_its_posted_date(self):
        self.write(50, [job("1", posted="")])
        self.write(0, [job("1", posted=ago(5))])
        v = self.check(job("1", posted=ago(5)))
        self.assertTrue(any("listed 7 weeks, dated 5 days" in s for s in v.signals), v.signals)

    def test_other_location_is_a_different_role(self):
        self.write(60, [job("pl", location="Remote, Poland")])
        self.write(0, [job("uk", location="Remote, UK")])
        self.assertEqual(self.check(job("uk", location="Remote, UK")).reposts, 0)

    def test_open_at_the_same_time_is_not_a_repost(self):
        both = [job("1", location="Berlin"), job("2", location="Berlin")]
        self.write(20, both)
        self.write(0, both)
        self.assertEqual(self.check(job("2", location="Berlin")).reposts, 0)

    def test_steady_role_stays_fresh(self):
        for d in (21, 14, 7, 0):
            self.write(d, [job("1", posted=ago(25))])
        v = self.check(job("1", posted=ago(25)))
        self.assertEqual((v.verdict, v.reposts), (gr.FRESH, 0))


class ShrinkTest(HistoryCase):
    def test_board_shrinking(self):
        self.write(42, [job(str(i), title=f"Role {i}") for i in range(10)])
        self.write(0, [job(str(i), title=f"Role {i}") for i in range(4)])
        v = self.check(job("1", title="Role 1"))
        self.assertIn("Acme roles down 60% in 6 weeks", v.signals)
        self.assertEqual(v.verdict, gr.AGING)  # worth a caution even on a new posting, never a ghost alone
        older = self.check(job("1", title="Role 1", posted=ago(100)))
        self.assertEqual(older.reason, "open 3 months; Acme roles down 60% in 6 weeks")

    def test_small_boards_are_ignored(self):
        self.write(42, [job(str(i), title=f"Role {i}") for i in range(3)])
        self.write(0, [job("1", title="Role 1")])
        self.assertEqual(gr.shrinking(gr.load_history(self.dir), "Acme"), "")


class SnapshotTest(HistoryCase):
    def test_same_day_runs_merge(self):
        self.write(0, [job("1")])
        self.write(0, [job("2", company="Beta")])
        history = gr.load_history(self.dir)
        self.assertEqual(history.days, [TODAY.isoformat()])
        self.assertEqual(sum(sum(b.values()) for c in history.counts.values() for b in c.values()), 2)

    def test_notes(self):
        self.assertIn("no board history yet", gr.history_note(gr.History()))
        self.write(14, [job("1")])
        self.write(0, [job("1")])
        self.assertEqual(gr.history_note(gr.load_history(self.dir), short=True), "history of 2 snapshots over 2 weeks")

    def test_ignores_other_files(self):
        self.write(0, [job("1")])
        (self.dir / "notes.csv").write_text("company\nx\n", encoding="utf-8")
        self.assertEqual(len(gr.load_history(self.dir).days), 1)


class CliTest(HistoryCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = gr.main(list(argv))
        return code, out.getvalue()

    def test_latest_snapshot_json(self):
        self.write(0, [job("1", posted=ago(5)), job("2", title="General Application")])
        code, out = self.run_cli("--history", str(self.dir), "--today", TODAY.isoformat(), "--format", "json")
        self.assertEqual(code, 0)
        verdicts = {row["id"]: row["ghost"]["verdict"] for row in json.loads(out)}
        self.assertEqual(verdicts, {"1": gr.FRESH, "2": gr.GHOST})

    def test_table_and_show(self):
        self.write(0, [job("1", posted=ago(5)), job("2", title="General Application")])
        _, out = self.run_cli("--history", str(self.dir), "--today", TODAY.isoformat(), "--show", "ghost")
        self.assertIn("General Application", out)
        self.assertNotIn("Backend Engineer", out)
        self.assertIn("1 likely ghost", out)

    def test_needs_input(self):
        self.assertEqual(gr.main(["--history", str(self.dir / "missing")]), 2)


class FetchBoardsSnapshotTest(unittest.TestCase):
    def test_snapshot_hides_ghosts_and_saves_everything(self):
        today = date.today()
        jobs = {"jobs": [
            {"id": "1", "title": "Backend Engineer", "location": "Remote", "isRemote": True,
             "publishedAt": (today - timedelta(days=3)).isoformat(), "jobUrl": "https://x/1", "descriptionPlain": "Go."},
            {"id": "2", "title": "General Application", "location": "Remote", "isRemote": True,
             "publishedAt": (today - timedelta(days=3)).isoformat(), "jobUrl": "https://x/2", "descriptionPlain": "Hi."},
            {"id": "3", "title": "Designer", "location": "Remote", "isRemote": True,
             "publishedAt": (today - timedelta(days=3)).isoformat(), "jobUrl": "https://x/3", "descriptionPlain": "Hi."},
        ]}
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with redirect_stdout(out):
                code = fb.main(["--board", "ashby:acme", "--title", "engineer", "--title", "application",
                                "--snapshot", tmp, "--format", "json"], get_json=lambda url: jobs)
            rows = json.loads(out.getvalue())
            saved = (Path(tmp) / f"{today.isoformat()}.csv").read_text(encoding="utf-8")
        self.assertEqual(code, 0)
        self.assertEqual([r["title"] for r in rows], ["Backend Engineer"])
        self.assertEqual(rows[0]["ghost"]["verdict"], gr.FRESH)
        self.assertIn("Designer", saved)  # the snapshot keeps postings the filters dropped

    def test_table_has_the_column_and_counts(self):
        from ui import Ui
        post = boards.Posting("Acme", "Backend Engineer", "Remote", True, "2027-02-20", "https://x/1", "ashby", id="1")
        found = [leads.Lead(post, ghost=gr.Verdict(gr.AGING, "open 4 months", [], 120))]
        out = leads.render_table(found, Ui(io.StringIO(), color=False), hidden_ghosts=2)
        self.assertIn("Is it real?", out)
        self.assertIn("! open 4 months", out)
        self.assertIn("2 likely ghost (2 hidden)", out)
        self.assertIn("--show-ghosts", out)


class TwoBoardsTest(HistoryCase):
    def test_a_board_that_failed_is_not_a_cut_in_jobs(self):
        def on(board, n):
            return [job(f"{board}{i}", title=f"Role {board}{i}") | {"url": f"https://{board}.example/{i}"} for i in range(n)]
        self.write(21, on("one", 6) + on("two", 6))
        self.write(0, on("one", 6))
        self.assertEqual(gr.shrinking(gr.load_history(self.dir), "Acme"), "")

    def test_titles_in_other_scripts_stay_apart(self):
        self.assertNotEqual(gr._norm("\u0418\u043d\u0436\u0435\u043d\u0435\u0440"), gr._norm("\u041c\u0435\u043d\u0435\u0434\u0436\u0435\u0440"))


if __name__ == "__main__":
    unittest.main()
