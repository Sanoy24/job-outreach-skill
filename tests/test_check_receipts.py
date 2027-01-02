import http.client
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from email.message import Message
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "job-outreach" / "scripts"))
import check_receipts as cr
import cv_markdown

URL = "https://x.example/p"


def page(text: str = "", final: str = URL, error: Exception | None = None):
    def get(url: str) -> tuple[str, str]:
        if error:
            raise error
        return final, text
    return get


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(URL, code, "", Message(), None)


class CheckLinkTest(unittest.TestCase):
    def status(self, claim: str, get) -> str:
        return cr.check_link(claim, URL, get).status

    def test_numbers_must_be_on_the_page(self):
        claim = "handles 40,000 orders a month"
        self.assertEqual(self.status(claim, page("<p>40000 orders</p>")), "ok")
        self.assertEqual(self.status(claim, page("<p>many orders</p>")), "warn")
        self.assertEqual(self.status(claim, page("<script>var n = 40000</script>")), "warn")
        self.assertEqual(self.status("built the importer", page("<p>hi</p>")), "ok")

    def test_failures(self):
        for error, status in ((http_error(404), "no"), (http_error(500), "no"), (http_error(999), "unclear"),
                              (http_error(403), "unclear"), (TimeoutError(), "unclear"),
                              (urllib.error.URLError("no such host"), "no")):
            with self.subTest(error=repr(error)):
                self.assertEqual(self.status("x", page(error=error)), status)

    def test_login_wall(self):
        self.assertEqual(self.status("x", page(final="https://x.example/login?next=p")), "no")


class PageTest(unittest.TestCase):
    def test_claims_and_links(self):
        text = "# Sam\nIntro https://no.example\n- **Checkout:** 40,000 orders. [Case](https://a.example/x)\n- Bare claim\n* See https://b.example/y.\n"
        self.assertEqual(cr.read_claims(text), [("Checkout: 40,000 orders", ["https://a.example/x"]), ("Bare claim", []),
                                                ("See", ["https://b.example/y"])])

    def test_claim_without_a_link_fails(self):
        self.assertEqual([r.status for r in cr.check_page("- Bare claim\n", page())], ["no"])

    def test_template_has_only_linked_claims_and_renders(self):
        text = (ROOT / "skills/job-outreach/templates/receipts.template.md").read_text(encoding="utf-8")
        self.assertTrue(all(urls for _, urls in cr.read_claims(text)))
        self.assertEqual(cv_markdown.parse(text)[1], "Your Name")


class MainTest(unittest.TestCase):
    def run_cli(self, text: str, *args: str) -> tuple[int, str, str]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipts.md"
            path.write_text(text, encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = cr.main([str(path), *args], get_page=page("40000"))
        return code, out.getvalue(), err.getvalue()

    def test_exit_codes(self):
        self.assertEqual(self.run_cli(f"- 40,000 orders [a]({URL})\n")[0], 0)
        self.assertEqual(self.run_cli("- no link\n")[0], 1)
        code, _, err = self.run_cli("no bullets\n")
        self.assertEqual(code, 2)
        self.assertIn("no bullets", err)

    def test_json(self):
        data = json.loads(self.run_cli(f"- 40,000 orders [a]({URL})\n", "--format", "json")[1])
        self.assertEqual((data[0]["status"], data[0]["url"]), ("ok", URL))


class AddressTest(unittest.TestCase):
    def test_addresses_in_brackets_and_bold(self):
        def urls(text):
            return cr.read_claims(f"- {text}\n")[0][1]
        self.assertEqual(urls("Built it (https://x.example/a)."), ["https://x.example/a"])
        self.assertEqual(urls("**https://x.example/a**"), ["https://x.example/a"])
        self.assertEqual(urls("[Ruby](https://x.example/Ruby_(language))"), ["https://x.example/Ruby_(language)"])

    def test_an_answer_that_breaks_off_or_takes_too_long_is_unclear(self):
        for error in (http.client.IncompleteRead(b""), urllib.error.URLError(TimeoutError("timed out"))):
            self.assertEqual(cr.check_link("Claim", URL, page(error=error)).status, "unclear")


if __name__ == "__main__":
    unittest.main()
