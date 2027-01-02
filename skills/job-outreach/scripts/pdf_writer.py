"""Write CV blocks as a PDF with real, selectable text in reading order."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from cv_markdown import Block, Run, header_line, inline, is_letter
from font_metrics import text_width
from looks import BLACK, GREY, Color, Look

Line = list[tuple[str, str]]  # (word, font variant)

PDF_PAPER = {"a4": (595.28, 841.89), "letter": (612.0, 792.0)}
MARGIN_TOP, MARGIN_BOTTOM, LETTER_MARGIN = 34.0, 34.0, 56.0
BULLET_INDENT = 11.0
FAMILIES = {
    "times": {"regular": "Times-Roman", "bold": "Times-Bold", "italic": "Times-Italic"},
    "helvetica": {"regular": "Helvetica", "bold": "Helvetica-Bold", "italic": "Helvetica-Oblique"},
}


# The built-in PDF fonts hold the Windows-1252 characters. These have a plain way to write them.
PLAIN = {"\u2192": "->", "\u2190": "<-", "\u21d2": "=>", "\u2265": ">=", "\u2264": "<=", "\u2260": "!=", "\u2248": "~", "\u2212": "-",
         "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2015": "\u2014", "\u2032": "'", "\u2033": '"', "\u25cf": "\u2022", "\u25aa": "\u2022",
         "\u2023": "\u2022", "\u00ad": "", "\u200b": "", "\u200c": "", "\u200d": "", "\u2060": "", "\ufe0f": "", "\ufeff": ""}


def printable(text: str) -> tuple[str, set[str]]:
    """The text in characters the PDF fonts have, and those that have no place there."""
    text = unicodedata.normalize("NFC", text)
    text = "".join(" " if unicodedata.category(c) == "Zs" and c != " " else PLAIN.get(c, c) for c in text)
    return text, {c for c in text if c != "\t" and not c.encode("cp1252", errors="ignore")}


def pdf_string(text: str) -> bytes:
    data = text.encode("cp1252", errors="replace")
    return b"(" + data.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def to_unicode_cmap() -> bytes:
    """CMap from the single-byte WinAnsi (cp1252) codes used in the content streams to Unicode."""
    pairs = []
    for code in range(32, 256):
        try:
            char = bytes([code]).decode("cp1252")
        except UnicodeDecodeError:
            continue
        pairs.append(b"<%02X> <%04X>" % (code, ord(char)))
    chunks = [pairs[i:i + 100] for i in range(0, len(pairs), 100)]
    body = b"".join(b"%d beginbfchar\n" % len(c) + b"\n".join(c) + b"\nendbfchar\n" for c in chunks)
    return (b"/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            b"/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            b"/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
            b"1 begincodespacerange\n<00> <FF>\nendcodespacerange\n" + body
            + b"endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend")


EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
URL_RE = re.compile(r"^(https?://)?(www\.)?[a-z0-9-]+(\.[a-z0-9-]+)+(/[^\s]*)?$", re.IGNORECASE)
LINK_TLDS = {"com", "io", "dev", "org", "net", "co", "me", "app", "ai", "so", "xyz", "tech", "page", "site", "info", "be"}


class Part(str):
    """A part of an address too long for one line. It still links to the whole address."""

    target: str | None = None


def address_in(word: str) -> str:
    """The word without the brackets and punctuation around it. "wiki/Ruby_(language)" keeps its own brackets."""
    word = word.lstrip("(").rstrip(".,;:")
    while word.endswith(")") and word.count(")") > word.count("("):
        word = word[:-1].rstrip(".,;:")
    return word


def link_target(word: str) -> str | None:
    """The URI a word should link to: emails and web addresses, never things like 'Node.js' or '99.9%'."""
    if isinstance(word, Part):
        return word.target
    word = address_in(word)
    if EMAIL_RE.match(word):
        return "mailto:" + word
    m = URL_RE.match(word)
    if not m:
        return None
    host = word.split("://")[-1].split("/")[0]
    tld = host.rsplit(".", 1)[-1]
    # A bare name needs a lowercase ending, so "Node.js/TypeScript" and "ASP.NET/C#" stay text.
    bare = tld.islower() and (tld in LINK_TLDS or ("/" in word and tld not in {"js", "ts"}))
    if m.group(1) or m.group(2) or bare:
        return word if m.group(1) else "https://" + word
    return None


def _fitting(words: list[tuple[Line, bool]], size: float, width: float, family: str) -> Iterator[tuple[Line, bool]]:
    """The words, with one that is wider than a whole line taken apart into its pieces."""
    for pieces, spaced in words:
        if sum(text_width(piece, size, family, v) for piece, v in pieces) <= width:
            yield pieces, spaced
        else:
            parts = [part for piece in pieces for part in _cut(piece, size, width, family)]
            yield from (([part], spaced and n == 0) for n, part in enumerate(parts))


def _cut(piece: tuple[str, str], size: float, width: float, family: str) -> Iterator[tuple[str, str]]:
    """A piece that fits on one line, or its parts when it does not."""
    text, variant = piece
    if text_width(text, size, family, variant) <= width:
        yield piece
        return
    target, start = link_target(text), 0
    while start < len(text):
        end = start + 1
        while end < len(text) and text_width(text[start:end + 1], size, family, variant) <= width:
            end += 1
        part = Part(text[start:end])
        part.target = target
        yield part, variant
        start = end


def wrap(runs: list[Run], size: float, width: float, family: str, italic: bool = False) -> list[Line]:
    """Greedy word wrap. Pieces with no space between them, like a bold word and its full stop, stay together."""
    words: list[tuple[Line, bool]] = []  # the pieces of one word, and whether a space comes before it
    spaced = False
    for text, bold in runs:
        variant = "bold" if bold else ("italic" if italic else "regular")
        for piece in re.split(r"( +)", text):
            if not piece:
                continue
            if piece.isspace():
                spaced = True
            elif words and not spaced:
                words[-1][0].append((piece, variant))
            else:
                words.append(([(piece, variant)], spaced))
                spaced = False
    lines: list[Line] = []
    line: Line = []
    used = 0.0
    for pieces, spaced in _fitting(words, size, width, family):
        variant = pieces[0][1]
        space = text_width(" ", size, family, variant) if line and spaced else 0.0
        w = sum(text_width(piece, size, family, v) for piece, v in pieces)
        if line and used + space + w > width:
            lines.append(line)
            line, used, space = [], 0.0, 0.0
        if space:
            line.append((" ", variant))
        line += pieces
        used += space + w
    if line:
        lines.append(line)
    return lines


@dataclass
class PdfPage:
    ops: list[bytes] = field(default_factory=list)
    links: list[bytes] = field(default_factory=list)


FONT_KEYS = {"regular": b"F1", "bold": b"F2", "italic": b"F3"}


class PdfWriter:
    def __init__(self, paper: str, look: Look, margin_x: float) -> None:
        self.w, self.h = PDF_PAPER[paper]
        self.look = look
        self.family = look.family
        self.left, self.right = margin_x, self.w - margin_x
        self.top, self.bottom = self.h - MARGIN_TOP, MARGIN_BOTTOM
        self.pages = [PdfPage()]
        self.y = self.top

    def new_page(self) -> None:
        self.pages.append(PdfPage())
        self.y = self.top

    def ensure(self, height: float) -> None:
        """Start a new page if height does not fit on this one."""
        if self.y - height < self.bottom and self.y < self.top:
            self.new_page()

    def width_of(self, words: Line, size: float) -> float:
        return sum(text_width(t, size, self.family, v) for t, v in words)

    def draw(self, words: Line, x: float, baseline: float, size: float, color: Color = BLACK) -> None:
        """Draw words from x. Links get the accent color and a link annotation."""
        page = self.pages[-1]
        ops = [b"BT %.2f %.2f Td" % (x, baseline)]
        cursor = x
        current: Color | None = None
        for word, variant in words:
            target = link_target(word)
            want = self.look.accent if target else color
            if want != current:
                ops.append(b" %.3f %.3f %.3f rg" % want)
                current = want
            ops.append(b" /%s %.2f Tf " % (FONT_KEYS[variant], size) + pdf_string(word) + b" Tj")
            if target:
                address = word if isinstance(word, Part) else address_in(word)
                begin = cursor + text_width(word[:word.index(address)], size, self.family, variant)
                shown = text_width(address, size, self.family, variant)
                page.links.append(
                    b"<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [%.2f %.2f %.2f %.2f] "
                    b"/A << /S /URI /URI " % (begin, baseline - size * 0.25, begin + shown, baseline + size)
                    + pdf_string(target) + b" >> >>")
            cursor += text_width(word, size, self.family, variant)
        ops.append(b" ET")
        page.ops.append(b"\n".join(ops))

    def next_baseline(self, size: float, leading: float = 1.24) -> float:
        """Move down one line, to a new page if needed."""
        self.ensure(size * leading)
        self.y -= size * leading
        return self.y + size * 0.24

    def paragraph(self, runs: list[Run], size: float, align: str = "left", color: Color = BLACK,
                  leading: float = 1.24) -> None:
        width = self.right - self.left
        for line in wrap(runs, size, width, self.family):
            base = self.next_baseline(size, leading)
            x = self.left + (width - self.width_of(line, size)) / 2 if align == "center" else self.left
            self.draw(line, x, base, size, color)

    def entry(self, left: str, right: str, size: float, italic: bool = False) -> None:
        """Role line: bold left text; dates either inline in grey after ' | ' or flush right."""
        left_runs = [(t, b or not italic) for t, b in inline(left)]
        right_variant = "italic" if italic else "regular"
        if self.look.dates == "right" and right:
            right_w = text_width(right, size, self.family, right_variant)
            lines = wrap(left_runs, size, self.right - self.left - right_w - 12, self.family, italic)
            for n, line in enumerate(lines):
                base = self.next_baseline(size)
                self.draw(line, self.left, base, size)
                if n == 0:
                    self.draw([(right, right_variant)], self.right - right_w, base, size)
            return
        color = GREY if italic else BLACK
        lines = wrap(left_runs, size, self.right - self.left, self.family, italic)
        for n, line in enumerate(lines):
            base = self.next_baseline(size)
            self.draw(line, self.left, base, size, color)
            if n == len(lines) - 1 and right:
                x = self.left + self.width_of(line, size)
                self.draw([(f"  |  {right}", right_variant)], x, base, size, GREY)

    def rule(self, color: Color, gap_above: float, width: float) -> None:
        self.y -= gap_above
        self.pages[-1].ops.append(b"%.3f %.3f %.3f RG %.2f w %.2f %.2f m %.2f %.2f l S"
                                  % (*color, width, self.left, self.y, self.right, self.y))

    def heading(self, text: str, size: float) -> None:
        self.ensure(size * 3.6)
        if self.look.dates == "right":     # classic: small capitals, black
            self.y -= size * 1.3
            base, x = self.y + size * 0.22, self.left
            for word_index, word in enumerate(text.split()):
                parts = [(word[0].upper(), size)]
                if len(word) > 1:
                    parts.append((word[1:].upper(), size * 0.8))
                if word_index:
                    parts.insert(0, (" ", size))
                for part, s in parts:
                    self.pages[-1].ops.append(b"BT 0 0 0 rg %.2f %.2f Td /F2 %.2f Tf " % (x, base, s)
                                              + pdf_string(part) + b" Tj ET")
                    x += text_width(part, s, self.family, "bold")
            self.rule(BLACK, gap_above=3.0, width=0.6)
        else:                                  # modern: accent uppercase
            self.y -= size * 1.25
            self.draw([(text.upper(), "bold")], self.left, self.y + size * 0.22, size, self.look.accent)
            self.rule(self.look.accent, gap_above=2.6, width=0.8)

    def bullet(self, text: str, size: float) -> None:
        x = self.left + BULLET_INDENT
        for n, line in enumerate(wrap(inline(text), size, self.right - x, self.family)):
            base = self.next_baseline(size)
            if n == 0:
                self.draw([("•", "bold")], self.left + 2.5, base, size)
            self.draw(line, x, base, size)

    def save(self, out: Path, title: str) -> None:
        objects: list[bytes] = []

        def add(obj: bytes) -> int:
            objects.append(obj)
            return len(objects)

        cmap = to_unicode_cmap()
        to_unicode = add(b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream")
        fonts = {v: add(b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding /ToUnicode %d 0 R >>"
                        % (base.encode(), to_unicode)) for v, base in FAMILIES[self.family].items()}
        font_res = b" ".join(b"/%s %d 0 R" % (FONT_KEYS[v], i) for v, i in fonts.items())
        pages_id = len(objects) + 1 + 2 * len(self.pages)
        page_ids = []
        for page in self.pages:
            stream = b"\n".join(page.ops)
            content_id = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
            annots = b" /Annots [" + b" ".join(page.links) + b"]" if page.links else b""
            page_ids.append(add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.2f %.2f] /Contents %d 0 R "
                                b"/Resources << /Font << %s >> >>%s >>"
                                % (pages_id, self.w, self.h, content_id, font_res, annots)))
        add(b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % i for i in page_ids)
            + b"] /Count %d >>" % len(page_ids))  # becomes object pages_id
        catalog = add(b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id)
        now = datetime.now(timezone.utc).strftime("D:%Y%m%d%H%M%SZ").encode()
        info = add(b"<< /Title " + pdf_string(title) + b" /Author " + pdf_string(title)
                   + b" /Producer (job-outreach render.py) /CreationDate (" + now + b") >>")
        data = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for number, obj in enumerate(objects, start=1):
            offsets.append(len(data))
            data += b"%d 0 obj\n" % number + obj + b"\nendobj\n"
        xref = len(data)
        data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
        data += b"".join(b"%010d 00000 n \n" % o for o in offsets)
        data += (b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
                 % (len(objects) + 1, catalog, info, xref))
        out.write_bytes(bytes(data))


def _draw_header_line(writer: PdfWriter, text: str) -> None:
    runs, kind = header_line(text)
    align = writer.look.align
    separator = "  |  " if align == "center" else "  ·  "
    spaced = [(re.sub(r"\s+·\s+", separator, t), bold) for t, bold in runs]
    size = writer.look.body + 0.8 if kind == "bold" else writer.look.header_size()
    line = [(t, "bold" if bold else "regular") for t, bold in spaced]
    # A letter's margins are wider than its CV's: shrink a little before breaking a contact line in two.
    size = max(size * 0.9, min(size, size * (writer.right - writer.left - 0.5) / max(writer.width_of(line, size), 1)))
    writer.paragraph(spaced, size, align=align,
                     color=GREY if kind == "grey" else BLACK, leading=1.28)


def _kept_together(writer: PdfWriter, blocks: list[Block], start: int, body: float) -> float:
    """Height of a heading or job entry with what must stay on its page: its detail line and its first bullet."""
    # Measured as it is drawn below: too high an estimate would push the end of a full page onto a second one.
    height, width = 0.0, writer.right - writer.left
    for i, (style, text) in enumerate(blocks[start:], start):
        if style == "Heading1":
            if i > start:
                break
            height += 24.6 if writer.look.dates == "right" else 22.9
            continue
        left, _, right = text.partition("\t")
        size = body + {"Entry": 0.2, "EntrySub": -0.3}.get(style, 0)
        room = width - (BULLET_INDENT if style == "ListBullet" else 0)
        if right and writer.look.dates == "right":
            room -= text_width(right, size, writer.family, "italic" if style == "EntrySub" else "regular") + 12
        height += len(wrap(inline(left), size, room, writer.family)) * size * 1.24
        if style == "Entry":
            height += 0 if blocks[i - 1][0] == "Heading1" else 3
        elif style != "EntrySub":
            break
    return height


def render_pdf(blocks: list[Block], title: str, out: Path, paper: str, look: Look) -> None:
    written = [printable(text) for _, text in blocks]
    if missing := set().union(*(unknown for _, unknown in written)):
        raise ValueError(f"the PDF fonts do not have: {' '.join(sorted(missing))}  Replace them, or write a .docx instead")
    blocks = [(style, text) for (style, _), (text, _) in zip(blocks, written, strict=True)]
    title = printable(title)[0]
    letter = is_letter(blocks)
    writer = PdfWriter(paper, look, LETTER_MARGIN if letter else look.margin)
    body = look.body_size(letter)
    for i, (style, text) in enumerate(blocks):
        if style in ("Heading1", "Entry"):
            writer.ensure(_kept_together(writer, blocks, i, body))
        if style == "Title":
            name = text.upper() if look.name_upper else text
            color = look.accent if look.dates == "inline" else BLACK
            writer.paragraph([(name, True)], look.name_size, align=look.align, color=color, leading=1.1)
            writer.y -= 1
        elif style == "Header":
            _draw_header_line(writer, text)
            if i + 1 < len(blocks) and blocks[i + 1][0] != "Header":
                writer.y -= 3
                if letter:
                    writer.rule(look.accent, gap_above=4, width=0.8)
                    writer.y -= 20
        elif style == "LetterDate":
            writer.paragraph([(text, False)], body - 0.6, color=GREY)
            writer.y -= 12
        elif style == "LetterTo":
            writer.paragraph([(text, False)], body)
            writer.y -= 12
        elif style == "LetterRole":
            writer.paragraph([(text, True)], body + 1.2, color=look.accent)
            writer.y -= 12
        elif style == "LetterName":
            writer.y -= 4
            writer.paragraph([(text, True)], body + 0.6)
        elif style == "Heading1":
            writer.y -= 5
            writer.heading(text, 11.5 if look.dates == "inline" else 12)
            writer.y -= 1
        elif style == "Entry":
            left, _, right = text.partition("\t")
            writer.y -= 3 if blocks[i - 1][0] != "Heading1" else 0
            writer.entry(left, right, body + 0.2)
        elif style == "EntrySub":
            left, _, right = text.partition("\t")
            writer.entry(left, right, body - 0.3, italic=True)
        elif style == "ListBullet":
            writer.bullet(text, body)
            writer.y -= 0.6
        else:
            writer.paragraph(inline(text), body, leading=1.45 if letter else 1.24)
            writer.y -= 10 if letter else 1.5
    writer.save(out, title)
