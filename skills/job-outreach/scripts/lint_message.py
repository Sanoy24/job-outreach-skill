"""Check an outreach draft against the skill's writing rules."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TextIO

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ui import utf8_output
from writing_rules import (
    TEMPLATE,
    Finding,
    ai_tell_findings,
    ai_word_findings,
    banned_findings,
    excess_years_findings,
    filler_findings,
    has_errors,
    hedged_years_findings,
    phrases,
    profile_years,
    render_report,
    repeated_shape_findings,
    unsourced_numbers,
)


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
LONG_SENTENCE = 30
FORM_QUESTION = re.compile(r"^#{1,6} .*$", re.MULTILINE)  # the form's own words, not the user's


def words(text: str) -> int:
    return len(re.findall(r"[^\W_][\w'’.-]*", text))


def split_subject(text: str) -> tuple[str | None, str]:
    lines = text.strip("\n").splitlines()
    if lines and re.match(r"\s*subject\s*:", lines[0], re.IGNORECASE):
        return lines[0].split(":", 1)[1].strip(), "\n".join(lines[1:]).strip()
    return None, text.strip()


def _subject_findings(spec: Channel, subject: str | None) -> list[Finding]:
    if spec.subject and not subject:
        return [Finding("error", "subject", 'email needs a first line "Subject: <role>"')]
    if not spec.subject and subject is not None:
        return [Finding("error", "subject", f"{spec.label.lower()} has no subject line")]
    return []


def _length_findings(spec: Channel, body: str, max_chars: int | None) -> list[Finding]:
    n_words, label = words(body), spec.label.lower()
    findings = []
    if spec.max_words and n_words >= spec.max_words:
        findings.append(Finding("error", "length", f"{n_words} words; {label} must be under {spec.max_words}"))
    if spec.min_words and n_words < spec.min_words:
        findings.append(Finding("warning", "length", f"{n_words} words; a {label} reads best at {spec.min_words} or more"))
    if max_chars and len(body) > max_chars:
        findings.append(Finding("error", "length", f"{len(body)} characters; limit is {max_chars}"))
    return findings


def _punctuation_findings(spec: Channel, subject: str | None, body: str) -> list[Finding]:
    numbered = list(enumerate(body.splitlines(), start=1))
    located = ([("subject", subject)] if subject else []) + [(f"line {i}", line) for i, line in numbered]
    findings = []
    for where, line in located:
        if "—" in line:
            findings.append(Finding("error", "em-dash", f"{where}: replace the em dash with a period or comma"))
        elif re.search(r"\s(?:–|--)\s", line):
            findings.append(Finding("warning", "dash", f"{where}: dash used as punctuation; a period or comma reads plainer"))
    bullets = [str(i) for i, line in numbered if BULLET.match(line)]
    if bullets and not spec.bullets_ok:
        findings.append(Finding("error", "bullets", f"bullet list on line(s) {', '.join(bullets)}; write sentences"))
    return findings


def _cover_findings(full: str, body: str) -> list[Finding]:
    findings = [Finding("error", "cover-cliche", f'"{found}" is the line every reader skips; start with them')
                for found in phrases(COVER_CLICHES, full)]
    if re.search(r"\bDear Hiring (?:Manager|Team)\b", body, re.IGNORECASE):
        findings.append(Finding("warning", "greeting", "use the person's name if the contact route found one"))
    return findings


def _ask_findings(channel: str, body: str) -> list[Finding]:
    findings = []
    questions = body.count("?")
    if channel == "note":
        asks = sorted({found.lower() for found in phrases([NOTE_ASKS], body)})
        if asks:
            findings.append(Finding("warning", "note-ask",
                                    f"connection notes ask for nothing beyond connecting; found {', '.join(asks)}"))
    elif questions > 1:
        findings.append(Finding("warning", "questions", f"{questions} questions; use one plain question or none"))
    if channel == "followup" and phrases([BUMP], body):
        findings.append(Finding("warning", "bump", "a follow-up should add one new thing, not just bump the thread"))
    return findings


def _long_sentence_findings(body: str) -> list[Finding]:
    return [Finding("warning", "long-sentence", f'{words(s)} words: "{s[:60].strip()}..."')
            for s in re.split(r"(?<=[.!?])\s+|\n+", body) if words(s) > LONG_SENTENCE]


def lint(text: str, channel: str, *, premium: bool = False, not_applied: bool = False,
         max_years: float | None = None, sources: list[str] | None = None) -> tuple[list[Finding], dict]:
    spec = CHANNELS[channel]
    if channel == "form":
        text = FORM_QUESTION.sub("", text)
    subject, body = split_subject(text)
    full = f"{subject or ''}\n{body}"
    max_chars = PREMIUM_NOTE_CHARS if channel == "note" and premium else spec.max_chars

    findings = _subject_findings(spec, subject)
    findings += _length_findings(spec, body, max_chars)
    findings += _punctuation_findings(spec, subject, body)
    findings += banned_findings(full)
    findings += [Finding("warning", "template-phrase", f'sounds like a template: "{found}"')
                 for found in phrases(TEMPLATE, full)]
    findings += filler_findings(full)
    prose = f"{subject or ''}\n\n{body}"  # the subject is not part of the first paragraph
    findings += ai_tell_findings(prose) + ai_word_findings(prose) + repeated_shape_findings(prose)
    if channel == "cover":
        findings += _cover_findings(full, body)
    if not_applied:
        findings += [Finding("error", "applied-claim", f'says an application was sent, but it was not: "{found}"')
                     for found in phrases([APPLIED], body)]
    findings += hedged_years_findings(body, "use the exact number from the profile")
    if sources:
        findings += [Finding("error", "unsourced-number",
                             f'"{value}" is in none of the sources (master CV, profile, posting)')
                     for value in unsourced_numbers(full, sources)]
    findings += excess_years_findings(body, max_years)
    findings += _ask_findings(channel, body)
    findings += _long_sentence_findings(body)

    stats = {"channel": channel, "words": words(body), "characters": len(body), "questions": body.count("?"),
             "subject": subject}
    return findings, stats


def render(findings: list[Finding], stats: dict, fmt: str) -> str:
    if fmt == "json":
        return json.dumps({"stats": stats, "findings": [asdict(f) for f in findings]}, indent=2)
    label = CHANNELS[stats["channel"]].label
    return render_report([f"{label}: {stats['words']} words, {stats['characters']} characters"], findings)


def build_parser() -> argparse.ArgumentParser:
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
    return ap


def read_draft(path: str, stdin: TextIO | None) -> str:
    if path != "-":
        return Path(path).read_text(encoding="utf-8")
    if stdin is not None:
        return stdin.read()
    # Decode as UTF-8 regardless of the console's code page.
    return sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")


def main(argv: list[str] | None = None, stdin: TextIO | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    try:
        text = read_draft(args.file, stdin)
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
    return 1 if has_errors(findings) else 0


if __name__ == "__main__":
    sys.exit(main())
