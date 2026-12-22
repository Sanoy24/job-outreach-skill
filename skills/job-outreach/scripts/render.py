"""Render a CV or cover letter from Markdown to an ATS-safe PDF (default) or .docx.

Two looks, both a single column of real text in reading order (what ATS parsers read):
- modern (default): sans-serif, name in bold uppercase with a colored accent, accent
  section headings with a rule, dates in grey after the role, links colored.
- classic: serif "Jake's Resume" look, centered name, small-caps headings, dates flush right.
Standard library only. The format comes from the output name (.pdf or .docx).

Markdown:
    # Name
    **Headline, for example: Backend Engineer | Python, PostgreSQL**     (optional, bold)
    City · email · phone                                                (each header line kept as is)
    linkedin.com/in/you · github.com/you
    ## Section
    ### Role · Company | Jan 2024 - Present                             (dates after " | ")
    One line about the company, or the location                         (optional, italic)
    - **Lead-in:** bullet text with **bold numbers** and [links](https://...)
    **Languages:** Python, SQL                                          (label lines, one per line)

    python render.py cv.md -o First-Last-CV-Company.pdf
    python render.py cv.md -o First-Last-CV-Company.pdf --style classic --paper letter
    python render.py cv.md -o First-Last-CV-Company.docx
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

# ---------- Markdown to blocks ----------
# Styles: Title, Header, Heading1, Entry, EntrySub, ListBullet, Normal.
# Entry and EntrySub carry "left\tright".

LABEL_LINE = re.compile(r"^\*\*[^*]{1,40}:\*\*")


def inline(text: str) -> list[tuple[str, bool]]:
    """Inline Markdown to (text, bold) runs. [text](url) becomes 'text (url)' unless text is the url."""
    def link(m):
        label, url = m.group(1), m.group(2)
        bare = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
        return label if label.rstrip("/") in (url.rstrip("/"), bare) else f"{label} ({bare})"
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
    return [(part, bool(i % 2)) for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)) if part]


def split_pipe(text: str) -> str:
    left, sep, right = text.rpartition(" | ")
    return f"{left.strip()}\t{right.strip()}" if sep else text.strip()


def parse(markdown: str) -> tuple[list[tuple[str, str]], str]:
    """Markdown to (style, text) blocks, plus the document title (the '# Name' line)."""
    blocks, buffer, title = [], [], ""
    in_header = after_entry = False

    def flush():
        if buffer:
            blocks.append(("Normal", " ".join(buffer)))
            buffer.clear()

    for raw in markdown.splitlines():
        line = raw.strip()
        if line.startswith("|") or line.startswith("!["):
            raise ValueError(f"tables and images are not ATS-safe; remove: {line[:40]}")
        if not line:
            flush()
            after_entry = False
            if in_header and blocks and blocks[-1][0] == "Header":
                in_header = False  # the header block ends at the first blank line after it
            continue
        if line.startswith("# "):
            flush(); title = line[2:].strip(); blocks.append(("Title", title)); in_header = True
        elif line.startswith("## "):
            flush(); blocks.append(("Heading1", line[3:].strip())); in_header = False
        elif line.startswith("### "):
            flush(); blocks.append(("Entry", split_pipe(line[4:]))); in_header = False
            after_entry = True
            continue
        elif in_header:
            blocks.append(("Header", line))
        elif re.match(r"[-*] \S", line):
            flush(); blocks.append(("ListBullet", line[2:].strip()))
        elif after_entry:
            blocks.append(("EntrySub", split_pipe(line)))
        elif LABEL_LINE.match(line):
            flush(); buffer.append(line); flush()
        else:
            buffer.append(line)
        after_entry = False
    flush()
    return blocks, title


def is_letter(blocks: list[tuple[str, str]]) -> bool:
    """A document without section headings (a cover letter) gets letter spacing."""
    return not any(style == "Heading1" for style, _ in blocks)


# ---------- Looks ----------

STYLES = {
    "modern": {"family": "helvetica", "accent": (0.12, 0.37, 0.75), "name_size": 22, "name_upper": True,
               "align": "left", "dates": "inline", "body": 9.8, "margin": 36.0},
    "classic": {"family": "times", "accent": (0.0, 0.0, 0.0), "name_size": 22, "name_upper": False,
                "align": "center", "dates": "right", "body": 10.5, "margin": 40.0},
}
BLACK, GREY = (0.0, 0.0, 0.0), (0.33, 0.33, 0.33)

# ---------- PDF ----------

PDF_PAPER = {"a4": (595.28, 841.89), "letter": (612.0, 792.0)}
MARGIN_TOP, MARGIN_BOTTOM, LETTER_MARGIN = 34.0, 34.0, 64.0
BULLET_INDENT = 11.0
FAMILIES = {
    "times": {"regular": "Times-Roman", "bold": "Times-Bold", "italic": "Times-Italic"},
    "helvetica": {"regular": "Helvetica", "bold": "Helvetica-Bold", "italic": "Helvetica-Oblique"},
}
# Glyph widths (1/1000 em), ASCII 32-126 plus common extras, measured from metric-compatible
# fonts (Times New Roman for Times, Arial for Helvetica).
METRICS = {
    "times": {
        "regular": ([250, 333, 408, 500, 500, 833, 778, 180, 333, 333, 500, 564, 250, 333, 250, 278, 500, 500, 500, 500, 500, 500, 500, 500, 500, 500, 278, 278, 564, 564, 564, 444, 921, 722, 667, 667, 722, 611, 556, 722, 722, 333, 389, 722, 611, 889, 722, 722, 556, 722, 667, 556, 611, 722, 722, 944, 722, 722, 611, 333, 278, 333, 469, 500, 333, 444, 500, 444, 500, 444, 333, 500, 500, 278, 278, 500, 278, 778, 500, 500, 500, 500, 333, 389, 278, 500, 500, 722, 500, 500, 444, 480, 200, 480, 541],
                    {'·': 333, '•': 350, '–': 500, '—': 1000, '’': 333, '‘': 333, '“': 444, '”': 444, '…': 1000, '€': 500, '°': 400, 'é': 444, 'è': 444, 'ü': 500, 'ö': 500, 'ä': 444, 'ñ': 500, 'ç': 444, 'á': 444, 'í': 278, 'ó': 500, 'ú': 500}),
        "bold": ([250, 333, 555, 500, 500, 1000, 833, 278, 333, 333, 500, 570, 250, 333, 250, 278, 500, 500, 500, 500, 500, 500, 500, 500, 500, 500, 333, 333, 570, 570, 570, 500, 930, 722, 667, 722, 722, 667, 611, 778, 778, 389, 500, 778, 667, 944, 722, 778, 611, 778, 722, 556, 667, 722, 722, 1000, 722, 722, 667, 333, 278, 333, 581, 500, 333, 500, 556, 444, 556, 444, 333, 500, 556, 278, 333, 556, 278, 833, 556, 500, 556, 556, 444, 389, 333, 556, 500, 722, 500, 500, 444, 394, 220, 394, 520],
                    {'·': 334, '•': 350, '–': 500, '—': 1000, '’': 333, '‘': 333, '“': 500, '”': 500, '…': 1000, '€': 500, '°': 400, 'é': 444, 'è': 444, 'ü': 556, 'ö': 500, 'ä': 500, 'ñ': 556, 'ç': 444, 'á': 500, 'í': 278, 'ó': 500, 'ú': 556}),
        "italic": ([250, 333, 420, 500, 500, 833, 778, 214, 333, 333, 500, 675, 250, 333, 250, 278, 500, 500, 500, 500, 500, 500, 500, 500, 500, 500, 333, 333, 675, 675, 675, 500, 920, 611, 611, 667, 722, 611, 611, 722, 722, 333, 444, 667, 556, 833, 667, 722, 611, 722, 611, 500, 556, 722, 611, 833, 611, 556, 556, 389, 278, 389, 422, 500, 333, 500, 500, 444, 500, 444, 278, 500, 500, 278, 278, 444, 278, 722, 500, 500, 500, 500, 389, 389, 278, 500, 444, 667, 444, 444, 389, 400, 275, 400, 541],
                    {'·': 250, '•': 350, '–': 500, '—': 889, '’': 333, '‘': 333, '“': 556, '”': 556, '…': 889, '€': 500, '°': 400, 'é': 444, 'è': 444, 'ü': 500, 'ö': 500, 'ä': 500, 'ñ': 500, 'ç': 444, 'á': 500, 'í': 278, 'ó': 500, 'ú': 500}),
    },
    "helvetica": {
        "regular": ([278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584],
                    {'·': 333, '•': 350, '–': 556, '—': 1000, '’': 222, '‘': 222, '“': 333, '”': 333, '…': 1000, '€': 556, '°': 400, 'é': 556, 'è': 556, 'ü': 556, 'ö': 556, 'ä': 556, 'ñ': 556, 'ç': 500, 'á': 556, 'í': 278, 'ó': 556, 'ú': 556}),
        "bold": ([278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584],
                    {'·': 333, '•': 350, '–': 556, '—': 1000, '’': 278, '‘': 278, '“': 500, '”': 500, '…': 1000, '€': 556, '°': 400, 'é': 556, 'è': 556, 'ü': 611, 'ö': 611, 'ä': 556, 'ñ': 611, 'ç': 556, 'á': 556, 'í': 278, 'ó': 611, 'ú': 611}),
        "italic": ([278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584],
                    {'·': 333, '•': 350, '–': 556, '—': 1000, '’': 222, '‘': 222, '“': 333, '”': 333, '…': 1000, '€': 556, '°': 400, 'é': 556, 'è': 556, 'ü': 556, 'ö': 556, 'ä': 556, 'ñ': 556, 'ç': 500, 'á': 556, 'í': 278, 'ó': 556, 'ú': 556}),
    },
}


def char_width(ch: str, family: str, variant: str) -> float:
    table, extra = METRICS[family][variant]
    code = ord(ch)
    if 32 <= code <= 126:
        return table[code - 32]
    return extra.get(ch, 500)


def text_width(text: str, size: float, family: str = "helvetica", variant: str = "regular") -> float:
    return sum(char_width(c, family, variant) for c in text) * size / 1000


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


def link_target(word: str) -> str | None:
    """The URI a word should link to: emails and web addresses, never things like 'Node.js' or '99.9%'."""
    word = word.rstrip(".,;:)")
    if EMAIL_RE.match(word):
        return "mailto:" + word
    m = URL_RE.match(word)
    if not m:
        return None
    host = word.split("://")[-1].split("/")[0]
    tld = host.rsplit(".", 1)[-1]
    if m.group(1) or m.group(2) or "/" in word.split("://")[-1] or (tld in LINK_TLDS and tld.islower()):
        return word if m.group(1) else "https://" + word
    return None


def wrap(runs, size, width, family, italic=False):
    """Greedy word wrap over (text, bold) runs. Returns lines of (word, variant)."""
    words = []
    for text, bold in runs:
        variant = "bold" if bold else ("italic" if italic else "regular")
        for piece in re.split(r"( +)", text):
            if piece:
                words.append(("", variant, True) if piece.isspace() else (piece, variant, False))
    lines, line, used, pending = [], [], 0.0, False
    for word, variant, is_space in words:
        if is_space:
            pending = bool(line)
            continue
        space = text_width(" ", size, family, variant) if pending else 0.0
        w = text_width(word, size, family, variant)
        if line and used + space + w > width:
            lines.append(line)
            line, used, space = [], 0.0, 0.0
        if space:
            line.append((" ", variant))
        line.append((word, variant))
        used += space + w
        pending = False
    if line:
        lines.append(line)
    return lines


class PdfPage:
    def __init__(self):
        self.ops: list[bytes] = []
        self.links: list[bytes] = []


class PdfWriter:
    FONT_KEYS = {"regular": b"F1", "bold": b"F2", "italic": b"F3"}

    def __init__(self, paper: str, look: dict, margin_x: float):
        self.w, self.h = PDF_PAPER[paper]
        self.look = look
        self.family = look["family"]
        self.left, self.right = margin_x, self.w - margin_x
        self.top, self.bottom = self.h - MARGIN_TOP, MARGIN_BOTTOM
        self.pages = [PdfPage()]
        self.y = self.top

    def new_page(self):
        self.pages.append(PdfPage())
        self.y = self.top

    def ensure(self, height: float):
        if self.y - height < self.bottom and self.y < self.top:
            self.new_page()

    def width_of(self, words, size):
        return sum(text_width(t, size, self.family, v) for t, v in words)

    def draw(self, words, x, baseline, size, color=BLACK):
        """Draw (word, variant) pieces from x. Links get the accent color and a link annotation."""
        page = self.pages[-1]
        ops = [b"BT %.2f %.2f Td" % (x, baseline)]
        cursor, current = x, None
        for word, variant in words:
            target = link_target(word)
            want = self.look["accent"] if target else color
            if want != current:
                ops.append(b" %.3f %.3f %.3f rg" % want)
                current = want
            ops.append(b" /%s %.2f Tf " % (self.FONT_KEYS[variant], size) + pdf_string(word) + b" Tj")
            if target:
                shown = text_width(word.rstrip(".,;:)"), size, self.family, variant)
                page.links.append(
                    b"<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [%.2f %.2f %.2f %.2f] "
                    b"/A << /S /URI /URI " % (cursor, baseline - size * 0.25, cursor + shown, baseline + size)
                    + pdf_string(target) + b" >> >>")
            cursor += text_width(word, size, self.family, variant)
        ops.append(b" ET")
        page.ops.append(b"\n".join(ops))

    def paragraph(self, runs, size, x_from=None, width=None, align="left", italic=False, color=BLACK,
                  leading=1.24, first_prefix=None):
        x_from = self.left if x_from is None else x_from
        width = (self.right - x_from) if width is None else width
        lines = wrap(runs, size, width, self.family, italic)
        for n, line in enumerate(lines):
            self.ensure(size * leading)
            self.y -= size * leading
            base = self.y + size * 0.24
            used = self.width_of(line, size)
            x = x_from + (width - used) / 2 if align == "center" else x_from
            if n == 0 and first_prefix:
                self.draw(first_prefix[0], first_prefix[1], base, size)
            self.draw(line, x, base, size, color)
        return lines

    def entry(self, left, right, size, italic=False):
        """Role line: bold left text; dates either inline in grey after ' | ' or flush right."""
        left_runs = [(t, b or not italic) for t, b in inline(left)]
        right_variant = "italic" if italic else "regular"
        if self.look["dates"] == "right" and right:
            right_w = text_width(right, size, self.family, right_variant)
            lines = wrap(left_runs, size, self.right - self.left - right_w - 12, self.family, italic)
            for n, line in enumerate(lines):
                self.ensure(size * 1.24)
                self.y -= size * 1.24
                base = self.y + size * 0.24
                self.draw(line, self.left, base, size)
                if n == 0:
                    self.draw([(right, right_variant)], self.right - right_w, base, size)
            return
        color = GREY if italic else BLACK
        lines = wrap(left_runs, size, self.right - self.left, self.family, italic)
        for n, line in enumerate(lines):
            self.ensure(size * 1.24)
            self.y -= size * 1.24
            base = self.y + size * 0.24
            self.draw(line, self.left, base, size, color)
            if n == len(lines) - 1 and right:
                x = self.left + self.width_of(line, size)
                self.draw([(f"  |  {right}", right_variant)], x, base, size, GREY)

    def rule(self, color, gap_above=1.5, width=0.7):
        self.y -= gap_above
        self.pages[-1].ops.append(b"%.3f %.3f %.3f RG %.2f w %.2f %.2f m %.2f %.2f l S"
                                  % (*color, width, self.left, self.y, self.right, self.y))

    def heading(self, text, size):
        self.ensure(size * 3.6)
        if self.look["dates"] == "right":     # classic: small capitals, black
            self.y -= size * 1.3
            base, x = self.y + size * 0.22, self.left
            for word_index, word in enumerate(text.split()):
                parts = [(word[0].upper(), size), (word[1:].upper(), size * 0.8)] if len(word) > 1 else [(word.upper(), size)]
                if word_index:
                    parts.insert(0, (" ", size))
                for part, s in parts:
                    self.pages[-1].ops.append(b"BT 0 0 0 rg %.2f %.2f Td /F2 %.2f Tf " % (x, base, s)
                                              + pdf_string(part) + b" Tj ET")
                    x += text_width(part, s, self.family, "bold")
            self.rule(BLACK, gap_above=3.0, width=0.6)
        else:                                  # modern: accent uppercase
            self.y -= size * 1.25
            self.draw([(text.upper(), "bold")], self.left, self.y + size * 0.22, size, self.look["accent"])
            self.rule(self.look["accent"], gap_above=2.6, width=0.8)

    def bullet(self, text, size):
        x = self.left + BULLET_INDENT
        self.paragraph(inline(text), size, x_from=x, first_prefix=([("•", "bold")], self.left + 2.5))

    def save(self, out: Path, title: str):
        objects: list[bytes] = []

        def add(obj: bytes) -> int:
            objects.append(obj)
            return len(objects)

        cmap = to_unicode_cmap()
        to_unicode = add(b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream")
        fonts = {v: add(b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding /ToUnicode %d 0 R >>"
                        % (base.encode(), to_unicode)) for v, base in FAMILIES[self.family].items()}
        font_res = b" ".join(b"/%s %d 0 R" % (self.FONT_KEYS[v], i) for v, i in fonts.items())
        pages_id = len(objects) + 1 + 2 * len(self.pages)
        page_ids = []
        for page in self.pages:
            stream = b"\n".join(page.ops)
            content_id = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
            annots = b" /Annots [" + b" ".join(page.links) + b"]" if page.links else b""
            page_ids.append(add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.2f %.2f] /Contents %d 0 R "
                                b"/Resources << /Font << %s >> >>%s >>"
                                % (pages_id, self.w, self.h, content_id, font_res, annots)))
        assert add(b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % i for i in page_ids)
                   + b"] /Count %d >>" % len(page_ids)) == pages_id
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


def header_line(line: str) -> tuple[list, str]:
    """Style a header line: fully bold (headline), contact details (grey), or plain."""
    if re.fullmatch(r"\*\*.+\*\*", line):
        return [(line[2:-2], True)], "bold"
    if re.search(r"@|\+?\d[\d ()-]{7,}\d|\(UTC", line):
        return inline(line), "grey"
    return inline(line), "plain"


def render_pdf(blocks, title, out: Path, paper: str, look: dict) -> None:
    letter = is_letter(blocks)
    writer = PdfWriter(paper, look, LETTER_MARGIN if letter else look["margin"])
    body = look["body"] + (1.0 if letter else 0)
    align = look["align"]
    for i, (style, text) in enumerate(blocks):
        if style == "Title":
            name = text.upper() if look["name_upper"] else text
            color = look["accent"] if look["dates"] == "inline" else BLACK
            writer.paragraph([(name, True)], look["name_size"], align=align, color=color, leading=1.1)
            writer.y -= 1
        elif style == "Header":
            runs, kind = header_line(text)
            if align == "center":
                text_runs = [(re.sub(r"\s+·\s+", "  |  ", t), b) for t, b in runs]
            else:
                text_runs = [(re.sub(r"\s+·\s+", "  ·  ", t), b) for t, b in runs]
            size = body + 0.8 if kind == "bold" else body - 0.4
            writer.paragraph(text_runs, size, align=align, color=GREY if kind == "grey" else BLACK, leading=1.28)
            if i + 1 < len(blocks) and blocks[i + 1][0] != "Header":
                writer.y -= 3
                if letter:
                    writer.rule(look["accent"], gap_above=3, width=0.6)
                    writer.y -= 16
        elif style == "Heading1":
            writer.y -= 5
            writer.heading(text, 11.5 if look["dates"] == "inline" else 12)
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
            writer.paragraph(inline(text), body, leading=1.32 if letter else 1.24)
            writer.y -= 9 if letter else 1.5
    writer.save(out, title)


# ---------- DOCX ----------

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
DOCX_PAPER = {"a4": (11906, 16838), "letter": (12240, 15840)}
DOCX_FONTS = {"times": "Times New Roman", "helvetica": "Arial"}

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
</Types>"""

ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
</Relationships>"""

DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>
</Relationships>"""

NUMBERING = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering {W}>
<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="singleLevel"/>
<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/>
<w:pPr><w:ind w:left="260" w:hanging="200"/></w:pPr></w:lvl></w:abstractNum>
<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
</w:numbering>"""


def hex_color(rgb) -> str:
    return "".join(f"{round(c * 255):02X}" for c in rgb)


def docx_styles(look: dict, text_width_twips: int, letter: bool) -> str:
    font = DOCX_FONTS[look["family"]]
    accent = hex_color(look["accent"])
    jc = '<w:jc w:val="center"/>' if look["align"] == "center" else ""
    half = lambda pt: str(round(pt * 2))  # noqa: E731

    def style(sid, name, size, bold=False, italic=False, before=0, after=0, extra_ppr="", color=None, caps=""):
        rpr = (f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/>' + ("<w:b/>" if bold else "")
               + ("<w:i/>" if italic else "") + caps + (f'<w:color w:val="{color}"/>' if color else "")
               + f'<w:sz w:val="{half(size)}"/><w:szCs w:val="{half(size)}"/>')
        return (f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/><w:basedOn w:val="Normal"/>'
                f'<w:qFormat/><w:pPr><w:spacing w:before="{before}" w:after="{after}"/>{extra_ppr}</w:pPr>'
                f'<w:rPr>{rpr}</w:rPr></w:style>')
    tab = f'<w:tabs><w:tab w:val="right" w:pos="{text_width_twips}"/></w:tabs>' if look["dates"] == "right" else ""
    body = look["body"] + (1.0 if letter else 0)
    heading_caps = "<w:smallCaps/>" if look["dates"] == "right" else "<w:caps/>"
    heading_color = None if look["dates"] == "right" else accent
    rule_color = "000000" if look["dates"] == "right" else accent
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles {W}>
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/>
<w:sz w:val="{half(body)}"/><w:szCs w:val="{half(body)}"/><w:lang w:val="en-US"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="{180 if letter else 30}" w:line="252" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>
{style("Title", "Title", look["name_size"], bold=True, after=20, extra_ppr=jc,
       color=None if look["dates"] == "right" else accent, caps="<w:caps/>" if look["name_upper"] else "")}
{style("Header", "Header Line", body - 0.4, after=10, extra_ppr=jc)}
{style("Heading1", "heading 1", 11.5, bold=True, before=140, after=60, color=heading_color, caps=heading_caps,
       extra_ppr=f'<w:keepNext/><w:outlineLvl w:val="0"/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="{rule_color}"/></w:pBdr>')}
{style("Entry", "Entry", body + 0.2, bold=True, before=60, extra_ppr='<w:keepNext/>' + tab)}
{style("EntrySub", "Entry Detail", body - 0.3, italic=True, after=20, color="555555", extra_ppr='<w:keepNext/>' + tab)}
<w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/><w:basedOn w:val="Normal"/>
<w:qFormat/><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr><w:spacing w:after="10"/>
<w:ind w:left="260" w:hanging="200"/></w:pPr></w:style>
</w:styles>"""


def docx_paragraph(style: str, text: str, look: dict) -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style != "Normal" else ""
    left, tab, right = text.partition("\t")
    if style == "Header" and re.fullmatch(r"\*\*.+\*\*", left):
        runs = [(left[2:-2], True)]
    else:
        runs = inline(left)
    grey = style == "Header" and re.search(r"@|\+?\d[\d ()-]{7,}\d|\(UTC", left)
    out = []
    for part, bold in runs:
        rpr = ("<w:b/>" if bold else "") + ('<w:color w:val="555555"/>' if grey else "")
        out.append(f'<w:r>{f"<w:rPr>{rpr}</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    if tab:
        if look["dates"] == "right":
            out.append(f'<w:r><w:rPr><w:b w:val="0"/></w:rPr><w:tab/><w:t xml:space="preserve">{escape(right)}</w:t></w:r>')
        else:
            out.append(f'<w:r><w:rPr><w:b w:val="0"/><w:color w:val="555555"/></w:rPr>'
                       f'<w:t xml:space="preserve">  |  {escape(right)}</w:t></w:r>')
    return f"<w:p>{ppr}{''.join(out)}</w:p>"


def render_docx(blocks, title, out: Path, paper: str, look: dict) -> None:
    width, height = DOCX_PAPER[paper]
    letter = is_letter(blocks)
    margin_x = 1280 if letter else round(look["margin"] * 20)
    body = "".join(docx_paragraph(s, t, look) for s, t in blocks)
    sect = (f'<w:sectPr><w:pgSz w:w="{width}" w:h="{height}"/>'
            f'<w:pgMar w:top="680" w:right="{margin_x}" w:bottom="680" w:left="{margin_x}" '
            f'w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>')
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {W}><w:body>'
                + body + sect + "</w:body></w:document>")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f"<dc:title>{escape(title)}</dc:title><dc:creator>{escape(title)}</dc:creator>"
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created></cp:coreProperties>')
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("_rels/.rels", ROOT_RELS)
        zf.writestr("word/_rels/document.xml.rels", DOC_RELS)
        zf.writestr("word/document.xml", document)
        zf.writestr("word/styles.xml", docx_styles(look, width - 2 * margin_x, letter))
        zf.writestr("word/numbering.xml", NUMBERING)
        zf.writestr("docProps/core.xml", core)


# ---------- CLI ----------

def render(markdown: str, out: Path, paper: str = "a4", style: str = "modern") -> None:
    blocks, title = parse(markdown)
    look = STYLES[style]
    suffix = out.suffix.lower()
    if suffix == ".pdf":
        render_pdf(blocks, title, out, paper, look)
    elif suffix == ".docx":
        render_docx(blocks, title, out, paper, look)
    else:
        raise ValueError(f"output must end in .pdf or .docx, not {suffix or 'nothing'}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render a Markdown CV or cover letter to an ATS-safe PDF or .docx.")
    ap.add_argument("markdown", help="input Markdown file")
    ap.add_argument("-o", "--output", required=True, help="output path ending in .pdf (default choice) or .docx")
    ap.add_argument("--paper", choices=["a4", "letter"], default="a4")
    ap.add_argument("--style", choices=list(STYLES), default="modern",
                    help="modern (default: sans-serif, colored accents) or classic (serif, centered, Jake's Resume look)")
    args = ap.parse_args(argv)
    try:
        render(Path(args.markdown).read_text(encoding="utf-8"), Path(args.output), args.paper, args.style)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
