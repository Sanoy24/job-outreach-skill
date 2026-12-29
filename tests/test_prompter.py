import io
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "job-outreach" / "scripts"))
import prompter

INTRO = """# Intro: Ferncroft, Platform Engineer
- Limit: 60 seconds

## Script
Hello, my name is Sam Rivera.
I build checkout services.

Thank you for watching.

## Sources
- Builds checkout services | master CV
"""


class PrompterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def script(self, text=INTRO, name="intro.md"):
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def run_cli(self, *args):
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = prompter.main(list(args))
        return code, err.getvalue()

    def test_reads_only_the_script_section(self):
        title, paragraphs = prompter.read_script(self.script())
        self.assertEqual(title, "Ferncroft, Platform Engineer")
        self.assertEqual(paragraphs, ["Hello, my name is Sam Rivera. I build checkout services.",
                                      "Thank you for watching."])

    def test_no_script_heading_uses_the_file_without_its_title(self):
        title, paragraphs = prompter.read_script(self.script("# Notes\n\nHello there.\n\nGoodbye.\n"))
        self.assertEqual((title, paragraphs), ("Notes", ["Hello there.", "Goodbye."]))
        self.assertEqual(prompter.read_script(self.script("Just this.\n")), ("intro", ["Just this."]))

    def test_page_loads_nothing(self):
        page = prompter.build([prompter.read_script(self.script())])
        self.assertNotRegex(page, r"https?://")
        self.assertIsNone(re.search(r"(src|href)\s*=|url\s*\(|@import|fetch\s*\(|XMLHttpRequest", page, re.IGNORECASE))
        self.assertIn("default-src 'none'", page)
        self.assertIn("Nothing is uploaded or recorded.", page)

    def test_script_text_is_escaped_and_kept_as_written(self):
        text = "# Intro: <b>Acme</b>, Dev\n\n## Script\n<script>alert(1)</script> costs $words & $$\n"
        page = prompter.build([prompter.read_script(self.script(text))])
        self.assertEqual(page.count("<script>"), 1)
        self.assertNotIn("<b>", page)
        self.assertIn("<p>&lt;script&gt;alert(1)&lt;/script&gt; costs $words &amp; $$</p>", page)

    def test_several_files_make_several_sections(self):
        other = self.script("# Intro: Acme, Developer\n\n## Script\nHello Acme.\n", "other.md")
        output = self.tmp / "all.html"
        self.assertEqual(self.run_cli(self.script(), other, "-o", str(output))[0], 0)
        page = output.read_text(encoding="utf-8")
        self.assertEqual(page.count("<section>"), 2)
        self.assertLess(page.index("<h2>Ferncroft, Platform Engineer</h2>"), page.index("<h2>Acme, Developer</h2>"))
        self.assertIn('data-words="16"', page)

    def test_each_section_shows_its_limit(self):
        other = self.script("# Intro: Acme, Developer\n- Limit: 2 min\n\n## Script\nHello Acme.\n", "other.md")
        none = self.script("# Intro: Globex, Dev\n\n## Script\nHello Globex.\n", "none.md")
        output = self.tmp / "all.html"
        self.assertEqual(self.run_cli(self.script(), other, none, "-o", str(output))[0], 0)
        sections = output.read_text(encoding="utf-8").split("<section>")[1:]
        self.assertIn("Limit: 60 s", sections[0])
        self.assertIn("Limit: 120 s", sections[1])
        self.assertNotIn("Limit:", sections[2])

    def test_wpm_reaches_the_page(self):
        self.assertEqual(self.run_cli(self.script(), "--wpm", "90")[0], 0)
        page = (self.tmp / "prompter.html").read_text(encoding="utf-8")
        self.assertIn('data-wpm="90"', page)
        self.assertIn('<output id="time">0:09</output>', page)  # 14 words at 90 a minute

    def test_open(self):
        with mock.patch.object(prompter.webbrowser, "open") as opened:
            self.run_cli(self.script(), "--open")
        opened.assert_called_once_with((self.tmp / "prompter.html").resolve().as_uri())

    def test_errors(self):
        for args in ([str(self.tmp / "none.md")], [self.script("# Intro: Acme, Dev\n\n## Script\n\n## Sources\n")]):
            code, err = self.run_cli(*args)
            self.assertEqual(code, 2)
            self.assertIn("error:", err)
        path = self.script()
        self.assertEqual(self.run_cli(path, "-o", path)[0], 2)
        self.assertEqual(Path(path).read_text(encoding="utf-8"), INTRO)
        with self.assertRaises(SystemExit):
            self.run_cli(path, "--wpm", "0")


if __name__ == "__main__":
    unittest.main()
