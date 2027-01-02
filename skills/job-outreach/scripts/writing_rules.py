"""Writing rules shared by the message linter and the CV check."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from ui import read_text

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
# Endings that state a lesson instead of stopping at the fact.
LESSONS = [
    r"\bwhat I took (?:away )?from\b", r"\bthe (?:real |biggest |main )?lesson (?:was|is|here)\b",
    r"\b(?:that|this|which)(?:['’]s| is| was) (?:the real win|what (?:really )?matters)\b",
    r"\b(?:it|this|that|which) (?:really )?showed me that\b",
]
# Words that machine-written text leans on (Wikipedia, "Signs of AI writing"). One alone proves
# nothing, so only two or more different ones warn. One pattern per word, with its forms.
# Words already in AI_TELLS are left out, and so are "key" and "highlight" (ordinary in software).
AI_WORDS = [
    r"\badditionally\b", r"\bboast(?:s|ed|ing)?\b", r"\bbolster(?:s|ed|ing)?\b", r"\bcrucial(?:ly)?\b",
    r"\bemphasi[sz](?:e|es|ed|ing)\b", r"\benduring\b", r"\benhanc(?:e|es|ed|ing|ements?)\b",
    r"\bfoster(?:s|ed|ing)?\b", r"\bgarner(?:s|ed|ing)?\b", r"\binterplay\b",
    r"\bintrica(?:te|tely|cy|cies)\b", r"\blandscapes?\b", r"\bmeticulous(?:ly)?\b", r"\bpivotal\b",
    r"\brobust(?:ly|ness)?\b", r"\bshowcas(?:e|es|ed|ing)\b", r"\btapestr(?:y|ies)\b",
    r"\bunderscor(?:e|es|ed|ing)\b", r"\bvibrant\b",
    # "aligns with my" is in AI_TELLS.
    r"\balign(?:(?:ed|ing) (?:(?:perfectly|closely|well) )?with|s? (?:(?:perfectly|closely|well) )?with(?! my\b))\b",
]
HARD_PART = (r"\bthe (?:(?:most )?(?:interesting|challenging|difficult)|hard(?:est)?|trick(?:y|iest))"
             r" (?:part|bit)\b")
# A sentence that ends on a contrast: "X, not Y."
NOT_Y_ENDING = re.compile(r",\s+not\s+[^,;:]{1,60}?[.!?\"'”’)]*$", re.IGNORECASE)
# Overused verbs: allowed, but a plainer word usually reads better.
FILLER_SOFT = [r"\bspearhead(?:ed|ing)?\b", r"\bleverag(?:e|ed|ing)\b", r"\butiliz(?:e|ed|ing)\b"]
NUMBER_WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
                "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"]
YEARS_COUNT = r"(?<![\d.])(?:\d{1,2}(?:\.\d+)?|" + "|".join(rf"\b{word}" for word in NUMBER_WORDS) + ")"
YEARS = re.compile(rf"({YEARS_COUNT})\s*\+?[\s-]*(?:years?|yrs?)\b", re.IGNORECASE)
# Years of something else: "a 10-year-old codebase", "over 2 years of data", "about 3 years ago".
NOT_EXPERIENCE = re.compile(r"[\s-]+(?:old|ago|contract|lease|warranty|roadmap|plan|anniversary|archive|"
                            r"(?:of|worth\s+of)\s+(?:\w+\s+)?(?:data|history|records|logs|backlog|orders|transactions|"
                            r"invoices|archives|messages))\b", re.IGNORECASE)
HEDGED_YEARS = re.compile(
    r"\b(?:about|around|almost|nearly|roughly|approximately|close to|over|more than)\s+"
    + YEARS_COUNT + r"\s*\+?[\s-]*(?:years?|yrs?)\b", re.IGNORECASE)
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
    lines = read_text(path).splitlines()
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


def paragraphs(text: str) -> list[str]:
    """Paragraphs and list items, each on one line, so a wrapped line does not hide a phrase."""
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n|\n(?=\s*(?:[-*•]|\d+[.)])\s)", text)]


def banned_findings(text: str) -> list[Finding]:
    return [Finding("error", "banned-phrase", f'{label}: "{found}"')
            for pattern, label in BANNED for found in phrases([pattern], text)]


def filler_findings(text: str) -> list[Finding]:
    return ([Finding("error", "filler", f'"{found}" is filler; show it with a fact instead')
             for found in phrases(FILLER, text)]
            + [Finding("warning", "filler", f'"{found}": a plainer verb reads better')
               for found in phrases(FILLER_SOFT, text)])


def ai_tell_findings(text: str) -> list[Finding]:
    flat = "\n".join(paragraphs(text))
    return ([Finding("warning", "ai-tell", f'"{found}" reads as machine-written; say the plain fact')
             for found in phrases(AI_TELLS, flat)]
            + [Finding("warning", "ai-tell", f'"{found}" states a lesson; stop at what happened')
               for found in phrases(LESSONS, flat)])


def ai_word_findings(text: str) -> list[Finding]:
    flat = "\n".join(paragraphs(text))
    found = [matches[0].lower() for pattern in AI_WORDS if (matches := phrases([pattern], flat))]
    if len(found) < 2:
        return []
    return [Finding("warning", "ai-tell", f"words that read as machine-written together: {', '.join(found)}; "
                                          "use plainer ones")]


def repeated_shape_findings(text: str) -> list[Finding]:
    """Sentence shapes that are fine once and read as machine-written from the second time."""
    flat = paragraphs(text)
    findings = []
    contrasts = [s for p in flat for s in re.split(r"(?<=[.!?])\s+", p) if NOT_Y_ENDING.search(s)]
    if len(contrasts) > 1:
        quoted = "; ".join(f'"{s}"' for s in contrasts)
        findings.append(Finding("warning", "ai-tell",
                                f'{len(contrasts)} sentences end on "X, not Y"; keep one at most: {quoted}'))
    hard = phrases([HARD_PART], "\n".join(flat))
    if len(hard) > 1:
        quoted = ", ".join(f'"{found}"' for found in hard)
        findings.append(Finding("warning", "ai-tell", f"the same framing {len(hard)} times: {quoted}; "
                                                      "say what happened"))
    return findings


def _years_level(text: str, m: re.Match) -> str:
    return "warning" if NOT_EXPERIENCE.match(text, m.end()) else "error"


def _count(text: str) -> float:
    return NUMBER_WORDS.index(text.lower()) + 1 if text.lower() in NUMBER_WORDS else float(text)


def hedged_years_findings(text: str, advice: str) -> list[Finding]:
    return [Finding(_years_level(text, m), "years", f'hedged years "{m.group(0)}"; {advice}') for m in HEDGED_YEARS.finditer(text)]


def excess_years_findings(text: str, max_years: float | None) -> list[Finding]:
    if max_years is None:
        return []
    return [Finding(_years_level(text, m), "years", f'claims "{m.group(0)}"; profile says {max_years:g}')
            for m in YEARS.finditer(text) if _count(m.group(1)) > max_years]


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
