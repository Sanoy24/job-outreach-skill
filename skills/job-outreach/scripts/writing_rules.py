"""Writing rules shared by the message linter and the CV check."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

# Hard rules from SKILL.md.
BANNED = [
    (r"\bI(?:'|’)?d love to\b|\bI would love to\b", "\"I'd love to\""),
    (r"\b(?:15|fifteen)[- ]?min(?:ute)?s?\b[^.?!]*\bcall\b|\bquick call\b|\bhop on a call\b",
     "asks for a short call"),
    (r"\bpassionate\b", "showcase word \"passionate\""),
    (r"\bliterally\b", "showcase word \"literally\""),
    (r"\bworld[- ]class\b", "showcase word \"world-class\""),
]
# Phrases that make a message read like a template.
TEMPLATE = [
    r"\bhope (?:this|you(?:'|’)?re|you are)\b[^.?!]*\b(?:finds you well|doing well)\b",
    r"\bI am writing to\b", r"\bI(?:'|’)m reaching out\b", r"\bI am reaching out\b",
    r"\bexcited to\b", r"\bthrilled\b", r"\bperfect fit\b", r"\bideal candidate\b",
    r"\bsynerg(?:y|ies)\b", r"\brockstar\b", r"\bninja\b", r"\bcutting[- ]edge\b",
    r"\bgame[- ]changer\b", r"\bpick your brain\b", r"\bat your earliest convenience\b",
    r"\bI look forward to hearing from you\b",
]
# Filler that recruiters skim past, in messages, cover letters and CVs.
FILLER = [
    r"\bresults[- ]driven\b", r"\bproven track record\b", r"\bteam player\b", r"\bdetail[- ]oriented\b",
    r"\bself[- ]starter\b", r"\bgo[- ]getter\b", r"\bhard[- ]working\b", r"\bfast[- ]paced environment\b",
    r"\bthink(?:ing)? outside the box\b", r"\bseasoned\b", r"\bguru\b",
    r"\bexcellent communication skills\b", r"\bhit the ground running\b",
]
# Phrases that read as machine-written. Warnings: each has an honest use.
AI_TELLS = [
    r"\bnot (?:just|only|merely)\b[^.?!\n]*\bbut\b", r"\bat the intersection of\b", r"\btestament to\b",
    r"\b(?:deeply )?resonat(?:e|es|ed|ing)\b", r"\baligns? (?:perfectly |closely |well )?with my\b",
    r"\bdelv(?:e|es|ed|ing)\b", r"\bseamless(?:ly)?\b", r"\bthriv(?:e|es|ed|ing)\b",
    r"\bwhat (?:excites|draws|drew) me\b", r"\b(?:this|that|it|which) (?:experience )?taught me\b",
    r"\bever-(?:evolving|changing)\b", r"\bfast-evolving\b",
]
# Overused verbs: allowed, but a plainer word usually reads better.
FILLER_SOFT = [r"\bspearhead(?:ed|ing)?\b", r"\bleverag(?:e|ed|ing)\b", r"\butiliz(?:e|ed|ing)\b"]
YEARS = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b", re.IGNORECASE)
HEDGED_YEARS = re.compile(
    r"\b(?:about|around|almost|nearly|roughly|approximately|close to|over|more than)\s+"
    r"(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\s*\+?\s*(?:years?|yrs?)\b",
    re.IGNORECASE)
NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*%?")


@dataclass(frozen=True)
class Finding:
    level: str  # "error" or "warning"
    rule: str
    detail: str


def numbers(text: str) -> set[str]:
    """Numbers in a text, normalized ('40,000' and '40000' match; '99.9%' keeps its point)."""
    return {m.group(0).replace(",", "").rstrip("%") for m in NUMBER.finditer(text)}


def unsourced_numbers(draft: str, sources: list[str]) -> list[str]:
    """Numbers in the draft that appear in none of the source texts (master CV, profile, posting)."""
    allowed = {number for source in sources for number in numbers(source)}
    seen: set[str] = set()
    out: list[str] = []
    for m in NUMBER.finditer(draft):
        value = m.group(0).replace(",", "").rstrip("%")
        if value not in allowed and value not in seen:
            seen.add(value)
            out.append(m.group(0))
    return out


def profile_years(path: str) -> float | None:
    """Years from the profile's 'Total professional experience in years' line.

    The value is after the line's last colon, or on the next non-empty line
    (never inside the experience table that follows it).
    """
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        if not re.search(r"total professional experience", line, re.IGNORECASE):
            continue
        candidates = [line.rsplit(":", 1)[1]] if ":" in line else []
        following = next((later for later in lines[i + 1:] if later.strip()), "")
        if not following.lstrip().startswith(("|", "#")):
            candidates.append(following)
        for text in candidates:
            match = re.search(r"(?<![\d/.-])(\d{1,2}(?:\.\d+)?)(?![\d/-])", text)
            if match:
                return float(match.group(1))
        return None
    return None


def phrases(patterns: Iterable[str], text: str) -> list[str]:
    """Every match of the patterns, pattern by pattern."""
    return [m.group(0) for pattern in patterns for m in re.finditer(pattern, text, re.IGNORECASE)]


def banned_findings(text: str) -> list[Finding]:
    return [Finding("error", "banned-phrase", f'{label}: "{found}"')
            for pattern, label in BANNED for found in phrases([pattern], text)]


def filler_findings(text: str) -> list[Finding]:
    return ([Finding("error", "filler", f'"{found}" is filler; show it with a fact instead')
             for found in phrases(FILLER, text)]
            + [Finding("warning", "filler", f'"{found}": a plainer verb reads better')
               for found in phrases(FILLER_SOFT, text)])


def ai_tell_findings(text: str) -> list[Finding]:
    return [Finding("warning", "ai-tell", f'"{found}" reads as machine-written; say the plain fact')
            for found in phrases(AI_TELLS, text)]


def hedged_years_findings(text: str, advice: str) -> list[Finding]:
    return [Finding("error", "years", f'hedged years "{m.group(0)}"; {advice}') for m in HEDGED_YEARS.finditer(text)]


def excess_years_findings(text: str, max_years: float | None) -> list[Finding]:
    if max_years is None:
        return []
    return [Finding("error", "years", f'claims "{m.group(0)}"; profile says {max_years:g}')
            for m in YEARS.finditer(text) if float(m.group(1)) > max_years]


def has_errors(findings: list[Finding]) -> bool:
    return any(f.level == "error" for f in findings)


def render_report(head: list[str], findings: list[Finding]) -> str:
    """The head lines, then findings with errors first, then the totals."""
    if not findings:
        return "\n".join([*head, "OK: no problems found."])
    errors = sum(f.level == "error" for f in findings)
    return "\n".join([*head,
                      *(f"{f.level}: {f.rule}: {f.detail}" for f in sorted(findings, key=lambda f: f.level != "error")),
                      f"{errors} error(s), {len(findings) - errors} warning(s)."])
