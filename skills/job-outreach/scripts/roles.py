"""Which kind of work a job title names, and which kinds fit the user.

`family` reads the part of a title before the first comma, bracket or dash (the whole title if that
part says nothing). In order: pre-sales anywhere, or a sales engineer, is sales; QA and technical support words win
over "engineer"; "engineer" or "developer" wins over a team name ("Growth Engineer"); otherwise the
last family word decides ("Product Marketing Manager" is marketing). Unsure means None, and None is
never filtered out.
"""

from __future__ import annotations

import re
from pathlib import Path

from eligibility import profile_fields
from tracker import read_rows

ENGINEERING, DATA, QA, SUPPORT = "engineering", "data", "QA", "technical support"

FIRST = {  # these win over any other word, in this order
    "sales": r"sales engineer(?:ing)?",
    QA: r"qa|quality assurance|quality engineer|test engineer|test automation|engineer in test|sdet|tester",
    SUPPORT: (r"(?:technical|it|desktop|application) support|technical customer support|support engineer"
              r"|help ?desk|sys ?ops|sys ?admin|systems? administrator"),
}
# "Developer Marketing Manager" and "Engineer Recruiter" are not engineering jobs.
ENGINEER = (r"(?<!business )(?:engineer|developer|programmer|engenheir[oa]|desenvolvedora?|desarrollador[a]?"
            r"|ingenier[oa])s?(?! (?:marketing|recruiter|recruiting))")
WORDS = {
    ENGINEERING: r"engineering|devops|sre|swe|back ?end|front ?end|full ?stack|architect",
    DATA: (r"data scientist|data science|data analyst|analytics|machine learning|business intelligence"
           r"|research scientist"),
    "product": r"product manager|product management|product owner|head of product",
    "design": r"design|designer|ux|ui|user experience|user research(?:er)?",
    "sales": (r"sales|account executive|account manager|sdr|bdr|business develop(?:ment|er)"
              r"|vendas|vendedora?|ventas|vendedor"),
    "marketing": (r"marketing|marketer|growth|seo|content (?:writer|creator|strategist|manager|lead)|copywriter"
                  r"|social media|brand|demand gen(?:eration)?|lead gen(?:eration)?"),
    "customer service": r"customer (?:success|service|support|experience|care)",
    "HR and recruiting": (r"recruit(?:er|ing|ment)|sourcer|talent|human resources|hr"
                          r"|people (?:partner|operations|ops)"),
    "finance": r"finance|financial|accountant|accounting|bookkeeper|controller|payroll|internal auditor",
    "legal": r"legal|counsel|lawyer|attorney|paralegal|compliance",
    "operations": r"operations|office manager|(?:administrative|executive|virtual) assistant|administrator",
}
# Data people apply to these too, though they are engineering titles.
DATA_ENGINEER = re.compile(r"\b(?:data|machine learning|ml|analytics) engineer", re.IGNORECASE)


PRE_SALES = re.compile(r"\bpre[- ]?sales\b", re.IGNORECASE)


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{pattern})\b")


_FIRST = {name: _words(p) for name, p in FIRST.items()}
_ENGINEER = _words(ENGINEER)
_WORDS = {name: _words(p) for name, p in WORDS.items()}


def _read(text: str) -> str | None:
    text = " ".join(re.sub(r"[-/_]", " ", text.lower()).split())
    for name, pattern in _FIRST.items():
        if pattern.search(text):
            return name
    if _ENGINEER.search(text):
        return ENGINEERING
    # The word that ends last is the head of the title; of two that end together, the longer one.
    found = [(m.end(), len(m.group()), name) for name, p in _WORDS.items() for m in p.finditer(text)]
    return max(found)[2] if found else None


def family(title: str) -> str | None:
    """The kind of work a title names, or None when it does not say clearly."""
    head = re.split(r"[,(|:]| [-–—] | at ", title or "", maxsplit=1)[0]
    if PRE_SALES.search(title or ""):  # often said in brackets, after the head
        return "sales"
    return _read(head) or _read(title or "")


def fits(title: str, families: set[str]) -> bool:
    """False only for a title of a known kind that is not one of the user's."""
    kind = family(title)
    return kind is None or kind in families or (DATA in families and bool(DATA_ENGINEER.search(title)))


# ---------- what the user has ----------

def section(text: str, name: str) -> list[str]:
    found = re.search(rf"^## {name}\b.*?$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return found.group(1).splitlines() if found else []


def target_titles(path: Path) -> list[str]:
    """What the bullets under Targets name, up to the hard filters. Title lists are not read."""
    titles: list[str] = []
    for line in section(path.read_text(encoding="utf-8"), "Targets"):
        if line.startswith("Hard filters"):
            break
        bullet = re.match(r"\s*[-*]\s+(.*)", line)
        if bullet and not bullet.group(1).lower().startswith(("job titles to look for", "titles to skip")):
            titles += re.split(r"[,;()]", bullet.group(1))  # "contract, technical support, QA"
    return titles


def profile_titles(path: Path) -> list[str]:
    """Headline, Experience roles and Targets segments. Hard filters and title lists are not read."""
    fields = profile_fields(str(path))
    titles = [fields.get("headline", ""), fields.get("title", "")]
    text = path.read_text(encoding="utf-8")
    table = [[c.strip() for c in line.strip().strip("|").split("|")]
             for line in section(text, "Experience") if line.strip().startswith("|")]
    if table and "Role" in table[0]:
        column = table[0].index("Role")
        titles += [row[column] for row in table[1:] if len(row) > column]
    return titles + target_titles(path)


def _cv_titles(path: Path) -> list[str]:
    """The headline under the name, and the job title of each Experience heading."""
    text = path.read_text(encoding="utf-8")
    headline = re.search(r"^\*\*([^*|]+)", text.split("\n## ", 1)[0], re.MULTILINE)
    jobs = [re.split(r"[·|]", line[4:])[0] for line in section(text, "Experience") if line.startswith("### ")]
    return ([headline.group(1)] if headline else []) + jobs


def candidate_families(folder: Path) -> set[str]:
    """The kinds of work shown by the profile, the master CV and the tracked roles. Empty if none say."""
    sources = (
        ("profile.md", profile_titles),
        ("cv.md", _cv_titles),
        ("targets.csv", lambda path: [row["Role"] for row in read_rows(str(path))]),
    )
    titles: list[str] = []
    for name, read in sources:
        try:
            titles += read(folder / name)
        except (OSError, ValueError):  # missing or unreadable: the others still count
            continue
    return {kind for kind in map(family, titles) if kind}
