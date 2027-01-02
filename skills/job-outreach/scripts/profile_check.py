"""Compare your public profiles (LinkedIn, GitHub, portfolio) with your master CV and your targets.

Recruiters read these before they write to anyone, and after they get an application. This finds what
does not match, is missing or is hard to find. LinkedIn is read from a text file you saved yourself.
With --github, it asks GitHub's public API about that one user and sends nothing else.
"""

from __future__ import annotations

import argparse
import base64
import re
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cv_check import (
    EXPERIENCE_HEADINGS,
    PERIOD,
    count_term,
    entries,
    months_of,
    name_words,
    shown_in_use,
    skill_terms,
    span_of,
    term_in,
)
from roles import target_titles
from ui import read_text, strip_control_chars, utf8_output
from web import FetchError, GetJson, fetch_json, http_get_json
from writing_rules import (
    Finding,
    excess_years_findings,
    has_errors,
    numbers,
    profile_years,
    render_report,
)

API = "https://api.github.com"
USER_AGENT = "job-outreach-profile-check"
TIMEOUT = 30
LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
TOP = 1500  # characters read as the top of a page: the name and headline
NEAR = 200  # a job's dates stand this close after its company
MAX_LISTED = 8
SHOWN_REPOS = 6  # GitHub pins up to six
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
NO_COMPANY = {"remote", "freelance", "self-employed", "self employed", "independent", "contract"}
# Words in a job title that do not say what the work is.
GENERIC = {"engineer", "engineers", "engineering", "developer", "developers", "software", "senior", "junior", "lead", "staff",
           "principal", "remote", "role", "roles", "job", "jobs", "work", "and", "or", "the", "for", "in", "of", "to", "with", "at",
           "also", "open", "since", "any", "part", "time", "part-time", "full-time", "contract", "freelance", "permanent", "worldwide",
           "onsite", "on-site", "hybrid", "technical", "training", "level", "entry", "mid", "experience"}
# A number that is a claim about work: "1,100 downloads", "2M+ active users".
CLAIM = re.compile(r"(?<![\w.])\d[\d,.]*\s?[kKmM%]?\+?\s+(?:[a-z-]+\s+){0,2}?(?:users|customers|subscribers|merchants|downloads"
                   r"|stars|transactions|requests|orders|clients|tests|developers|installs)\b", re.IGNORECASE)
OPEN = re.compile(r"\bopen to\b|\bavailable\b|\blooking for\b|\bseeking\b|\bhire me\b|\bfor hire\b|\bwork with me\b",
                  re.IGNORECASE)


def _joined(text: str) -> str:
    """'Full-stack', 'full stack' and 'fullstack' are one word here."""
    return re.sub(r"\b(full|back|front)[\s-]?(stack|end)\b", r"\1\2", text.lower())


def work_words(titles: list[str]) -> list[str]:
    """What kinds of work the titles name: 'Backend & AI Engineer' gives backend, ai."""
    words: dict[str, None] = {}
    for title in titles:
        found = re.findall(r"[a-z][a-z0-9+#]*(?:[.-][a-z0-9]+)*", _joined(title.rsplit(":", 1)[-1]))
        if len(found) <= 5:  # longer is a description, not a title
            words.update({w: None for w in found if w not in GENERIC})
    return list(words)


def says(word: str, text: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(word.removesuffix('s'))}s?(?![a-z0-9])", _joined(text)))


def cv_headline(cv: str) -> str:
    found = re.search(r"^\*\*([^*|]+)", cv.split("\n## ", 1)[0], re.MULTILINE)
    return found.group(1).strip() if found else ""


def jobs_of(cv: str) -> dict[str, set[tuple[int, int]]]:
    """Each company in the CV's Experience with the periods worked there."""
    jobs: dict[str, set[tuple[int, int]]] = {}
    for section, heading, _ in entries(cv).values():
        company = re.split(r"[,(|]", heading.split("\u00b7", 1)[1])[0].strip() if "\u00b7" in heading else ""
        if section in EXPERIENCE_HEADINGS and company and company.lower() not in NO_COMPANY:
            period = months_of(heading)
            jobs.setdefault(company, set()).update({period} if period else set())
    return jobs


def _month(count: int) -> str:
    return "now" if count >= 10**6 else f"{MONTH_NAMES[count % 12]} {count // 12}"


def _periods(spans: set[tuple[int, int]]) -> str:
    return ", ".join(f"{_month(a)} to {_month(b)}" for a, b in sorted(spans))


def _listed(items: list[str]) -> str:
    more = len(items) - MAX_LISTED
    return ", ".join(items[:MAX_LISTED]) + (f" and {more} more" if more > 0 else "")


def job_findings(label: str, page: str, cv: str) -> list[Finding]:
    """A company the page leaves out, or dates next to it that the CV does not have."""
    findings = []
    for company, spans in jobs_of(cv).items():
        places = [m.end() for m in re.finditer(re.escape(company), page, re.IGNORECASE)]
        if not places:
            findings.append(Finding("warning", "missing-job", f"{label} does not name {company}, which is on your CV"))
            continue
        near = {span for at in places if (span := span_of(PERIOD.search(page[at:at + NEAR])))}
        if spans and near and not spans & near:
            findings.append(Finding("warning", "dates", f"{label} has {_periods(near)} next to {company}; your CV has "
                                                        f"{_periods(spans)}. Use the same dates in both"))
    return findings


def text_findings(label: str, page: str, cv: str, sources: list[str], words: list[str], max_years: float | None) -> list[Finding]:
    """What holds for any page: the name, the kind of work, open to work, numbers and years."""
    findings = []
    top = page[:TOP]
    missing_name = [w for w in name_words(cv.splitlines()[0]) if len(w) > 1 and w not in name_words(top)] if cv else []
    if missing_name:
        findings.append(Finding("warning", "name", f"{label} does not show {', '.join(w.title() for w in missing_name)}, which is in "
                                                   "the name on your CV; use one name everywhere"))
    headline = work_words([cv_headline(cv)])
    if headline and not any(says(w, top) for w in headline):
        findings.append(Finding("warning", "headline", f"the top of {label} names none of your CV's work ({', '.join(headline)})"))
    unsaid = [w for w in words if not says(w, page)]
    if unsaid:
        findings.append(Finding("warning", "not-named", f"{label} never says: {_listed(unsaid)}. Someone searching for that will not "
                                                        "find it; add what is true"))
    if not OPEN.search(page):
        findings.append(Finding("warning", "open", f"{label} does not say you are open to work, or to what"))
    known = {n for source in sources for n in numbers(source)}
    new = [" ".join(m.group().split()) for m in CLAIM.finditer(page) if not numbers(re.sub(r"(?<=\d)[kKmM]", " ", m.group())) <= known]
    if new:
        findings.append(Finding("warning", "number", f"{label} gives numbers your CV and profile do not have: "
                                                     f"{_listed(list(dict.fromkeys(new)))}. Check each one is right today"))
    findings += [Finding(f.level, f.rule, f"{label} {f.detail}") for f in excess_years_findings(page, max_years)]
    return findings


def linkedin_findings(page: str, cv: str) -> list[Finding]:
    """Skills the CV shows in use and the LinkedIn page leaves out. Recruiters filter on skills there."""
    used = shown_in_use(cv)
    skills = [s for s in skill_terms(cv) if term_in(s, used) and not term_in(s, page)]
    skills.sort(key=lambda s: -count_term(s, used))
    if not skills:
        return []
    return [Finding("warning", "skills", f"LinkedIn does not list skills your CV shows in use: {_listed(skills)}")]


# ---------- GitHub ----------

def _clean(value: object) -> str:
    return strip_control_chars(value).strip() if isinstance(value, str) else ""


def read_github(login: str, get_json: GetJson) -> tuple[str, list[Finding]]:
    """The profile's own text, and what is empty on it. A repo's text is never mixed in."""
    if not LOGIN.fullmatch(login):
        raise ValueError(f"not a GitHub user name: {login!r}")
    user = fetch_json(get_json, f"{API}/users/{login}")
    repos = fetch_json(get_json, f"{API}/users/{login}/repos?per_page=100&sort=pushed")
    try:
        readme = fetch_json(get_json, f"{API}/repos/{login}/{login}/readme")
        about = base64.b64decode(readme.get("content") or "").decode("utf-8", errors="replace")
    except FetchError as exc:
        if exc.status != 404:
            raise
        about = ""
    findings = [Finding("warning", "github", f"GitHub profile has no {what}")
                for key, what in (("name", "name"), ("bio", "bio"), ("location", "location"), ("blog", "link to your site or LinkedIn"))
                if not _clean(user.get(key))]
    if not about.strip():
        findings.append(Finding("warning", "github", f"no profile page text; a README in a repo named {login} shows on your profile"))
    own = [r for r in repos if isinstance(r, dict) and not r.get("fork") and not r.get("archived")]
    own.sort(key=lambda r: -(r.get("stargazers_count") or 0))  # the sort keeps the newest first among equals
    bare = [_clean(r.get("name")) for r in own[:SHOWN_REPOS] if not _clean(r.get("description"))]
    if bare:
        findings.append(Finding("warning", "github", f"repos with no description: {_listed(bare)}"))
    fields = [_clean(user.get(key)) for key in ("name", "bio", "location", "company")]
    if user.get("hireable"):
        fields.append("Available for hire")
    return "\n".join([*fields, strip_control_chars(about)]), findings


# ---------- all together ----------

def check(cv: str, pages: dict[str, str], *, profile: str = "", targets: list[str] | None = None,
          max_years: float | None = None) -> list[Finding]:
    """`pages` maps a label ("LinkedIn", "GitHub", a file's name) to its text."""
    words = work_words([cv_headline(cv), *(targets or [])])
    findings: list[Finding] = []
    for label, page in pages.items():
        findings += text_findings(label, page, cv, [cv, profile], words, max_years)
        if label != "GitHub":  # a GitHub profile has no work history
            findings += job_findings(label, page, cv)
        if label == "LinkedIn":
            findings += linkedin_findings(page, cv)
    return findings


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Compare your public profiles with your master CV and targets.")
    ap.add_argument("--master", required=True, help="master CV in Markdown")
    ap.add_argument("--profile", help="profile.md; its Targets say which kinds of work the pages should name")
    ap.add_argument("--linkedin", metavar="FILE", help="the text of your own LinkedIn profile, saved by you")
    ap.add_argument("--page", action="append", default=[], metavar="FILE", help="the text of another page, such as your portfolio (repeatable)")
    ap.add_argument("--github", metavar="USER", help="your GitHub user name; reads the public profile")
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    utf8_output()
    if not (args.linkedin or args.page or args.github):
        ap.error("give at least one of --linkedin, --page or --github")
    fetch: Callable = get_json or (lambda url: http_get_json(url, USER_AGENT, TIMEOUT))
    pages: dict[str, str] = {}
    findings: list[Finding] = []
    try:
        cv = read_text(args.master)
        profile = read_text(args.profile) if args.profile else ""
        targets = target_titles(Path(args.profile)) if args.profile else []
        max_years = profile_years(args.profile) if args.profile else None
        if args.linkedin:
            pages["LinkedIn"] = read_text(args.linkedin)
        for path in args.page:
            pages[Path(path).stem] = read_text(path)
        if args.github:
            pages["GitHub"], findings = read_github(args.github, fetch)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except FetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    findings = check(cv, pages, profile=profile, targets=targets, max_years=max_years) + findings
    print(render_report([f"Checked against your CV: {', '.join(pages)}"], findings))
    return 1 if has_errors(findings) else 0


if __name__ == "__main__":
    sys.exit(main())
