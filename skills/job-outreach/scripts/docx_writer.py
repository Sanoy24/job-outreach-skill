"""Write CV blocks as a Word document."""

from __future__ import annotations

import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from cv_markdown import CONTACT_LINE, Block, header_line, inline, is_letter
from looks import Color, Look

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


def hex_color(rgb: Color) -> str:
    return "".join(f"{round(c * 255):02X}" for c in rgb)


def docx_styles(look: Look, text_width_twips: int, letter: bool) -> str:
    font = DOCX_FONTS[look.family]
    accent = hex_color(look.accent)
    jc = '<w:jc w:val="center"/>' if look.align == "center" else ""

    def half(points: float) -> str:  # Word counts font sizes in half points
        return str(round(points * 2))

    def style(sid: str, name: str, size: float, *, bold: bool = False, italic: bool = False, before: int = 0,
              after: int = 0, extra_ppr: str = "", color: str | None = None, caps: str = "") -> str:
        rpr = (f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/>' + ("<w:b/>" if bold else "")
               + ("<w:i/>" if italic else "") + caps + (f'<w:color w:val="{color}"/>' if color else "")
               + f'<w:sz w:val="{half(size)}"/><w:szCs w:val="{half(size)}"/>')
        return (f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/><w:basedOn w:val="Normal"/>'
                f'<w:qFormat/><w:pPr><w:spacing w:before="{before}" w:after="{after}"/>{extra_ppr}</w:pPr>'
                f'<w:rPr>{rpr}</w:rPr></w:style>')
    tab = f'<w:tabs><w:tab w:val="right" w:pos="{text_width_twips}"/></w:tabs>' if look.dates == "right" else ""
    body = look.body_size(letter)
    heading_caps = "<w:smallCaps/>" if look.dates == "right" else "<w:caps/>"
    heading_color = None if look.dates == "right" else accent
    rule_color = "000000" if look.dates == "right" else accent
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles {W}>
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/>
<w:sz w:val="{half(body)}"/><w:szCs w:val="{half(body)}"/><w:lang w:val="en-US"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="{180 if letter else 30}" w:line="{290 if letter else 252}" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>
{style("Title", "Title", look.name_size, bold=True, after=20, extra_ppr=jc,
       color=None if look.dates == "right" else accent, caps="<w:caps/>" if look.name_upper else "")}
{style("Header", "Header Line", look.header_size(), after=10, extra_ppr=jc)}
{style("LetterDate", "Letter Date", body - 0.6, before=260, after=220, color="555555")}
{style("LetterTo", "Letter Recipient", body, after=220)}
{style("LetterRole", "Letter Role", body + 1.2, bold=True, after=220, color=accent)}
{style("LetterName", "Letter Name", body + 0.6, bold=True, before=80)}
{style("Heading1", "heading 1", 11.5, bold=True, before=140, after=60, color=heading_color, caps=heading_caps,
       extra_ppr=f'<w:keepNext/><w:outlineLvl w:val="0"/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="{rule_color}"/></w:pBdr>')}
{style("Entry", "Entry", body + 0.2, bold=True, before=60, extra_ppr='<w:keepNext/>' + tab)}
{style("EntrySub", "Entry Detail", body - 0.3, italic=True, after=20, color="555555", extra_ppr='<w:keepNext/>' + tab)}
<w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/><w:basedOn w:val="Normal"/>
<w:qFormat/><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr><w:spacing w:after="10"/>
<w:ind w:left="260" w:hanging="200"/></w:pPr></w:style>
</w:styles>"""


def docx_paragraph(style: str, text: str, look: Look, rule_below: bool = False) -> str:
    border = (f'<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="6" w:color="{hex_color(look.accent)}"/></w:pBdr>'
              if rule_below else "")
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/>{border}</w:pPr>' if style != "Normal" else ""
    left, tab, right = text.partition("\t")
    runs = header_line(left)[0] if style == "Header" else inline(left)
    grey = style == "Header" and CONTACT_LINE.search(left)
    out = []
    for part, bold in runs:
        rpr = ("<w:b/>" if bold else "") + ('<w:color w:val="555555"/>' if grey else "")
        out.append(f'<w:r>{f"<w:rPr>{rpr}</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    if tab:
        if look.dates == "right":
            out.append(f'<w:r><w:rPr><w:b w:val="0"/></w:rPr><w:tab/><w:t xml:space="preserve">{escape(right)}</w:t></w:r>')
        else:
            out.append(f'<w:r><w:rPr><w:b w:val="0"/><w:color w:val="555555"/></w:rPr>'
                       f'<w:t xml:space="preserve">  |  {escape(right)}</w:t></w:r>')
    return f"<w:p>{ppr}{''.join(out)}</w:p>"


def render_docx(blocks: list[Block], title: str, out: Path, paper: str, look: Look) -> None:
    width, height = DOCX_PAPER[paper]
    letter = is_letter(blocks)
    margin_x = 1120 if letter else round(look.margin * 20)
    last_header = max((i for i, (s, _) in enumerate(blocks) if s == "Header"), default=-1) if letter else -1
    body = "".join(docx_paragraph(s, t, look, rule_below=i == last_header) for i, (s, t) in enumerate(blocks))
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
