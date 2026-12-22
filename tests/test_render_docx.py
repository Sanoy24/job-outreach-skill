import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "job-outreach"
sys.path.insert(0, str(SKILL / "scripts"))
import render_docx  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class RenderTest(unittest.TestCase):
    def render(self, markdown, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp, "out.docx")
            render_docx.render(markdown, out, **kw)
            with zipfile.ZipFile(out) as zf:
                parts = {n: zf.read(n) for n in zf.namelist()}
        for name, data in parts.items():
            if name.endswith((".xml", ".rels")):
                ET.fromstring(data)  # every part is well-formed
        return parts

    def paragraphs(self, parts):
        doc = ET.fromstring(parts["word/document.xml"])
        out = []
        for p in doc.iter(W + "p"):
            style = p.find(f"{W}pPr/{W}pStyle")
            text = "".join(t.text or "" for t in p.iter(W + "t"))
            out.append((style.get(W + "val") if style is not None else "Normal", text))
        return out

    def test_example_cv_structure(self):
        parts = self.render((SKILL / "examples" / "example-cv.md").read_text(encoding="utf-8"))
        for required in ["[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml",
                         "word/numbering.xml", "word/_rels/document.xml.rels", "docProps/core.xml"]:
            self.assertIn(required, parts)
        paras = self.paragraphs(parts)
        styles = Counter(s for s, _ in paras)
        self.assertEqual(styles["Title"], 1)
        self.assertEqual(styles["Heading1"], 4)
        self.assertEqual(styles["Heading2"], 3)
        self.assertEqual(styles["ListBullet"], 10)
        self.assertEqual(paras[0], ("Title", "Sam Rivera"))
        self.assertIn(b"Sam Rivera", parts["docProps/core.xml"])
        self.assertNotIn(b"<w:tbl", parts["word/document.xml"])
        self.assertNotIn(b"<w:hdr", parts["word/document.xml"])

    def test_paragraphs_inline_and_escaping(self):
        paras = self.paragraphs(self.render(
            "Line one\nstill one.\n\nSee [github.com/x](https://github.com/x) and [blog](https://b.dev/).\n\n"
            "**Bold** & <tags> stay text."))
        self.assertEqual(paras[0], ("Normal", "Line one still one."))
        self.assertEqual(paras[1][1], "See github.com/x and blog (b.dev).")
        self.assertEqual(paras[2][1], "Bold & <tags> stay text.")

    def test_paper_size(self):
        letter = self.render("# A\n", paper="letter")["word/document.xml"]
        self.assertIn(b'w:w="12240"', letter)
        a4 = self.render("# A\n")["word/document.xml"]
        self.assertIn(b'w:w="11906"', a4)

    def test_rejects_tables_and_images(self):
        for bad in ["| a | b |", "![me](me.png)"]:
            with self.assertRaises(ValueError):
                render_docx.to_paragraphs(bad)


if __name__ == "__main__":
    unittest.main()
