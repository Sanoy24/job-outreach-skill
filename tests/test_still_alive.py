import io
import json
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "job-outreach" / "scripts"))
import ghost_radar as gr
import still_alive as sa

HEADER = "Company,Role,Status,Link,Posted,Sent\n"
LINK = "https://jobs.ashbyhq.com/acme/aaa"
OWN = "https://acme.example/careers/backend"


def ashby(id_="aaa", title="Backend Engineer", location="Remote", posted="2027-01-05", pay="", **extra):
    return {"id": id_, "title": title, "location": location, "publishedAt": posted,
            "jobUrl": f"https://jobs.ashbyhq.com/acme/{id_}",
            "compensation": {"scrapeableCompensationSalarySummary": pay}, **extra}


def reply(*jobs):
    return lambda url: {"jobs": list(jobs)}


def fail(code):
    def get(url):
        raise urllib.error.HTTPError(url, code, "x", None, None)
    return get


def no_network(url):
    raise AssertionError(f"unexpected request: {url}")


class TrackerCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.targets(f"Acme,Backend Engineer,Sent,{LINK},,2027-01-10")

    def tearDown(self):
        self.tmp.cleanup()

    def targets(self, *lines):
        (self.dir / "targets.csv").write_text(HEADER + "\n".join(lines) + "\n", encoding="utf-8")

    def save(self, day="2027-01-08", id_="aaa", title="Backend Engineer", location="Remote",
             posted="2027-01-05", salary="", url=LINK, ats="ashby"):
        gr.save_snapshot(self.dir / "board-history",
                         [{"company": "Acme", "ats": ats, "id": id_, "title": title, "location": location,
                           "posted": posted, "url": url, "salary": salary}], today=date.fromisoformat(day))

    def one(self, get_json=no_network, get_page=no_network):
        results = sa.check_applications(self.dir, get_json, get_page, sleep=lambda s: None)
        self.assertEqual(len(results), 1)
        return results[0]


class ManyTest(TrackerCase):
    def test_sites_are_read_at_once_a_board_once_and_answers_keep_their_order(self):
        import threading
        self.targets(f"Acme,Backend Engineer,Sent,{LINK},,2027-01-10",
                     "Acme,Designer,Sent,https://jobs.ashbyhq.com/acme/bbb,,2027-01-10",
                     *(f"Co{n},Dev,Sent,https://co{n}.example/jobs/dev,,2027-01-10" for n in range(4)))
        together, asked = threading.Barrier(4, timeout=10), []

        def board(url):
            asked.append(url)
            return {"jobs": [ashby()]}

        def page(url):
            together.wait()  # passes only when all four sites are being read at the same time
            return url, "Dev. Apply now."

        results = sa.check_applications(self.dir, board, page, sleep=lambda s: None)
        self.assertEqual([r["company"] for r in results], ["Acme", "Acme", "Co0", "Co1", "Co2", "Co3"])
        self.assertEqual([r["answer"] for r in results[:2]], [sa.STILL_UP, sa.GONE])
        self.assertEqual(len(asked), 1)


class BoardTest(TrackerCase):
    def test_still_up(self):
        self.assertEqual(self.one(reply(ashby()))["answer"], sa.STILL_UP)

    def test_gone_only_when_the_board_answered(self):
        self.assertEqual(self.one(reply(ashby("zzz", "Designer")))["answer"], sa.GONE)
        self.assertEqual(self.one(reply())["answer"], sa.GONE)

    def test_failures_are_never_gone(self):
        def down(url):
            raise urllib.error.URLError("no route")

        def slow(url):
            raise TimeoutError

        def broken(url):
            raise ConnectionResetError

        for get in (fail(404), fail(429), fail(503), down, slow, broken,
                    lambda url: {"error": "nope"}, lambda url: "<html>", lambda url: {"jobs": ["x"]}):
            self.assertEqual(self.one(get)["answer"], sa.UNCHECKED)

    def test_unlisted_is_not_gone(self):
        self.assertEqual(self.one(reply(ashby(isListed=False)))["answer"], sa.UNCHECKED)

    def test_link_without_a_posting_or_no_link(self):
        for link in ("https://jobs.ashbyhq.com/acme", ""):
            self.targets(f"Acme,Backend Engineer,Sent,{link},,")
            self.assertEqual(self.one()["answer"], sa.UNCHECKED)

    def test_reposted_under_a_new_id(self):
        self.save()
        got = self.one(reply(ashby("bbb", posted="2027-02-01")))
        self.assertEqual(got["answer"], sa.REPOSTED)
        self.assertTrue(got["new_link"].endswith("/bbb"))

    def test_an_opening_beside_yours_is_not_a_repost(self):
        self.save()
        self.save(id_="bbb")
        self.assertEqual(self.one(reply(ashby("bbb")))["answer"], sa.GONE)

    def test_another_location_is_not_a_repost(self):
        self.save()
        self.assertEqual(self.one(reply(ashby("bbb", location="Berlin", posted="2027-02-01")))["answer"], sa.GONE)

    def test_reposted_by_a_newer_date(self):
        self.save()
        self.assertEqual(self.one(reply(ashby(posted="2027-02-01")))["answer"], sa.REPOSTED)

    def test_changed(self):
        self.save(salary="$100K")
        for job, word in ((ashby(title="Senior Backend Engineer", pay="$100K"), "title"),
                          (ashby(location="Berlin", pay="$100K"), "location"),
                          (ashby(pay="$80K"), "pay")):
            got = self.one(reply(job))
            self.assertEqual(got["answer"], sa.CHANGED)
            self.assertIn(word, got["reason"])

    def test_compares_with_the_copy_from_when_you_applied(self):
        self.save()
        self.save(day="2027-02-01", location="Berlin")  # a later run already saw the change
        self.assertEqual(self.one(reply(ashby(location="Berlin")))["answer"], sa.CHANGED)

    def test_nothing_saved_is_not_changed(self):
        self.assertEqual(self.one(reply(ashby(title="Other", pay="$1")))["answer"], sa.STILL_UP)

    def test_greenhouse_link_on_the_company_site(self):
        self.targets("Acme,Backend Engineer,Sent,https://acme.example/jobs?gh_jid=7,,")
        (self.dir / "companies.csv").write_text("company,board\nAcme,greenhouse:acme\n", encoding="utf-8")
        self.assertEqual(self.one(lambda url: {"jobs": [{"id": 7, "title": "Backend Engineer"}]})["answer"],
                         sa.STILL_UP)
        self.assertEqual(self.one(reply())["answer"], sa.GONE)


    def test_watched_board_matches_the_company_however_it_is_spelled(self):
        self.targets("Acme Inc,Backend Engineer,Sent,https://acme.example/jobs?gh_jid=7,,")
        (self.dir / "companies.csv").write_text("company,board\nacme-inc,greenhouse:acme-inc\n", encoding="utf-8")
        self.assertEqual(self.one(lambda url: {"jobs": [{"id": 7, "title": "Backend Engineer"}]})["answer"],
                         sa.STILL_UP)

    def test_watched_board_of_a_longer_name_is_not_used(self):
        self.targets(f"Acme,Backend Engineer,Sent,{OWN}?gh_jid=7,,")
        (self.dir / "companies.csv").write_text("company,board\nAcme Robotics,greenhouse:acmerobotics\n",
                                                encoding="utf-8")
        got = self.one(get_page=lambda url: (url, "Backend Engineer"))  # the page, never the other board
        self.assertEqual(got["answer"], sa.STILL_UP)


class PageTest(TrackerCase):
    def setUp(self):
        super().setUp()
        self.targets(f"Acme,Backend Engineer,Replied,{OWN},,")

    def page(self, text, final=OWN):
        return self.one(get_page=lambda url: (final, text))["answer"]

    def test_pages(self):
        self.assertEqual(self.page("<h1>Backend Engineer</h1>"), sa.STILL_UP)
        self.assertEqual(self.page("<h1>Careers</h1>"), sa.UNCHECKED)
        self.assertEqual(self.page("Backend Engineer: no longer accepting applications"), sa.UNCHECKED)
        self.assertEqual(self.page("Backend Engineer", "https://acme.example/login"), sa.UNCHECKED)

    def test_errors(self):
        def missing_page(url):
            if url == OWN:
                fail(404)(url)
            return url, "home"

        self.assertEqual(self.one(get_page=missing_page)["answer"], sa.GONE)
        self.assertEqual(self.one(get_page=fail(410))["answer"], sa.GONE)
        for code in (404, 403, 429, 500):  # a 404 everywhere says nothing about this posting
            self.assertEqual(self.one(get_page=fail(code))["answer"], sa.UNCHECKED)

    def test_login_wall_site_is_not_fetched(self):
        self.targets("Acme,Backend Engineer,Sent,https://www.linkedin.com/jobs/view/1,,")
        self.assertEqual(self.one()["answer"], sa.UNCHECKED)


class CliTest(TrackerCase):
    def test_only_open_applications_and_nothing_written(self):
        self.targets(f"Acme,Backend Engineer,Interview,{LINK},,", f"Beta,Designer,Ready,{LINK},,",
                     f"Gamma,Designer,Closed,{LINK},,2027-01-02")
        before = {p.name: p.read_bytes() for p in self.dir.iterdir()}
        out = io.StringIO()
        with redirect_stdout(out):
            code = sa.main(["--tracker", str(self.dir), "--format", "json"], reply(ashby()), no_network)
        self.assertEqual(code, 0)
        self.assertEqual([(r["company"], r["answer"]) for r in json.loads(out.getvalue())], [("Acme", sa.STILL_UP)])
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.dir.iterdir()})
        with redirect_stdout(io.StringIO()) as table:
            sa.main(["--tracker", str(self.dir)], reply(), no_network)
        self.assertIn("gone", table.getvalue())


class BadLinkTest(TrackerCase):
    def test_a_link_that_is_no_address_does_not_stop_the_others(self):
        self.assertIsNone(sa.job_of("https://[company].example/jobs/1"))


if __name__ == "__main__":
    unittest.main()
