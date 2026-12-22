"""Check an outreach draft against the skill's writing rules.

Errors break a hard rule in SKILL.md (length limits, em dashes, banned phrases,
bullet lists, missing subject, claiming an application that was not sent,
inflated years). Warnings are judgment calls worth a second look.

    python lint_message.py --channel email draft.txt
    python lint_message.py --channel note --premium < note.txt
    python lint_message.py --channel dm --not-applied --profile profile.md draft.txt

Email drafts start with a "Subject: ..." line. Exit code 1 if there are errors.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Channel:
    label: str
    max_words: int | None = None
    max_chars: int | None = None
    min_words: int | None = None
    subject: bool = False        # True: required, False: not allowed
    bullets_ok: bool = False


CHANNELS = {
    "email": Channel("Email", max_words=120, subject=True),
    "dm": Channel("LinkedIn DM", max_words=100),
    "note": Channel("Connection note", max_chars=200),
    "followup": Channel("Follow-up", max_words=60),
    "form": Channel("Application form answer", bullets_ok=True),
    "cover": Channel("Cover letter", max_words=250, min_words=150),
}
PREMIUM_NOTE_CHARS = 300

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
# Overused verbs: allowed, but a plainer word usually reads better.
FILLER_SOFT = [r"\bspearhead(?:ed|ing)?\b", r"\bleverag(?:e|ed|ing)\b", r"\butiliz(?:e|ed|ing)\b"]
# Cover letter openings and closings everyone skips.
COVER_CLICHES = [
    r"\bI am writing to express my interest\b", r"\bI am (?:excited|thrilled) to apply\b",
    r"\bI am confident that\b", r"\bI believe I (?:would|will) be a (?:great|perfect|strong) fit\b",
    r"\bTo whom it may concern\b", r"\bDear Sir or Madam\b", r"\bplease find (?:attached|enclosed)\b",
]
BUMP = r"\b(?:just\s+)?bump(?:ing)?\b|\bcircling back\b|\bjust checking in\b|\bfollowing up on my (?:last|previous)\b"
APPLIED = r"\bI(?:'|’)?ve applied\b|\bI have applied\b|\bI applied\b|\bI(?:'|’)?ve submitted\b|\bI submitted my\b|\bmy application\b"
NOTE_ASKS = r"\?|\b(?:call|chat|meeting|refer(?:ral)?|opening|position|role|job|hiring|resume|CV)\b"
BULLET = re.compile(r"^\s*(?:[-*•‣▪]|\d+[.)])\s+\S")
YEARS = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b", re.IGNORECASE)
HEDGED_YEARS = re.compile(
    r"\b(?:about|around|almost|nearly|roughly|approximately|close to|over|more than)\s+"
    r"(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\s*\+?\s*(?:years?|yrs?)\b",
    re.IGNORECASE)
LONG_SENTENCE = 30
NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*%?")


def numbers(text: str) -> set[str]:
    """Numbers in a text, normalized ('40,000' and '40000' match; '99.9%' keeps its point)."""
    return {m.group(0).replace(",", "").rstrip("%") for m in NUMBER.finditer(text)}


def unsourced_numbers(draft: str, sources: list[str]) -> list[str]:
    """Numbers in the draft that appear in none of the source texts (master CV, profile, posting)."""
    allowed = set().union(*(numbers(s) for s in sources)) if sources else set()
    seen, out = set(), []
    for m in NUMBER.finditer(draft):
        value = m.group(0).replace(",", "").rstrip("%")
        if value not in allowed and value not in seen:
            seen.add(value)
            out.append(m.group(0))
    return out


@dataclass
class Finding:
    level: str  # "error" or "warning"
    rule: str
    detail: str


def words(text: str) -> int:
    return len(re.findall(r"[^\W_][\w'’.-]*", text))


def split_subject(text: str) -> tuple[str | None, str]:
    lines = text.strip("\n").splitlines()
    if lines and re.match(r"\s*subject\s*:", lines[0], re.IGNORECASE):
        return lines[0].split(":", 1)[1].strip(), "\n".join(lines[1:]).strip()
    return None, text.strip()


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
        following = next((l for l in lines[i + 1:] if l.strip()), "")
        if not following.lstrip().startswith(("|", "#")):
            candidates.append(following)
        for text in candidates:
            match = re.search(r"(?<![\d/.-])(\d{1,2}(?:\.\d+)?)(?![\d/-])", text)
            if match:
                return float(match.group(1))
        return None
    return None


def lint(text: str, channel: str, *, premium: bool = False, not_applied: bool = False,
         max_years: float | None = None, sources: list[str] | None = None) -> tuple[list[Finding], dict]:
    spec = CHANNELS[channel]
    findings: list[Finding] = []

    def add(level, rule, detail):
        findings.append(Finding(level, rule, detail))

    subject, body = split_subject(text)
    if spec.subject and not subject:
        add("error", "subject", 'email needs a first line "Subject: <role>"')
    if not spec.subject and subject is not None:
        add("error", "subject", f"{spec.label.lower()} has no subject line")

    n_words, n_chars = words(body), len(body)
    max_chars = PREMIUM_NOTE_CHARS if channel == "note" and premium else spec.max_chars
    if spec.max_words and n_words >= spec.max_words:
        add("error", "length", f"{n_words} words; {spec.label.lower()} must be under {spec.max_words}")
    if spec.min_words and n_words < spec.min_words:
        add("warning", "length", f"{n_words} words; a {spec.label.lower()} reads best at {spec.min_words} or more")
    if max_chars and n_chars > max_chars:
        add("error", "length", f"{n_chars} characters; limit is {max_chars}")

    full = f"{subject or ''}\n{body}"
    located = ([("subject", subject)] if subject else []) + [
        (f"line {i}", line) for i, line in enumerate(body.splitlines(), start=1)]
    for where, line in located:
        if "—" in line:
            add("error", "em-dash", f"{where}: replace the em dash with a period or comma")
        elif re.search(r"\s(?:–|--)\s", line):
            add("warning", "dash", f"{where}: dash used as punctuation; a period or comma reads plainer")
    if not spec.bullets_ok:
        bullets = [i for i, line in enumerate(body.splitlines(), start=1) if BULLET.match(line)]
        if bullets:
            add("error", "bullets", f"bullet list on line(s) {', '.join(map(str, bullets))}; write sentences")

    for pattern, label in BANNED:
        for m in re.finditer(pattern, full, re.IGNORECASE):
            add("error", "banned-phrase", f"{label}: \"{m.group(0)}\"")
    for pattern in TEMPLATE:
        for m in re.finditer(pattern, full, re.IGNORECASE):
            add("warning", "template-phrase", f"sounds like a template: \"{m.group(0)}\"")
    for pattern in FILLER:
        for m in re.finditer(pattern, full, re.IGNORECASE):
            add("error", "filler", f"\"{m.group(0)}\" is filler; show it with a fact instead")
    for pattern in FILLER_SOFT:
        for m in re.finditer(pattern, full, re.IGNORECASE):
            add("warning", "filler", f"\"{m.group(0)}\": a plainer verb reads better")
    if channel == "cover":
        for pattern in COVER_CLICHES:
            for m in re.finditer(pattern, full, re.IGNORECASE):
                add("error", "cover-cliche", f"\"{m.group(0)}\" is the line every reader skips; start with them")
        if re.search(r"\bDear Hiring (?:Manager|Team)\b", body, re.IGNORECASE):
            add("warning", "greeting", "use the person's name if the contact route found one")

    if not_applied:
        for m in re.finditer(APPLIED, body, re.IGNORECASE):
            add("error", "applied-claim", f"says an application was sent, but it was not: \"{m.group(0)}\"")
    for m in HEDGED_YEARS.finditer(body):
        add("error", "years", f"hedged years \"{m.group(0)}\"; use the exact number from the profile")
    if sources:
        for value in unsourced_numbers(full, sources):
            add("error", "unsourced-number", f"\"{value}\" is in none of the sources (master CV, profile, posting)")
    if max_years is not None:
        for m in YEARS.finditer(body):
            if float(m.group(1)) > max_years:
                add("error", "years", f"claims \"{m.group(0)}\"; profile says {max_years:g}")

    questions = body.count("?")
    if channel == "note":
        asks = sorted({m.group(0).lower() for m in re.finditer(NOTE_ASKS, body, re.IGNORECASE)})
        if asks:
            add("warning", "note-ask", f"connection notes ask for nothing beyond connecting; found {', '.join(asks)}")
    elif questions > 1:
        add("warning", "questions", f"{questions} questions; use one plain question or none")
    if channel == "followup" and re.search(BUMP, body, re.IGNORECASE):
        add("warning", "bump", "a follow-up should add one new thing, not just bump the thread")

    for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
        if words(sentence) > LONG_SENTENCE:
            add("warning", "long-sentence", f"{words(sentence)} words: \"{sentence[:60].strip()}...\"")

    stats = {"channel": channel, "words": n_words, "characters": n_chars, "questions": questions,
             "subject": subject}
    return findings, stats


def render(findings: list[Finding], stats: dict, fmt: str) -> str:
    if fmt == "json":
        return json.dumps({"stats": stats, "findings": [asdict(f) for f in findings]}, indent=2)
    spec = CHANNELS[stats["channel"]]
    head = f"{spec.label}: {stats['words']} words, {stats['characters']} characters"
    if not findings:
        return f"{head}\nOK: no problems found."
    lines = [head]
    for f in sorted(findings, key=lambda f: f.level != "error"):
        lines.append(f"{f.level}: {f.rule}: {f.detail}")
    errors = sum(f.level == "error" for f in findings)
    lines.append(f"{errors} error(s), {len(findings) - errors} warning(s).")
    return "\n".join(lines)


def main(argv: list[str] | None = None, stdin=None) -> int:
    ap = argparse.ArgumentParser(description="Check an outreach draft against the job-outreach writing rules.")
    ap.add_argument("file", nargs="?", default="-", help="draft file, or - for stdin (default)")
    ap.add_argument("--channel", required=True, choices=list(CHANNELS))
    ap.add_argument("--premium", action="store_true", help="LinkedIn Premium: 300 character connection notes")
    ap.add_argument("--not-applied", action="store_true", help="the user has not applied yet")
    years = ap.add_mutually_exclusive_group()
    years.add_argument("--profile", help="profile.md; flags years of experience above the profile's number")
    years.add_argument("--years", type=float, help="years of experience from the Profile; flags any higher claim")
    ap.add_argument("--source", action="append", default=[],
                    help="master CV, profile or posting; any number not found in these is an error (repeatable)")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    try:
        if args.file == "-" and stdin is not None:
            text = stdin.read()
        elif args.file == "-":  # decode as UTF-8 regardless of the console's code page
            text = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")
        else:
            text = Path(args.file).read_text(encoding="utf-8")
        max_years = profile_years(args.profile) if args.profile else args.years
        sources = [Path(p).read_text(encoding="utf-8") for p in args.source]
        if args.profile:
            sources.append(Path(args.profile).read_text(encoding="utf-8"))
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not text.strip():
        print("error: the draft is empty", file=sys.stderr)
        return 2
    if args.profile and max_years is None:
        print("warning: could not find years of experience in the profile; skipping the years check",
              file=sys.stderr)

    findings, stats = lint(text, args.channel, premium=args.premium, not_applied=args.not_applied,
                           max_years=max_years, sources=sources if args.source else None)
    print(render(findings, stats, args.format))
    return 1 if any(f.level == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
