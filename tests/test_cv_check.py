import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "job-outreach"
sys.path.insert(0, str(SKILL / "scripts"))
import cv_check

EXAMPLE = (SKILL / "examples" / "example-cv.md").read_text(encoding="utf-8")


def rules(cv, **kw):
    findings, stats = cv_check.check(cv, **kw)
    return [(f.level, f.rule) for f in findings], stats


class ExampleTest(unittest.TestCase):
    def test_example_cv_has_no_errors(self):
        found, stats = rules(EXAMPLE, keywords=["Python", "PostgreSQL", "AWS", "Docker", "payments"],
                             max_years=3, max_pages=1)
        self.assertEqual([r for r in found if r[0] == "error"], [])
        self.assertEqual(stats["keywords_missing"], [])  # "payments" matches "payment"


class AiWordTest(unittest.TestCase):
    def test_two_different_ai_words_warn_and_contrasts_do_not(self):
        one = EXAMPLE + "\n- Built a robust queue, not a slow one.\n- Built an API, not a UI.\n"
        self.assertNotIn(("warning", "ai-tell"), rules(one)[0])
        self.assertIn(("warning", "ai-tell"), rules(one + "- Showcased the results.\n")[0])


class TruthTest(unittest.TestCase):
    """The master CV is the example, and the tailored CV is the example with one claim changed."""

    def found(self, old, new, master=EXAMPLE):
        self.assertIn(old, EXAMPLE)
        return rules(EXAMPLE.replace(old, new), master=master)[0]

    def test_unchanged_cv_is_clean(self):
        self.assertEqual({r for _, r in rules(EXAMPLE, master=EXAMPLE)[0]} & {"changed-entry", "wrong-job", "lost-limit"},
                         set())

    def test_changed_title_or_date_is_an_error(self):
        self.assertIn(("error", "changed-entry"), self.found("### Junior Developer", "### Senior Developer"))
        self.assertIn(("error", "changed-entry"), self.found("Jan 2023 – Dec 2023", "Jan 2022 – Dec 2023"))

    def test_skill_or_number_moved_to_another_job_warns(self):
        self.assertIn(("warning", "wrong-job"), self.found("3 marketplaces in Django", "3 marketplaces in FastAPI"))
        self.assertIn(("warning", "wrong-job"), self.found("5,000 orders a day", "40,000 orders a day"))

    def test_dropped_limit_warns(self):
        master = EXAMPLE.replace("Built admin tools for refunds", "Built admin tools (pre-release) for refunds")
        self.assertIn(("warning", "lost-limit"), rules(EXAMPLE, master=master)[0])
        self.assertNotIn(("warning", "lost-limit"), rules(master, master=master)[0])


class LeadTest(unittest.TestCase):
    """Paid work goes before a personal project that shows the same thing."""

    MASTER = EXAMPLE.replace("## Skills", "## Projects\n\n- **Queue Lab:** a job queue in Go and PostgreSQL.\n"
                                          "- **Map Tiles:** a tile server in Rust.\n\n## Skills")

    def found(self, lead, keywords, cv=EXAMPLE, **kw):
        return {f.rule: f.detail for f in cv_check.check(cv, master=self.MASTER, keywords=keywords, lead=lead, **kw)[0]
                if f.rule in ("paid-proof", "paid-first", "stronger-line", "lead-proof")}

    def test_a_project_that_paid_work_can_replace(self):
        found = self.found("Queue Lab; Checkout service", ["PostgreSQL"])
        self.assertEqual(set(found), {"paid-proof"})
        self.assertIn("Backend Engineer", found["paid-proof"])

    def test_a_project_that_shows_more_may_lead(self):
        self.assertEqual(self.found("Queue Lab", ["Go", "PostgreSQL"]), {})
        self.assertEqual(self.found("Map Tiles", ["Rust"]), {})

    def test_paid_work_or_no_lead_says_nothing(self):
        for lead in ("Checkout service", "Paylane invoicing", "checkout service, Queue Lab", "Python and PostgreSQL", ""):
            with self.subTest(lead):
                self.assertEqual(self.found(lead, ["PostgreSQL"]), {})

    def test_a_lead_that_is_not_in_the_cv(self):
        self.assertEqual(set(self.found("Weather balloon", ["PostgreSQL"])), {"lead-proof"})

    def test_projects_before_experience(self):
        early = EXAMPLE.replace("## Experience", "## Projects\n\n- **Queue Lab:** a job queue.\n\n## Experience")
        self.assertEqual(set(self.found("", [], cv=early, max_years=3)), {"paid-first"})
        self.assertEqual(self.found("", [], cv=early, max_years=1), {})

    def test_a_later_bullet_that_shows_more(self):
        self.assertEqual(set(self.found("", ["Docker", "AWS", "ECS"])), {"stronger-line"})


class ReviewerDoubtTest(unittest.TestCase):
    """What makes a reviewer, or a check for fake applicants, stop: names, dates and skills that do not add up."""

    def details(self, cv, rule, **kw):
        return [f.detail for f in cv_check.check(cv, **kw)[0] if f.rule == rule]

    def test_a_name_on_the_form_that_the_cv_does_not_have(self):
        answers = "## First Name\nSam\n\n## Last Name / Surname\nOtieno\n\n## Company name\nPaylane\n\n## Preferred name\nSammy\n"
        self.assertEqual(len(self.details(EXAMPLE, "name", answers=answers)), 1)
        self.assertIn("Otieno", self.details(EXAMPLE, "name", answers=answers)[0])
        for same in ("## Full name\nsam rivera\n", "## What is your legal first and last name?\n\nSam Rivera\n", "## Why us?\nOtieno\n", ""):
            self.assertEqual(self.details(EXAMPLE, "name", answers=same), [])
        self.assertEqual(self.details(EXAMPLE.replace("# Sam Rivera", "# S\u00e1m Rivera"), "name", answers="## Name\nSam Rivera\n"), [])

    def test_two_jobs_over_the_same_months(self):
        self.assertEqual(self.details(EXAMPLE, "overlap"), [])
        both = EXAMPLE.replace("Jan 2023 \u2013 Dec 2023", "Jan 2023 \u2013 Jun 2024")
        self.assertEqual(len(self.details(both, "overlap")), 1)
        self.assertEqual(self.details(both.replace("### Junior Developer", "### Junior Developer (part-time)"), "overlap"), [])
        self.assertEqual(self.details(EXAMPLE.replace("Jan 2023 \u2013 Dec 2023", "Jan 2023 \u2013 Jan 2024"), "overlap"), [])

    def test_a_skill_that_is_only_listed(self):
        self.assertEqual(self.details(EXAMPLE, "only-listed", keywords=["Python", "AWS"]), [])
        found = self.details(EXAMPLE, "only-listed", keywords=["Redis", "Kubernetes"])
        self.assertEqual(len(found), 1)  # Kubernetes is a gap, reported as one
        self.assertIn("Redis", found[0])
        cv = EXAMPLE.replace("- Containerized 6 services with Docker and moved them to AWS ECS and RDS.\n", "")
        self.assertIn("bring that one in", self.details(cv, "only-listed", keywords=["Docker"], master=EXAMPLE)[0])


class LayoutTest(unittest.TestCase):
    def test_missing_contact_and_sections(self):
        found, _ = rules("# Sam\n\n## Summary\n\nText.\n")
        self.assertIn(("error", "contact"), found)
        self.assertEqual(sum(r == ("error", "headings") for r in found), 3)  # experience, skills, education

    def test_tables_images_and_odd_headings(self):
        cv = EXAMPLE + "\n## My Journey\n\n| a | b |\n|---|---|\n\n![photo](me.png)\n"
        found, _ = rules(cv)
        self.assertIn(("error", "layout"), found)
        self.assertEqual(sum(r == ("error", "layout") for r in found), 2)
        self.assertIn(("warning", "headings"), found)

    def test_double_brackets(self):
        found, _ = rules(EXAMPLE.replace("Amazon Web Services (AWS), ECS, RDS", "Amazon Web Services (AWS) (ECS, RDS)"))
        self.assertIn(("warning", "wording"), found)
        self.assertNotIn(("warning", "wording"), rules(EXAMPLE)[0])

    def test_references_and_personal_details(self):
        found, _ = rules(EXAMPLE + "\nDate of birth: 1 Jan 2000\n\nReferences available upon request.\n")
        self.assertIn(("warning", "filler"), found)
        self.assertIn(("warning", "personal"), found)

    def test_mixed_dates(self):
        found, _ = rules(EXAMPLE + "\n03/2021 - 05/2022\n")
        self.assertIn(("warning", "dates"), found)

    def test_page_limit(self):
        long_cv = EXAMPLE + "\n" + "- Built a thing with a number 5 and more words here.\n" * 80
        found, stats = rules(long_cv, max_pages=1)
        self.assertIn(("error", "length"), found)
        self.assertGreater(stats["pages"], 1)


class ContentTest(unittest.TestCase):
    def test_weak_bullets_and_first_person(self):
        cv = EXAMPLE.replace("- Built admin tools", "- Responsible for admin tools I built")
        found, _ = rules(cv)
        self.assertGreaterEqual(sum(r == ("warning", "bullet") for r in found), 2)

    def test_filler_and_years(self):
        cv = EXAMPLE.replace("Backend engineer with 3 years", "Results-driven backend engineer with about 4 years")
        found, _ = rules(cv, max_years=3)
        self.assertIn(("error", "filler"), found)
        self.assertEqual(sum(r == ("error", "years") for r in found), 2)  # hedged, and above 3

    def test_keywords_addable_vs_gap(self):
        cv = EXAMPLE.replace(", Redis", "")
        master = EXAMPLE
        found, stats = rules(cv, keywords=["Redis", "Kubernetes"], master=master)
        self.assertIn(("error", "keyword"), found)        # Redis is in the master: add it
        self.assertIn(("warning", "keyword-gap"), found)  # Kubernetes is nowhere: a gap
        self.assertEqual(stats["keywords_missing"], ["Redis", "Kubernetes"])

    def test_keyword_matching(self):
        self.assertTrue(cv_check.term_in("C#", "Wrote C# services"))
        self.assertFalse(cv_check.term_in("C", "Wrote C# services"))
        self.assertTrue(cv_check.term_in("Node.js", "APIs in Node.js"))
        self.assertTrue(cv_check.term_in("payments", "payment provider"))
        self.assertFalse(cv_check.term_in("Java", "JavaScript only"))

    def test_numbers_must_come_from_master(self):
        found, _ = rules(EXAMPLE, master=EXAMPLE)
        self.assertNotIn(("error", "unsourced-number"), found)
        changed = EXAMPLE.replace("40,000 orders", "45,000 orders").replace("6 services", "9 services")
        found, _ = rules(changed, master=EXAMPLE)
        self.assertEqual(sum(r == ("error", "unsourced-number") for r in found), 2)

    def test_bullets_without_numbers_under_any_experience_heading(self):
        for heading in ("Experience", "Work Experience", "Employment"):
            cv = f"# Sam\n\n## {heading}\n\n- Built a thing\n- Ran a team\n\n## Skills\n\n- Python 3\n"
            self.assertIn(("warning", "numbers"), rules(cv)[0], heading)

    def test_stuffing(self):
        found, _ = rules(EXAMPLE + "\nPython Python Python Python Python\n", keywords=["Python"])
        self.assertIn(("warning", "stuffing"), found)


class MainTest(unittest.TestCase):
    def test_years_under_five_means_one_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp, "cv.md")
            p.write_text(EXAMPLE + "\n" + "- Built a thing with a number 5 and more words here.\n" * 60,
                         encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                code = cv_check.main([str(p), "--years", "3"])
        self.assertEqual(code, 1)
        self.assertIn("keep it to 1", out.getvalue())


class OrdinaryWordTest(unittest.TestCase):
    def test_a_skill_that_is_also_a_word_needs_its_capital(self):
        self.assertFalse(cv_check.term_in("Go", "ready to go live"))
        self.assertTrue(cv_check.term_in("Go", "Python, Go"))
        self.assertFalse(cv_check.term_in("REST", "the rest of the team"))
        self.assertTrue(cv_check.term_in("REST", "a REST API"))

    def test_a_term_is_found_across_a_line_break(self):
        self.assertTrue(cv_check.term_in("machine learning", "machine\nlearning"))

    def test_skills_with_the_colon_outside_the_bold(self):
        self.assertEqual(cv_check.skill_terms("## Skills\n\n**Languages**: Python, Go\n"), ["Python", "Go"])


if __name__ == "__main__":
    unittest.main()
