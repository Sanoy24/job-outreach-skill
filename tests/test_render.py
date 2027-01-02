import contextlib
import io
import re
import sys
import tempfile
import unittest
import unittest.mock
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "job-outreach"
sys.path.insert(0, str(SKILL / "scripts"))
import cv_markdown
import font_metrics
import pdf_writer
import render

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
CV = (SKILL / "examples" / "example-cv.md").read_text(encoding="utf-8")
LETTER_BODY = (SKILL / "examples" / "example-cover-letter.md").read_text(encoding="utf-8")
LETTER = cv_markdown.letterhead(CV) + "\n\n" + LETTER_BODY


def build(markdown, suffix, **kw):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp, "out" + suffix)
        render.render(markdown, out, **kw)
        return out.read_bytes()


def pdf_text(data: bytes) -> str:
    """Strings drawn with Tj, in drawing order (what a text extractor reads), as one string."""
    parts = []
    for m in re.finditer(rb"\((.*?)(?<!\\)\) Tj", data, re.DOTALL):
        raw = m.group(1).replace(b"\\(", b"(").replace(b"\\)", b")").replace(b"\\\\", b"\\")
        parts.append(raw.decode("cp1252"))
    return re.sub(r"\s+", " ", " ".join(parts))


class PdfTest(unittest.TestCase):
    def test_structure_and_xref(self):
        data = build(CV, ".pdf")
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertTrue(data.rstrip().endswith(b"%%EOF"))
        xref_at = int(re.search(rb"startxref\n(\d+)", data).group(1))
        self.assertTrue(data[xref_at:].startswith(b"xref"))
        offsets = [int(o) for o in re.findall(rb"(\d{10}) 00000 n", data)]
        for number, offset in enumerate(offsets, start=1):
            self.assertTrue(data[offset:].startswith(b"%d 0 obj" % number), number)
        self.assertIn(b"/Title (Sam Rivera)", data)
        self.assertIn(b"/Count 1", data)
        self.assertNotIn(b"/Image", data)

    def test_text_is_real_and_in_reading_order(self):
        text = pdf_text(build(CV, ".pdf"))
        order = ["SAM RIVERA", "Backend Engineer | Payments", "sam.rivera@example.com", "SUMMARY", "EXPERIENCE",
                 "Backend Engineer · Paylane", "Jan 2024 – Present", "Checkout service:",
                 "Junior Developer · Shoplet", "SKILLS", "Languages:", "EDUCATION"]
        positions = [text.index(o) for o in order]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("40,000 orders a month at 99.9% uptime", text)

    def test_long_document_breaks_pages(self):
        data = build(CV + "\n" + "- A bullet line with enough words to take some space.\n" * 120, ".pdf")
        self.assertGreaterEqual(int(re.search(rb"/Count (\d+)", data).group(1)), 2)

    def test_lines_fit_the_margins(self):
        for look in render.STYLES.values():
            width = pdf_writer.PDF_PAPER["a4"][0] - 2 * look.margin - pdf_writer.BULLET_INDENT
            for line in pdf_writer.wrap(cv_markdown.inline(CV.replace("\n", " ")), 10, width, look.family):
                used = sum(font_metrics.text_width(t, 10, look.family, v) for t, v in line)
                self.assertLessEqual(used, width + 0.01)

    def test_punctuation_stays_with_the_bold_word_before_it(self):
        for width in range(40, 200, 3):
            lines = pdf_writer.wrap([("one unique key; ", False), ("71 test files", True), (". Then (", False),
                                     ("more", True), (").", False)], 10, width, render.STYLES["modern"].family)
            starts = ["".join(t for t, _ in line)[0] for line in lines]
            self.assertFalse(set(starts) & set(".) "), (width, lines))
        self.assertEqual("".join(t for t, _ in pdf_writer.wrap([("a ", False), ("b", True), (", c", False)],
                                                               10, 500, render.STYLES["modern"].family)[0]), "a b, c")

    def test_joined_pieces_wider_than_a_line_are_taken_apart(self):
        family = render.STYLES["modern"].family
        lines = pdf_writer.wrap([("x" * 15, True), ("y" * 15, False)], 10, 100, family)
        self.assertEqual(lines, [[("x" * 15, "bold")], [("y" * 15, "regular")]])

    def test_letter_detection_and_paper(self):
        self.assertTrue(cv_markdown.is_letter(cv_markdown.parse(LETTER)[0]))
        self.assertFalse(cv_markdown.is_letter(cv_markdown.parse(CV)[0]))
        self.assertIn(b"/MediaBox [0 0 612.00 792.00]", build(LETTER, ".pdf", paper="letter"))

    def test_fonts_have_unicode_map(self):
        data = build("# Zoë\n\nZürich · “quoted” – café’s €40k • ok", ".pdf")
        self.assertEqual(data.count(b"/ToUnicode"), 3)  # regular, bold, italic
        cmap = pdf_writer.to_unicode_cmap()
        for code, char in [(0xB7, "·"), (0x95, "•"), (0x92, "’"), (0x80, "€"), (0xEB, "ë")]:
            self.assertIn(b"<%02X> <%04X>" % (code, ord(char)), cmap)

    def test_contact_links_are_clickable(self):
        targets = [t.decode() for t in re.findall(rb"/URI \(([^)]*)\)", build(CV, ".pdf"))]
        self.assertEqual(targets, ["mailto:sam.rivera@example.com", "https://linkedin.com/in/example",
                                   "https://github.com/example"])

    def test_link_detection(self):
        for word in ["Node.js", "99.9%", "ASP.NET", "e.g.", "40,000", "FastAPI"]:
            self.assertIsNone(pdf_writer.link_target(word), word)
        self.assertEqual(pdf_writer.link_target("github.com/me."), "https://github.com/me")
        self.assertEqual(pdf_writer.link_target("https://x.dev"), "https://x.dev")

    def test_slash_does_not_make_a_tool_name_a_link(self):
        for word in ["Node.js/TypeScript", "Vue.js", "ASP.NET", "ASP.NET/C#"]:
            self.assertIsNone(pdf_writer.link_target(word), word)
        self.assertEqual(pdf_writer.link_target("https://example.com"), "https://example.com")
        self.assertEqual(pdf_writer.link_target("example.com/path"), "https://example.com/path")

    def test_escaping(self):
        self.assertIn("(parens)", pdf_text(build("Uses (parens) and a back\\slash.", ".pdf")))


class ParseTest(unittest.TestCase):
    def test_blocks(self):
        blocks, title = cv_markdown.parse(CV)
        self.assertEqual(title, "Sam Rivera")
        self.assertEqual([s for s, _ in blocks][:5], ["Title", "Header", "Header", "Header", "Header"])
        self.assertIn(("Entry", "Backend Engineer · Paylane\tJan 2024 – Present"), blocks)
        self.assertIn(("EntrySub", "Payments startup running checkout and invoicing for online shops. Remote."), blocks)
        self.assertIn(("Normal", "**Languages:** Python, SQL, TypeScript"), blocks)  # label lines stay separate
        self.assertIn(("Normal", "**Frameworks:** FastAPI, Django"), blocks)

    def test_letter_header_ends_at_blank_line(self):
        styles = [s for s, _ in cv_markdown.parse(LETTER)[0]]
        self.assertEqual(styles[:3], ["Title", "Header", "Header"])
        self.assertTrue(all(s == "Normal" for s in styles[4:]))

    def test_header_line_kinds(self):
        self.assertEqual(cv_markdown.header_line("**Backend Engineer**")[1], "bold")
        self.assertEqual(cv_markdown.header_line("Nairobi · sam@example.com")[1], "grey")
        self.assertEqual(cv_markdown.header_line("github.com/example")[1], "plain")


class StyleTest(unittest.TestCase):
    def test_modern_is_default_sans_with_accent(self):
        data = build(CV, ".pdf")
        self.assertIn(b"/BaseFont /Helvetica-Bold", data)
        self.assertIn(b"0.120 0.370 0.750 rg", data)

    def test_classic_is_serif_with_dates_flush_right(self):
        data = build(CV, ".pdf", style="classic")
        self.assertIn(b"/BaseFont /Times-Roman", data)
        date = "Jan 2024 – Present".encode("cp1252")
        m = re.search(rb"BT ([0-9.]+) ([0-9.]+) Td\s+[0-9. ]+rg\s+/F1 ([0-9.]+) Tf \(" + re.escape(date) + rb"\) Tj", data)
        self.assertIsNotNone(m)
        right_edge = pdf_writer.PDF_PAPER["a4"][0] - render.STYLES["classic"].margin
        width = font_metrics.text_width("Jan 2024 – Present", float(m.group(3)), "times")
        self.assertAlmostEqual(float(m.group(1)) + width, right_edge, delta=1.0)


class DocxTest(unittest.TestCase):
    def parts(self, markdown, **kw):
        data = build(markdown, ".docx", **kw)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp, "x.docx")
            p.write_bytes(data)
            with zipfile.ZipFile(p) as zf:
                parts = {n: zf.read(n) for n in zf.namelist()}
        for name, part in parts.items():
            if name.endswith((".xml", ".rels")):
                ET.fromstring(part)
        return parts

    def paragraphs(self, parts):
        doc = ET.fromstring(parts["word/document.xml"])
        out = []
        for p in doc.iter(W + "p"):
            style = p.find(f"{W}pPr/{W}pStyle")
            out.append((style.get(W + "val") if style is not None else "Normal",
                        "".join(t.text or "" for t in p.iter(W + "t"))))
        return out

    def test_cv_structure(self):
        parts = self.parts(CV)
        styles = Counter(s for s, _ in self.paragraphs(parts))
        self.assertEqual((styles["Title"], styles["Header"], styles["Heading1"], styles["Entry"],
                          styles["EntrySub"], styles["ListBullet"]), (1, 4, 4, 3, 2, 6))
        self.assertNotIn(b"<w:tbl", parts["word/document.xml"])

    def test_inline_links_and_escaping(self):
        paras = self.paragraphs(self.parts(
            "Line one\nstill one.\n\nSee [github.com/x](https://github.com/x) and [blog](https://b.dev/).\n\n"
            "**Bold** & <tags> stay text."))
        self.assertEqual(paras[0], ("Normal", "Line one still one."))
        self.assertEqual(paras[1][1], "See github.com/x and blog (b.dev).")
        self.assertEqual(paras[2][1], "Bold & <tags> stay text.")

    def test_classic_docx_uses_right_tab(self):
        parts = self.parts(CV, style="classic")
        self.assertIn(b'w:val="right"', parts["word/styles.xml"])
        self.assertIn(b"<w:tab/>", parts["word/document.xml"])
        self.assertIn(b"Times New Roman", parts["word/styles.xml"])

    def test_letter_spacing(self):
        self.assertIn(b'w:after="180"', self.parts(LETTER)["word/styles.xml"])
        self.assertNotIn(b'w:after="180"', self.parts(CV)["word/styles.xml"])


class LetterTest(unittest.TestCase):
    def render_files(self, letter, cv=None, *args):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "letter.md").write_text(letter, encoding="utf-8")
            if cv:
                Path(tmp, "cv.md").write_text(cv, encoding="utf-8")
            out = Path(tmp, "letter.pdf")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                code = render.main([str(Path(tmp, "letter.md")), "-o", str(out), *args])
            return code, out.read_bytes() if out.exists() else b"", err.getvalue()

    def test_takes_the_header_from_the_cv_next_to_it(self):
        code, data, _ = self.render_files(LETTER_BODY, CV)
        self.assertEqual(code, 0)
        text = pdf_text(data)
        today = cv_markdown.written_date(date.today(), us=False)
        order = ["SAM RIVERA", "sam.rivera@example.com", today, "Ada Okafor, CTO, Ferncroft", "Platform Engineer", "Dear Ada Okafor,", "Sincerely,"]
        positions = [text.index(o) for o in order]
        self.assertEqual(positions, sorted(positions))
        self.assertTrue(text.rstrip().endswith("Sam Rivera"))
        self.assertIn(b"/Count 1", data)
        self.assertIn(b"mailto:sam.rivera@example.com", data)

    def test_no_header_and_no_cv_is_an_error(self):
        code, data, err = self.render_files(LETTER_BODY)
        self.assertEqual((code, data), (2, b""))
        self.assertIn("--cv", err)

    def test_a_letter_with_its_own_header_keeps_it(self):
        code, data, _ = self.render_files("# Ada Osei\n\nada@example.com\n\nHello,\n\nText.\n\nAda", CV)
        self.assertEqual(code, 0)
        self.assertIn("ADA OSEI", pdf_text(data))
        self.assertNotIn("SAM RIVERA", pdf_text(data))

    def test_header_leaves_out_availability(self):
        self.assertIn("**Open to remote roles", CV)
        head = cv_markdown.letterhead(CV)
        self.assertIn("**Backend Engineer |", head)
        self.assertNotIn("Open to remote roles", head)

    def test_cv_is_not_dated(self):
        self.assertNotIn(cv_markdown.written_date(date.today(), us=False), pdf_text(build(CV, ".pdf")))

    def test_blocks_and_dates(self):
        blocks = cv_markdown.letter_blocks(*cv_markdown.parse(LETTER), "today")
        styles = [s for s, _ in blocks]
        self.assertEqual((styles.count("LetterDate"), styles.count("LetterRole"), styles[-1]), (1, 1, "LetterName"))
        self.assertEqual(cv_markdown.written_date(date(2026, 3, 2), us=True), "March 2, 2026")
        self.assertEqual(cv_markdown.written_date(date(2026, 3, 2), us=False), "2 March 2026")
        self.assertTrue(cv_markdown.is_signature("Sam", "Sam Rivera"))
        self.assertFalse(cv_markdown.is_signature("Talk soon.", "Sam Rivera"))

    def test_contact_line_shrinks_a_little_instead_of_wrapping(self):
        line = "Nairobi, Kenya (UTC+3) · sam.rivera@example.com · +254 700 000 000 · Swahili (native), English (fluent), x"
        data = build(f"# Sam\n\n{line}\n\nHello,", ".pdf")
        baselines = {m for m in re.findall(rb"BT [0-9.]+ ([0-9.]+) Td", data)}
        self.assertEqual(len(baselines), 4)  # name, contact line, date, greeting

    def test_docx_has_the_same_parts(self):
        doc = DocxTest()
        parts = doc.parts(LETTER)
        styles = [s for s, _ in doc.paragraphs(parts)]
        for style in ("Title", "Header", "LetterDate", "LetterTo", "LetterRole", "LetterName"):
            self.assertIn(style, styles)
            self.assertIn(f'w:styleId="{style}"'.encode(), parts["word/styles.xml"])
        self.assertEqual(parts["word/document.xml"].count(b"<w:pBdr>"), 1)


class InputTest(unittest.TestCase):
    def test_rejects_tables_images_and_unknown_formats(self):
        for bad in ["| a | b |", "![me](me.png)"]:
            with self.assertRaises(ValueError):
                cv_markdown.parse(bad)
        with self.assertRaises(ValueError):
            build("# A", ".txt")


class PlainMarkdownTest(unittest.TestCase):
    def blocks(self, text):
        return cv_markdown.parse(f"# Sam Rivera\nsam@example.com\n\n## Experience\n\n{text}\n")[0][3:]

    def test_a_wrapped_bullet_stays_one_bullet(self):
        self.assertEqual(self.blocks("- Built a queue\n  that holds 40 jobs\n- Next"),
                         [("ListBullet", "Built a queue that holds 40 jobs"), ("ListBullet", "Next")])

    def test_comments_and_dividers_are_left_out(self):
        self.assertEqual(self.blocks("<!-- ask\nSam -->\n- One\n\n---\n\n1. First\n2. Second"),
                         [("ListBullet", "One"), ("Normal", "1. First"), ("Normal", "2. Second")])

    def test_marks_do_not_reach_the_page(self):
        def shown(text):
            return "".join(t for t, _ in cv_markdown.inline(text))
        self.assertEqual(shown("*Lead* of `core`, _part time_"), "Lead of core, part time")
        self.assertEqual(shown("2 * 3 * 4, snake_case_name, *.py"), "2 * 3 * 4, snake_case_name, *.py")
        self.assertEqual(shown("[sam@example.com](mailto:sam@example.com) [+1 555 0100](tel:+15550100)"),
                         "sam@example.com +1 555 0100")

    def test_skills_with_the_colon_outside_the_bold_stay_on_their_own_lines(self):
        self.assertEqual(len(self.blocks("**Languages**: Python\n**Databases**: Postgres")), 2)

    def test_the_name_under_the_sign_off_is_its_own_line(self):
        blocks, title = cv_markdown.parse("# Sam Rivera\nsam@example.com\n\nI built a queue.\n\nKind regards,\nSam Rivera\n")
        self.assertEqual(cv_markdown.letter_blocks(blocks, title, "1 May 2026")[-2:],
                         [("Normal", "Kind regards,"), ("LetterName", "Sam Rivera")])


class PdfCharactersTest(unittest.TestCase):
    CV = "# Sam Rivera\nsam@example.com\n\n## Experience\n\n### Dev \u00b7 Ferncroft | 2024\n- {}\n"

    def test_common_symbols_are_written_plainly(self):
        self.assertIn("p95 400 -> 90 ms, >= 99%", pdf_text(build(self.CV.format("p95 400 \u2192 90 ms, \u2265 99%"), ".pdf")))

    def test_a_character_the_fonts_lack_is_an_error_that_names_it(self):
        with self.assertRaisesRegex(ValueError, "\u0141"):
            build(self.CV.format("\u0141ukasz"), ".pdf")
        build(self.CV.format("\u0141ukasz"), ".docx")

    def test_an_address_in_brackets_links_to_the_address(self):
        self.assertEqual(pdf_writer.link_target("(github.com/sam/queue)."), "https://github.com/sam/queue")
        self.assertEqual(pdf_writer.link_target("(https://x.example/a_(b))"), "https://x.example/a_(b)")

    def test_an_address_longer_than_the_line_is_cut_and_still_links_to_all_of_it(self):
        url = "https://x.example/" + "a" * 200
        data = build(self.CV.format(url), ".pdf")
        self.assertGreater(data.count(b"(" + url.encode() + b")"), 1)
        size, width = 10, 300
        for line in pdf_writer.wrap([(url, False)], size, width, "helvetica"):
            self.assertLessEqual(sum(font_metrics.text_width(w, size, "helvetica", v) for w, v in line), width)

    def test_a_cv_that_fills_its_page_exactly_stays_on_one(self):
        # The end of a full page: whatever fitted line by line must still fit when kept together.
        tail = "\n## Education\n\n### Degree \u00b7 School | 2018 \u2013 2022\n"
        for style in ("modern", "classic"):
            for n in range(30, 62):
                cv = self.CV.format("\n- ".join(["filler"] * n)) + tail
                kept = build(cv, ".pdf", style=style).count(b"/Type /Page ")
                with unittest.mock.patch.object(pdf_writer, "_kept_together", lambda *a: 0.0):
                    self.assertEqual(kept, build(cv, ".pdf", style=style).count(b"/Type /Page "), (style, n))

    def test_a_job_keeps_its_first_bullet_on_its_page(self):
        for n in range(30, 62):
            cv = self.CV.format("\n- ".join(["filler"] * n)) + "\n### Lead \u00b7 Paylane | 2023\n- firstbullet\n"
            pages = re.findall(rb"stream\n(BT.*?)endstream", build(cv, ".pdf"), re.DOTALL)
            self.assertTrue(any(b"Paylane" in page and b"firstbullet" in page for page in pages), n)


if __name__ == "__main__":
    unittest.main()
