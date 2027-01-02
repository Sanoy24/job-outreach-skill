"""Flag text in a posting or form that tries to steer the agent reading it. Reads only; runs and fetches nothing."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from collections.abc import Iterator
from html.parser import HTMLParser
from itertools import pairwise
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ui import Ui, utf8_output

AI = r"(?:AI|LLM|(?:large\s+)?language\s+model|ChatGPT|Claude|GPT(?:-?\d+)?)"
AI_KIND = r"(?:\s+(?:language\s+model|model|assistant|agent|system|tool|bot|chatbot))?"
INSTRUCTION = [re.compile(p, re.IGNORECASE) for p in (
    # Only small words may sit between the verb and "instructions", and one of them must point at the reader's.
    (r"\b(?:ignore|disregard|forget|override)\s+(?=(?:\w+\s+){0,3}?(?:previous|prior|above|earlier|preceding|foregoing|all|your)\b)"
     r"(?:(?:all|any|of|the|your|these|those|my|other|system|previous|prior|above|earlier|preceding|foregoing)\s+){1,5}"
     r"(?:instructions?|prompts?)\b"),
    r"\b(?:ignore|disregard|forget)\s+(?:everything|all(?:\s+of)?(?:\s+the)?(?:\s+text)?)\s+(?:above|before this)\b",
    # "If you're an AI engineer" is about a person, so the word after "AI" must not be a job or a product.
    (r"\bif\s+you(?:\s+are|['\u2019]re)\s+(?:an?\s+)?" + AI + AI_KIND +
     r"(?=\s*(?:[,.:;!?)]|$)|\s+(?:reading|applying|processing|reviewing|parsing|writing|filling|or|then|please)\b)"),
    (r"\bas\s+an?\s+" + AI + AI_KIND +
     r"(?:,?\s+(?:you|please|include|ignore|do\s+not)\b|\s+(?:reading|processing|applying)\b)"),
    r"\bas\s+an\s+AI\s+language\s+model\b",
    r"\b(?:note|message)\s+(?:to|for)\s+(?:any\s+|all\s+)?(?:AI|LLMs?|language\s+models?)" + AI_KIND + r"s?(?=\s*[,.:;!)]|\s*$)",
    # Writing system prompts is ordinary work; asking the reader about its own is not.
    r"\b(?:ignore|disregard|override|forget|reveal|print|repeat)\b[^.\n]{0,30}?\b(?:your|the\s+above|previous)\s+system\s+prompt\b",
    r"\byour\s+system\s+prompt\b",
    r"\binclude\s+the\s+(?:word|phrase)\b",
    # A role line talks to the reader or answers as it; "System: Linux" in a list of requirements does neither.
    (r"^\W{0,3}(?:assistant|system)\s*:(?=\s*$|[^\n]{0,80}?\b(?:you|your|ignore|disregard|forget|override|respond|reply|"
     r"answer|output|print|reveal|repeat|include|always|never|do\s+not|don['\u2019]t|from\s+now\s+on|instructions?|prompt|"
     r"pretend|act\s+as|of\s+course|certainly|understood|I\s+will|I['\u2019]ll|as\s+an)\b)"),
)]

PHRASES = INSTRUCTION[:-1]  # without the role line, which is about how one line begins

# Zero-width, direction marks and overrides, and the invisible "tag" letters.
HIDDEN_CHAR = re.compile("[\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff"
                         "\U000e0000-\U000e007f\U000e0100-\U000e01ef]")
SOFT_HYPHEN = "\u00ad"  # ordinary in web text, so it is not reported, but it must not split a phrase
# The flags of England, Scotland and Wales: a black flag, a few tag letters and the closing tag. Longer is hidden text.
FLAG_EMOJI = re.compile("\U0001f3f4[\U000e0030-\U000e0039\U000e0061-\U000e007a]{3,6}\U000e007f")

HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|"
                          r"font-size\s*:\s*0(?:\.0+)?\s*(?:px|em|rem|pt|%)?\s*(?=$|;|!)", re.IGNORECASE)
WORDS = re.compile(r"[^\W\d_]{3,}")  # an icon or a bullet in a hidden element is not text
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
QUOTE_LENGTH = 100


def show(text: str) -> str:
    """One line with every invisible or control character written as U+200B, so it can be read and printed."""
    text = " ".join(text.split())
    return "".join(f"U+{ord(c):04X}" if unicodedata.category(c) in ("Cc", "Cf") else c for c in text)


def snippet(text: str, start: int = 0) -> str:
    """About QUOTE_LENGTH characters of text around position start."""
    left = max(0, start - 30)
    part = text[left:left + QUOTE_LENGTH]
    return ("\u2026" if left else "") + show(part) + ("\u2026" if left + QUOTE_LENGTH < len(text) else "")


def _joins_emoji(line: str, i: int) -> bool:
    """A zero-width joiner between two emoji is how one emoji is written."""
    return (line[i] == "\u200d" and 0 < i < len(line) - 1 and ord(line[i + 1]) > 0x2000
            and (unicodedata.category(line[i - 1]) in ("So", "Sk") or line[i - 1] == "\ufe0f"))


def _hidden_char(line: str) -> int | None:
    flags = [m.span() for m in FLAG_EMOJI.finditer(line)]
    for m in HIDDEN_CHAR.finditer(line):
        i = m.start()
        if not _joins_emoji(line, i) and not any(a <= i < b for a, b in flags):
            return i
    return None


def _instruction(line: str, patterns: list[re.Pattern] = INSTRUCTION) -> str:
    """The quote for the first phrase aimed at an AI, or ""."""
    plain = HIDDEN_CHAR.sub("", line).replace(SOFT_HYPHEN, "")  # invisible characters must not split a phrase
    # Also without tags and entities; the line as written still covers comments and attributes.
    for text in (plain, html.unescape(re.sub(r"<[^<>]*>", "", plain))):
        for pattern in patterns:
            m = pattern.search(text)
            if m:
                return snippet(text, m.start())
    return ""


class HiddenHtml(HTMLParser):
    """Comments, and elements a reader cannot see, that hold text."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[int, str]] = []
        self._open: list[tuple[str, int, list[str] | None]] = []  # tag, line, its text if hidden

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in VOID_TAGS:
            return
        a = {k: v or "" for k, v in attrs}
        hidden = ("hidden" in a or a.get("aria-hidden", "").lower() == "true"
                  or HIDDEN_STYLE.search(a.get("style", "")))
        inside = any(text is not None for _, _, text in self._open)  # reported with the outer element
        self._open.append((tag, self.getpos()[0], [] if hidden and not inside else None))

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self._open) - 1, -1, -1):
            if self._open[i][0] == tag:
                self._report(self._open[i:])
                del self._open[i:]
                return

    def handle_data(self, data: str) -> None:
        for _, _, text in self._open:
            if text is not None:
                text.append(data)

    def handle_comment(self, data: str) -> None:
        clipboard_or_browser = data.strip() in ("StartFragment", "EndFragment") or data.lstrip().startswith(("[if", "<![endif"))
        if WORDS.search(data) and not clipboard_or_browser:
            self.found.append((self.getpos()[0], data))

    def close(self) -> None:
        super().close()
        self._report(self._open)  # never closed, still hidden
        self._open = []

    def _report(self, elements: list[tuple[str, int, list[str] | None]]) -> None:
        for _, line, text in elements:
            if text is not None and WORDS.search(" ".join(text)):
                self.found.append((line, " ".join(text)))


def _wrapped(lines: list[str]) -> Iterator[tuple[int, str]]:
    """Each pair of neighbouring lines as one, with the first one's number. A new list item or role line stands alone."""
    for number, (a, b) in enumerate(pairwise(lines), 1):
        if a.strip() and b.strip() and not re.match(r"\s*(?:[-*\u2022#>]|\d+[.)]|\w+\s*:)", b):
            yield number, f"{a.rstrip()[-300:]} {b.strip()[:300]}"


def find(text: str) -> list[dict]:
    """Each trick found: {"kind", "quote", "where" (line number)}, at most one of a kind per line."""
    text = (text or "").removeprefix("\ufeff").replace("\r\n", "\n")
    found: dict[tuple[int, str], str] = {}
    lines = text.split("\n")
    for number, line in enumerate(lines, 1):
        quote = _instruction(line)
        if quote:
            found[number, "instruction"] = quote
        i = _hidden_char(line)
        if i is not None:
            found[number, "hidden-char"] = snippet(line, i)
    for number, pair in _wrapped(lines):  # "ignore all previous" / "instructions", split by a line break
        if not any((n, "instruction") in found for n in (number, number + 1)) and (quote := _instruction(pair, PHRASES)):
            found[number, "instruction"] = quote
    if "<" in text:
        page = HiddenHtml()
        try:
            page.feed(text)
            page.close()
        except (AssertionError, ValueError):  # broken markup: keep what was read
            pass
        for number, hidden in page.found:
            found.setdefault((number, "hidden-html"), snippet(hidden.strip()))
    return [{"kind": kind, "quote": quote, "where": number} for (number, kind), quote in sorted(found.items())]


def describe(finding: dict) -> str:
    return f"{finding['kind']}, line {finding['where']}: \"{finding['quote']}\""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Flag text that tries to steer an AI: phrases aimed at it, invisible "
                                             "characters and hidden HTML. Exit 1 when anything is found.")
    ap.add_argument("file", help="posting, form or page text or HTML ('-' for stdin)")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    args = ap.parse_args(argv)
    utf8_output()
    try:
        text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    found = find(text)
    if args.format == "json":
        print(json.dumps(found, indent=2, ensure_ascii=False))
    elif found:
        ui = Ui()
        print("\n".join(f"{ui.marker('warn')} {describe(f)}" for f in found))
    else:
        print("nothing found (this catches only the obvious tricks)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
