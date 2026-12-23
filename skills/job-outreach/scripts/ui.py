"""Shared terminal output for the job-outreach scripts: tables, status markers, color, links.

Color and clickable links are used only on an interactive terminal. They are off when
output is piped or redirected, when NO_COLOR is set, or when TERM is "dumb";
FORCE_COLOR turns them on. Standard library only.
"""

from __future__ import annotations

import os
import shutil
import sys
import unicodedata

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


def _enable_windows_vt(stream) -> bool:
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


class Ui:
    def __init__(self, stream=None, color: bool | None = None):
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

    def marker(self, status: str) -> str:
        symbol, plain, color = MARKERS[status]
        return self.style(symbol if self.unicode else plain, color, "bold")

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

    def table(self, headers: list[str], rows: list[list], max_widths: dict[int, int] | None = None,
              shrink: int | None = None, overflow_last: bool = False) -> str:
        """Aligned table. Cells are (plain_text, styled_text) pairs or plain strings.

        shrink: index of the column that gives up width first when the table is too wide.
        overflow_last: the last column (e.g. URLs) is never truncated and does not count
        toward the width budget, so it never squeezes the other columns.
        """
        cells = [[c if isinstance(c, tuple) else (str(c), str(c)) for c in row] for row in rows]
        widths = [display_width(h) for h in headers]
        for row in cells:
            for i, (plain, _) in enumerate(row):
                widths[i] = max(widths[i], display_width(plain))
        for i, cap in (max_widths or {}).items():
            widths[i] = min(widths[i], cap)
        gap = 2
        budget = widths[:-1] if overflow_last else widths
        total = sum(budget) + gap * (len(budget) - 1)
        if shrink is not None and total > self.width:
            widths[shrink] = max(8, widths[shrink] - (total - self.width))
        out = ["  ".join(self.style(pad(h, widths[i]), "grey") for i, h in enumerate(headers)).rstrip()]
        for row in cells:
            parts = []
            for i, (plain, styled) in enumerate(row):
                if display_width(plain) > widths[i] and not (overflow_last and i == len(row) - 1):
                    plain = truncate(plain, widths[i], self.unicode)
                    styled = plain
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
