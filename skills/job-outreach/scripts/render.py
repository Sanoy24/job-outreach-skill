"""Render a CV or cover letter from Markdown to an ATS-safe PDF or .docx."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cv_markdown import parse  # noqa: E402
from docx_writer import render_docx  # noqa: E402
from looks import STYLES  # noqa: E402
from pdf_writer import render_pdf  # noqa: E402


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
