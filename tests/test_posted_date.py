import io
import json
import sys
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "job-outreach" / "scripts"))
import posted_date as pd

ASHBY = {"jobs": [{"id": "abc-1", "title": "Engineer", "location": "Remote", "publishedAt": "2026-12-11T09:00:00Z",
                   "jobUrl": "https://jobs.ashbyhq.com/ferncroft/abc-1"}]}
PERSONIO = ("<positions><position><id>7</id><name>Cook</name><createdAt>2026-01-02T10:00:00+00:00</createdAt></position>"
            "<position><id>77</id><createdAt>2026-12-20T10:00:00+00:00</createdAt></position></positions>")


def no_json(url):
    raise AssertionError(url)


def no_page(url):
    raise AssertionError(url)


class PostedDateTest(unittest.TestCase):
    def check(self, link, get_json=no_json, get_page=no_page):
        out = io.StringIO()
        with redirect_stdout(out):
            code = pd.main([link, "--format", "json", "--today", "2027-01-02"], get_json=get_json, get_page=get_page)
        result = json.loads(out.getvalue())[0]
        self.assertEqual(code, 0 if result["posted"] else 3)
        return result

    def test_job_boards(self):
        found = self.check("https://jobs.ashbyhq.com/ferncroft/ABC-1", get_json=lambda url: ASHBY)
        self.assertEqual((found["posted"], found["days"], found["late"]), ("2026-12-11", 22, True))
        gone = self.check("https://jobs.ashbyhq.com/ferncroft/zzz", get_json=lambda url: ASHBY)
        self.assertIn("not on the company's board", gone["reason"])

    def test_other_job_systems(self):
        workable = self.check("https://apply.workable.com/ferncroft/j/A1/", get_json=lambda url: {"published": "2026-12-30T00:00:00Z"})
        self.assertEqual((workable["posted"], workable["late"]), ("2026-12-30", False))
        offers = {"offers": [{"slug": "other", "published_at": "2025-01-01 1:00:00 UTC"},
                             {"slug": "engineer", "published_at": "2026-12-23 14:04:29 UTC"}]}
        self.assertEqual(self.check("https://ferncroft.recruitee.com/o/engineer", get_json=lambda url: offers)["posted"], "2026-12-23")
        personio = self.check("https://ferncroft.jobs.personio.de/job/77?language=en", get_page=lambda url: (url, PERSONIO))
        self.assertEqual(personio["posted"], "2026-12-20")

    def test_any_page_that_states_its_date(self):
        for page in ('<script type="application/ld+json">{"datePosted": "2026-12-28T08:00", "title": "x"}</script>',
                     '<meta itemprop="datePosted" content="2026-12-28">', '{\\"datePosted\\":\\"2026-12-28\\"}'):
            with self.subTest(page):
                self.assertEqual(self.check("https://ferncroft.example/jobs/1", get_page=lambda url, p=page: (url, p))["posted"], "2026-12-28")
        none = self.check("https://ferncroft.example/jobs/1", get_page=lambda url: (url, "<p>Join us</p>"))
        self.assertIn("does not state a date", none["reason"])

    def test_copies_are_refused(self):
        for link in ("https://www.arbeitnow.nl/jobs/x", "https://himalayas.app/companies/x/jobs/y", "https://nl.linkedin.com/jobs/view/1"):
            with self.subTest(link):
                self.assertIn("is a copy", self.check(link)["reason"])

    def test_a_page_that_cannot_be_read(self):
        def refuse(url):
            raise urllib.error.HTTPError(url, 403, "no", None, None)
        self.assertEqual(self.check("https://ferncroft.example/jobs/1", get_page=refuse)["reason"], "HTTP 403")


if __name__ == "__main__":
    unittest.main()
