import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "job-outreach"
sys.path.insert(0, str(SKILL / "scripts"))
import cv_review

POSTING = """Platform Engineer at Ferncroft
You’ll need 2+ years with Python.
Experience running services on Kubernetes.
Experience with cloud infrastructure, such as AWS or GCP.
Nice to have: mentoring engineers.
"""
CV = """# Sam Rivera

**Backend Engineer | Python**

## Experience

### Backend Engineer · Paylane | Jan 2024 – Present
- **Checkout:** built it in Python, handling **40,000 orders a month**.

## Skills

**Cloud:** AWS, Docker
"""
MASTER = CV.replace("## Skills", """- Moved 6 services to AWS ECS and RDS.
- Led a team of 3 for two months.

## Skills""")
CRITERIA = [
    {"id": "c1", "kind": "must", "need": "Uses Python at work", "quote": "2+ years with Python", "terms": ["Python"]},
    {"id": "c2", "kind": "must", "need": "Ran services on Kubernetes", "quote": "running services on Kubernetes",
     "terms": ["Kubernetes"]},
    {"id": "c3", "kind": "must", "need": "Ran services on a cloud", "quote": "such as AWS or GCP", "terms": ["AWS", "GCP"]},
    {"id": "c4", "kind": "nice", "need": "Led engineers", "quote": "mentoring engineers", "terms": ["Led a team"]},
]


def review(**changes):
    verdicts = {"c1": ("meets", "built it in Python, handling 40,000 orders a month"), "c2": ("missing", ""),
                "c3": ("meets", "Cloud: AWS, Docker"), "c4": ("missing", ""), **changes}
    return {"skim": {"role": "Backend engineer", "remember": ["checkout"], "doubt": "no Kubernetes"},
            "verdicts": [{"id": i, "verdict": v, "quote": q, "why": ""} for i, (v, q) in verdicts.items()], "missed": []}


def points(cv=CV, **changes):
    return {p.id: p for p in cv_review.judge(CRITERIA, review(**changes), cv, MASTER)}


class JudgeTest(unittest.TestCase):
    def test_quoted_proof_is_shown_and_a_skills_line_is_only_listed(self):
        got = points()
        self.assertEqual(got["c1"].status, "shown")
        self.assertEqual(got["c3"].status, "listed")

    def test_invented_quote_does_not_count(self):
        self.assertEqual(points(c1=("meets", "five years of Python at Google"))["c1"].status, "unclear")
        self.assertEqual(points(c1=("meets", ""))["c1"].status, "unclear")

    def test_fix_comes_from_the_master_and_the_rest_is_a_gap(self):
        got = points()
        self.assertEqual(got["c3"].unused, ["Moved 6 services to AWS ECS and RDS."])
        self.assertEqual(got["c4"].unused, ["Led a team of 3 for two months."])
        self.assertEqual((got["c2"].unused, got["c2"].used), ([], []))

    def test_a_master_line_already_on_the_cv_is_a_reword(self):
        got = points(c1=("unclear", ""))["c1"]
        self.assertEqual(got.unused, [])
        self.assertEqual(len(got.used), 1)

    def test_a_skill_with_no_work_behind_it_is_a_question(self):
        master = MASTER.replace("AWS, Docker", "AWS, Docker, Kubernetes")
        got = {p.id: p for p in cv_review.judge(CRITERIA, review(), CV, master)}
        self.assertEqual((got["c2"].skills, got["c2"].unused), (["Kubernetes"], []))
        self.assertEqual(points()["c2"].skills, [])

    def test_missing_or_unknown_verdict_stops(self):
        incomplete = review()
        incomplete["verdicts"].pop()
        for bad in (incomplete, review(c1=("probably", "")), {}, []):
            with self.assertRaises(cv_review.ReviewError):
                cv_review.judge(CRITERIA, bad, CV, MASTER)

    def test_lost_since_the_last_review(self):
        now = list(points(c1=("missing", "")).values())
        self.assertEqual([p.id for p in cv_review.lost_since(now, review())], ["c1"])

    def test_same_line_judged_differently_is_borderline(self):
        quote = "built it in Python, handling 40,000 orders a month"
        now = list(points().values())
        self.assertEqual([p.id for p in cv_review.borderline(now, review(c1=("unclear", "built it in Python")), CV)], ["c1"])
        self.assertEqual(cv_review.borderline(now, review(c1=("meets", quote)), CV), [])
        self.assertEqual(cv_review.borderline(now, review(c1=("unclear", "Cloud: AWS")), CV), [])

    def test_borderline_leaves_room_for_an_edited_line(self):
        now = list(points().values())
        out = cv_review.render(now, review(), [], cv_review.Ui(), now[:1])
        self.assertIn("Borderline unless you edited its line", out)

    def test_an_empty_earlier_review_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = {"cv": CV, "posting": POSTING, "criteria": json.dumps(CRITERIA), "review": json.dumps(review()),
                     "master": MASTER, "previous": "{}"}
            args = ["check"]
            for name, text in files.items():
                Path(tmp, name).write_text(text, encoding="utf-8")
                args += [f"--{name}", str(Path(tmp, name))]
            err = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                self.assertEqual(cv_review.main(args), 2)
        self.assertIn("no list of verdicts", err.getvalue())

    def test_suggested_line_names_the_word_that_matched(self):
        out = cv_review.render(list(points().values()), review(), [], cv_review.Ui())
        self.assertIn("(has: AWS) Moved 6 services", out)


class CriteriaTest(unittest.TestCase):
    def test_quote_must_be_in_the_posting(self):
        cv_review.check_criteria(CRITERIA, POSTING)
        cv_review.check_criteria([{**CRITERIA[0], "quote": "You'll need ... Python"}], POSTING)  # straight quote, skip
        with self.assertRaisesRegex(cv_review.ReviewError, "not in the posting"):
            cv_review.check_criteria([{**CRITERIA[0], "quote": "5+ years with Rust"}], POSTING)

    def test_bad_criteria(self):
        for bad in ([], {}, ["x"], [CRITERIA[0], CRITERIA[0]], [{**CRITERIA[0], "kind": "maybe"}],
                    [{**CRITERIA[0], "terms": "Python"}],
                    [{**CRITERIA[0], "id": f"c{i}"} for i in range(cv_review.MAX_CRITERIA + 1)]):
            with self.assertRaises(cv_review.ReviewError):
                cv_review.check_criteria(bad, POSTING)


class CommandTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for name, text in (("cv.md", CV), ("posting.txt", POSTING), ("master.md", MASTER),
                           ("criteria.json", json.dumps(CRITERIA)),
                           ("r.json", f"```json\n{json.dumps(review())}\n```")):
            (self.dir / name).write_text(text, encoding="utf-8")

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cv_review.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def files(self):
        return ["--cv", self.dir / "cv.md", "--posting", self.dir / "posting.txt", "--criteria", self.dir / "criteria.json"]

    def test_packet_has_no_master_facts(self):
        code, _, _ = self.run_main("packet", *self.files(), "-o", self.dir / "review" / "packet.md")
        text = (self.dir / "review" / "packet.md").read_text(encoding="utf-8")
        self.assertEqual(code, 0)
        self.assertIn("40,000 orders a month", text)
        self.assertNotIn("**", text)
        self.assertNotIn("Led a team of 3", text)

    def test_check_reads_fenced_json_and_reports(self):
        code, out, _ = self.run_main("check", *self.files(), "--review", self.dir / "r.json", "--master",
                                     self.dir / "master.md")
        self.assertEqual(code, 1)
        self.assertIn("gap: no master CV line has Kubernetes", out)
        self.assertIn("add?    (has: AWS) Moved 6 services", out)
        self.assertIn("Must-haves not shown: 2. With a master CV line to read: 1. With none: 1.", out)

    def test_bad_json_is_an_error(self):
        (self.dir / "r.json").write_text("not json", encoding="utf-8")
        code, _, err = self.run_main("check", *self.files(), "--review", self.dir / "r.json", "--master",
                                     self.dir / "master.md")
        self.assertEqual(code, 2)
        self.assertIn("not valid JSON", err)

    def test_gaps_counts_the_last_review_of_each_application(self):
        for name, last in (("acme-dev", review()), ("ferncroft-dev", review(c4=("meets", "x")))):
            folder = self.dir / "applications" / name / "review"
            folder.mkdir(parents=True)
            (folder / "criteria.json").write_text(json.dumps(CRITERIA), encoding="utf-8")
            (folder / "review-1.json").write_text(json.dumps(review(c1=("missing", ""))), encoding="utf-8")
            (folder / "review-2.json").write_text(json.dumps(last), encoding="utf-8")
        code, out, _ = self.run_main("gaps", self.dir / "applications")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"Kubernetes\s+2\s+2\s+acme-dev, ferncroft-dev")
        self.assertNotIn("Python", out)
        self.assertNotIn("Led a team", out)  # asked for and missing only once


class WholeWordTest(unittest.TestCase):
    def test_a_quote_must_be_whole_words(self):
        self.assertFalse(cv_review.quoted_in("Java", "Built it in JavaScript"))
        self.assertFalse(cv_review.quoted_in("C", "Wrote C++"))
        self.assertTrue(cv_review.quoted_in("Java.", "Built it in Java, then left"))

    def test_a_quote_over_two_lines_has_a_section(self):
        cv = "# Sam\n\n## Experience\n\n- Built a queue\n  in Go\n\n## Skills\n\nGo\n"
        self.assertEqual(cv_review.section_of("Built a queue in Go", cv), "experience")


if __name__ == "__main__":
    unittest.main()
