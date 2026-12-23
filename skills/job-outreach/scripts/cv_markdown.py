"""Parse the Markdown used for CVs and cover letters into styled blocks."""

from __future__ import annotations

import re

# (style, text). Styles: Title, Header, Heading1, Entry, EntrySub, ListBullet, Normal.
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


def header_line(line: str) -> tuple[list[Run], str]:
    """Runs of a header line and its kind: "bold" (headline), "grey" (contact details) or "plain"."""
    if re.fullmatch(r"\*\*.+\*\*", line):
        return [(line[2:-2], True)], "bold"
    return inline(line), "grey" if CONTACT_LINE.search(line) else "plain"
