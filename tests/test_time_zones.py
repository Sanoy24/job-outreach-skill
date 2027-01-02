import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "job-outreach" / "scripts"))
import time_zones
from time_zones import overlap_line

SUMMER, WINTER = date(2026, 7, 15), date(2026, 1, 14)
MINE = "10:00 to 19:00, Monday to Friday"


def has_zones(*names):
    try:
        return all(ZoneInfo(n) for n in names)
    except ZoneInfoNotFoundError:
        return False


@unittest.skipUnless(has_zones("Europe/Berlin", "Asia/Kolkata", "Africa/Addis_Ababa"), "no time zone data")
class OverlapTests(unittest.TestCase):
    def test_summer_and_winter_differ(self):
        # Ethiopia has no clock changes and Berlin does, so the answer moves by an hour.
        summer = overlap_line("12:00 to 21:00", "UTC+3", "Europe/Berlin", day=SUMMER)
        winter = overlap_line("12:00 to 21:00", "UTC+3", "Europe/Berlin", day=WINTER)
        self.assertEqual(summer.line, "I overlap with your team 11 am to 5 pm Berlin time")
        self.assertEqual(winter.line, "I overlap with your team 10 am to 5 pm Berlin time")
        self.assertEqual((summer.hours, winter.hours), (6, 7))

    def test_half_hour_zone(self):
        got = overlap_line(MINE, "Asia/Kolkata", "Europe/Berlin", day=WINTER)
        self.assertEqual(got.line, "I overlap with your team 9 am to 2:30 pm Berlin time")
        self.assertEqual(got.hours, 5.5)
        self.assertEqual(overlap_line(MINE, "UTC+5:30", "Europe/Berlin", day=SUMMER).line,
                         "I overlap with your team 9 am to 3:30 pm Berlin time")

    def test_iana_candidate_zone(self):
        got = overlap_line(MINE, "Africa/Addis_Ababa", "Europe/Berlin", day=WINTER, label="Munich")
        self.assertEqual(got.line, "I overlap with your team 9 am to 5 pm Munich time")
        self.assertEqual(got.note, "")

    def test_no_overlap(self):
        got = overlap_line(MINE, "UTC+9", "UTC-8", day=WINTER)
        self.assertEqual((got.line, got.hours), ("", 0))
        self.assertIn("No overlap", got.note)

    def test_your_day_on_another_date(self):
        got = overlap_line("08:00 to 12:00", "UTC+12", "UTC-8", day=WINTER)
        self.assertEqual(got.line, "I overlap with your team noon to 4 pm UTC-8 time")

    def test_across_midnight(self):
        got = overlap_line("22:00 to 06:00", "UTC+0", "UTC+0", their_hours="23:00 to 07:00", day=WINTER)
        self.assertEqual((got.line, got.hours), ("I overlap with your team 11 pm to 6 am UTC+0 time", 7))

    def test_two_separate_pieces(self):
        got = overlap_line("20:00 to 12:00", "UTC+0", "UTC+0", day=WINTER)
        self.assertEqual(got.line, "I overlap with your team 9 am to noon UTC+0 time")
        got = overlap_line("15:00 to 11:00", "UTC+0", "UTC+0", day=WINTER)
        self.assertEqual(got.line, "I overlap with your team 9 to 11 am and 3 to 5 pm UTC+0 time")

    def test_ways_of_writing_hours(self):
        for text in ("9-5", "9am - 5pm", "09:00–17:00 weekdays", "1 to 5pm"):
            got = overlap_line(text, "UTC+0", "UTC+0", day=WINTER)
            self.assertTrue(got.line, text)
        self.assertEqual(overlap_line("1 to 5pm", "UTC+0", "UTC+0", day=WINTER).hours, 4)

    def test_only_the_start_says_am_or_pm(self):
        for text, want in (("9am to 5", 8), ("9am to 12", 3), ("1pm to 5", 4), ("9am to 17:00", 8)):
            self.assertEqual(overlap_line(text, "UTC+0", "UTC+0", day=WINTER).hours, want, text)
        self.assertEqual(overlap_line("9pm to 5", "UTC+0", "UTC+0", "21:00 to 05:00", day=WINTER).hours, 8)

    def test_missing_or_unreadable(self):
        for hours, zone in (("", "UTC+3"), ("flexible", "UTC+3"), ("10-13 and 15-19", "UTC+3"), (MINE, "")):
            got = overlap_line(hours, zone, "Europe/Berlin", day=WINTER)
            self.assertEqual((got.line, got.hours), ("", None), (hours, zone))
            self.assertTrue(got.note)

    def run_cli(self, profile_lines, *extra):
        with tempfile.TemporaryDirectory() as folder:
            profile = Path(folder) / "profile.md"
            profile.write_text(profile_lines, encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                code = time_zones.main(["--profile", str(profile), "--their-zone", "Europe/Berlin",
                                        "--date", "2026-01-14", *extra])
        return code, out.getvalue()

    def test_cli_reads_the_profile(self):
        code, out = self.run_cli("- Time zone (UTC offset): UTC+3\n- Working hours: 12:00 to 21:00\n",
                                 "--format", "json")
        self.assertEqual(code, 0)
        got = json.loads(out)
        self.assertEqual(got["line"], "I overlap with your team 10 am to 5 pm Berlin time")
        self.assertEqual(got["spans"], [["10:00", "17:00"]])

    def test_cli_unfilled_profile(self):
        for value in ("TODO", "", '(in your own time zone, for example "10:00 to 19:00")'):
            code, out = self.run_cli(f"- Time zone (UTC offset): UTC+3\n- Working hours: {value}\n")
            self.assertEqual(code, 2, value)
            self.assertIn("working hours", out)


class NoZoneDataTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(time_zones, "ZoneInfo", side_effect=ZoneInfoNotFoundError("gone"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_falls_back_to_the_offset_and_says_so(self):
        got = overlap_line(MINE, "UTC+3", "Europe/Berlin", day=SUMMER, their_utc="UTC+1")
        self.assertEqual(got.line, "I overlap with your team 9 am to 5 pm Berlin time")
        self.assertIn("Clock changes are not counted", got.note)

    def test_says_plainly_without_an_offset(self):
        got = overlap_line(MINE, "UTC+3", "Europe/Berlin", day=SUMMER)
        self.assertEqual((got.line, got.hours), ("", None))
        self.assertIn("no time zone data for Europe/Berlin", got.note)


if __name__ == "__main__":
    unittest.main()
