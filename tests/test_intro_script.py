import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "job-outreach" / "scripts"))
import intro_script

SCRIPT = ("Hi, I'm Sam Rivera. I build payment APIs. My checkout service handles 40,000 orders a day.\n\n"
          "Ferncroft is moving its billing to events, and I did that for a bookshop.")
SOURCES = """- Sam Rivera | master CV header
- I build payment APIs | master CV, Summary
- checkout service, 40000 orders a day | master CV, Experience
- Ferncroft is moving billing to events | posting
"""


def intro(script=SCRIPT, sources=SOURCES, limit="60 seconds"):
    return f"# Intro: Ferncroft, Platform Engineer\n- Limit: {limit}\n\n## Script\n{script}\n\n## Sources\n{sources}"


class IntroScriptTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def save(self, text):
        path = self.tmp / "intro.md"
        path.write_text(text, encoding="utf-8")
        return path

    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = intro_script.main(list(args))
        return code, out.getvalue()

    def test_fits(self):
        got = intro_script.check(intro())
        self.assertEqual((got["words"], got["seconds_estimated"], got["limit"]), (31, 14, 60))
        self.assertTrue(got["fits"])
        self.assertEqual(got["unsourced"], [])
        self.assertEqual(self.run_cli(str(self.save(intro())))[0], 0)

    def test_too_long(self):
        path = self.save(intro(limit="10 seconds"))
        self.assertFalse(intro_script.check(path)["fits"])
        code, out = self.run_cli(str(path))
        self.assertEqual(code, 1)
        self.assertIn("cut to 23 words", out)

    def test_seconds_wins_over_the_file(self):
        path = str(self.save(intro(limit="10 seconds")))
        code, out = self.run_cli(path, "--seconds", "30", "--format", "json")
        self.assertEqual((code, json.loads(out)["limit"]), (0, 30))
        self.assertEqual(self.run_cli(path, "--seconds", "30", "--wpm", "60")[0], 1)

    def test_limit_line(self):
        self.assertEqual(intro_script.check(intro(limit="2 minutes"))["limit"], 120)
        self.assertEqual(intro_script.check(intro(limit="not stated"))["limit"], 60)

    def test_unsourced_number_and_name(self):
        script = SCRIPT + " Quillstone's team cut costs 35% in 2024 with Kafka."
        got = intro_script.check(intro(script))
        self.assertEqual(got["unsourced"], ["35%", "2024", "Quillstone", "Kafka"])
        self.assertEqual(self.run_cli(str(self.save(intro(script))))[0], 1)

    def test_a_fact_without_a_source_does_not_count(self):
        got = intro_script.check(intro(SCRIPT + " I also use Kafka.", SOURCES + "- Kafka\n- Kafka |\n"))
        self.assertEqual(got["unsourced"], ["Kafka"])

    def test_sourced_names_and_sentence_openers_are_not_flagged(self):
        script = "Recently I moved Ferncroft's API to events. Building it was the fun part."
        self.assertEqual(intro_script.check(intro(script))["unsourced"], [])

    def test_read_script(self):
        self.assertEqual(intro_script.read_script(intro()), SCRIPT)
        self.assertEqual(intro_script.read_script("# Intro\n"), "")

    def test_nothing_to_read(self):
        self.assertEqual(self.run_cli(str(self.save(intro(""))))[0], 2)
        self.assertEqual(self.run_cli(str(self.tmp / "none.md"))[0], 2)


class LimitTests(unittest.TestCase):
    def test_ways_to_write_a_limit(self):
        for text, seconds in (("1:30", 90), ("1-2 minutes", 120), ("90 seconds", 90), ("1.5 min", 90), ("up to 2 minutes", 120),
                              ("60 seconds   (what the form allows)", 60), ("", 60)):
            self.assertEqual(intro_script.read_limit(f"- Limit: {text}\n"), seconds, text)
        with self.assertRaises(ValueError):
            intro_script.read_limit("- Limit: short\n")


if __name__ == "__main__":
    unittest.main()
