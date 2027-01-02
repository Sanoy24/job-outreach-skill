"""Check a cold reviewer's verdicts on a tailored CV and say what can be fixed truthfully.

The reviewer sees only the packet (posting, criteria, CV), never the master CV. This script does the
rest: it confirms every quote, then looks in the master CV for each point the reviewer could not find.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cv_check import SAME_BULLET, SKILLS_HEADINGS, closest, skill_terms, term_in
from cv_markdown import is_bullet, whole_lines
from ui import Ui, read_text, strip_control_chars, utf8_output

VERDICTS = ("meets", "unclear", "missing")
KINDS = ("must", "nice")
MAX_CRITERIA = 15
MAX_LINES = 3  # master CV lines shown per point
# status: (marker, label)
LABELS = {"shown": ("ok", "shown"), "listed": ("warn", "only listed"), "unclear": ("unclear", "unclear"),
          "missing": ("no", "not found")}


class ReviewError(ValueError):
    """The criteria or the review cannot be used as they are."""


@dataclass
class Point:
    id: str
    need: str
    kind: str
    terms: list[str]
    status: str
    quote: str
    why: str
    unused: list[str] = field(default_factory=list)  # master CV lines that are not on this CV
    used: list[str] = field(default_factory=list)  # master CV lines behind what is on it
    skills: list[str] = field(default_factory=list)  # terms the master CV has only in its Skills section


def plain(text: str) -> str:
    """Markdown as a reader sees it: no marks, straight quotes."""
    text = re.sub(r"\*\*|^#+ |^\s*[-*] ", "", text, flags=re.MULTILINE)
    return text.translate(str.maketrans("’‘“”–—", "''\"\"--"))


def flat(text: str) -> str:
    return " ".join(plain(text).lower().split())


def quoted_in(quote: str, text: str) -> bool:
    """Whether the quote is in the text word for word. '...' may skip words."""
    parts = [flat(part).strip(" .,;:\"'") for part in re.split(r"\.\.\.|…", quote)]
    parts = [part for part in parts if part]
    whole = flat(text)
    return bool(parts) and all(_has_words(part, whole) for part in parts)


def _has_words(part: str, text: str) -> bool:
    """Whole words only: "Java" is not in "JavaScript", and "C" is not in "C++"."""
    before = r"(?<!\w)" if re.match(r"\w", part) else ""
    after = r"(?![\w#]|\+\+)" if re.search(r"\w$", part) else ""
    return re.search(before + re.escape(part) + after, text) is not None


def check_criteria(criteria: object, posting: str) -> list[dict]:
    if not isinstance(criteria, list) or not criteria:
        raise ReviewError("the criteria file must be a list of criteria")
    problems, seen = [], set()
    for i, c in enumerate(criteria, 1):
        name = str(c.get("id") or f"number {i}") if isinstance(c, dict) else f"number {i}"
        if not isinstance(c, dict) or not all(c.get(k) for k in ("id", "need", "kind", "quote", "terms")):
            problems.append(f"{name}: needs id, need, kind, quote and terms")
            continue
        if name in seen:
            problems.append(f"{name}: used twice")
        seen.add(name)
        if c["kind"] not in KINDS:
            problems.append(f"{name}: kind must be one of {', '.join(KINDS)}")
        if not isinstance(c["terms"], list):
            problems.append(f"{name}: terms must be a list")
        if not quoted_in(str(c["quote"]), posting):
            problems.append(f"{name}: its quote is not in the posting: \"{c['quote']}\"")
    if len(criteria) > MAX_CRITERIA:
        problems.append(f"{len(criteria)} criteria; keep the {MAX_CRITERIA} that decide it")
    if problems:
        raise ReviewError("\n".join(problems))
    return criteria


def verdicts_of(review: object) -> dict[str, dict]:
    rows = review.get("verdicts") if isinstance(review, dict) else None
    if not isinstance(rows, list):
        raise ReviewError("the review has no list of verdicts")
    return {str(v["id"]): v for v in rows if isinstance(v, dict) and v.get("id")}


def section_of(quote: str, cv: str) -> str:
    """The CV section a quote comes from, or "" when none holds it whole. Outside Skills wins: the stronger proof."""
    first = next((p for p in re.split(r"\.\.\.|…", quote) if p.strip()), quote)
    sections: list[tuple[str, list[str]]] = [("header", [])]
    for line in whole_lines(cv):
        if line.startswith("## "):
            sections.append((line[3:].strip().lower(), []))
        else:
            sections[-1][1].append(line)
    found = [name for name, lines in sections if quoted_in(first, "\n".join(lines))]
    return next((s for s in found if s != "header" and s not in SKILLS_HEADINGS), found[0] if found else "")


def master_lines(terms: list[str], master: str, cv: str) -> tuple[list[str], list[str]]:
    """Master CV bullets with any of the terms: those not on the CV, and those already behind a CV bullet."""
    bullets = [line.strip()[2:] for line in whole_lines(master) if is_bullet(line)]
    on_cv = [closest(line.strip()[2:], bullets) for line in whole_lines(cv) if is_bullet(line)]
    behind = {original for original, share in on_cv if share >= SAME_BULLET}
    hits = [(sum(term_in(t, b) for t in terms), b) for b in bullets]
    ranked = [b for n, b in sorted(hits, key=lambda h: -h[0]) if n]
    return [b for b in ranked if b not in behind][:MAX_LINES], [b for b in ranked if b in behind][:MAX_LINES]


def judge(criteria: list[dict], review: object, cv: str, master: str) -> list[Point]:
    verdicts = verdicts_of(review)
    problems = [f"{c['id']}: no verdict" for c in criteria if str(c["id"]) not in verdicts]
    problems += [f"{i}: '{v.get('verdict')}' is not one of {', '.join(VERDICTS)}"
                 for i, v in verdicts.items() if v.get("verdict") not in VERDICTS]
    if problems:
        raise ReviewError("\n".join(problems))
    points = []
    for c in criteria:
        v = verdicts[str(c["id"])]
        status, quote, why = v["verdict"], str(v.get("quote") or ""), str(v.get("why") or "")
        if status == "meets":
            if not quoted_in(quote, cv):
                status, why = "unclear", "the reviewer's quote is not on the CV, so this is not proven"
            elif not (section := section_of(quote, cv)):
                status, why = "unclear", "the reviewer's quote runs over two sections, so this is not proven"
            elif section in SKILLS_HEADINGS | {"header"}:
                status, why = "listed", "named, but no line shows it in use"
            else:
                status = "shown"
        terms = [str(t) for t in c["terms"]]
        point = Point(str(c["id"]), str(c["need"]), c["kind"], terms, status, quote, why)
        if status != "shown":
            point.unused, point.used = master_lines(terms, master, cv)
            if not point.unused and not point.used:
                point.skills = [t for t in terms if any(term_in(t, skill) for skill in skill_terms(master))]
        points.append(point)
    return points


def lost_since(points: list[Point], previous: object) -> list[Point]:
    """Points an earlier review found that this one does not."""
    before = verdicts_of(previous)
    return [p for p in points if before.get(p.id, {}).get("verdict") == "meets" and p.status in ("unclear", "missing")]


def line_with(quote: str, cv: str) -> str:
    return next((line for line in whole_lines(cv) if quoted_in(quote, line)), "")


def borderline(points: list[Point], previous: object, cv: str) -> list[Point]:
    """Points two reviewers judged differently from one line of the CV as it is now.

    The earlier CV is not known here, so whether that line was edited in between is for the reader to say.
    """
    before = verdicts_of(previous)
    found = []
    for p in points:
        old = before.get(p.id, {})
        line = line_with(p.quote, cv)
        changed = (old.get("verdict") == "meets") != (p.status in ("shown", "listed"))
        if line and changed and line == line_with(str(old.get("quote") or ""), cv):
            found.append(p)
    return found


def matched(terms: list[str], line: str) -> str:
    return ", ".join(t for t in terms if term_in(t, line))


def packet(criteria: list[dict], posting: str, cv: str) -> str:
    """The only file the reviewer reads."""
    asked = "\n".join(f"- {c['id']} ({c['kind']}): {c['need']}" for c in criteria)
    return (f"# Criteria\n\n{asked}\n\n# Job posting\n\n<posting>\n{posting.strip()}\n</posting>\n\n"
            f"# CV\n\n<cv>\n{plain(cv).strip()}\n</cv>\n")


def render(points: list[Point], review: dict, lost: list[Point], ui: Ui, split: Sequence[Point] = ()) -> str:
    out = []
    for kind, title in (("must", "Must-haves"), ("nice", "Nice to have")):
        rows = [p for p in points if p.kind == kind]
        if not rows:
            continue
        shown = sum(p.status == "shown" for p in rows)
        out.append(ui.heading(title, f"{shown} of {len(rows)} shown"))
        for p in rows:
            marker, label = LABELS[p.status]
            out.append(f"{ui.marker(marker)} {p.need} ({p.id}, {label})")
            if p.status == "shown":
                continue
            if p.why:
                out.append(f"    {p.why}")
            out += [f"    add?    (has: {matched(p.terms, line)}) {line}" for line in p.unused]
            out += [f"    reword? (has: {matched(p.terms, line)}) {line}" for line in p.used]
            if p.skills:
                out.append(f"    ask: the master CV has {', '.join(p.skills)} only as a skill; where was it used?")
            elif not p.unused and not p.used:
                out.append(f"    gap: no master CV line has {', '.join(p.terms)}")
        out.append("")
    skim = review.get("skim") if isinstance(review.get("skim"), dict) else {}
    remembered = skim.get("remember")
    for label, value in (("Reads as", skim.get("role")),
                         ("Remembered", "; ".join(map(str, remembered)) if isinstance(remembered, list) else remembered),
                         ("Main doubt", skim.get("doubt"))):
        if value:
            out.append(f"{label}: {value}")
    missed = review.get("missed")
    if isinstance(missed, list) and missed:
        out.append(f"In the posting but not in the criteria: {'; '.join(map(str, missed))}")
    out += [f"Lost since the last review: {p.need} ({p.id})" for p in lost]
    out += [f"Borderline unless you edited its line, two reviewers read it differently: {p.need} ({p.id})" for p in split]
    musts = [p for p in points if p.kind == "must" and p.status != "shown"]
    fixable = sum(bool(p.unused or p.used) for p in musts)
    out.append(f"Must-haves not shown: {len(musts)}. With a master CV line to read: {fixable}. "
               f"With none: {len(musts) - fixable}.")
    return "\n".join(out)


def clean(value: object) -> object:
    """The JSON value with control codes removed from every text in it."""
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return strip_control_chars(value) if isinstance(value, str) else value


def load(path: str) -> object:
    text = read_text(path)
    fenced = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.DOTALL)
    try:
        return clean(json.loads(fenced.group(1) if fenced else text))
    except ValueError as exc:
        raise ReviewError(f"{path} is not valid JSON: {exc}") from exc


def gaps(applications: Path) -> tuple[int, list[tuple[str, int, int, list[str]]]]:
    """How often each term was asked for and not shown: (term, applications, as a must-have, where)."""
    where: dict[str, list[str]] = {}
    names: dict[str, str] = {}
    musts: Counter[str] = Counter()
    reviewed = 0
    for folder in sorted(applications.glob("*/review")):
        reviews = sorted(folder.glob("review-*.json"))
        if not reviews or not (folder / "criteria.json").is_file():
            continue
        try:
            criteria, verdicts = load(str(folder / "criteria.json")), verdicts_of(load(str(reviews[-1])))
            open_points = [c for c in criteria if verdicts.get(str(c["id"]), {}).get("verdict") != "meets"]
            found = {str(t).lower(): (str(t), c["kind"]) for c in reversed(open_points) for t in c["terms"]}
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            print(f"warning: skipped {folder.parent.name}: {exc}", file=sys.stderr)
            continue
        reviewed += 1
        for key, (name, kind) in found.items():
            names.setdefault(key, name)
            where.setdefault(key, []).append(folder.parent.name)
            musts[key] += kind == "must"
    rows = [(names[k], len(v), musts[k], v) for k, v in where.items()]
    return reviewed, sorted(rows, key=lambda r: (-r[2], -r[1], r[0].lower()))


def render_gaps(reviewed: int, rows: list[tuple[str, int, int, list[str]]], ui: Ui, limit: int = 10) -> str:
    if not reviewed:
        return "No saved CV reviews yet."
    repeated = [r for r in rows if r[1] > 1]
    head = ui.heading(f"Asked for and not shown, over {reviewed} reviewed application(s)")
    if not repeated:
        return f"{head}\nNothing came up more than once."
    table = ui.table(["Term", "Jobs", "As a must", "Where"],
                     [[t, str(n), str(m), ", ".join(w)] for t, n, m, w in repeated[:limit]], overflow_last=True)
    return f"{head}\n{table}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    pack = sub.add_parser("packet", help="write the one file the reviewer reads")
    pack.add_argument("-o", "--out", required=True)
    chk = sub.add_parser("check", help="confirm the verdicts and look for fixes in the master CV")
    chk.add_argument("--review", required=True, help="the reviewer's JSON")
    chk.add_argument("--master", required=True, help="master CV in Markdown")
    chk.add_argument("--previous", help="an earlier review, to see what a change lost")
    for p in (pack, chk):
        p.add_argument("--cv", required=True, help="tailored CV in Markdown")
        p.add_argument("--posting", required=True, help="the posting's text")
        p.add_argument("--criteria", required=True, help="criteria JSON")
    gap = sub.add_parser("gaps", help="what past reviews found missing, most often first")
    gap.add_argument("applications", help="the tracker's applications folder")
    args = ap.parse_args(argv)
    utf8_output()
    ui = Ui()
    try:
        if args.command == "gaps":
            if not Path(args.applications).is_dir():
                raise ReviewError(f"no such folder: {args.applications}")
            print(render_gaps(*gaps(Path(args.applications)), ui))
            return 0
        cv, posting = read_text(args.cv), read_text(args.posting)
        criteria = check_criteria(load(args.criteria), posting)
        if args.command == "packet":
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(packet(criteria, posting, cv), encoding="utf-8")
            print(out)
            return 0
        review = load(args.review)
        points = judge(criteria, review, cv, read_text(args.master))
        previous = load(args.previous) if args.previous else None
        lost = lost_since(points, previous) if args.previous else []
        split = borderline(points, previous, cv) if args.previous else []
    except (OSError, ValueError) as exc:  # ReviewError is a ValueError
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(render(points, review, lost, ui, split))
    return 1 if any(p.kind == "must" and (p.unused or p.used) for p in points) else 0


if __name__ == "__main__":
    sys.exit(main())
