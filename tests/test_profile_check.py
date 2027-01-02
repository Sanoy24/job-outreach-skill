import base64
import io
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "skills" / "job-outreach"
sys.path.insert(0, str(SKILL / "scripts"))
import profile_check as pc

CV = (SKILL / "examples" / "example-cv.md").read_text(encoding="utf-8")
LINKEDIN = """Sam Rivera
Backend Engineer, payments and checkout. Open to remote roles
Nairobi, Kenya
Experience
Backend Engineer
Paylane \u00b7 Full-time
Jan 2024 - Present \u00b7 3 yrs
Built a checkout service in Python (FastAPI) and PostgreSQL for 40,000 orders a month.
Junior Developer
Shoplet
Jan 2023 - Dec 2023 \u00b7 1 yr
Skills: Python, FastAPI, Django, PostgreSQL, Docker, AWS, ECS, RDS
"""


def found(page=LINKEDIN, label="LinkedIn", **kw):
    out = {}
    for f in pc.check(CV, {label: page}, **kw):
        out.setdefault(f.rule, []).append(f.detail)
    return out


class PageTest(unittest.TestCase):
    def test_a_page_that_matches_has_no_findings(self):
        self.assertEqual(found(), {})

    def test_dates_that_differ(self):
        details = found(LINKEDIN.replace("Jan 2024 - Present", "Mar 2024 - Present"))["dates"]
        self.assertEqual(len(details), 1)
        self.assertIn("Mar 2024 to now next to Paylane; your CV has Jan 2024 to now", details[0])

    def test_a_company_left_out(self):
        self.assertIn("Shoplet", found(LINKEDIN.replace("Shoplet", "A shop"))["missing-job"][0])

    def test_a_company_named_in_the_text_first_is_still_matched_by_its_dates(self):
        self.assertEqual(found(LINKEDIN.replace("Experience\n", "I work at Paylane.\nExperience\n")), {})

    def test_name_headline_and_open_to_work(self):
        page = LINKEDIN.replace("Sam Rivera", "Sam R.").replace("Backend Engineer", "Engineer").replace("payments and checkout. Open to remote roles", "")
        page = page.replace("checkout", "shop")
        self.assertLessEqual({"name", "headline", "open"}, set(found(page)))

    def test_skills_used_in_the_cv_but_not_on_linkedin(self):
        page = LINKEDIN.replace("Docker, ", "")
        self.assertIn("Docker", found(page)["skills"][0])
        self.assertNotIn("skills", found(page, label="portfolio"))

    def test_numbers_and_years_the_cv_does_not_have(self):
        details = found(LINKEDIN + "Used by 2,500 active customers. 500+ connections. 6 years of experience.\n")
        self.assertIn("2,500 active customers", details["number"][0])
        self.assertNotIn("connections", details["number"][0])
        self.assertIn("6 years", found(LINKEDIN + "6 years of experience", max_years=3)["years"][0])

    def test_every_kind_of_work_wanted_is_looked_for(self):
        targets = ["Full-stack engineer", "Backend", "since 2026-12-25: contract", "technical support"]
        self.assertIn("never says: fullstack, support.", found(targets=targets)["not-named"][0])
        self.assertNotIn("not-named", found(LINKEDIN + "Full stack. Support.", targets=targets))

    def test_work_words(self):
        self.assertEqual(pc.work_words(["Backend & AI Engineer", "React", "Node.js", "Senior Back-end Developer"]),
                         ["backend", "ai", "react", "node.js"])


class GitHubTest(unittest.TestCase):
    def api(self, user, repos=(), readme=None):
        def get(url):
            if url.endswith("/readme"):
                if readme is None:
                    raise urllib.error.HTTPError(url, 404, "no", {}, None)
                return {"content": base64.b64encode(readme.encode()).decode()}
            return list(repos) if "/repos" in url else user
        return get

    def test_empty_profile(self):
        text, findings = pc.read_github("sam", self.api({"name": "Sam Rivera"}, [
            {"name": "queue", "stargazers_count": 3}, {"name": "copied", "fork": True}, {"name": "told", "description": "A map"}]))
        details = " | ".join(f.detail for f in findings)
        for part in ("no bio", "no location", "no link", "README in a repo named sam", "no description: queue"):
            self.assertIn(part, details)
        self.assertNotIn("copied", details)
        self.assertEqual(text.splitlines()[0], "Sam Rivera")

    def test_full_profile(self):
        user = {"name": "Sam Rivera", "bio": "Backend engineer", "location": "Nairobi", "blog": "x.example", "hireable": True}
        text, findings = pc.read_github("sam", self.api(user, readme="Payments and checkout."))
        self.assertEqual(findings, [])
        self.assertEqual({f.rule for f in pc.check(CV, {"GitHub": text})}, set())  # no work history is expected there

    def test_bad_name_and_failed_request(self):
        with self.assertRaises(ValueError):
            pc.read_github("sam/../x", self.api({}))

        def down(url):
            raise urllib.error.HTTPError(url, 403, "limit", {}, None)
        with tempfile.TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()) as err:
            Path(tmp, "cv.md").write_text(CV, encoding="utf-8")
            self.assertEqual(pc.main(["--master", str(Path(tmp, "cv.md")), "--github", "sam"], get_json=down), 1)
        self.assertIn("HTTP 403", err.getvalue())


class CliTest(unittest.TestCase):
    def test_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in (("cv.md", CV), ("linkedin.txt", LINKEDIN), ("site.txt", LINKEDIN)):
                Path(tmp, name).write_text(text, encoding="utf-8")
            with redirect_stdout(io.StringIO()) as out:
                code = pc.main(["--master", str(Path(tmp, "cv.md")), "--linkedin", str(Path(tmp, "linkedin.txt")),
                                "--page", str(Path(tmp, "site.txt"))])
            self.assertEqual(code, 0)
            self.assertIn("LinkedIn, site\nOK: no problems found.", out.getvalue())
            with redirect_stderr(io.StringIO()):
                self.assertEqual(pc.main(["--master", str(Path(tmp, "none.md")), "--page", str(Path(tmp, "site.txt"))]), 2)


if __name__ == "__main__":
    unittest.main()
