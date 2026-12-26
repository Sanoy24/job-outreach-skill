"""Render a CV or cover letter from Markdown to an ATS-safe PDF or .docx."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cv_markdown import is_letter, letter_blocks, letterhead, parse, written_date
from docx_writer import render_docx
from looks import STYLES
from pdf_writer import render_pdf


def render(markdown: str, out: Path, paper: str = "a4", style: str = "modern") -> None:
    blocks, title = parse(markdown)
    if is_letter(blocks):
        blocks = letter_blocks(blocks, title, written_date(date.today(), us=paper == "letter"))
    look = STYLES[style]
    suffix = out.suffix.lower()
    if suffix == ".pdf":
        render_pdf(blocks, title, out, paper, look)
    elif suffix == ".docx":
        render_docx(blocks, title, out, paper, look)
    else:
        raise ValueError(f"output must end in .pdf or .docx, not {suffix or 'nothing'}")


def add_letterhead(markdown: str, cv: Path) -> str:
    """Put the CV's header on a letter that has none, so the two files look like a pair."""
    blocks, title = parse(markdown)
    if title or not is_letter(blocks):
        return markdown
    head = letterhead(cv.read_text(encoding="utf-8")) if cv.is_file() else ""
    if not head:
        raise ValueError(f"the letter has no header and no CV to take it from was found at {cv}; pass --cv <cv.md>")
    return f"{head}\n\n{markdown.lstrip()}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render a Markdown CV or cover letter to an ATS-safe PDF or .docx.")
    ap.add_argument("markdown", help="input Markdown file")
    ap.add_argument("-o", "--output", required=True, help="output path ending in .pdf (default choice) or .docx")
    ap.add_argument("--paper", choices=["a4", "letter"], default="a4")
    ap.add_argument("--style", choices=list(STYLES), default="modern",
                    help="modern (default: sans-serif, colored accents) or classic (serif, centered, Jake's Resume look)")
    ap.add_argument("--cv", help="for a letter: the CV to copy the header from (default: cv.md next to the letter)")
    args = ap.parse_args(argv)
    source = Path(args.markdown)
    try:
        markdown = add_letterhead(source.read_text(encoding="utf-8"), Path(args.cv or source.with_name("cv.md")))
        render(markdown, Path(args.output), args.paper, args.style)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
