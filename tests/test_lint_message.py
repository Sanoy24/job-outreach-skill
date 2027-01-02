import io
import json
import re
import sys
import tempfile
import unittest
import unittest.mock
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "job-outreach" / "scripts"))
import lint_message as lm
import writing_rules

GOOD_EMAIL = """Subject: Backend Engineer (Python)

Hi Dana,

Your post says the team is rebuilding invoicing on Postgres. I spent last year on a checkout service
handling about 40,000 orders a month, mostly Python and PostgreSQL. Is the role still open to
someone in UTC+3?

Sam
"""


def rules(text, channel, **kw):
    findings, _ = lm.lint(text, channel, **kw)
    return [(f.level, f.rule) for f in findings]


class FormAnswersTest(unittest.TestCase):
    def test_questions_as_headings_are_not_linted(self):
        text = "## What are you passionate about after 9 years?\n\nI built a checkout service.\n"
        self.assertEqual(rules(text, "form", sources=["checkout"], max_years=3), [])

    def test_answers_under_headings_are_linted(self):
        text = "## Why you?\n\nI am passionate about 77 things.\n"
        found = rules(text, "form", sources=["checkout"])
        self.assertIn(("error", "banned-phrase"), found)
        self.assertIn(("error", "unsourced-number"), found)

    def test_machine_written_phrases_warn(self):
        for text in ("It is not just a queue but a platform.", "Your mission resonates with me.",
                     "This experience taught me patience.", "What excites me is scale.", "I made it seamless."):
            with self.subTest(text=text):
                self.assertIn(("warning", "ai-tell"), rules(text, "form"))

    def test_plain_negation_is_fine(self):
        self.assertEqual(rules("I did not write the UI. I wrote the API.", "form"), [])


class ShapeAndWordTest(unittest.TestCase):
    def details(self, text, channel="form"):
        findings, _ = lm.lint(text, channel)
        return [f.detail for f in findings if f.rule == "ai-tell"]

    def test_ai_words_and_contrasts_warn_once_each(self):
        text = ("The work showcases a robust ledger. Additionally, it was crucial in a pivotal quarter,\n"
                "underscoring the billing landscape.\n\n"
                "I built the ledger, not the dashboard. I fixed the queue, not the cron job. "
                "I own the API, not\nthe UI.")
        words, contrast = self.details(text)
        for word in ("showcases", "robust", "additionally", "crucial", "pivotal", "underscoring", "landscape"):
            self.assertIn(word, words)
        self.assertIn("3 sentences", contrast)
        self.assertIn('"I own the API, not the UI."', contrast)
        self.assertTrue(all(level == "warning" for level, rule in rules(text, "form") if rule == "ai-tell"))

    def test_one_of_each_is_fine(self):
        for text in ("I did not write the UI. I wrote the API.",
                     "I built the ledger, not the dashboard.",
                     "I wrote a robust parser. Its robustness held up.",
                     "The hardest part was the refunds.",
                     "I fixed it, not Dana, and shipped it. I own it, not them, since May."):
            with self.subTest(text=text):
                self.assertEqual(rules(text, "form"), [])

    def test_hard_part_twice(self):
        text = "The hardest part was retries.\n\nThe interesting part\nis the ledger."
        (detail,) = self.details(text)
        self.assertIn('"The interesting part"', detail)

    def test_lesson_endings_warn_on_the_first(self):
        for text in ("What I took from it was patience.", "That is the real win.", "That's what\nmatters.",
                     "The lesson was to test first.", "In the end it showed me that retries count."):
            with self.subTest(text=text):
                self.assertEqual(len(self.details(text)), 1)

    def test_no_double_warning_and_wrapped_lines(self):
        self.assertEqual(len(self.details("Your goal aligns with my work.")), 1)
        self.assertEqual(len(self.details("I made it seamless at the intersection\nof two teams.")), 2)
        self.assertEqual(self.details("It aligned with the audit and enhanced it.")[0].count(","), 1)

    def test_questions_add_nothing(self):
        text = ("## Which robust, crucial work was the hardest part, not the easiest?\nI built a ledger, not a UI.\n"
                "## What was the hardest part, not the easiest?\nThe hardest part was refunds.")
        self.assertEqual(rules(text, "form"), [])


class CleanDraftTest(unittest.TestCase):
    def test_good_email_passes(self):
        self.assertEqual(rules(GOOD_EMAIL, "email"), [])

    def test_example_card_messages_pass(self):
        card = (ROOT / "skills/job-outreach/examples/example-card.md").read_text(encoding="utf-8")
        blocks = re.findall(r"\*\*Message\*\* \((.*?),.*?\n\n```\n(.*?)\n```", card, re.DOTALL)
        self.assertEqual(len(blocks), 2)
        for label, text in blocks:
            channel = "email" if label == "email" else "form"
            self.assertEqual(rules(text, channel, max_years=3), [], label)


class HardRuleTest(unittest.TestCase):
    def test_email_needs_subject_and_dm_has_none(self):
        self.assertIn(("error", "subject"), rules("Hi, quick note about the role.", "email"))
        self.assertIn(("error", "subject"), rules("Subject: Hi\n\nHello there.", "dm"))

    def test_word_limits(self):
        self.assertIn(("error", "length"), rules("Subject: Role\n\n" + "word " * 120, "email"))
        self.assertNotIn(("error", "length"), rules("Subject: Role\n\n" + "word " * 119, "email"))
        self.assertIn(("error", "length"), rules("word " * 100, "dm"))
        self.assertIn(("error", "length"), rules("word " * 60, "followup"))

    def test_note_character_limit_and_premium(self):
        note = "a" * 250
        self.assertIn(("error", "length"), rules(note, "note"))
        self.assertNotIn(("error", "length"), rules(note, "note", premium=True))

    def test_em_dash_is_error_spaced_dash_is_warning(self):
        self.assertIn(("error", "em-dash"), rules("I built it—fast.", "dm"))
        self.assertIn(("warning", "dash"), rules("I built it -- fast.", "dm"))
        self.assertEqual(rules("A well-known co-op.", "dm"), [])

    def test_bullets_except_forms(self):
        text = "Here is what I did:\n- Built X\n- Shipped Y"
        self.assertIn(("error", "bullets"), rules(text, "dm"))
        self.assertNotIn(("error", "bullets"), rules(text, "form"))

    def test_banned_phrases(self):
        for phrase in ["I'd love to chat.", "I would love to help.", "Would a 15-minute call make sense?",
                       "I'm passionate about APIs.", "It literally doubled.", "A world-class team."]:
            self.assertIn(("error", "banned-phrase"), rules(phrase, "dm"), phrase)

    def test_applied_claim_only_when_not_applied(self):
        text = "I applied through your form yesterday."
        self.assertIn(("error", "applied-claim"), rules(text, "dm", not_applied=True))
        self.assertNotIn(("error", "applied-claim"), rules(text, "dm"))

    def test_hedged_years(self):
        for text in ["I have about 3 years of backend work.", "Almost five years in Python.", "over 2 yrs"]:
            self.assertIn(("error", "years"), rules(text, "dm"), text)
        self.assertNotIn(("error", "years"), rules("I have 3 years of backend work.", "dm"))

    def test_inflated_years(self):
        self.assertIn(("error", "years"), rules("I have 5+ years of Python.", "dm", max_years=3))
        self.assertNotIn(("error", "years"), rules("I have 3 years of Python.", "dm", max_years=3))


class CoverLetterTest(unittest.TestCase):
    def test_example_cover_letter_passes(self):
        text = (ROOT / "skills/job-outreach/examples/example-cover-letter.md").read_text(encoding="utf-8")
        self.assertEqual(rules(text, "cover", max_years=3), [])

    def test_cliches_filler_and_length(self):
        found = rules("To whom it may concern, I am writing to express my interest. I am a results-driven "
                      "team player and I am confident that I would be a great fit.", "cover")
        self.assertEqual(sum(r == ("error", "cover-cliche") for r in found), 3)
        self.assertEqual(sum(r == ("error", "filler") for r in found), 2)
        self.assertIn(("warning", "length"), found)
        self.assertIn(("error", "length"), rules("word " * 251, "cover"))

    def test_generic_greeting_and_soft_filler(self):
        found = rules("Dear Hiring Manager, I leveraged Python.", "cover")
        self.assertIn(("warning", "greeting"), found)
        self.assertIn(("warning", "filler"), found)

    def test_filler_applies_to_messages_too(self):
        self.assertIn(("error", "filler"), rules("I have a proven track record in payments.", "dm"))
        self.assertEqual(rules("We use dynamic pricing.", "dm"), [])


class SourceNumbersTest(unittest.TestCase):
    MASTER = "Built checkout handling 40,000 orders a month at 99.9% uptime. Cut failures from 300 to 20."
    POSTING = "We run checkout for 14 marketplaces."

    def test_numbers_must_come_from_sources(self):
        ok = "Your 14 marketplaces need what I built: 40000 orders a month at 99.9% uptime."
        self.assertEqual(rules(ok, "dm", sources=[self.MASTER, self.POSTING]), [])
        bad = "I handled 45,000 orders a month and cut failures by 95%."
        found = rules(bad, "dm", sources=[self.MASTER, self.POSTING])
        self.assertEqual(sum(r == ("error", "unsourced-number") for r in found), 2)

    def test_no_sources_means_no_check(self):
        self.assertEqual(rules("I handled 45,000 orders.", "dm"), [])

    def test_cli_source_and_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            master = Path(tmp, "cv.md")
            master.write_text(self.MASTER, encoding="utf-8")
            profile = Path(tmp, "profile.md")
            profile.write_text("Total professional experience in years: 3\n", encoding="utf-8")
            code, out, _ = MainTest.run_main(MainTest(), ["--channel", "dm", "--source", str(master),
                                             "--profile", str(profile)], "3 years, 40,000 orders, 7 teams.")
        self.assertEqual(code, 1)
        self.assertIn('"7"', out)
        self.assertNotIn('"3"', out)


class WarningTest(unittest.TestCase):
    def test_template_phrases(self):
        self.assertIn(("warning", "template-phrase"), rules("I hope this email finds you well.", "dm"))

    def test_questions(self):
        self.assertIn(("warning", "questions"), rules("Is it open? Is it remote?", "dm"))
        self.assertNotIn(("warning", "questions"), rules("Is it open?", "dm"))

    def test_note_asks(self):
        self.assertIn(("warning", "note-ask"), rules("Saw your post. Can we hop on a chat about the role?", "note"))
        self.assertEqual(rules("Enjoyed your post on Postgres partitioning. Would be glad to connect.", "note"), [])

    def test_bump_followup(self):
        self.assertIn(("warning", "bump"), rules("Just bumping this up in your inbox.", "followup"))

    def test_long_sentence(self):
        self.assertIn(("warning", "long-sentence"), rules(" ".join(["word"] * 31) + ".", "form"))


class ProfileYearsTest(unittest.TestCase):
    def years(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp, "profile.md")
            p.write_text(text, encoding="utf-8")
            return writing_rules.profile_years(str(p))

    def test_same_line_next_line_and_table(self):
        head = "## Experience\n\nTotal professional experience in years (be exact, never round up):"
        self.assertEqual(self.years(head + " 3\n"), 3)
        self.assertEqual(self.years(head + "\n\n2.5\n"), 2.5)
        self.assertIsNone(self.years(head + "\n\n| 03/2021 | Acme | Eng |\n"))
        self.assertIsNone(self.years("# Profile\n"))

    def test_template_has_no_years(self):
        template = ROOT / "skills/job-outreach/templates/profile.template.md"
        self.assertIsNone(writing_rules.profile_years(str(template)))


class MainTest(unittest.TestCase):
    def run_main(self, argv, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = lm.main(argv, stdin=io.StringIO(stdin))
        return code, out.getvalue(), err.getvalue()

    def test_exit_codes_and_text(self):
        code, out, _ = self.run_main(["--channel", "email"], GOOD_EMAIL)
        self.assertEqual(code, 0)
        self.assertIn("OK: no problems found.", out)
        code, out, _ = self.run_main(["--channel", "dm"], "I'd love to chat—soon.")
        self.assertEqual(code, 1)
        self.assertIn("error: banned-phrase", out)

    def test_warnings_only_exit_0_and_json(self):
        code, out, _ = self.run_main(["--channel", "dm", "--format", "json"], "Is it open? Is it remote?")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["stats"]["questions"], 2)
        self.assertEqual(data["findings"][0]["rule"], "questions")

    def test_stdin_is_read_as_utf8(self):
        fake_stdin = io.TextIOWrapper(io.BytesIO("Hi — there.".encode()), encoding="cp1252")
        out = io.StringIO()
        with unittest.mock.patch.object(sys, "stdin", fake_stdin), redirect_stdout(out):
            code = lm.main(["--channel", "dm"])
        self.assertEqual(code, 1)
        self.assertIn("em-dash", out.getvalue())

    def test_years_flag(self):
        code, out, _ = self.run_main(["--channel", "dm", "--years", "3"], "I bring 6 years of Go.")
        self.assertEqual(code, 1)
        self.assertIn("profile says 3", out)

    def test_profile_and_empty_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp, "profile.md")
            p.write_text("Total professional experience in years: 3\n", encoding="utf-8")
            code, out, _ = self.run_main(["--channel", "dm", "--profile", str(p)], "I bring 6 years of Go.")
        self.assertEqual(code, 1)
        self.assertIn("profile says 3", out)
        self.assertEqual(self.run_main(["--channel", "dm"], "  \n")[0], 2)


class MoreYearsTest(unittest.TestCase):
    def levels(self, text):
        found = [*writing_rules.excess_years_findings(text, 3.5), *writing_rules.hedged_years_findings(text, "")]
        return [f.level for f in found]

    def test_words_hyphens_and_decimals(self):
        self.assertEqual(self.levels("I have 3.5 years of Go"), [])
        for text in ("ten years of Python", "a 10-year career", "4.5 years in backend work"):
            self.assertEqual(self.levels(text), ["error"], text)

    def test_years_of_something_else_are_only_a_warning(self):
        for text in ("moved a 10-year-old codebase", "over 2 years of data", "a 12 year contract"):
            self.assertEqual(self.levels(text), ["warning"], text)

    def test_a_file_saved_by_notepad_is_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.md"
            path.write_bytes(b"\xef\xbb\xbfTotal professional experience in years: 4")
            self.assertEqual(writing_rules.profile_years(str(path)), 4)


class FounderEmailExampleTest(unittest.TestCase):
    def test_the_example_in_the_workflow_passes_with_its_own_evidence(self):
        workflow = Path(lm.__file__).resolve().parent.parent / "workflows" / "founder-email.md"
        evidence, email = re.findall(r"```text\n(.*?)```", workflow.read_text(encoding="utf-8"), re.DOTALL)
        findings, stats = lm.lint(email, "email", sources=[evidence])
        self.assertEqual(findings, [], stats)


if __name__ == "__main__":
    unittest.main()
