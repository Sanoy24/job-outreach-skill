"""Check a spoken introduction: does it fit the time limit, and does every number and name have a source?"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lint_message import words as count_words
from ui import utf8_output
from writing_rules import Finding, render_report, unsourced_numbers

DEFAULT_SECONDS = 60
DEFAULT_WPM = 140
TOKEN = re.compile(r"[^\W_](?:[\w+#'’.-]*[\w+#])?")
# Words that open a sentence with a capital without being a name. Words in -ing and -ly are skipped there too.
STARTERS = frozenset({
    "a", "about", "after", "all", "also", "an", "and", "as", "at", "because", "before", "besides", "both",
    "but", "by", "can", "currently", "each", "every", "first", "for", "from", "he", "hello", "here", "hey",
    "hi", "how", "if", "in", "it", "its", "last", "let", "like", "looking", "more", "most", "my", "no", "not",
    "now", "of", "on", "once", "one", "or", "our", "outside", "over", "she", "since", "so", "some", "thank",
    "thanks", "that", "that's", "the", "their", "then", "there", "these", "they", "this", "those", "to",
    "today", "two", "we", "we're", "we've", "what", "when", "where", "which", "while", "who", "why", "with",
    "yes", "you", "your",
})


def _section(text: str, name: str) -> str:
    match = re.search(rf"^## {name}[ \t]*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return match.group(1).strip() if match else ""


def read_script(text: str) -> str:
    """The words to say aloud: the '## Script' section, or "" when there is none."""
    return _section(text, "Script")


def read_limit(text: str, default: int | None = DEFAULT_SECONDS) -> int | None:
    """Seconds from the '- Limit:' line; `default` (60) when it says nothing."""
    line = re.search(r"^- Limit:[ \t]*([^(\n]*)", text, re.MULTILINE | re.IGNORECASE)
    stated = line.group(1).strip() if line else ""
    if not stated or re.match(r"(?:none|no\b|not\b|[-?]+$)", stated, re.IGNORECASE):
        return default
    if clock := re.match(r"(\d{1,2}):(\d{2})\b", stated):
        return int(clock[1]) * 60 + int(clock[2])
    # In "1-2 minutes" the second number is the limit.
    amount = re.match(r"(?:\D{0,12}?)(?:\d+(?:\.\d+)?\s*(?:-|\u2013|to)\s*)?(\d+(?:\.\d+)?)\s*(m|s|$)", stated, re.IGNORECASE)
    if not amount:
        raise ValueError(f'could not read the limit "{stated}"; write it as "90 seconds" or "2 minutes"')
    return round(float(amount[1]) * (60 if amount[2].lower() == "m" else 1))


def _facts(text: str) -> list[str]:
    """The fact side of each '- fact | source' line. A line without a source proves nothing."""
    facts = []
    for line in _section(text, "Sources").splitlines():
        fact, _, source = line.strip().rpartition("|")
        if fact.startswith("- ") and source.strip():
            facts.append(fact[2:])
    return facts


def _name_forms(token: str) -> set[str]:
    base = re.sub(r"['’](?:s|m|ve|d|ll)$", "", token).casefold()
    return {base, base[:-1]} if base.endswith("s") else {base, base + "s"}


def _unsourced_names(script: str, facts: list[str]) -> list[str]:
    known = {form for fact in facts for token in TOKEN.findall(fact) for form in _name_forms(token)}
    out: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", script):
        for i, token in enumerate(TOKEN.findall(sentence)):
            if token == token.lower() or re.fullmatch(r"I(?:['’]\w+)?", token) or token[0].isdigit():
                continue
            if i == 0 and (token.lower().replace("’", "'") in STARTERS or re.fullmatch(r"[A-Z][a-z]+(?:ing|ly)", token)):
                continue
            name = re.sub(r"['’]s$", "", token)
            if not _name_forms(token) & known and name not in out:
                out.append(name)
    return out


def check(path_or_text: str | Path, seconds: int | None = None, wpm: int = DEFAULT_WPM) -> dict:
    """Read an intro.md (a path, or its text) and report its length and unsourced numbers and names."""
    if isinstance(path_or_text, Path) or "\n" not in path_or_text:
        text = Path(path_or_text).read_text(encoding="utf-8-sig")
    else:
        text = path_or_text
    script, facts = read_script(text), _facts(text)
    words = count_words(script)
    estimated = math.ceil(words * 60 / wpm)
    limit = read_limit(text) if seconds is None else seconds
    return {"words": words, "seconds_estimated": estimated, "limit": limit, "fits": 0 < words and estimated <= limit,
            "unsourced": unsourced_numbers(script, facts) + _unsourced_names(script, facts), "script": script}


def render(result: dict, wpm: int) -> str:
    findings = []
    if not result["fits"]:
        room = result["limit"] * wpm // 60
        findings.append(Finding("error", "length",
                                f"too long for {result['limit']} seconds; cut to {room} words or fewer"))
    findings += [Finding("error", "unsourced", f'"{value}" is in no "- fact | source" line under ## Sources')
                 for value in result["unsourced"]]
    head = f"Intro: {result['words']} words, about {result['seconds_estimated']} of {result['limit']} seconds"
    return render_report([head], findings)


def _positive(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be above 0")
    return number


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check a spoken introduction's length and sources.")
    ap.add_argument("file", help="intro.md")
    ap.add_argument("--seconds", type=_positive, help="what the form allows; wins over the file's Limit line")
    ap.add_argument("--wpm", type=_positive, default=DEFAULT_WPM, help="speaking speed in words a minute")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    args = ap.parse_args(argv)
    utf8_output()
    try:
        result = check(Path(args.file), args.seconds, args.wpm)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not result["words"]:
        print("error: no words under ## Script", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.format == "json" else render(result, args.wpm))
    return 0 if result["fits"] and not result["unsourced"] else 1


if __name__ == "__main__":
    sys.exit(main())
