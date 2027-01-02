"""Read the tracker's Targets, Actions and Hiring facts tables, and match postings against the targets.

Run it to move the last log row's "Next" text, from a tracker without an Actions table, into actions.csv:

    python scripts/tracker.py --tracker <folder>           # show the proposed rows, write nothing
    python scripts/tracker.py --tracker <folder> --move    # write them, only after the user's yes

Or to save one hiring fact to hiring_facts.csv, also only after the user's yes:

    python scripts/tracker.py --tracker <folder> --add-fact --company Acme --country Kenya --hires no \
        --source "email from their recruiter at Acme" --date 2026-12-20 [--pays "contractor invoice"]

Or to write the facts others can use to a new file, to propose by hand (CONTRIBUTING.md); nothing is sent:

    python scripts/tracker.py --tracker <folder> --export-facts <out.csv>
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from ui import clean_record, utf8_output

Tracked = tuple[set[str], set[tuple[str, str]]]  # links, and (company, role) pairs


def normalize(text: str) -> str:
    return " ".join((text or "").lower().split())


def company_key(name: str) -> str:
    """A company's name for matching: case, spaces and separators are ignored, so "acme-inc" is "Acme Inc".

    Every word still counts: "Acme" is not "Acme Robotics".
    """
    return re.sub(r"[\s\-_.,'\u2019]+", "", (name or "").casefold())


ID_PARAMS = ("id", "gh_jid", "token", "jk", "currentjobid", "jobid", "job_id", "job")  # query params that identify a posting (HN items, embedded Greenhouse jobs)


def normalize_url(url: str) -> str:
    """Compare URLs by host and path, keeping only query params that identify a posting."""
    text = (url or "").strip().lower()
    try:
        parts = urlsplit(text)
    except ValueError:  # such as a "https://[company].com" left from a template
        return text
    keep = [f"{k}={v}" for k, v in parse_qsl(parts.query) if k in ID_PARAMS]
    base = f"{parts.netloc.removeprefix('www.')}{parts.path}".rstrip("/")
    return f"{base}?{'&'.join(keep)}" if keep else base


def _names(company: str) -> tuple[set[str], set[str]]:
    """The names in one cell, and what is in its brackets: "Ferncroft (ferncroft.example)" is also "Ferncroft"."""
    def keys(parts: list[str]) -> set[str]:
        return {key for part in parts if (key := company_key(part))}
    return keys([company, re.sub(r"\([^)]*\)", " ", company)]), keys(re.findall(r"\(([^)]*)\)", company))


def _same_company(a: str, b: str) -> bool:
    """Brackets can hold another name, but sharing only them, as in "(Remote)" or "(YC S24)", is no match."""
    (names_a, extra_a), (names_b, extra_b) = _names(a), _names(b)
    return bool(names_a & names_b or names_a & extra_b or extra_a & names_b)


# A long number, or a code such as a UUID. A title like "web3-engineer" can be the same at two companies.
JOB_ID = re.compile(r"\d{5}|^(?=.*\d)[0-9a-f-]{8,}$")


def _posting_id(url: str) -> tuple[str, str]:
    """(host, job ID) when a link ends in one: boards serve the same job with and without the company's name."""
    host, _, path = normalize_url(url).partition("/")
    last = path.removesuffix("/apply").removesuffix("/application").rpartition("/")[2]
    return (host, last) if JOB_ID.search(last) and "?" not in last else ("", "")


def known_rows(rows: list[dict[str, str]], company: str, link: str = "") -> list[dict[str, str]]:
    """The targets already saved for this company or this posting, leaving out logged scam messages."""
    url, job = normalize_url(link), _posting_id(link)
    return [row for row in rows if not _logged_scam(row) and (
            _same_company(company, row["Company"])
            or (url and url == normalize_url(row.get("Link", "")))
            or (job[1] and job == _posting_id(row.get("Link", ""))))]


def _logged_scam(row: dict[str, str]) -> bool:
    """A row the recruiter check closed for a warning sign: it says nothing about a real posting there."""
    return (normalize(row.get("Status", "")) == "closed" and not (row.get("Sent") or "").strip()
            and normalize(row.get("Reply / notes", "")).startswith("! warning sign"))


def read_tracked(path: str) -> Tracked:
    """Links and (company, role) pairs already in the Targets table, leaving out logged scam messages."""
    links: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if _logged_scam(row):
                continue
            if row.get("Link"):
                links.add(normalize_url(row["Link"]))
            if row.get("Company") and row.get("Role"):
                pairs.add((normalize(row["Company"]), normalize(row["Role"])))
    return links, pairs


# How a Contact cell says the person is reached, first match wins.
CHANNELS = (
    ("form only", re.compile(r"\bform[ -]only\b", re.IGNORECASE)),
    ("founder email", re.compile(r"\bfounder email\b", re.IGNORECASE)),  # as workflows/founder-email.md writes it
    ("warm intro", re.compile(r"\bwarm\b|\bintro\b|\breferr", re.IGNORECASE)),
    ("email", re.compile(r"@\w|\be-?mail\b", re.IGNORECASE)),
    ("LinkedIn", re.compile(r"\blinkedin\b|\bDM\b|\bconnection note\b", re.IGNORECASE)),
)


def contact_channel(contact: str) -> str:
    """The channel a Contact cell describes, "other" if it names none, or "" if it is empty."""
    if not contact.strip():
        return ""
    return next((name for name, pattern in CHANNELS if pattern.search(contact)), "other")


def read_rows(path: str) -> list[dict[str, str]]:
    """Every Targets row with a company, as trimmed text without control codes."""
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = {"Company", "Role", "Status"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: not a Targets table (no {', '.join(sorted(missing))} column)")
        rows = [{k: (v or "").strip() for k, v in clean_record(row).items() if isinstance(k, str)} for row in reader]
    return [row for row in rows if row["Company"]]


# Statuses of an application that was sent and is not closed.
APPLIED = ("sent", "followed up", "replied", "interview")

# Why a target was closed, as written in its "Close reason" cell, and how the brief says it.
CLOSE_REASONS = {
    "experience": "more experience or seniority asked than you have",
    "role-filled": "the role was filled or taken down",
    "timing": "they were not hiring then",
    "location": "your location or work permission",
    "no-reply": "no reply",
    "user-declined": "you said no",
    "other": "another reason",
}
REOPENABLE = ("experience", "role-filled", "timing")  # reasons that can go away: a new job is worth a look
FINAL = ("location", "user-declined")  # never suggest the company again


def close_reason(row: dict[str, str]) -> str:
    """The row's close reason, or "" (unknown) for an older tracker, an empty cell or any other word."""
    value = normalize(row.get("Close reason", ""))
    return value if value in CLOSE_REASONS else ""


def parse_day(text: str) -> date | None:
    m = re.match(r"\s*(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?!\d)", text or "")
    try:
        return date(*map(int, m.groups())) if m else None
    except ValueError:
        return None


ACTION_COLUMNS = ["What", "Target", "Due", "Waiting for", "Done"]


def _read_table(path: str | Path) -> tuple[list[str], list[dict[str, str]]]:
    """The header and rows of a tracker table, or nothing for a table that does not exist."""
    if not Path(path).exists():
        return [], []
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = [{k: (v or "").strip() for k, v in clean_record(row).items() if isinstance(k, str)} for row in reader]
        return list(reader.fieldnames or []), rows


def _read_action_rows(path: str | Path) -> tuple[list[str], list[dict[str, str]]]:
    fields, rows = _read_table(path)
    if fields and "What" not in fields:
        raise ValueError(f"{path}: not an Actions table (no What column)")
    return fields, [row for row in rows if row["What"]]


def read_actions(path: str | Path, done: bool = False) -> list[dict[str, str]]:
    """Open to-dos (Done is empty), or with `done` the finished ones. A tracker without an Actions table has none."""
    return [row for row in _read_action_rows(path)[1] if bool(row.get("Done")) is done]


FACT_REQUIRED = ["Company", "Country", "Hires", "Source", "Date"]
FACT_COLUMNS = ["Company", "Country", "Hires", "Pays how", "Source", "Date"]
SHARED_COLUMNS = [*FACT_COLUMNS, "Proof"]
SHARED_FACTS = Path(__file__).resolve().parent.parent / "data" / "shared_hiring_facts.csv"
# Words that show an answer came to someone privately, and hosts only their owner can open.
PRIVATE_WORDS = re.compile(r"(?<![a-z])(recruiters?|e-?mail(s|ed|ing)?|messag(e|es|ed|ing)|call(s|ed|ing)?|"
                           r"dms?|inbox|chat)(?![a-z])")
PRIVATE_HOSTS = ("mail.google.com", "docs.google.com", "drive.google.com", "outlook.live.com", "outlook.office.com",
                 "slack.com", "discord.com", "teams.microsoft.com", "t.me", "wa.me", "web.whatsapp.com")


def _fact_problems(row: dict[str, str]) -> list[str]:
    day = row["Date"]
    problems = [f"no {column}" for column in FACT_REQUIRED if not row[column]]
    if row["Hires"] and row["Hires"].lower() not in ("yes", "no"):
        problems.append("Hires is not yes or no")
    if day and not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) and parse_day(day)):
        problems.append("Date is not YYYY-MM-DD")
    return problems


def _read_fact_rows(path: str | Path) -> tuple[list[str], list[dict[str, str]]]:
    fields, rows = _read_table(path)
    missing = [column for column in FACT_REQUIRED if fields and column not in fields]
    if missing:
        raise ValueError(f"{path}: not a Hiring facts table (no {', '.join(missing)} column)")
    return fields, rows


def read_hiring_facts(path: str | Path) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Answers on who a company hires, as (facts, skipped). A tracker without the table has none.

    A fact has a company, a country, Hires as "yes" or "no", a source and a YYYY-MM-DD date.
    Any other row is returned in skipped, as written, with the reason under "Problem".
    """
    facts, skipped = [], []
    for row in _read_fact_rows(path)[1]:
        if not any(row.values()):
            continue
        problems = _fact_problems(row)
        if problems:
            skipped.append({**row, "Problem": ", ".join(problems)})
        else:
            facts.append({**row, "Hires": row["Hires"].lower()})
    return facts, skipped


def company_facts(facts: list[dict[str, str]], company: str, country: str) -> list[dict[str, str]]:
    """The facts about one company and country: your own newest first, then shared ones, newest first.

    Names are compared by company_key.
    """
    wanted = (company_key(company), normalize(country))
    found = [fact for fact in facts if (company_key(fact["Company"]), normalize(fact["Country"])) == wanted]
    return sorted(found, key=lambda fact: (not fact.get("Shared"), fact["Date"]), reverse=True)


def is_public_url(text: str) -> bool:
    """Whether the whole text is one web link that anyone could open, judged from the link alone."""
    if not re.fullmatch(r"https?://\S+", text or "", re.IGNORECASE):
        return False
    try:
        parts = urlsplit(text)
        host = (parts.hostname or "").rstrip(".")
    except ValueError:
        return False
    if parts.username is not None or not re.search(r"\.[a-z]{2,}$", host) or host.endswith((".local", ".internal")):
        return False
    return not any(host == private or host.endswith(f".{private}") for private in PRIVATE_HOSTS)


def _unshareable(row: dict[str, str]) -> str:
    """Why a fact must not be shared, or "". It errs on the side of keeping a fact to yourself."""
    problems = _fact_problems(row)
    if problems:
        return ", ".join(problems)
    if not is_public_url(row["Source"]) or (row.get("Proof") and not is_public_url(row["Proof"])):
        return "the proof is not just a public web link"
    text = unquote(" ".join(value for value in row.values() if value)).lower()
    if "@" in text:
        return 'it has an "@", as in an email address or a handle'
    if found := PRIVATE_WORDS.search(text):
        return f'it says "{found.group()}", which suggests a private message or a person'
    if "linkedin.com/in/" in text:
        return "it links to a person's profile"
    return ""


def read_shared_facts(path: str | Path = SHARED_FACTS) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """The shared list as (facts, skipped), each fact marked "Shared" with its "Proof" link.

    It is other people's text, so a row an export would not write is skipped, with the reason under "Problem".
    """
    facts, skipped = read_hiring_facts(path)
    shared = []
    for fact in facts:
        problem = _unshareable(fact)
        if problem:
            skipped.append({**fact, "Problem": problem})
        else:
            shared.append({**fact, "Proof": fact.get("Proof") or fact["Source"], "Shared": "yes"})
    return shared, skipped


def export_facts(table: str | Path, out: str | Path) -> tuple[list[dict[str, str]], list[tuple[dict[str, str], str]]]:
    """Write the facts that can be shared to a new file, in the shared list's columns.

    Returns the rows written and the (row, reason) pairs left out. With nothing to write, no file is made.
    An existing file is never overwritten: FileExistsError.
    """
    if Path(out).exists():
        raise FileExistsError(f"{out} already exists; name a new file")
    kept, dropped = [], []
    for row in _read_fact_rows(table)[1]:
        if not any(row.values()):
            continue
        reason = _unshareable(row)
        if reason:
            dropped.append((row, reason))
        else:
            kept.append({**{column: row.get(column, "") for column in FACT_COLUMNS},
                         "Hires": row["Hires"].lower(), "Proof": row["Source"]})
    if kept:
        with Path(out).open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, SHARED_COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(kept)
    return kept, dropped


def split_next(text: str) -> list[str]:
    """Cut a log row's "Next" text at line breaks, semicolons and sentence ends. The words stay as written."""
    parts = re.split(r"[\n;]+|(?<=[.!?])(?<!e\.g\.)(?<!i\.e\.)(?<!vs\.)\s+(?=[A-Z])", text)
    cleaned = (re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s+", "", part).strip().rstrip(".") for part in parts)
    return [part for part in cleaned if part]


def propose_actions(folder: str | Path) -> list[dict[str, str]]:
    """Actions rows for the last log row's "Next" text that are not in the table yet. Writes nothing.

    Target and Due are filled only when the piece names exactly one tracked company or one date.
    """
    folder = Path(folder)
    if not (folder / "log.csv").exists():
        raise ValueError(f"{folder / 'log.csv'}: no such file")
    log = [row for row in _read_table(folder / "log.csv")[1] if any(row.values())]
    companies = {row.get("Company", "") for row in _read_table(folder / "targets.csv")[1]} - {""}
    known = {normalize(row["What"]) for row in _read_action_rows(folder / "actions.csv")[1]}
    proposed = []
    for what in split_next(log[-1].get("Next", "") if log else ""):
        if normalize(what) in known:
            continue
        known.add(normalize(what))
        named = [c for c in companies if re.search(rf"(?<!\w){re.escape(c)}(?!\w)", what, re.IGNORECASE)]
        days = {d for d in re.findall(r"\b\d{4}-\d{2}-\d{2}\b", what) if parse_day(d)}
        proposed.append({"What": what, "Target": named[0] if len(named) == 1 else "",
                         "Due": days.pop() if len(days) == 1 else "", "Waiting for": "", "Done": ""})
    return proposed


def add_actions(path: str | Path, rows: list[dict[str, str]]) -> None:
    """Append rows to the Actions table, creating it if needed. Existing rows stay as they are."""
    path = Path(path)
    _append(path, _read_action_rows(path)[0], ACTION_COLUMNS, rows)


def add_hiring_fact(path: str | Path, row: dict[str, str]) -> None:
    """Append one answer to the Hiring facts table, creating it if needed. Existing rows stay as they are.

    ValueError, with nothing written, for a row read_hiring_facts would skip.
    """
    path = Path(path)
    row = {column: (row.get(column) or "").strip() for column in FACT_COLUMNS}
    row["Hires"] = row["Hires"].lower()
    problems = _fact_problems(row)
    if problems:
        raise ValueError(f"not saved: {', '.join(problems)}")
    fields = _read_fact_rows(path)[0]
    if fields and row["Pays how"] and "Pays how" not in fields:
        raise ValueError(f"{path}: not saved, it has no Pays how column")
    _append(path, fields, FACT_COLUMNS, [row])


def _append(path: Path, fields: list[str], columns: list[str], rows: list[dict[str, str]]) -> None:
    """Append rows under the table's own header (fields), or write the header first when it has none."""
    text = path.read_bytes().decode("utf-8-sig") if path.exists() else ""
    newline = "\r\n" if "\r\n" in text else "\n"
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fields or columns, lineterminator=newline, extrasaction="ignore")
        if not fields:
            writer.writeheader()
        elif not text.endswith("\n"):
            f.write(newline)
        writer.writerows(rows)


def _export(table: Path, out: Path) -> int:
    try:
        kept, dropped = export_facts(table, out)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for row, reason in dropped:
        print(f"dropped: {row['Company'] or '(no company)'}, {row['Country'] or '(no country)'}: {reason}")
    if not kept:
        print("No fact can be shared, so no file was written. A shared fact needs a date and a public link as Source.")
        return 0
    print(f"Wrote {len(kept)} fact(s) to {out.resolve()}. Nothing was sent.")
    print("Read every row: it must be about the company only, and its link must show the answer to anyone.")
    print('To propose them, follow "Proposing shared hiring facts" in CONTRIBUTING.md: add the rows to '
          "skills/job-outreach/data/shared_hiring_facts.csv in your fork and open a pull request.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Move the last log row\'s "Next" text into the Actions table, '
                                             "save one hiring fact, or export facts to share.")
    ap.add_argument("--tracker", required=True, help="the local tracker folder")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--move", action="store_true", help="write the rows (only after the user agrees)")
    mode.add_argument("--add-fact", action="store_true", help="save one hiring fact (only after the user agrees)")
    mode.add_argument("--export-facts", metavar="OUT.CSV",
                      help="write the hiring facts others can use to a new file; nothing is sent")
    for column in FACT_COLUMNS:
        ap.add_argument(f"--{column.split()[0].lower()}", default="", help=f"with --add-fact: {column}")
    args = ap.parse_args(argv)
    utf8_output()
    if args.add_fact:
        facts = Path(args.tracker) / "hiring_facts.csv"
        try:
            add_hiring_fact(facts, {column: getattr(args, column.split()[0].lower()) for column in FACT_COLUMNS})
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(f"Saved 1 hiring fact to {facts.resolve()}.")
        return 0
    if args.export_facts:
        return _export(Path(args.tracker) / "hiring_facts.csv", Path(args.export_facts))
    table = Path(args.tracker) / "actions.csv"
    try:
        rows = propose_actions(args.tracker)
        if args.move:
            add_actions(table, rows)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for row in rows:
        print(f"- {row['What']} | target: {row['Target'] or '-'} | due: {row['Due'] or '-'}")
    if args.move:
        print(f"Added {len(rows)} row(s) to {table}.")
    else:
        print(f"{len(rows)} row(s) proposed. Nothing written; after the user agrees, run again with --move.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
