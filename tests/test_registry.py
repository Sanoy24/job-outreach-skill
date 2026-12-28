import csv
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "job-outreach" / "scripts"))
import boards
import registry

RAW = "https://raw.example.test/{ats}/{name}"
FILES = {
    "ashby": {"a.ndjson": [
        {"ats": "ashby", "board": "AcmeLabs", "careers_url": "https://jobs.ashbyhq.com/AcmeLabs", "name": "Acme Labs",
         "added": "2026-11-16"},
        {"ats": "ashby", "board": "acmelabs", "name": "Acme Labs again", "added": "2026-12-01"},
        {"ats": "ashby", "board": "oldco", "name": "Old Co", "retired": "2026-12-02", "retired_reason": "gone"},
    ]},
    "greenhouse": {"b.ndjson": [
        {"ats": "greenhouse", "region": "us", "board": "betaworks", "name": "Beta Works", "added": "2026-11-18"},
        {"ats": "greenhouse", "region": "eu", "board": "BetaEU", "name": "Beta EU", "added": "2026-11-18"},
    ]},
    "lever": {"g.ndjson": [
        {"ats": "lever", "region": "eu", "board": "gamma", "name": "Gamma", "added": "2026-11-19"},
        {"ats": "workable", "board": "notreadable", "name": "Delta"},
    ]},
}


class FakeWeb:
    def __init__(self) -> None:
        self.calls = 0

    def get_json(self, url: str) -> list:
        self.calls += 1
        ats = url.rsplit("/", 1)[1]
        listing = [{"name": "README.md", "type": "file", "download_url": "x"}]
        return listing + [{"name": n, "type": "file", "download_url": RAW.format(ats=ats, name=n)}
                          for n in FILES[ats]]

    def get_text(self, url: str) -> str:
        self.calls += 1
        ats, name = url.split("/")[-2:]
        return "\n".join(json.dumps(e) for e in FILES[ats][name]) + "\nnot json\n"


def run(argv: list[str], web: FakeWeb) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = registry.main(argv, get_json=web.get_json, get_text=web.get_text)
    return code, out.getvalue(), err.getvalue()


class RegistryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.out = Path(self.dir.name) / "list.csv"

    def tearDown(self) -> None:
        self.dir.cleanup()

    def rows(self) -> list[dict]:
        with self.out.open(newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_saves_readable_boards_once_each(self) -> None:
        code, out, _ = run(["--out", str(self.out)], FakeWeb())
        self.assertEqual(code, 0)
        self.assertEqual([r["board"] for r in self.rows()],
                         ["ashby:AcmeLabs", "greenhouse:BetaEU", "greenhouse:betaworks", "lever-eu:gamma"])
        self.assertIn("Saved 4 boards", out)
        self.assertIn("CC BY 4.0", out)

    def test_fetch_boards_can_read_the_list(self) -> None:
        run(["--out", str(self.out)], FakeWeb())
        read = boards.read_companies(str(self.out))
        self.assertEqual(read[0], boards.Board("Acme Labs", "ashby", "AcmeLabs"))
        self.assertEqual(read[-1].ats, "lever-eu")

    def test_second_run_reuses_the_saved_copy(self) -> None:
        run(["--out", str(self.out)], FakeWeb())
        web = FakeWeb()
        code, out, _ = run(["--out", str(self.out)], web)
        self.assertEqual((code, web.calls), (0, 0))
        self.assertIn("Using the saved list", out)
        self.assertIn("4 boards", out)
        self.assertIn("CC BY 4.0", out)

    def test_old_copy_or_refresh_downloads_again(self) -> None:
        run(["--out", str(self.out)], FakeWeb())
        old = time.time() - 8 * 86400
        os.utime(self.out, (old, old))
        web = FakeWeb()
        run(["--out", str(self.out)], web)
        self.assertGreater(web.calls, 0)
        web = FakeWeb()
        run(["--out", str(self.out), "--refresh"], web)
        self.assertGreater(web.calls, 0)

    def test_failed_download_keeps_the_saved_copy(self) -> None:
        run(["--out", str(self.out)], FakeWeb())
        before = self.out.read_text(encoding="utf-8")

        class Broken(FakeWeb):
            def get_text(self, url: str) -> str:
                raise urllib.error.URLError("offline")

        code, _, err = run(["--out", str(self.out), "--refresh"], Broken())
        self.assertEqual(code, 1)
        self.assertIn("saved copy", err)
        self.assertEqual(self.out.read_text(encoding="utf-8"), before)
        self.assertFalse(self.out.with_name(self.out.name + ".tmp").exists())


if __name__ == "__main__":
    unittest.main()
