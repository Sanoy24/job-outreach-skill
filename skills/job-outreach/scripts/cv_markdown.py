"""Parse the Markdown used for CVs and cover letters into styled blocks."""

from __future__ import annotations

import re
from datetime import date

# (style, text). Styles: Title, Header, Heading1, Entry, EntrySub, ListBullet, Normal,
# and in letters LetterDate, LetterTo, LetterRole and LetterName.
# Entry and EntrySub carry "left\tright".
Block = tuple[str, str]
Run = tuple[str, bool]  # text, bold

LABEL_LINE = re.compile(r"^\*\*[^*]{1,40}(?::\*\*|\*\*:)")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
RULE_LINE = re.compile(r"([-*_])(?:\s*\1){2,}")
NUMBERED = re.compile(r"\d{1,2}[.)] \S")
ITALIC = re.compile(r"(?<![\w*/])\*(?![\s*.])([^*\n]+?)(?<!\s)\*(?![\w*])|(?<![^\s(])_(?!\s)([^_\n]+?)(?<!\s)_(?![^\s).,;:!?])")
CONTACT_LINE = re.compile(r"@|\+?\d[\d ()-]{7,}\d|\(UTC")


def inline(text: str) -> list[Run]:
    """Inline Markdown to (text, bold) runs. [text](url) becomes 'text (url)' unless text is the url."""
    def link(m: re.Match[str]) -> str:
        label, url = m.group(1), m.group(2)
        bare = re.sub(r"^(?:https?://(www\.)?|mailto:|tel:)", "", url).rstrip("/")
        if url.startswith("tel:") and re.sub(r"\D", "", label) == re.sub(r"\D", "", bare):
            return label  # the same number, written with spaces
        return label if label.rstrip("/") in (url.rstrip("/"), bare) else f"{label} ({bare})"
    text = re.sub(r"\[([^\]]+)\]\(((?:[^()]|\([^()]*\))+)\)", link, text)
    parts = re.split(r"\*\*(.+?)\*\*", text.replace("***", "**"))
    # Italics and code marks are not used in these files, so only their text is kept.
    return [(ITALIC.sub(lambda m: m[1] or m[2], part).replace("`", ""), bool(i % 2)) for i, part in enumerate(parts) if part]


def is_bullet(line: str) -> bool:
    return re.match(r"\s*[-*] \S", line) is not None


def whole_lines(markdown: str) -> list[str]:
    """The lines without comments, each bullet with the lines it wraps onto."""
    out: list[str] = []
    open_bullet = False
    for line in COMMENT.sub("", markdown).splitlines():
        text = line.strip()
        starts = (not text or is_bullet(line) or text.startswith(("#", "|", "![")) or LABEL_LINE.match(text)
                  or RULE_LINE.fullmatch(text) or NUMBERED.match(text))
        if open_bullet and not starts:
            out[-1] = f"{out[-1].rstrip()} {text}"
            continue
        open_bullet = is_bullet(line) and not RULE_LINE.fullmatch(text)
        out.append(line)
    return out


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

    for raw in whole_lines(markdown):
        line = raw.strip()
        if line.startswith(("|", "![")):
            raise ValueError(f"tables and images are not ATS-safe; remove: {line[:40]}")
        if not line:
            flush()
            after_entry = False
            if in_header and blocks and blocks[-1][0] == "Header":
                in_header = False  # the header block ends at the first blank line after it
            continue
        if RULE_LINE.fullmatch(line):  # a divider; the headings already divide the page
            flush()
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
        elif re.match(r"#{4,} ", line):
            add("Normal", f"**{line.lstrip('#').strip().replace('**', '')}**")
            in_header = False
        elif in_header:
            blocks.append(("Header", line))
        elif re.match(r"[-*] \S", line):
            add("ListBullet", line[2:].strip())
        elif after_entry:
            blocks.append(("EntrySub", split_pipe(line)))
        elif LABEL_LINE.match(line) or NUMBERED.match(line):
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
    if body and title and body[-1][0] == "Normal":  # "Kind regards," and the name on the next line are one paragraph
        sign_off = re.fullmatch(r"([^,]{2,40},)\s+(.{2,60})", body[-1][1])
        if sign_off and len(sign_off[1].split()) <= 4 and is_signature(sign_off[2], title):
            body[-1:] = [("Normal", sign_off[1]), ("Normal", sign_off[2])]
    if body and title and is_signature(body[-1][1], title):
        body[-1] = ("LetterName", body[-1][1])
    return head + ([("LetterDate", today)] if head else []) + body


def header_line(line: str) -> tuple[list[Run], str]:
    """Runs of a header line and its kind: "bold" (headline), "grey" (contact details) or "plain"."""
    if re.fullmatch(r"\*\*[^*]+\*\*", line):
        return [(line[2:-2], True)], "bold"
    return inline(line), "grey" if CONTACT_LINE.search(line) else "plain"
