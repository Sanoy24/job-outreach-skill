import io
import json
import sys
import tempfile
import unittest
import urllib.error
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "job-outreach" / "scripts"))
import sweep

LONG = ("We are a remote company and we hire people anywhere in the world, and where you live is up to you "
        "as long as you write clearly, enjoy working on your own and can join one short call with the team each "
        "week at a time we agree on together.")
NAMES = ["open", "closed", "unclear", "gone"]


def job(title: str, location: str, text: str, n: int = 1) -> dict:
    return {"title": title, "location": location, "isRemote": True, "descriptionPlain": text,
            "jobUrl": f"https://jobs.ashbyhq.com/made-up/{title.replace(' ', '-')}-{n}"}


BOARDS = {
    "open": [job("Backend Engineer", "Remote", "Build things.\n" + LONG), job("Office Lead", "Remote - US", "Hi.", 2)],
    "closed": [job("Data Engineer", "Remote - US", "You must be based in the United States.")],
    "unclear": [job("Designer", "Remote", "Draw things.")],
    "worldwide": [job("Writer", "Remote (Worldwide)", "Write things.")],
}


class FakeWeb:
    def __init__(self, fail: dict[str, BaseException] | None = None) -> None:
        self.fail = fail or {}
        self.calls: Counter = Counter()

    def __call__(self, url: str) -> dict:
        name = url.split("/job-board/")[1].split("?")[0]
        self.calls[name] += 1
        if name in self.fail:
            raise self.fail[name]
        if name == "gone":
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return {"jobs": BOARDS.get(name, [])}


class SweepTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.profile = self.tmp / "profile.md"
        self.write_profile("Nairobi, Kenya")
        self.registry = self.tmp / "board-registry.csv"
        self.write_registry(NAMES)
        self.state = self.tmp / sweep.STATE_DIR

    def write_profile(self, location: str) -> None:
        self.profile.write_text(f"- City, country: {location}\n- Open to: remote\n", encoding="utf-8")

    def write_registry(self, names: list[str]) -> None:
        rows = "".join(f"{n.title()} Co,ashby:{n}\n" for n in names)
        self.registry.write_text("company,board\n" + rows, encoding="utf-8")

    def run_sweep(self, web: FakeWeb, *extra: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = sweep.main(["--profile", str(self.profile), "--registry", str(self.registry),
                               "--workers", "1", *extra], web)
        return code, out.getvalue(), err.getvalue()

    def results(self) -> list[dict]:
        return json.loads((self.state / sweep.RESULTS).read_text(encoding="utf-8"))

    def test_keeps_only_open_companies_with_the_job_and_the_whole_sentence(self):
        self.write_registry([*NAMES, "worldwide"])
        code, out, _ = self.run_sweep(FakeWeb())
        self.assertEqual(code, 0)
        self.assertIn("5 of 5 boards done, 4 read, 2 companies", out)
        first, second = self.results()
        self.assertEqual((first["company"], [j["title"] for j in first["jobs"]]), ("Open Co", ["Backend Engineer"]))
        self.assertEqual((first["jobs"][0]["sentence"], first["jobs"][0]["sentence_from"]), (LONG, "text"))
        self.assertEqual((second["jobs"][0]["sentence"], second["jobs"][0]["sentence_from"]),
                         ("Remote (Worldwide)", "location"))
        _, report, _ = self.run_sweep(FakeWeb(), "--report")
        for part in ("Open Co", "Backend Engineer", "made-up/Backend-Engineer-1", LONG, "from its location line"):
            self.assertIn(part, report)
        self.assertNotIn("Closed Co", report)

    def test_a_company_that_said_no_is_not_kept_or_added(self):
        (self.tmp / "hiring_facts.csv").write_text(
            "Company,Country,Hires,Pays how,Source,Date\n"
            f"Open Co,Kenya,no,,email from Sam Doe,{date.today().isoformat()}\n", encoding="utf-8")
        code, _, _ = self.run_sweep(FakeWeb())
        self.assertEqual((code, self.results()), (0, []))
        code, _, err = self.run_sweep(FakeWeb(), "--add", "Open Co")
        self.assertEqual(code, 2, err)

    def test_limit_splits_the_sweep_and_finished_boards_are_not_read_again(self):
        web = FakeWeb()
        _, out, _ = self.run_sweep(web, "--limit", "2")
        self.assertIn("2 of 4 boards done", out)
        _, out, _ = self.run_sweep(web)
        self.assertIn("4 of 4 boards done", out)
        self.run_sweep(web)
        self.assertEqual(web.calls, Counter(NAMES))
        self.assertEqual([c["company"] for c in self.results()], ["Open Co"])

    def test_ctrl_c_keeps_what_was_read_and_continues(self):
        code, _, err = self.run_sweep(FakeWeb({"unclear": KeyboardInterrupt()}))
        self.assertEqual(code, 130)
        self.assertIn("Stopped", err)
        self.assertEqual([c["company"] for c in self.results()], ["Open Co"])
        web = FakeWeb()
        code, _, _ = self.run_sweep(web)
        self.assertEqual(code, 0)
        self.assertNotIn("open", web.calls)
        self.assertNotIn("closed", web.calls)
        self.assertEqual(web.calls["unclear"], 1)

    def test_line_cut_short_by_a_kill_is_read_again(self):
        self.run_sweep(FakeWeb(), "--limit", "1")
        with (self.state / sweep.JOURNAL).open("a", encoding="utf-8") as f:
            f.write('{"board": "ashby:closed", "comp')
        web = FakeWeb()
        self.run_sweep(web)
        self.assertEqual(web.calls, Counter(NAMES[1:]))
        web = FakeWeb()
        self.run_sweep(web)
        self.assertFalse(web.calls)

    def test_failed_board_is_tried_again_on_later_runs_then_given_up(self):
        err = urllib.error.HTTPError("u", 403, "Forbidden", {}, None)
        web = FakeWeb({"open": err})
        for _ in range(sweep.MAX_TRIES + 1):
            self.run_sweep(web)
        self.assertEqual((web.calls["open"], web.calls["closed"], web.calls["gone"]), (sweep.MAX_TRIES, 1, 1))

    def test_no_connection_records_nothing(self):
        names = [f"c{i}" for i in range(sweep.OUTAGE_MIN)]
        self.write_registry(names)
        code, out, err = self.run_sweep(FakeWeb({n: TimeoutError("down") for n in names}))
        self.assertEqual(code, 1)
        self.assertIn("check the connection", err)
        self.assertIn(f"0 of {len(names)} boards done", out)

    def test_changed_profile_needs_a_restart(self):
        self.run_sweep(FakeWeb(), "--limit", "1")
        self.write_profile("Lima, Peru")
        web = FakeWeb()
        code, _, err = self.run_sweep(web)
        self.assertEqual(code, 2)
        self.assertIn("--restart", err)
        self.assertFalse(web.calls)
        code, _, _ = self.run_sweep(web, "--restart")
        self.assertEqual((code, web.calls), (0, Counter(NAMES)))

    def test_missing_board_list(self):
        self.registry.unlink()
        code, _, err = self.run_sweep(FakeWeb())
        self.assertEqual(code, 2)
        self.assertIn("registry.py", err)


class AddTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.table = self.tmp / "companies.csv"
        self.state = self.tmp / sweep.STATE_DIR
        self.keep(("Acme Robotics", "AcmeRobotics"), ("Birch Labs", "birch"), ("Cedar Works", "cedar"))

    def keep(self, *companies: tuple[str, str]) -> None:
        self.state.mkdir(exist_ok=True)
        records = [{"board": f"ashby:{slug.lower()}", "slug": slug, "company": name, "open": [{"title": "Writer"}]}
                   for name, slug in companies]
        (self.state / sweep.JOURNAL).write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")

    def add(self, *choices: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = sweep.main(["--dir", str(self.state), "--companies", str(self.table), "--add", *choices])
        return code, out.getvalue() + err.getvalue()

    def rows(self) -> list[str]:
        return self.table.read_text(encoding="utf-8").splitlines()

    def test_adds_only_the_companies_named_and_running_twice_changes_nothing(self):
        code, _ = self.add("acme robotics", "ashby:birch")
        self.assertEqual(code, 0)
        self.assertEqual(self.rows(), ["company,board", "Acme Robotics,ashby:AcmeRobotics", "Birch Labs,ashby:birch"])
        before = self.table.read_bytes()
        code, out = self.add("acme robotics", "ashby:birch")
        self.assertEqual(code, 0)
        self.assertIn("0 added", out)
        self.assertEqual(self.table.read_bytes(), before)

    def test_skips_a_company_already_there_by_board_url_or_name(self):
        original = ("company,board,note\r\nAcme,https://jobs.ashbyhq.com/acmerobotics,mine\r\n"
                    "BIRCH LABS,lever:birch,")  # no newline at the end
        self.table.write_bytes(original.encode("utf-8"))
        code, out = self.add("Acme Robotics", "Birch Labs", "Cedar Works", "Cedar Works")
        self.assertEqual(code, 0)
        self.assertIn("1 added", out)
        self.assertEqual(self.table.read_bytes().decode("utf-8"), original + "\r\nCedar Works,ashby:cedar,\r\n")

    def test_one_unknown_or_ambiguous_name_adds_nothing(self):
        code, out = self.add("Acme Robotics", "Nobody Inc")
        self.assertEqual(code, 2)
        self.assertIn("Nobody Inc", out)
        self.assertFalse(self.table.exists())
        self.keep(("Twin Co", "twin-us"), ("Twin Co", "twin-eu"))
        code, out = self.add("Twin Co")
        self.assertEqual(code, 2)
        self.assertIn("ashby:twin-eu", out)
        self.assertFalse(self.table.exists())

    def test_nothing_is_added_when_none_is_chosen(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(sweep.main(["--dir", str(self.state), "--report", "--format", "json"]), 0)
            with self.assertRaises(SystemExit):
                sweep.main(["--dir", str(self.state), "--companies", str(self.table), "--add"])
        self.assertFalse(self.table.exists())


class BoardByHandTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.table = self.tmp / "companies.csv"

    def run_main(self, *args: str, web: FakeWeb | None = None) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = sweep.main(list(args), web or FakeWeb())
        return code, out.getvalue() + err.getvalue()

    def test_adds_a_board_from_a_url_or_ats_slug_once(self):
        profile = self.tmp / "profile.md"
        args = ["--profile", str(profile),
                "--add-board", "Ferncroft", "https://job-boards.greenhouse.io/Ferncroft/jobs/123",
                "--add-board", "Alder Labs", "ashby:alder"]
        web = FakeWeb()
        code, out = self.run_main(*args, web=web)
        self.assertEqual(code, 0)
        self.assertIn("added: Ferncroft (greenhouse:Ferncroft)", out)
        self.assertEqual(self.table.read_text(encoding="utf-8").splitlines(),
                         ["company,board", "Ferncroft,greenhouse:Ferncroft", "Alder Labs,ashby:alder"])
        self.assertFalse(web.calls)
        before = self.table.read_bytes()
        code, out = self.run_main(*args)
        self.assertEqual(code, 0)
        self.assertIn("already there: Ferncroft", out)
        self.assertEqual(self.table.read_bytes(), before)
        # the same board under another name, and the same name with another board
        code, out = self.run_main("--companies", str(self.table), "--add-board", "Other Name", "ashby:ALDER",
                                  "--add-board", "ferncroft", "lever:ferncroft")
        self.assertIn("0 added", out)
        self.assertEqual(self.table.read_bytes(), before)

    def test_one_unreadable_board_adds_nothing(self):
        code, out = self.run_main("--companies", str(self.table), "--add-board", "Alder Labs", "ashby:alder",
                                  "--add-board", "Ferncroft", "https://apply.workable.com/ferncroft")
        self.assertEqual(code, 2)
        self.assertIn("not a supported job board URL", out)
        self.assertFalse(self.table.exists())

    def test_check_counts_jobs_and_writes_nothing(self):
        web = FakeWeb()
        code, out = self.run_main("--check-board", "Open Co", "https://jobs.ashbyhq.com/open",
                                  "--check-board", "Gone Co", "ashby:gone", web=web)
        self.assertEqual(code, 1)
        self.assertIn("readable: Open Co (ashby:open), 2 open jobs", out)
        self.assertIn("for example: Backend Engineer", out)
        self.assertIn("not readable: Gone Co", out)
        self.assertEqual(web.calls, Counter(["open", "gone"]))
        self.assertEqual(list(self.tmp.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
