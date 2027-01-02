import io
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "job-outreach" / "scripts"))
import ui as ui_mod


class FakeTty(io.StringIO):
    def __init__(self, encoding="utf-8"):
        super().__init__()
        self._enc = encoding

    @property
    def encoding(self):
        return self._enc

    def isatty(self):
        return True


class DetectTest(unittest.TestCase):
    def env(self, **values):
        clean = {k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "FORCE_COLOR", "TERM")}
        clean.update(values)
        return mock.patch.dict(os.environ, clean, clear=True)

    def test_no_color_when_piped(self):
        with self.env():
            self.assertFalse(ui_mod.Ui(io.StringIO()).color)

    def test_color_on_tty_unless_no_color(self):
        with self.env(), mock.patch.object(ui_mod, "_enable_windows_vt", return_value=True):
            self.assertTrue(ui_mod.Ui(FakeTty()).color)
        with self.env(NO_COLOR="1"):
            self.assertFalse(ui_mod.Ui(FakeTty()).color)
        with self.env(TERM="dumb"):
            self.assertFalse(ui_mod.Ui(FakeTty()).color)

    def test_force_color(self):
        with self.env(FORCE_COLOR="1"):
            self.assertTrue(ui_mod.Ui(io.StringIO()).color)


class StyleTest(unittest.TestCase):
    def test_plain_output_has_no_escape_codes(self):
        u = ui_mod.Ui(io.StringIO(), color=False)
        self.assertEqual(u.style("x", "bold"), "x")
        self.assertEqual(u.link("Role", "https://x.dev"), "Role")

    def test_color_and_links(self):
        u = ui_mod.Ui(io.StringIO(), color=True)
        self.assertEqual(u.style("x", "bold", "green"), "\033[1;32mx\033[0m")
        self.assertIn("\033]8;;https://x.dev\033\\Role", u.link("Role", "https://x.dev"))

    def test_markers_fall_back_on_narrow_encodings(self):
        self.assertEqual(ui_mod.Ui(FakeTty("cp1252"), color=False).marker("ok"), "+")
        self.assertEqual(ui_mod.Ui(FakeTty("utf-8"), color=False).marker("ok"), "✓")


class TableTest(unittest.TestCase):
    def test_alignment_and_truncation(self):
        u = ui_mod.Ui(io.StringIO(), color=False)
        out = u.table(["A", "Bee"], [["short", "x"], ["a much longer cell", "y"]], max_widths={0: 10})
        lines = out.splitlines()
        self.assertEqual(lines[0], "A           Bee")
        self.assertEqual(lines[1], "short       x")
        self.assertEqual(lines[2], "a much lo…  y")

    def test_styled_cells_keep_alignment(self):
        u = ui_mod.Ui(io.StringIO(), color=True)
        out = u.table(["A", "B"], [[("ok", u.style("ok", "green")), "z"]])
        self.assertIn("\033[32mok\033[0m  z", out)

    def test_wide_characters(self):
        self.assertEqual(ui_mod.display_width("日本"), 4)
        self.assertEqual(ui_mod.pad("日本", 6), "日本  ")


class TextTest(unittest.TestCase):
    def test_half_an_emoji_is_dropped(self):
        self.assertEqual(ui_mod.strip_control_chars("Dev \ud83d now"), "Dev  now")


if __name__ == "__main__":
    unittest.main()


class ShrinkAndRestyleTest(unittest.TestCase):
    def test_shrink_order_and_floors(self):
        ui = ui_mod.Ui(io.StringIO(), color=False)
        rows = [["a" * 30, "b" * 30, "c" * 30]]
        with mock.patch.dict(os.environ, {"COLUMNS": "70"}):
            lines = ui.table(["A", "B", "C"], rows, shrink=[(2, 20), (0, 10)]).splitlines()
        # 94 wide in 70: C gives up 10 (down to its floor of 20), then A gives up the other 14.
        self.assertEqual(lines[1], "a" * 15 + "…  " + "b" * 30 + "  " + "c" * 19 + "…")

    def test_truncated_cell_keeps_its_style(self):
        ui = ui_mod.Ui(io.StringIO(), color=True)
        cell = ("long title here", ui.style("long title here", "bold"), lambda t: ui.style(t, "bold"))
        out = ui.table(["Role"], [[cell]], max_widths={0: 8})
        self.assertIn(ui.style("long ti…", "bold"), out)
