"""The "hiring me is easy" note and one-page Markdown, filled from the profile and nothing else.

python hiring_note.py --profile profile.md --their-zone Europe/Berlin --page hiring.md

A sentence in a template whose fact is missing is left out, and so is a heading with nothing under it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

from eligibility import filled_fields
from time_zones import overlap_line
from ui import utf8_output

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
# template field -> profile label
FACTS = {"name": "Name", "city": "City, country", "zone": "Time zone (UTC offset)",
         "authorization": "Work authorization", "hired": "How I can be hired", "paid": "How I can be paid",
         "hours": "Working hours", "trial_terms": "Paid trial"}
WORTH_SENDING = ("hired", "paid", "hours", "trial_terms")  # a name and a city alone say nothing about hiring
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def trial_terms(value: str) -> str | None:
    """What follows "yes" ("" for a plain yes), or None when the answer is not a yes."""
    m = re.match(r"yes\b(.*)", value, re.IGNORECASE)
    if not m:
        return None
    rest = m.group(1).strip().rstrip(".")
    if rest.startswith("("):
        return f" {rest}"
    rest = rest.lstrip(",;:.-–— ")
    return f", {rest}" if rest else ""


def facts_from_profile(path: str) -> tuple[dict[str, str | None], list[str]]:
    """Template values (None means leave it out) and the labels the profile does not answer."""
    fields = filled_fields(path)
    values: dict[str, str | None] = {}
    missing = []
    for key, label in FACTS.items():
        value = fields.get(label.lower(), "")
        if key == "zone":
            value = value or fields.get("time zone", "")
            if re.match(r"[+-]\s*\d", value):
                value = f"UTC{value}"
        if not value.rstrip(". "):
            missing.append(label)
            values[key] = None
        else:
            values[key] = trial_terms(value) if key == "trial_terms" else value.rstrip(". ")
    return values, missing


def fill(template: str, values: dict[str, str | None]) -> str:
    """The template with each sentence that lacks a value removed, then the headings left empty."""
    lines: list[str] = []
    for line in template.splitlines():
        if not line.strip():
            lines.append("")
            continue
        kept = []
        for sentence in re.split(r"(?<=\.)\s+", line.strip()):
            if all(values.get(k) is not None for k in PLACEHOLDER.findall(sentence)):
                text = PLACEHOLDER.sub(lambda m: values[m.group(1)] or "", sentence)
                kept.append(text[:1].upper() + text[1:] if sentence.startswith("{") else text)
        if kept:
            lines.append(" ".join(kept))
    out: list[str] = []
    for i, line in enumerate(lines):
        if line.startswith("## "):
            body = next((later for later in lines[i + 1:] if later), "")
            if not body or body.startswith("## "):
                continue
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


def build(profile: str, their_zone: str = "", their_hours: str = "09:00 to 17:00", label: str = "",
          day: date | None = None, their_utc: str = "") -> dict:
    """{"note", "page", "missing", "overlap_note"}; "note" and "page" are "" when there is nothing to say."""
    values, missing = facts_from_profile(profile)
    values["overlap"], overlap_note = None, ""
    if their_zone:
        result = overlap_line(values["hours"] or "", values["zone"] or "", their_zone, their_hours, label, day,
                              their_utc)
        values["overlap"], overlap_note = result.line or None, result.note
    texts = {}
    for kind in ("note", "page"):
        template = (TEMPLATES / f"hiring-{kind}.template.md").read_text(encoding="utf-8")
        texts[kind] = fill(template, values)
    if all(values[k] is None for k in WORTH_SENDING):
        texts = {"note": "", "page": ""}
    return {**texts, "missing": missing, "overlap_note": overlap_note}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Write the hiring note and page from the profile. Sends nothing.")
    p.add_argument("--profile", required=True, help="profile.md")
    p.add_argument("--their-zone", default="", help="the company's time zone, for the overlap line: Europe/Berlin")
    p.add_argument("--their-hours", default="09:00 to 17:00", help="their working hours (default: %(default)s)")
    p.add_argument("--their-utc", default="", help="their UTC offset, used if there is no data for --their-zone")
    p.add_argument("--label", default="", help='place name in the overlap line (default: from the zone, "Berlin")')
    p.add_argument("--date", help="YYYY-MM-DD, for clock changes (default: today)")
    p.add_argument("--page", help="write the page to this Markdown file, for render.py to turn into a PDF")
    p.add_argument("--format", choices=("text", "json"), default="text")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    try:
        day = date.fromisoformat(args.date) if args.date else date.today()
        result = build(args.profile, args.their_zone, args.their_hours, args.label, day, args.their_utc)
        if args.page and result["page"]:
            Path(args.page).write_text(result["page"] + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        if result["note"]:
            print(result["note"])
        if result["missing"]:
            print(f"Left out, not in the profile: {', '.join(result['missing'])}", file=sys.stderr)
        if result["overlap_note"]:
            print(result["overlap_note"], file=sys.stderr)
    if not result["page"]:
        print("error: the profile has nothing about hiring, pay, hours or a paid trial", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
