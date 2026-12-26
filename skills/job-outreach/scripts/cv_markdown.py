"""Parse the Markdown used for CVs and cover letters into styled blocks."""

from __future__ import annotations

import re
from datetime import date

# (style, text). Styles: Title, Header, Heading1, Entry, EntrySub, ListBullet, Normal,
# and in letters LetterDate, LetterTo, LetterRole and LetterName.
# Entry and EntrySub carry "left\tright".
Block = tuple[str, str]
Run = tuple[str, bool]  # text, bold

LABEL_LINE = re.compile(r"^\*\*[^*]{1,40}:\*\*")
CONTACT_LINE = re.compile(r"@|\+?\d[\d ()-]{7,}\d|\(UTC")


def inline(text: str) -> list[Run]:
    """Inline Markdown to (text, bold) runs. [text](url) becomes 'text (url)' unless text is the url."""
    def link(m: re.Match[str]) -> str:
        label, url = m.group(1), m.group(2)
        bare = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
        return label if label.rstrip("/") in (url.rstrip("/"), bare) else f"{label} ({bare})"
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
    return [(part, bool(i % 2)) for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)) if part]


def split_pipe(text: str) -> str:
    left, sep, right = text.rpartition(" | ")
    return f"{left.strip()}\t{right.strip()}" if sep else text.strip()


def parse(markdown: str) -> tuple[list[Block], str]:
    """Markdown to (style, text) blocks, plus the document title (the '# Name' line)."""
    blocks: list[Block] = []
    buffer: list[str] = []
    title = ""
    in_header = after_entry = False

    def flush() -> None:
        if buffer:
            blocks.append(("Normal", " ".join(buffer)))
            buffer.clear()

    def add(style: str, text: str) -> None:
        flush()
        blocks.append((style, text))

    for raw in markdown.splitlines():
        line = raw.strip()
        if line.startswith(("|", "![")):
            raise ValueError(f"tables and images are not ATS-safe; remove: {line[:40]}")
        if not line:
            flush()
            after_entry = False
            if in_header and blocks and blocks[-1][0] == "Header":
                in_header = False  # the header block ends at the first blank line after it
            continue
        is_entry = line.startswith("### ")
        if line.startswith("# "):
            title = line[2:].strip()
            add("Title", title)
            in_header = True
        elif line.startswith("## "):
            add("Heading1", line[3:].strip())
            in_header = False
        elif is_entry:
            add("Entry", split_pipe(line[4:]))
            in_header = False
        elif in_header:
            blocks.append(("Header", line))
        elif re.match(r"[-*] \S", line):
            add("ListBullet", line[2:].strip())
        elif after_entry:
            blocks.append(("EntrySub", split_pipe(line)))
        elif LABEL_LINE.match(line):
            add("Normal", line)
        else:
            buffer.append(line)
        after_entry = is_entry
    flush()
    return blocks, title


def is_letter(blocks: list[Block]) -> bool:
    """A document without section headings (a cover letter) gets letter spacing."""
    return not any(style == "Heading1" for style, _ in blocks)


def letterhead(cv_markdown: str) -> str:
    """The CV's name, headline and contact lines. Later bold lines (availability) belong in the letter's text."""
    head = re.split(r"^##", cv_markdown, maxsplit=1, flags=re.MULTILINE)[0].strip()
    if not re.match(r"# \S", head):
        return ""
    lines, headline_seen = [], False
    for line in head.splitlines():
        if re.fullmatch(r"\*\*.+\*\*", line.strip()):
            if headline_seen:
                continue
            headline_seen = True
        lines.append(line)
    return "\n".join(lines).strip()


def written_date(day: date, us: bool) -> str:
    return f"{day:%B} {day.day}, {day.year}" if us else f"{day.day} {day:%B} {day.year}"


def is_signature(text: str, name: str) -> bool:
    """The name at the end of a letter, also when it is shorter or longer than the one in the header."""
    signed, full = set(text.lower().split()), set(name.lower().split())
    return bool(signed and full) and (signed <= full or full <= signed) and len(signed) <= 6


def letter_blocks(blocks: list[Block], title: str, today: str) -> list[Block]:
    """Mark a letter's recipient, role line and signature, and date it under the header."""
    first = next((i for i, (style, _) in enumerate(blocks) if style not in ("Title", "Header")), len(blocks))
    head, body = blocks[:first], blocks[first:]
    role = next((i for i, (_, text) in enumerate(body[:3]) if re.fullmatch(r"\*\*[^*]+\*\*", text)), None)
    if role is not None:
        body[:role] = [("LetterTo", text) for _, text in body[:role]]
        body[role] = ("LetterRole", body[role][1][2:-2])
    if body and title and is_signature(body[-1][1], title):
        body[-1] = ("LetterName", body[-1][1])
    return head + ([("LetterDate", today)] if head else []) + body


def header_line(line: str) -> tuple[list[Run], str]:
    """Runs of a header line and its kind: "bold" (headline), "grey" (contact details) or "plain"."""
    if re.fullmatch(r"\*\*.+\*\*", line):
        return [(line[2:-2], True)], "bold"
    return inline(line), "grey" if CONTACT_LINE.search(line) else "plain"
