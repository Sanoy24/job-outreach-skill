"""Terminal output shared by the scripts: tables, status markers, color and links."""

from __future__ import annotations

import os
import re
import shutil
import sys
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

RESET = "\033[0m"
CODES = {
    "bold": "1", "dim": "2", "italic": "3", "underline": "4",
    "red": "31", "green": "32", "yellow": "33", "blue": "34", "magenta": "35", "cyan": "36", "grey": "90",
}
MARKERS = {  # status: (symbol, plain fallback, color)
    "ok": ("✓", "+", "green"),
    "no": ("✗", "x", "red"),
    "warn": ("!", "!", "yellow"),
    "unclear": ("?", "?", "yellow"),
    "info": ("•", "-", "cyan"),
}


# Half of an emoji (a lone surrogate) cannot be written to a file, so it goes too.
CONTROL_CHARS = re.compile("[\\x00-\\x08\\x0b-\\x1f\\x7f-\\x9f\\ud800-\\udfff]")


def strip_control_chars(text: str) -> str:
    """Drop terminal control codes (a job title could otherwise move the cursor or rewrite the screen)."""
    return CONTROL_CHARS.sub("", text.replace("\r\n", "\n"))


def read_text(path: str | Path) -> str:
    """A text file the user or an editor saved, without the mark Windows puts first and without control codes."""
    try:
        return strip_control_chars(Path(path).read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path} is not saved as UTF-8 text; save it again with that encoding") from exc


def clean_record(record: dict) -> dict:
    """The record with control codes removed from its text values."""
    return {k: strip_control_chars(v) if isinstance(v, str) else v for k, v in record.items()}


def utf8_output() -> None:
    """Postings contain any Unicode; don't crash on consoles with a narrow default encoding."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _enable_windows_vt(stream: TextIO) -> bool:
    """Turn on ANSI escape handling in the Windows console. Returns False if it can't."""
    if os.name != "nt":
        return True
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11 if stream is sys.stdout else -12)
        mode = wintypes.DWORD()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
    except Exception:  # noqa: BLE001 - any failure just means no color
        return False


# Plain text, or (plain, styled), or (plain, styled, restyle): restyle(shortened) styles a cut-off cell.
Cell = str | tuple[str, str] | tuple[str, str, Callable[[str], str]]


class Ui:
    def __init__(self, stream: TextIO | None = None, color: bool | None = None):
        self.stream = stream or sys.stdout
        if color is None:
            color = self._detect()
        self.color = color
        self.unicode = self._can_encode("✓✗•…")

    def _detect(self) -> bool:
        if os.environ.get("FORCE_COLOR"):
            return True
        if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
            return False
        isatty = getattr(self.stream, "isatty", None)
        if not (isatty and isatty()):
            return False
        return _enable_windows_vt(self.stream)

    def _can_encode(self, text: str) -> bool:
        try:
            text.encode(getattr(self.stream, "encoding", None) or "utf-8")
            return True
        except (UnicodeEncodeError, LookupError):
            return False

    # ---------- styling ----------

    def style(self, text: str, *names: str) -> str:
        if not self.color or not names or not text:
            return text
        return "\033[" + ";".join(CODES[n] for n in names) + "m" + text + RESET

    def link(self, text: str, url: str) -> str:
        """Clickable text in terminals that support OSC 8 hyperlinks; plain text elsewhere."""
        if not self.color or not url:
            return text
        return f"\033]8;;{url}\033\\{text}\033]8;;\033\\"

    def symbol(self, status: str) -> str:
        """The marker character alone, unstyled: for width maths and plain cells."""
        symbol, plain, _ = MARKERS[status]
        return symbol if self.unicode else plain

    def marker(self, status: str) -> str:
        return self.style(self.symbol(status), MARKERS[status][2], "bold")

    def status_cell(self, status: str, text: str) -> Cell:
        """A table cell led by a marker, which survives truncation."""
        return (f"{self.symbol(status)} {text}", f"{self.marker(status)} {text}",
                lambda short: self.marker(status) + short[1:])

    def link_cell(self, title: str, url: str) -> Cell:
        """A table cell with a bold title that links to url, also when truncated."""
        def styled(text: str) -> str:
            return self.link(self.style(text, "bold"), url)
        return title, styled(title), styled

    @property
    def width(self) -> int:
        return shutil.get_terminal_size((100, 24)).columns

    # ---------- blocks ----------

    def heading(self, text: str, detail: str = "") -> str:
        line = self.style(text, "bold")
        return line + (self.style(f"  {detail}", "grey") if detail else "")

    def summary(self, parts: list[tuple[str, str]]) -> str:
        """One line like '✓ 3 eligible  ✗ 5 not  ? 1 unclear'."""
        return "  ".join(f"{self.marker(status)} {text}" for status, text in parts)

    def hint(self, text: str) -> str:
        return self.style(("→ " if self.unicode else "-> ") + text, "grey")

    def table(self, headers: list[str], rows: list[list[Cell]], max_widths: dict[int, int] | None = None,
              shrink: int | list[tuple[int, int]] | None = None, overflow_last: bool = False) -> str:
        """Aligned table.

        shrink: when the table is too wide, the columns that give up width, in order, as
        (index, minimum width) pairs; a bare index means (index, 8).
        overflow_last: the last column (e.g. URLs) is never truncated and does not count
        toward the width budget, so it never squeezes the other columns.
        """
        cells = [[c if isinstance(c, tuple) else (str(c), str(c)) for c in row] for row in rows]
        widths = [display_width(h) for h in headers]
        for row in cells:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], display_width(cell[0]))
        for i, cap in (max_widths or {}).items():
            widths[i] = min(widths[i], cap)
        gap = 2
        budget = widths[:-1] if overflow_last else widths
        excess = sum(budget) + gap * (len(budget) - 1) - self.width
        order = [(shrink, 8)] if isinstance(shrink, int) else (shrink or [])
        for i, floor in order:
            if excess <= 0:
                break
            give = max(0, min(excess, widths[i] - max(floor, display_width(headers[i]))))
            widths[i] -= give
            excess -= give
        out = ["  ".join(self.style(pad(h, widths[i]), "grey") for i, h in enumerate(headers)).rstrip()]
        for row in cells:
            parts = []
            for i, cell in enumerate(row):
                plain, styled = cell[0], cell[1]
                if display_width(plain) > widths[i] and not (overflow_last and i == len(row) - 1):
                    plain = truncate(plain, widths[i], self.unicode)
                    styled = cell[2](plain) if len(cell) > 2 else plain
                parts.append(styled + " " * max(0, widths[i] - display_width(plain)))
            out.append("  ".join(parts).rstrip())
        return "\n".join(out)


def display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 0 if unicodedata.combining(ch) else 1
               for ch in text)


def truncate(text: str, width: int, unicode_ok: bool = True) -> str:
    ellipsis = "…" if unicode_ok else "."
    out = ""
    for ch in text:
        if display_width(out + ch) > width - 1:
            return out.rstrip() + ellipsis
        out += ch
    return out


def pad(text: str, width: int) -> str:
    return text + " " * max(0, width - display_width(text))
