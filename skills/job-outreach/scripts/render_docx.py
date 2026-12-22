"""Render a CV or cover letter from Markdown to an ATS-safe .docx.

Single column, real Word heading and list styles, a standard font, no tables,
text boxes, headers, footers or images. Those are what ATS parsers read reliably.
Standard library only.

Supported Markdown: '# Name' (title), '## Section', '### Role line', '- bullet',
paragraphs separated by blank lines, **bold** and [text](url).

    python render_docx.py cv.md -o Sam-Rivera-CV-Ferncroft.docx
    python render_docx.py cover-letter.md -o Sam-Rivera-Cover-Letter-Ferncroft.docx --paper letter
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
PAPER = {"a4": (11906, 16838), "letter": (12240, 15840)}
MARGIN = 1000  # twips, about 0.7 inch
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


STYLES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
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


def runs(text: str) -> str:
    """Inline Markdown to runs: **bold**, [text](url) as 'text (url)' unless text is the url."""
    def link(m):
        label, url = m.group(1), m.group(2)
        bare = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
        return label if label.rstrip("/") in (url.rstrip("/"), bare) else f"{label} ({bare})"
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
    out = []
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if not part:
            continue
        bold = "<w:rPr><w:b/></w:rPr>" if i % 2 else ""
        out.append(f'<w:r>{bold}<w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    return "".join(out)


def paragraph(text: str, style: str | None = None) -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}{runs(text)}</w:p>"


def to_paragraphs(markdown: str) -> tuple[list[str], str]:
    paras, buffer, title = [], [], ""

    def flush():
        if buffer:
            paras.append(paragraph(" ".join(buffer)))
            buffer.clear()

    for raw in markdown.splitlines():
        line = raw.strip()
        if not line:
            flush()
        elif line.startswith("### "):
            flush(); paras.append(paragraph(line[4:], "Heading2"))
        elif line.startswith("## "):
            flush(); paras.append(paragraph(line[3:], "Heading1"))
        elif line.startswith("# "):
            flush(); title = line[2:].strip(); paras.append(paragraph(title, "Title"))
        elif re.match(r"[-*] \S", line):
            flush(); paras.append(paragraph(line[2:].strip(), "ListBullet"))
        elif line.startswith("|") or line.startswith("!["):
            raise ValueError(f"tables and images are not ATS-safe; remove: {line[:40]}")
        else:
            buffer.append(line)
    flush()
    return paras, title


def document_xml(paras: list[str], paper: str) -> str:
    width, height = PAPER[paper]
    sect = (f'<w:sectPr><w:pgSz w:w="{width}" w:h="{height}"/>'
            f'<w:pgMar w:top="{MARGIN}" w:right="{MARGIN}" w:bottom="{MARGIN}" w:left="{MARGIN}" '
            f'w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>')
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {W}><w:body>'
            + "".join(paras) + sect + "</w:body></w:document>")


def core_xml(title: str) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f"<dc:title>{escape(title)}</dc:title><dc:creator>{escape(title)}</dc:creator>"
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created></cp:coreProperties>')


def render(markdown: str, out: Path, paper: str = "a4") -> None:
    paras, title = to_paragraphs(markdown)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("_rels/.rels", ROOT_RELS)
        zf.writestr("word/_rels/document.xml.rels", DOC_RELS)
        zf.writestr("word/document.xml", document_xml(paras, paper))
        zf.writestr("word/styles.xml", STYLES)
        zf.writestr("word/numbering.xml", NUMBERING)
        zf.writestr("docProps/core.xml", core_xml(title))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render a Markdown CV or cover letter to an ATS-safe .docx.")
    ap.add_argument("markdown", help="input Markdown file")
    ap.add_argument("-o", "--output", required=True, help="output .docx path")
    ap.add_argument("--paper", choices=list(PAPER), default="a4")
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
