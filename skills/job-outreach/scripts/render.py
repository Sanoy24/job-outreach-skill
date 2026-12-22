"""Render a CV or cover letter from Markdown to an ATS-safe PDF (default) or .docx.

PDF: a real text PDF (never an image), single column, Helvetica, text drawn in
reading order, so ATS parsers extract it cleanly. .docx: real Word heading and
list styles. Both: no tables, text boxes, headers, footers or images.
Standard library only. The format comes from the output file's extension.

Supported Markdown: '# Name' (title), '## Section', '### Role line', '- bullet',
paragraphs separated by blank lines, **bold** and [text](url).

    python render.py cv.md -o Sam-Rivera-CV-Ferncroft.pdf
    python render.py cover-letter.md -o Sam-Rivera-Cover-Letter-Ferncroft.pdf --paper letter
    python render.py cv.md -o Sam-Rivera-CV-Ferncroft.docx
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

STYLES = ("Title", "Heading1", "Heading2", "ListBullet", "Normal")


def inline(text: str) -> list[tuple[str, bool]]:
    """Inline Markdown to (text, bold) runs. [text](url) becomes 'text (url)' unless text is the url."""
    def link(m):
        label, url = m.group(1), m.group(2)
        bare = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
        return label if label.rstrip("/") in (url.rstrip("/"), bare) else f"{label} ({bare})"
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
    return [(part, bool(i % 2)) for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)) if part]


def parse(markdown: str) -> tuple[list[tuple[str, str]], str]:
    """Markdown to (style, text) blocks, plus the document title (the '# Name' line)."""
    blocks, buffer, title = [], [], ""

    def flush():
        if buffer:
            blocks.append(("Normal", " ".join(buffer)))
            buffer.clear()

    for raw in markdown.splitlines():
        line = raw.strip()
        if not line:
            flush()
        elif line.startswith("### "):
            flush(); blocks.append(("Heading2", line[4:].strip()))
        elif line.startswith("## "):
            flush(); blocks.append(("Heading1", line[3:].strip()))
        elif line.startswith("# "):
            flush(); title = line[2:].strip(); blocks.append(("Title", title))
        elif re.match(r"[-*] \S", line):
            flush(); blocks.append(("ListBullet", line[2:].strip()))
        elif line.startswith("|") or line.startswith("!["):
            raise ValueError(f"tables and images are not ATS-safe; remove: {line[:40]}")
        else:
            buffer.append(line)
    flush()
    return blocks, title


def is_letter(blocks: list[tuple[str, str]]) -> bool:
    """A document without section headings (a cover letter) gets wider paragraph gaps."""
    return not any(style.startswith("Heading") for style, _ in blocks)


# ---------- PDF ----------

PDF_PAPER = {"a4": (595.28, 841.89), "letter": (612.0, 792.0)}
PDF_MARGIN = 50.0
# (font size, bold, space before, space after) per style, in points.
PDF_LAYOUT = {
    "Title": (18, True, 0, 4),
    "Heading1": (12, True, 10, 3),
    "Heading2": (10.5, True, 6, 1),
    "ListBullet": (10, False, 0, 1.5),
    "Normal": (10, False, 0, 3),
}
LINE = 1.25
BULLET_INDENT = 14.0
# Glyph widths (1/1000 em) of the standard Helvetica fonts, ASCII 32 to 126.
_HELV = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556,
         556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667,
         611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667,
         667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500,
         222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]
_HELV_BOLD = [278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556,
              556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611, 975, 722, 722, 722,
              722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722,
              667, 944, 667, 667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556, 611, 556, 333, 611,
              611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556,
              500, 389, 280, 389, 584]
_EXTRA = {"·": 278, "•": 350, "–": 556, "—": 1000, "’": 222, "‘": 222, "“": 333, "”": 333, "…": 1000,
          "€": 556, "°": 400}


def char_width(ch: str, bold: bool) -> float:
    code = ord(ch)
    if 32 <= code <= 126:
        return (_HELV_BOLD if bold else _HELV)[code - 32]
    if bold and ch in "’‘“”":
        return {"’": 278, "‘": 278, "“": 500, "”": 500}[ch]
    return _EXTRA.get(ch, 556)


def text_width(text: str, bold: bool, size: float) -> float:
    return sum(char_width(c, bold) for c in text) * size / 1000


def pdf_string(text: str) -> bytes:
    data = text.encode("cp1252", errors="replace")
    return b"(" + data.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def wrap(runs: list[tuple[str, bool]], size: float, width: float) -> list[list[tuple[str, bool]]]:
    """Greedy word wrap over mixed bold and regular runs."""
    words = []  # (word, bold, space_before)
    for text, bold in runs:
        for i, piece in enumerate(re.split(r"( +)", text)):
            if not piece:
                continue
            if piece.isspace():
                words.append(("", bold, True))
            else:
                words.append((piece, bold, False))
    lines, line, used, pending_space = [], [], 0.0, False
    for word, bold, is_space in words:
        if is_space:
            pending_space = bool(line)
            continue
        space = text_width(" ", bold, size) if pending_space else 0.0
        w = text_width(word, bold, size)
        if line and used + space + w > width:
            lines.append(line)
            line, used, space = [], 0.0, 0.0
        if space:
            line.append((" ", bold))
        line.append((word, bold))
        used += space + w
        pending_space = False
    if line:
        lines.append(line)
    return lines


def to_unicode_cmap() -> bytes:
    """CMap from the single-byte WinAnsi (cp1252) codes used in the content streams to Unicode."""
    pairs = []
    for code in range(32, 256):
        try:
            char = bytes([code]).decode("cp1252")
        except UnicodeDecodeError:
            continue
        pairs.append(b"<%02X> <%04X>" % (code, ord(char)))
    chunks = [pairs[i:i + 100] for i in range(0, len(pairs), 100)]  # at most 100 entries per block
    body = b"".join(b"%d beginbfchar\n" % len(c) + b"\n".join(c) + b"\nendbfchar\n" for c in chunks)
    return (b"/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            b"/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            b"/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
            b"1 begincodespacerange\n<00> <FF>\nendcodespacerange\n" + body
            + b"endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend")


EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
URL_RE = re.compile(r"^(https?://)?(www\.)?[a-z0-9-]+(\.[a-z0-9-]+)+(/[^\s]*)?$")
LINK_TLDS = {"com", "io", "dev", "org", "net", "co", "me", "app", "ai", "so", "xyz", "tech", "page", "site", "info"}


def link_target(word: str) -> str | None:
    """The URI a word should link to: emails and web addresses, never things like 'Node.js' or '99.9%'."""
    word = word.rstrip(".,;:)")
    if EMAIL_RE.match(word):
        return "mailto:" + word
    m = URL_RE.match(word)
    if not m:
        return None
    host = word.split("://")[-1].split("/")[0]
    if m.group(1) or m.group(2) or "/" in word.split("://")[-1] or host.rsplit(".", 1)[-1] in LINK_TLDS:
        return word if m.group(1) else "https://" + word
    return None


def render_pdf(blocks: list[tuple[str, str]], title: str, out: Path, paper: str) -> None:
    page_w, page_h = PDF_PAPER[paper]
    left, right, top, bottom = PDF_MARGIN, page_w - PDF_MARGIN, page_h - PDF_MARGIN, PDF_MARGIN
    pages: list[list[bytes]] = [[]]
    links: list[list[bytes]] = [[]]  # link annotations per page
    y = top

    def new_page():
        nonlocal y
        pages.append([])
        links.append([])
        y = top

    letter = is_letter(blocks)
    for index, (style, text) in enumerate(blocks):
        size, bold, before, after = PDF_LAYOUT[style]
        if letter and style == "Normal":
            after = 9
        leading = size * LINE
        x = left + (BULLET_INDENT if style == "ListBullet" else 0)
        lines = wrap([(t, b or bold) for t, b in inline(text)], size, right - x)
        if y != top:
            y -= before
        # Keep a heading with at least two lines of what follows it.
        needed = len(lines) * leading + (2 * 10 * LINE if style.startswith("Heading") else 0)
        if y - needed < bottom and y != top:
            new_page()
        for n, line in enumerate(lines):
            if y - leading < bottom:
                new_page()
            y -= leading
            baseline = y + (leading - size) / 2 + size * 0.2
            ops = []
            if style == "ListBullet" and n == 0:
                ops.append(b"BT /F1 %.2f Tf %.2f %.2f Td " % (size, left + 3, baseline) + pdf_string("•")
                           + b" Tj ET")
            ops.append(b"BT %.2f %.2f Td" % (x, baseline))
            cursor = x
            for word, is_bold in line:
                ops.append(b" /F%d %.2f Tf " % (2 if is_bold else 1, size) + pdf_string(word) + b" Tj")
                width = text_width(word, is_bold, size)
                target = link_target(word)
                if target:
                    shown = text_width(word.rstrip(".,;:)"), is_bold, size)
                    links[-1].append(
                        b"<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [%.2f %.2f %.2f %.2f] "
                        b"/A << /S /URI /URI " % (cursor, baseline - size * 0.25, cursor + shown, baseline + size)
                        + pdf_string(target) + b" >> >>")
                cursor += width
            ops.append(b" ET")
            pages[-1].append(b"\n".join(ops))
        y -= after

    objects: list[bytes] = []

    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    # A ToUnicode map tells every parser which character each byte is, including ·, •, ’ and accents.
    cmap = to_unicode_cmap()
    to_unicode = add(b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream")
    font1 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding "
                b"/ToUnicode %d 0 R >>" % to_unicode)
    font2 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding "
                b"/ToUnicode %d 0 R >>" % to_unicode)
    pages_id = len(objects) + 1 + 2 * len(pages)  # reserved after the page and content objects
    page_ids = []
    for content, annots in zip(pages, links):
        stream = b"\n".join(content)
        content_id = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        annots_entry = b" /Annots [" + b" ".join(annots) + b"]" if annots else b""
        page_ids.append(add(
            b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.2f %.2f] /Contents %d 0 R "
            b"/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >>%s >>"
            % (pages_id, page_w, page_h, content_id, font1, font2, annots_entry)))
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


# ---------- DOCX ----------

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
DOCX_PAPER = {"a4": (11906, 16838), "letter": (12240, 15840)}
DOCX_MARGIN = 1000  # twips, about 0.7 inch
FONT = "Calibri"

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


def _style(sid, name, size, bold=False, before=0, after=60, keep_next=False, extra_ppr=""):
    rpr = f'<w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/>' + ("<w:b/>" if bold else "") + \
          f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    ppr = f'<w:spacing w:before="{before}" w:after="{after}"/>' + ("<w:keepNext/>" if keep_next else "") + extra_ppr
    return (f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/>'
            f'<w:basedOn w:val="Normal"/><w:qFormat/><w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>')


DOCX_STYLES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles {W}>
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/>
<w:sz w:val="21"/><w:szCs w:val="21"/><w:lang w:val="en-US"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="60" w:line="259" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>
{_style("Title", "Title", 36, bold=True, after=40)}
{_style("Heading1", "heading 1", 24, bold=True, before=200, after=60, keep_next=True,
        extra_ppr='<w:outlineLvl w:val="0"/>')}
{_style("Heading2", "heading 2", 21, bold=True, before=120, after=20, keep_next=True,
        extra_ppr='<w:outlineLvl w:val="1"/>')}
<w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/><w:basedOn w:val="Normal"/>
<w:qFormat/><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr><w:spacing w:after="30"/>
<w:ind w:left="360" w:hanging="360"/></w:pPr></w:style>
</w:styles>"""

NUMBERING = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering {W}>
<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="singleLevel"/>
<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/>
<w:pPr><w:ind w:left="360" w:hanging="360"/></w:pPr></w:lvl></w:abstractNum>
<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
</w:numbering>"""


def docx_paragraph(style: str, text: str) -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style != "Normal" else ""
    runs = "".join(f'<w:r>{"<w:rPr><w:b/></w:rPr>" if bold else ""}'
                   f'<w:t xml:space="preserve">{escape(part)}</w:t></w:r>' for part, bold in inline(text))
    return f"<w:p>{ppr}{runs}</w:p>"


def render_docx(blocks: list[tuple[str, str]], title: str, out: Path, paper: str) -> None:
    width, height = DOCX_PAPER[paper]
    sect = (f'<w:sectPr><w:pgSz w:w="{width}" w:h="{height}"/>'
            f'<w:pgMar w:top="{DOCX_MARGIN}" w:right="{DOCX_MARGIN}" w:bottom="{DOCX_MARGIN}" '
            f'w:left="{DOCX_MARGIN}" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>')
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {W}><w:body>'
                + "".join(docx_paragraph(s, t) for s, t in blocks) + sect + "</w:body></w:document>")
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
        styles = DOCX_STYLES
        if is_letter(blocks):
            styles = styles.replace('w:after="60" w:line', 'w:after="180" w:line')
        zf.writestr("word/styles.xml", styles)
        zf.writestr("word/numbering.xml", NUMBERING)
        zf.writestr("docProps/core.xml", core)


# ---------- CLI ----------

def render(markdown: str, out: Path, paper: str = "a4") -> None:
    blocks, title = parse(markdown)
    suffix = out.suffix.lower()
    if suffix == ".pdf":
        render_pdf(blocks, title, out, paper)
    elif suffix == ".docx":
        render_docx(blocks, title, out, paper)
    else:
        raise ValueError(f"output must end in .pdf or .docx, not {suffix or 'nothing'}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render a Markdown CV or cover letter to an ATS-safe PDF or .docx.")
    ap.add_argument("markdown", help="input Markdown file")
    ap.add_argument("-o", "--output", required=True, help="output path ending in .pdf (default choice) or .docx")
    ap.add_argument("--paper", choices=["a4", "letter"], default="a4")
    args = ap.parse_args(argv)
    try:
        render(Path(args.markdown).read_text(encoding="utf-8"), Path(args.output), args.paper)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
