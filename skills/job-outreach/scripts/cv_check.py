"""Check a tailored CV (Markdown) for ATS parsing, keyword coverage and filler before it is rendered."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cv_markdown import is_bullet, whole_lines
from ui import read_text, utf8_output
from writing_rules import (
    TEMPLATE,
    Finding,
    ai_word_findings,
    banned_findings,
    excess_years_findings,
    filler_findings,
    has_errors,
    hedged_years_findings,
    phrases,
    profile_years,
    render_report,
    unsourced_numbers,
)

STANDARD_HEADINGS = {
    "summary", "profile", "professional summary", "experience", "work experience",
    "professional experience", "employment", "skills", "technical skills", "education",
    "projects", "certifications", "publications", "awards", "languages", "volunteering",
}
EXPERIENCE_HEADINGS = {"experience", "work experience", "professional experience", "employment"}
SKILLS_HEADINGS = {"skills", "technical skills"}
REQUIRED = [("experience", EXPERIENCE_HEADINGS),
            ("skills", SKILLS_HEADINGS),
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
# Words that limit a claim. Dropping one makes the claim bigger than the master CV's.
LIMITS = re.compile(r"\b(pre-?release|in development|in progress|prototype|beta|pilot|proof of concept|part[- ]time"
                    r"|about \d+ \w+|contributed|helped|assisted|part of|planned|not yet \w+)\b", re.IGNORECASE)
SAME_BULLET = 0.5  # share of a bullet's words found in a master bullet for the two to be the same fact


# Skills that are also ordinary words: "go live" is not Go. In a text they need a capital, and REST needs all of them.
ORDINARY_WORDS = {"go", "rest", "spark", "rust", "swift", "express", "chef", "puppet", "dart", "flask", "helm", "make",
                  "salt", "vault", "react", "node", "next", "ray", "looker", "segment", "r", "c"}


def term_pattern(term: str) -> str:
    """Whole-term match that also accepts the singular or plural form ('payment' / 'payments')."""
    term = term.strip()
    stem = term[:-1] if term.lower().endswith("s") and len(term) > 3 else term
    body = r"\s+".join(map(re.escape, stem.split())) + ("s?" if stem[-1:].isalpha() else "")
    return r"(?<![\w+#.])" + body + r"(?![\w+#])"


def count_term(term: str, text: str) -> int:
    found = [m.group() for m in re.finditer(term_pattern(term), text, re.IGNORECASE)]
    name = term.strip().lower()
    if name in ORDINARY_WORDS:
        found = [word for word in found if (word.isupper() if name == "rest" else word != word.lower())]
    return len(found)


def term_in(term: str, text: str) -> bool:
    return count_term(term, text) > 0


def headings_of(lines: list[str]) -> list[str]:
    return [line[3:].strip().lower() for line in lines if line.startswith("## ")]


def experience_bullets(lines: list[str]) -> list[str]:
    bullets, heading = [], ""
    for line in lines:
        if line.startswith("## "):
            heading = line[3:].strip().lower()
        elif heading in EXPERIENCE_HEADINGS and is_bullet(line):
            bullets.append(line)
    return bullets


def entry_key(heading: str) -> str:
    return " ".join(re.findall(r"\w+", heading.lower()))


def entries(cv: str) -> dict[str, tuple[str, str, list[str]]]:
    """Every '### ' entry (a role, a degree) by its key: section, heading and lines."""
    out: dict[str, tuple[str, str, list[str]]] = {}
    section, lines = "", None
    for line in whole_lines(cv):
        if line.startswith("## "):
            section, lines = line[3:].strip().lower(), None
        elif line.startswith("### "):
            heading = line[4:].strip()
            lines = out.setdefault(entry_key(heading), (section, heading, []))[2]
        elif lines is not None and line.strip():
            lines.append(line.strip())
    return out


def skill_terms(cv: str) -> list[str]:
    """The single skills named in the Skills section."""
    terms, section = {}, ""
    for line in cv.splitlines():
        if line.startswith("## "):
            section = line[3:].strip().lower()
        elif section in SKILLS_HEADINGS:
            text = re.sub(r"^\s*[-*] |\*\*[^*]*(?::\*\*|\*\*:)|\*", "", line)
            terms.update({t.strip(): None for t in re.split(r"[,;()/·]", text) if 1 < len(t.strip()) < 30})
    return list(terms)


def words_of(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9][a-z0-9+#]*", text.lower()) if len(w) > 2 or w.isdigit()}


def closest(line: str, candidates: Sequence[str]) -> tuple[str, float]:
    """The candidate that shares most of the line's words, and the share."""
    wanted = words_of(line)
    best = max(candidates, key=lambda c: len(wanted & words_of(c)), default="")
    return best, len(wanted & words_of(best)) / len(wanted) if wanted else 0.0


def _truth_findings(cv: str, bullets: list[str], master: str) -> list[Finding]:
    """Claims that grew while tailoring: a changed title or date, a skill moved to another job, a lost limit."""
    findings = []
    source = entries(master)
    skills = skill_terms(master)
    for key, (section, heading, lines) in entries(cv).items():
        if key not in source:
            if source:
                findings.append(Finding("error", "changed-entry", f"'{heading}' is not in your master CV like this; "
                                                                  "copy the title, company and dates exactly"))
            continue
        if section not in EXPERIENCE_HEADINGS:
            continue
        here = "\n".join([source[key][1], *source[key][2]])
        for line in lines:
            moved = [t for t in skills if term_in(t, line) and not term_in(t, here)]
            moved += [n for n in unsourced_numbers(line, [here]) if n not in unsourced_numbers(line, [master])]
            if moved:
                findings.append(Finding("warning", "wrong-job", f"your master CV does not say {', '.join(moved)} for "
                                                                f"'{heading.split(' | ')[0]}': \"{line[:60]}...\""))
    master_bullets = [line.strip()[2:] for line in whole_lines(master) if is_bullet(line)]
    for bullet in bullets:
        original, share = closest(bullet, master_bullets)
        lost = [q for q in phrases([LIMITS.pattern], original) if q.lower() not in bullet.lower()]
        if share >= SAME_BULLET and lost:
            findings.append(Finding("warning", "lost-limit", f"your master CV says \"{', '.join(lost)}\" here; "
                                                             f"without it the claim is bigger: \"{bullet[:60]}...\""))
    return findings


def _structure_findings(lines: list[str]) -> list[Finding]:
    findings = []
    if not lines or not lines[0].startswith("# "):
        findings.append(Finding("error", "name", "first line must be '# Your Name'"))
    head = "\n".join(lines[:8])
    if not EMAIL.search(head):
        findings.append(Finding("error", "contact", "put an email address in the first lines, not in a header or footer"))
    if not PHONE.search(head):
        findings.append(Finding("warning", "contact", "no phone number near the top"))
    headings = headings_of(lines)
    findings += [Finding("error", "headings", f"missing a standard '{key.title()}' section")
                 for key, names in REQUIRED if not names & set(headings)]
    findings += [Finding("warning", "headings", f"'{h}' is not a standard heading; parsers may file it wrongly")
                 for h in headings if h not in STANDARD_HEADINGS]
    return findings


def _layout_findings(cv: str, lines: list[str]) -> list[Finding]:
    findings = []
    if any(line.lstrip().startswith("|") for line in lines):
        findings.append(Finding("error", "layout", "tables break ATS parsing; use headings and bullets"))
    if "![" in cv or "<img" in cv.lower():
        findings.append(Finding("error", "layout", "images are invisible to ATS parsers; remove them"))
    if re.search(r"<(table|div|span|font|td)\b", cv, re.IGNORECASE):
        findings.append(Finding("error", "layout", "HTML layout found; use plain Markdown"))
    if ICONS.search(cv):
        findings.append(Finding("warning", "layout", "icons or emoji can turn into garbage characters after parsing"))
    return findings


def _wording_findings(cv: str) -> list[Finding]:
    findings = [Finding("warning", "wording", f'two brackets in a row read badly: "{found}"')
                for found in phrases([r"\([^()\n]*\) \([^()\n]*\)"], cv)]
    if re.search(r"\breferences (?:are )?available (?:up)?on request\b", cv, re.IGNORECASE):
        findings.append(Finding("warning", "filler", "drop 'References available upon request'; it is assumed"))
    if re.search(r"\b(?:date of birth|marital status|nationality:)", cv, re.IGNORECASE):
        findings.append(Finding("warning", "personal", "leave out date of birth, marital status and similar details"))
    if "—" in cv:
        findings.append(Finding("warning", "em-dash", "em dash found; use a period, comma or plain hyphen"))
    formats = [name for name, rx in DATE_FORMATS.items() if rx.search(cv)]
    if len(formats) > 1:
        findings.append(Finding("warning", "dates",
                                f"mixed date formats ({', '.join(formats)}); pick one, ideally 'Mon YYYY'"))
    return findings


def _length_findings(n_words: int, pages: float, max_pages: float | None) -> list[Finding]:
    size = f"about {pages:.1f} pages ({n_words} words)"
    if max_pages and pages > max_pages + 0.15:
        return [Finding("error", "length", f"{size}; keep it to {max_pages:g}")]
    if pages > 2.15:
        return [Finding("error", "length", f"{size}; two pages is the maximum")]
    return []


def _bullet_findings(bullets: list[str], experience: list[str]) -> list[Finding]:
    findings = []
    for b in bullets:
        start = f'"{b[:50]}..."'
        if WEAK_OPENERS.match(b):
            findings.append(Finding("warning", "bullet", f"starts with a duty, not an action: {start}"))
        if len(b.split()) > 35:
            findings.append(Finding("warning", "bullet", f"{len(b.split())} words; keep bullets under 35: {start}"))
        if re.search(r"\b(I|my|me)\b", b):
            findings.append(Finding("warning", "bullet", f"drop first person in bullets: {start}"))
    with_numbers = sum(bool(re.search(r"\d", b)) for b in experience)
    if experience and with_numbers / len(experience) < 0.5:
        findings.append(Finding("warning", "numbers",
                                f"only {with_numbers} of {len(experience)} experience bullets have a number"))
    return findings


def _keyword_findings(cv: str, keywords: list[str], master: str | None) -> list[Finding]:
    findings = [Finding("warning", "stuffing", f"'{k}' appears {count_term(k, cv)} times; 2 or 3 reads naturally")
                for k in keywords if count_term(k, cv) > 4]
    missing = [k for k in keywords if not term_in(k, cv)]
    addable = [k for k in missing if master and term_in(k, master)]
    findings += [Finding("error", "keyword", f"'{k}' is in your master CV but not in this one; add it where it is true")
                 for k in addable]
    where = "this CV or your master CV" if master else "this CV"
    findings += [Finding("warning", "keyword-gap",
                         f"'{k}' is not in {where}: a real gap. Do not add it unless it is true; ask the user")
                 for k in missing if k not in addable]
    return findings


def check(cv: str, *, keywords: Sequence[str] = (), master: str | None = None, sources: list[str] | None = None,
          max_years: float | None = None, max_pages: float | None = None) -> tuple[list[Finding], dict]:
    lines = whole_lines(cv)
    bullets = [line.lstrip()[2:].strip() for line in lines if is_bullet(line)]
    keywords = [k.strip() for k in keywords if k.strip()]
    n_words = len(re.findall(r"[^\W_][\w'’.+#-]*", cv))
    pages = n_words / WORDS_PER_PAGE

    findings = _structure_findings(lines) + _layout_findings(cv, lines) + _wording_findings(cv)
    findings += _length_findings(n_words, pages, max_pages)
    findings += _bullet_findings(bullets, experience_bullets(lines))
    findings += filler_findings(cv) + banned_findings(cv) + ai_word_findings(cv)
    findings += [Finding("warning", "template-phrase", f'"{found}"') for found in phrases(TEMPLATE, cv)]
    if master is not None:
        findings += [Finding("error", "unsourced-number", f'"{value}" is not in your master CV; numbers are never added')
                     for value in unsourced_numbers(cv, [master, *(sources or [])])]
        findings += _truth_findings(cv, bullets, master)
    findings += hedged_years_findings(cv, "use the exact number")
    findings += excess_years_findings(cv, max_years)
    findings += _keyword_findings(cv, keywords, master)

    stats = {"words": n_words, "pages": round(pages, 1), "bullets": len(bullets), "keywords_total": len(keywords),
             "keywords_present": [k for k in keywords if term_in(k, cv)],
             "keywords_missing": [k for k in keywords if not term_in(k, cv)]}
    return findings, stats


def render(findings: list[Finding], stats: dict, fmt: str) -> str:
    if fmt == "json":
        return json.dumps({"stats": stats, "findings": [asdict(f) for f in findings]}, indent=2)
    lines = [f"CV: {stats['words']} words (about {stats['pages']} pages), {stats['bullets']} bullets"]
    if stats["keywords_total"]:
        lines.append(f"Keywords: {len(stats['keywords_present'])} of {stats['keywords_total']} present"
                     + (f"; missing: {', '.join(stats['keywords_missing'])}" if stats["keywords_missing"] else ""))
    return render_report(lines, findings)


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
    utf8_output()
    try:
        cv = read_text(args.cv)
        master = read_text(args.master) if args.master else None
        max_years = profile_years(args.profile) if args.profile else args.years
        sources = [read_text(args.profile)] if args.profile else []
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.profile and max_years is None:
        print("warning: could not find years of experience in the profile; skipping the years check",
              file=sys.stderr)
    pages = args.pages
    if pages is None and max_years is not None and max_years < 5:
        pages = 1
    findings, stats = check(cv, keywords=args.keywords.split(","), master=master, sources=sources,
                            max_years=max_years, max_pages=pages)
    print(render(findings, stats, args.format))
    return 1 if has_errors(findings) else 0


if __name__ == "__main__":
    sys.exit(main())
