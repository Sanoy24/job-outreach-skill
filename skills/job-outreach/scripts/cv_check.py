"""Check a tailored CV (Markdown, see templates/cv.template.md) for ATS parsing,
keyword coverage and filler, before it is rendered and sent.

No tool can promise an ATS "pass": every company configures its own. This checks
what decides it in practice: a layout parsers read reliably, the posting's exact
terms present where they are true, and bullets a recruiter will actually read.

    python cv_check.py cv.md --keywords "Python, PostgreSQL, AWS, Kubernetes" \\
        --master <tracker>/cv.md --years 3

--keywords are the posting's must-have terms, spelled exactly as the posting
spells them. With --master, a missing keyword is split into "in your master CV,
add it" and "not in your master CV, a gap: do not add unless true".
Exit code 1 if there are errors. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lint_message import (BANNED, FILLER, FILLER_SOFT, HEDGED_YEARS, TEMPLATE, YEARS,  # noqa: E402
                          profile_years, unsourced_numbers)

STANDARD_HEADINGS = {
    "summary", "profile", "professional summary", "experience", "work experience",
    "professional experience", "employment", "skills", "technical skills", "education",
    "projects", "certifications", "publications", "awards", "languages", "volunteering",
}
EXPERIENCE_HEADINGS = {"experience", "work experience", "professional experience", "employment"}
REQUIRED = [("experience", EXPERIENCE_HEADINGS),
            ("skills", {"skills", "technical skills"}),
            ("education", {"education"})]
WEAK_OPENERS = re.compile(r"^(responsible for|worked on|helped( with)?|assisted( with)?|duties included|"
                          r"involved in|participated in|tasked with)\b", re.IGNORECASE)
DATE_FORMATS = {
    "Mon YYYY": re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.? \d{4}\b"),
    "MM/YYYY": re.compile(r"\b\d{1,2}/\d{4}\b"),
    "YYYY-MM": re.compile(r"\b\d{4}-\d{2}\b"),
}
ICONS = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐⭕☎✉✆]")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
WORDS_PER_PAGE = 550


@dataclass
class Finding:
    level: str
    rule: str
    detail: str


def term_pattern(term: str) -> str:
    """Whole-term match that also accepts the singular or plural form ('payment' / 'payments')."""
    term = term.strip()
    stem = term[:-1] if term.lower().endswith("s") and len(term) > 3 else term
    body = re.escape(stem) + ("s?" if stem[-1:].isalpha() else "")
    return r"(?<![\w+#.])" + body + r"(?![\w+#])"


def term_in(term: str, text: str) -> bool:
    return re.search(term_pattern(term), text, re.IGNORECASE) is not None


def count_term(term: str, text: str) -> int:
    return len(re.findall(term_pattern(term), text, re.IGNORECASE))


def check(cv: str, *, keywords=(), master: str | None = None, sources: list[str] | None = None,
          max_years: float | None = None,
          max_pages: float | None = None) -> tuple[list[Finding], dict]:
    findings: list[Finding] = []

    def add(level, rule, detail):
        findings.append(Finding(level, rule, detail))

    lines = cv.splitlines()
    headings = [l[3:].strip().lower() for l in lines if l.startswith("## ")]
    bullets = [l.lstrip()[2:].strip() for l in lines if re.match(r"\s*[-*] \S", l)]
    n_words = len(re.findall(r"[^\W_][\w'’.+#-]*", cv))

    # Layout: what parsers read reliably.
    if not lines or not lines[0].startswith("# "):
        add("error", "name", "first line must be '# Your Name'")
    head = "\n".join(lines[:8])
    if not EMAIL.search(head):
        add("error", "contact", "put an email address in the first lines, not in a header or footer")
    if not PHONE.search(head):
        add("warning", "contact", "no phone number near the top")
    for key, names in REQUIRED:
        if not names & set(headings):
            add("error", "headings", f"missing a standard '{key.title()}' section")
    for h in headings:
        if h not in STANDARD_HEADINGS:
            add("warning", "headings", f"'{h}' is not a standard heading; parsers may file it wrongly")
    if any(l.lstrip().startswith("|") for l in lines):
        add("error", "layout", "tables break ATS parsing; use headings and bullets")
    if "![" in cv or "<img" in cv.lower():
        add("error", "layout", "images are invisible to ATS parsers; remove them")
    if re.search(r"<(table|div|span|font|td)\b", cv, re.IGNORECASE):
        add("error", "layout", "HTML layout found; use plain Markdown")
    if ICONS.search(cv):
        add("warning", "layout", "icons or emoji can turn into garbage characters after parsing")
    for m in re.finditer(r"\([^()\n]*\) \([^()\n]*\)", cv):
        add("warning", "wording", f"two brackets in a row read badly: \"{m.group(0)}\"")
    if re.search(r"\breferences (?:are )?available (?:up)?on request\b", cv, re.IGNORECASE):
        add("warning", "filler", "drop 'References available upon request'; it is assumed")
    if re.search(r"\b(?:date of birth|marital status|nationality:)", cv, re.IGNORECASE):
        add("warning", "personal", "leave out date of birth, marital status and similar details")
    if "—" in cv:
        add("warning", "em-dash", "em dash found; use a period, comma or plain hyphen")

    formats = [name for name, rx in DATE_FORMATS.items() if rx.search(cv)]
    if len(formats) > 1:
        add("warning", "dates", f"mixed date formats ({', '.join(formats)}); pick one, ideally 'Mon YYYY'")

    # Length.
    pages = n_words / WORDS_PER_PAGE
    if max_pages and pages > max_pages + 0.15:
        add("error", "length", f"about {pages:.1f} pages ({n_words} words); keep it to {max_pages:g}")
    elif pages > 2.15:
        add("error", "length", f"about {pages:.1f} pages ({n_words} words); two pages is the maximum")

    # Bullets: what the human reader sees after the ATS.
    for b in bullets:
        if WEAK_OPENERS.match(b):
            add("warning", "bullet", f"starts with a duty, not an action: \"{b[:50]}...\"")
        if len(b.split()) > 35:
            add("warning", "bullet", f"{len(b.split())} words; keep bullets under 35: \"{b[:50]}...\"")
        if re.search(r"\b(I|my|me)\b", b):
            add("warning", "bullet", f"drop first person in bullets: \"{b[:50]}...\"")
    exp_bullets, heading = [], ""
    for line in lines:
        if line.startswith("## "):
            heading = line[3:].strip().lower()
        elif heading in EXPERIENCE_HEADINGS and re.match(r"\s*[-*] \S", line):
            exp_bullets.append(line)
    if exp_bullets:
        with_numbers = sum(bool(re.search(r"\d", l)) for l in exp_bullets)
        if with_numbers / len(exp_bullets) < 0.5:
            add("warning", "numbers", f"only {with_numbers} of {len(exp_bullets)} experience bullets have a number")

    # Filler.
    for pattern in FILLER:
        for m in re.finditer(pattern, cv, re.IGNORECASE):
            add("error", "filler", f"\"{m.group(0)}\" is filler; show it with a fact instead")
    for pattern in FILLER_SOFT:
        for m in re.finditer(pattern, cv, re.IGNORECASE):
            add("warning", "filler", f"\"{m.group(0)}\": a plainer verb reads better")
    for pattern, label in BANNED:
        for m in re.finditer(pattern, cv, re.IGNORECASE):
            add("error", "banned-phrase", f"{label}: \"{m.group(0)}\"")
    for pattern in TEMPLATE:
        for m in re.finditer(pattern, cv, re.IGNORECASE):
            add("warning", "template-phrase", f"\"{m.group(0)}\"")

    # Every number must come from the master CV (or the profile).
    if master is not None:
        for value in unsourced_numbers(cv, [master, *(sources or [])]):
            add("error", "unsourced-number", f"\"{value}\" is not in your master CV; numbers are never added")

    # Years.
    for m in HEDGED_YEARS.finditer(cv):
        add("error", "years", f"hedged years \"{m.group(0)}\"; use the exact number")
    if max_years is not None:
        for m in YEARS.finditer(cv):
            if float(m.group(1)) > max_years:
                add("error", "years", f"claims \"{m.group(0)}\"; profile says {max_years:g}")

    # Keywords from the posting.
    present, missing = [], []
    for kw in [k.strip() for k in keywords if k.strip()]:
        (present if term_in(kw, cv) else missing).append(kw)
        if count_term(kw, cv) > 4:
            add("warning", "stuffing", f"'{kw}' appears {count_term(kw, cv)} times; 2 or 3 reads naturally")
    addable = [k for k in missing if master and term_in(k, master)]
    gaps = [k for k in missing if k not in addable]
    for k in addable:
        add("error", "keyword", f"'{k}' is in your master CV but not in this one; add it where it is true")
    for k in gaps:
        add("warning", "keyword-gap",
            f"'{k}' is not in this CV" + (" or your master CV" if master else "")
            + ": a real gap. Do not add it unless it is true; ask the user")

    stats = {"words": n_words, "pages": round(pages, 1), "bullets": len(bullets),
             "keywords_total": len(present) + len(missing), "keywords_present": present,
             "keywords_missing": missing}
    return findings, stats


def render(findings: list[Finding], stats: dict, fmt: str) -> str:
    if fmt == "json":
        return json.dumps({"stats": stats, "findings": [asdict(f) for f in findings]}, indent=2)
    lines = [f"CV: {stats['words']} words (about {stats['pages']} pages), {stats['bullets']} bullets"]
    if stats["keywords_total"]:
        lines.append(f"Keywords: {len(stats['keywords_present'])} of {stats['keywords_total']} present"
                     + (f"; missing: {', '.join(stats['keywords_missing'])}" if stats["keywords_missing"] else ""))
    if not findings:
        lines.append("OK: no problems found.")
        return "\n".join(lines)
    for f in sorted(findings, key=lambda f: f.level != "error"):
        lines.append(f"{f.level}: {f.rule}: {f.detail}")
    errors = sum(f.level == "error" for f in findings)
    lines.append(f"{errors} error(s), {len(findings) - errors} warning(s).")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check a tailored CV for ATS parsing, keywords and filler.")
    ap.add_argument("cv", help="tailored CV in Markdown")
    ap.add_argument("--keywords", default="", help="comma-separated must-have terms from the posting")
    ap.add_argument("--master", help="master CV in Markdown; splits missing keywords into addable and gaps, "
                                     "and any number not in it is an error")
    years = ap.add_mutually_exclusive_group()
    years.add_argument("--profile", help="profile.md; flags years above the profile's number")
    years.add_argument("--years", type=float, help="years of experience; flags any higher claim")
    ap.add_argument("--pages", type=float, help="page limit (default: 2; use 1 under 5 years of experience)")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        cv = Path(args.cv).read_text(encoding="utf-8")
        master = Path(args.master).read_text(encoding="utf-8") if args.master else None
        max_years = profile_years(args.profile) if args.profile else args.years
        sources = [Path(args.profile).read_text(encoding="utf-8")] if args.profile else []
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    pages = args.pages
    if pages is None and max_years is not None and max_years < 5:
        pages = 1
    findings, stats = check(cv, keywords=args.keywords.split(","), master=master, sources=sources,
                            max_years=max_years, max_pages=pages)
    print(render(findings, stats, args.format))
    return 1 if any(f.level == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
