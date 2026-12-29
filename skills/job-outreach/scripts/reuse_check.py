"""Find sentences reused between a draft, the rest of its application and earlier applications.

Input: an application folder (<tracker>/applications/<company>-<role>/) or one draft file in it.

Texts compared, by file name (.md or .txt, directly in an application folder). The name, split at
"-", "_", "." and spaces, has one of: answers, cover, letter, email, dm, message, note, followup,
follow, referral, draft, intro. It has none of: posting, job, cv, resume, receipts, hiring, fix,
source, sources, recruiter, received, incoming. So postings, CVs, receipts, hiring pages and notes,
fix.txt and saved sources are skipped. Of two files that differ only in .md or .txt, the .md is read.
A draft file you name is checked whatever it is called.

Inside a text, headings, "Subject:" lines, links, email addresses, phone numbers, greetings,
sign-offs and signatures are skipped. In an intro file only the text under "## Script" is read.

A finding is a run of 6 or more words in a row, ignoring case and punctuation, inside one sentence.
Levels: twice within one application, or in another application to the same company, is an error.
In an application to another company it is a warning. Inside its own application, an intro script
and a "short version" answer (its heading or label says so) may repeat the others.
An intro script's fixed part is reused by design, so two applications' intro scripts are not compared.

Text that is meant to repeat (a saved hiring note, fix.txt) is named with --allow: the words of a run
that are also in an allowed file are cut out, and what is left counts only if it is still a finding.

Plain facts repeat legitimately, so a run is ignored when it has fewer than 3 telling words. Not
telling: common words (the, I, have, work), numbers, names (a capital letter anywhere but the start
of a sentence) and background words (years, experience, degree, university, based, remote, time,
zone). "3 years of professional experience" has none. Being in cv.md or answers.md exempts nothing.

Same company: a folder name starts with a company in targets.csv (the longest match wins), or with
the words before the first role word ("acme-data-engineer" is "acme"). If neither settles it, the
application counts as another company.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tracker import company_key
from ui import utf8_output
from writing_rules import Finding, has_errors, render_report

RUN = 6          # words in a row that count as reuse
TELLING = 3      # fewer telling words than this is a plain fact
PLACES = 3       # places named in one finding

PROSE_NAMES = {"answers", "cover", "letter", "email", "dm", "message", "note", "followup", "follow",
               "referral", "draft", "intro"}
SKIP_NAMES = {"posting", "job", "cv", "resume", "receipts", "hiring", "fix", "source", "sources",
              "recruiter", "received", "incoming"}

_STOP_WORDS = """
a about after all also am an and any are as at be been before being but by can could did do does doing for
from had has have having he her here his how i if im in into is it its ive just me more most my no not of
on one only or other our out over she so some such than that the their them then there these they this those
through to too two three four five six seven eight nine ten under up us very was we were what when where
which while who why will with work worked working works would you your
"""
STOP_WORDS = frozenset(_STOP_WORDS.split())
_FACT_WORDS = """
bachelor bachelors based bsc college degree experience gmt hold holds live lives living master masters month months
msc period notice professional remote remotely studied time timezone university utc week weeks year years zone
"""
FACT_WORDS = frozenset(_FACT_WORDS.split())
_ROLE_WORDS = """
ai analyst android application applications architect associate back backend cloud consultant data
designer developer devops engineer engineering founding front frontend full fullstack graduate head intern
ios java javascript junior lead machine manager mid ml mobile platform principal product python qa remote
ruby rust scientist senior site software solutions sr staff support systems tech technical typescript web
"""
ROLE_WORDS = frozenset(_ROLE_WORDS.split())

WORD = re.compile(r"[^\W_]+(?:['’.,-][^\W_]+)*")
HEADING = re.compile(r"^\s{0,3}#{1,6}(?:\s+(.*))?$")
LIST_ITEM = re.compile(r"^\s*(?:[-*•‣▪]|\d+[.)])\s+")
SENTENCE_END = re.compile(r"(?<=[.!?])[\"'”’)\]*_]*\s+")
MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
LINKS_AND_CONTACTS = re.compile(
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"                        # email address
    r"|(?:https?://|www\.)\S+"                             # link
    r"|\b[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|io|dev|ai|app|co|me)\b(?:/\S*)?"  # bare domain
    r"|\+?\(?\d(?:[\s().-]?\d){7,}")                       # phone number
GREETING = re.compile(r"^\s*(?:hi|hello|hey|dear|good (?:morning|afternoon|evening))\b[^,:!.?]{0,60}(?:[,:!]|$)",
                      re.IGNORECASE)
SIGN_OFF = re.compile(r"^\s*(?:(?:best|kind|warm)(?: regards| wishes)?|regards|sincerely|cheers|thanks|thank you"
                      r"|many thanks|all the best)\s*[,.!]?\s*$", re.IGNORECASE)
THANKS_LINE = re.compile(r"^\s*(?:thanks|thank you)(?: (?:so much|very much))? for (?:reading|your)\b[^.!?]*[.!]?\s*$",
                         re.IGNORECASE)
SHORT_HEADING = re.compile(r"\bshort(?:er|ened)? version\b|(?:^|[(\[,:—–-])\s*short(?:er)?\s*[)\]]?\s*[:.]?\s*$",
                           re.IGNORECASE)
SHORT_LABEL = re.compile(r"^\s*[*_(\[]*(?:short(?:er|ened)? version|shorter|short)[*_)\]]*\s*:[*_]*", re.IGNORECASE)


@dataclass(frozen=True)
class Sentence:
    place: str                 # "<application folder>/<file>"
    own: bool                  # in the application being checked
    intro: bool                # part of an intro script
    repeats: bool              # intro script or short version
    same_company: bool
    text: str
    words: tuple[str, ...]     # normalized, for matching
    spans: tuple[tuple[int, int], ...]


def name_parts(name: str) -> list[str]:
    return [part for part in re.split(r"[-_. ]+", name.casefold()) if part]


def is_prose(path: Path) -> bool:
    parts = set(name_parts(path.stem))
    return path.suffix.lower() in (".md", ".txt") and bool(parts & PROSE_NAMES) and not parts & SKIP_NAMES


def prose_files(folder: Path) -> list[Path]:
    chosen: dict[str, Path] = {}
    for path in sorted(folder.iterdir()):
        if path.is_file() and is_prose(path):
            key = path.stem.casefold()
            if key not in chosen or path.suffix.lower() == ".md":
                chosen[key] = path
    return sorted(chosen.values())


def _without_signature(lines: list[str]) -> list[str]:
    """Drop greetings and sign-off lines, and the short name and contact lines under a sign-off."""
    out: list[str] = []
    for i, line in enumerate(lines):
        rest = [later for later in lines[i + 1:] if later.strip()]
        if SIGN_OFF.match(line) and len(rest) <= 4 and all(len(later.split()) <= 8 for later in rest):
            break
        if SIGN_OFF.match(line) or THANKS_LINE.match(line):
            out.append("")
        else:
            out.append(GREETING.sub("", line))
    return out


def paragraphs(text: str, intro: bool) -> list[tuple[str, bool]]:
    """(paragraph, is a short version) for the written prose in a text."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in text.splitlines():
        heading = HEADING.match(line)
        if heading:
            sections.append(((heading.group(1) or "").strip(), []))
        else:
            sections[-1][1].append(line)

    out: list[tuple[str, bool]] = []
    for title, lines in sections:
        if intro and title.casefold() != "script":
            continue
        short = bool(SHORT_HEADING.search(title.strip("*_ ")))
        current: list[str] = []
        for line in [*_without_signature(lines), ""]:
            label = SHORT_LABEL.match(line)
            starts = bool(label or LIST_ITEM.match(line))
            if current and (starts or not line.strip()):
                out.append((" ".join(current), short))
                current = []
            if label:
                short, line = True, line[label.end():]
            line = LIST_ITEM.sub("", line)
            if line.strip() and not re.match(r"\s*\**subject\s*:", line, re.IGNORECASE):
                current.append(line.strip())
    return out


def sentences(path: Path, place: str, own: bool, same_company: bool) -> list[Sentence]:
    text = path.read_text(encoding="utf-8-sig")
    intro = "intro" in name_parts(path.stem)
    out = []
    for paragraph, short in paragraphs(text, intro):
        paragraph = LINKS_AND_CONTACTS.sub(" ", MARKDOWN_LINK.sub(r"\1", paragraph))
        for sentence in SENTENCE_END.split(paragraph):
            found = list(WORD.finditer(sentence))
            if found:
                out.append(Sentence(place, own, intro, intro or short, same_company, sentence,
                                    tuple(re.sub(r"['’.,-]", "", m.group(0).casefold()) for m in found),
                                    tuple(m.span() for m in found)))
    return out


def is_plain_fact(sentence: Sentence, start: int, end: int) -> bool:
    telling = 0
    for i in range(start, end):
        word, first = sentence.words[i], sentence.text[sentence.spans[i][0]]
        name = i > 0 and first.isupper()
        if not (name or word in STOP_WORDS or word in FACT_WORDS or word.isdigit()):
            telling += 1
    return telling < TELLING


def target_companies(tracker: Path) -> set[str]:
    try:
        with (tracker / "targets.csv").open(encoding="utf-8-sig", newline="") as f:
            return {company_key(row.get("Company") or "") for row in csv.DictReader(f)} - {""}
    except (OSError, UnicodeError, csv.Error):
        return set()


def folder_company(folder: str, targets: set[str]) -> str | None:
    """The company key in a folder name <company>-<role>, or None when it can't be told."""
    parts = name_parts(folder)
    matches = [key for i in range(1, len(parts) + 1) if (key := company_key("".join(parts[:i]))) in targets]
    if matches:
        return matches[-1]
    role = next((i for i, part in enumerate(parts) if part in ROLE_WORDS), 0)
    return company_key("".join(parts[:role])) or None


def application_folder(path: Path) -> Path | None:
    """The folder under applications/ that the path is, or is in."""
    for folder in (path, *path.parents):
        if folder.parent.name.casefold() == "applications" and folder.is_dir():
            return folder
    return None


def collect(source: Path, tracker: Path | None, company: str | None) -> tuple[list[Sentence], list[Sentence], dict]:
    """The draft's sentences, every other sentence to compare with, and counts. Raises ValueError on empty input."""
    source = source.resolve(strict=True)
    app = application_folder(source)
    if app is None and source.is_dir():
        app = source
    if tracker is None and app is not None and app.parent.name.casefold() == "applications":
        tracker = app.parent.parent
    targets = target_companies(tracker) if tracker else set()
    wanted = company_key(company) if company else (folder_company(app.name, targets) if app else None)

    drafts = prose_files(source) if source.is_dir() else [source]
    if not any(path.read_text(encoding="utf-8-sig").strip() for path in drafts):
        raise ValueError("no written text to check")
    stems = {path.stem.casefold() for path in drafts}  # a .txt copy of a .md draft is the same text
    own_files = [path for path in prose_files(app) if path.stem.casefold() not in stems] if app else []
    own_files += drafts
    app_name = app.name if app else source.parent.name

    own: list[Sentence] = []
    for path in own_files:
        own += sentences(path, f"{app_name}/{path.name}", True, True)
    places = {f"{app_name}/{path.name}" for path in drafts}

    others: list[Sentence] = []
    compared = 0
    applications = tracker.resolve() / "applications" if tracker else None
    for folder in sorted(applications.iterdir()) if applications and applications.is_dir() else []:
        if not folder.is_dir() or (app and folder.samefile(app)):
            continue
        same = wanted is not None and folder_company(folder.name, targets) == wanted
        found: list[Sentence] = []
        for path in prose_files(folder):
            try:
                found += sentences(path, f"{folder.name}/{path.name}", False, same)
            except (OSError, UnicodeError) as exc:
                print(f"warning: skipped {folder.name}/{path.name}: {exc}", file=sys.stderr)
        compared += bool(found)
        others += found

    stats = {"texts": len(drafts), "other_applications": compared}
    return [s for s in own if s.place in places], own + others, stats


def shared_runs(a: tuple[str, ...], b: tuple[str, ...], starts: dict[tuple[str, ...], list[int]]):
    """Maximal shared runs of RUN or more words, as (start in a, end in a)."""
    for i in range(len(a) - RUN + 1):
        for j in starts.get(a[i:i + RUN], []):
            if i and j and a[i - 1] == b[j - 1]:
                continue  # inside a run that started earlier
            n = RUN
            while i + n < len(a) and j + n < len(b) and a[i + n] == b[j + n]:
                n += 1
            yield i, i + n


def allowed_words(draft: Sentence, allowed: list[Sentence]) -> set[int]:
    """Positions of the draft's words that are in a run shared with an allowed text."""
    out: set[int] = set()
    for other in allowed:
        starts: dict[tuple[str, ...], list[int]] = {}
        for j in range(len(other.words) - RUN + 1):
            starts.setdefault(other.words[j:j + RUN], []).append(j)
        for start, end in shared_runs(draft.words, other.words, starts):
            out.update(range(start, end))
    return out


def outside(start: int, end: int, cut: set[int]):
    """The parts of a run that are not cut out and are still RUN words or more."""
    first = start
    for i in range(start, end + 1):
        if i == end or i in cut:
            if i - first >= RUN:
                yield first, i
            first = i + 1


def find_reuse(drafts: list[Sentence], everything: list[Sentence],
               allowed: list[Sentence] | None = None) -> list[Finding]:
    index: dict[tuple[str, ...], dict[int, list[int]]] = {}
    for k, other in enumerate(everything):
        for j in range(len(other.words) - RUN + 1):
            index.setdefault(other.words[j:j + RUN], {}).setdefault(k, []).append(j)
    position = {id(s): k for k, s in enumerate(everything)}
    draft_ids = {id(s) for s in drafts}

    found: dict[tuple[str, ...], dict] = {}  # by the phrase's words, so one phrase is one finding
    for draft in drafts:
        k = position[id(draft)]
        candidates: dict[int, dict[tuple[str, ...], list[int]]] = {}
        for i in range(len(draft.words) - RUN + 1):
            gram = draft.words[i:i + RUN]
            for other, starts in index.get(gram, {}).items():
                candidates.setdefault(other, {})[gram] = starts
        cut = allowed_words(draft, allowed or [])
        runs = []
        for n, starts in candidates.items():
            other = everything[n]
            if n == k:
                continue
            # Within the application: intro and short versions may repeat; a pair is reported once, on the later one.
            if other.own and (draft.repeats or other.repeats or (id(other) in draft_ids and n > k)):
                continue
            if draft.intro and other.intro and not other.own:
                continue
            error = other.own or other.same_company
            runs += [(start, end, error, other.place)
                     for run in shared_runs(draft.words, other.words, starts)
                     for start, end in outside(*run, cut)
                     if not is_plain_fact(draft, start, end)]

        clusters: list[list] = []  # [start, end, error, places]; overlapping runs become one
        for start, end, error, place in sorted(runs):
            if clusters and start < clusters[-1][1]:
                cluster = clusters[-1]
                cluster[1] = max(cluster[1], end)
                cluster[2] = cluster[2] or error
                cluster[3].append((not error, place))
            else:
                clusters.append([start, end, error, [(not error, place)]])

        for start, end, error, where in clusters:
            phrase = draft.text[draft.spans[start][0]:draft.spans[end - 1][1]]
            entry = found.setdefault(draft.words[start:end],
                                     {"phrase": phrase, "draft": draft.place, "error": False, "places": set()})
            entry["error"] = entry["error"] or error
            entry["places"].update(where)

    findings = []
    for entry in found.values():
        ordered = list(dict.fromkeys(place for _, place in sorted(entry["places"])))  # errors' places first
        listed = ", ".join(ordered[:PLACES])
        if len(ordered) > PLACES:
            listed += f", and {len(ordered) - PLACES} more"
        findings.append(Finding("error" if entry["error"] else "warning", "reused-phrase",
                                f'{entry["draft"]}: "{entry["phrase"]}" is also in {listed}'))
    return findings


def render(findings: list[Finding], stats: dict, fmt: str) -> str:
    if fmt == "json":
        return json.dumps({"stats": stats, "findings": [asdict(f) for f in findings]}, indent=2)
    head = f"Reuse check: {stats['texts']} text(s), compared with {stats['other_applications']} other application(s)"
    return render_report([head], findings)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Find sentences reused from other answers and earlier applications.")
    ap.add_argument("path", help="an application folder, or one draft file")
    ap.add_argument("--tracker", help="tracker folder, for a draft that lives outside applications/")
    ap.add_argument("--company", help="the draft's company, for a draft that lives outside applications/")
    ap.add_argument("--allow", action="append", default=[], metavar="FILE",
                    help="text that may repeat, such as a saved hiring note or fix.txt (repeatable)")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    try:
        drafts, everything, stats = collect(Path(args.path), Path(args.tracker) if args.tracker else None,
                                            args.company)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    allowed: list[Sentence] = []
    for name in args.allow:
        try:
            allowed += sentences(Path(name), name, False, False)
        except (OSError, UnicodeError) as exc:
            print(f"error: cannot read the --allow file {name}: {exc}", file=sys.stderr)
            return 2
    findings = find_reuse(drafts, everything, allowed)
    print(render(findings, stats, args.format))
    return 1 if has_errors(findings) else 0


if __name__ == "__main__":
    sys.exit(main())
