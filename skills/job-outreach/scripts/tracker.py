"""Read the tracker's Targets, Actions and Hiring facts tables, and match postings against the targets.

Run it to move the last log row's "Next" text, from a tracker without an Actions table, into actions.csv:

    python scripts/tracker.py --tracker <folder>           # show the proposed rows, write nothing
    python scripts/tracker.py --tracker <folder> --move    # write them, only after the user's yes

Or to save one hiring fact to hiring_facts.csv, also only after the user's yes:

    python scripts/tracker.py --tracker <folder> --add-fact --company Acme --country Kenya --hires no \
        --source "email from their recruiter at Acme" --date 2026-12-20 [--pays "contractor invoice"]
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from ui import clean_record, utf8_output

Tracked = tuple[set[str], set[tuple[str, str]]]  # links, and (company, role) pairs


def normalize(text: str) -> str:
    return " ".join((text or "").lower().split())


def company_key(name: str) -> str:
    """A company's name for matching: case, spaces and separators are ignored, so "acme-inc" is "Acme Inc".

    Every word still counts: "Acme" is not "Acme Robotics".
    """
    return re.sub(r"[\s\-_.,'\u2019]+", "", (name or "").casefold())


ID_PARAMS = ("id", "gh_jid")  # query params that identify a posting (HN items, embedded Greenhouse jobs)


def normalize_url(url: str) -> str:
    """Compare URLs by host and path, keeping only query params that identify a posting."""
    parts = urlsplit((url or "").strip().lower())
    keep = [f"{k}={v}" for k, v in parse_qsl(parts.query) if k in ID_PARAMS]
    base = f"{parts.netloc.removeprefix('www.')}{parts.path}".rstrip("/")
    return f"{base}?{'&'.join(keep)}" if keep else base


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
    try:
        return date.fromisoformat(text[:10])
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
    """The facts about one company and country, newest first. Names are compared by company_key."""
    wanted = (company_key(company), normalize(country))
    found = [fact for fact in facts if (company_key(fact["Company"]), normalize(fact["Country"])) == wanted]
    return sorted(found, key=lambda fact: fact["Date"], reverse=True)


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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Move the last log row\'s "Next" text into the Actions table, '
                                             "or save one hiring fact.")
    ap.add_argument("--tracker", required=True, help="the local tracker folder")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--move", action="store_true", help="write the rows (only after the user agrees)")
    mode.add_argument("--add-fact", action="store_true", help="save one hiring fact (only after the user agrees)")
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
