"""Sweep a long list of job boards in parts, and keep the companies with a job open to the candidate.

Meant for the list registry.py saves. Every finished board is written to a journal as soon as it is
read, so a sweep that is stopped (Ctrl+C, or the process killed) carries on from there on the next run.
"Open to the candidate" is the "eligible" verdict of eligibility.py for the profile; "unclear" postings
are not kept. Nothing reaches the tracker's Companies table by itself: --add writes only the companies named.

A board the sweep did not find (a careers page link) goes in with --add-board, after --check-board read it once.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import TextIO

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eligibility
import fetch_boards as fb
import registry
from boards import Board, Posting, parse_board, read_companies
from leads import Lead
from posting_facts import sentences
from ui import strip_control_chars, utf8_output
from web import GetJson, http_get_json

USER_AGENT = "job-outreach-sweep"
STATE_DIR = "board-sweep"  # next to the profile, so it stays in the user's tracker folder
JOURNAL = "journal.jsonl"
RESULTS = "open-companies.json"
PART = 200  # boards between progress lines and saves of the results
MAX_TRIES = 3  # a board that keeps failing is given up on after this many runs
OUTAGE_MIN = 10  # a part this size with nothing reachable means the connection, not the boards


def board_key(board: Board) -> str:
    return f"{board.ats}:{board.slug}".lower()


def candidate_record(candidate: eligibility.Candidate) -> dict:
    return {**asdict(candidate), "authorized": sorted(candidate.authorized)}


# ---------- what has been done ----------

def read_journal(path: Path) -> list[dict]:
    """Every complete record. A line cut short by a killed run is skipped, so its board is read again."""
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8", errors="replace").split("\n"):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def open_journal(path: Path) -> TextIO:
    path.parent.mkdir(parents=True, exist_ok=True)
    cut_short = path.exists() and path.stat().st_size and not path.read_bytes().endswith(b"\n")
    f = path.open("a", encoding="utf-8", newline="\n")
    if cut_short:
        f.write("\n")
    return f


def write_record(f: TextIO, record: dict) -> None:
    f.write(json.dumps(record, ensure_ascii=False) + "\n")
    f.flush()  # in the operating system's hands now, so killing this process cannot lose it


def pending(boards: list[Board], records: Iterable[dict]) -> list[Board]:
    """Boards still to read: those never tried first, then the ones that failed and are worth another go."""
    done: set[str] = set()
    tries: Counter[str] = Counter()
    for r in records:
        key, error = r.get("board"), r.get("error")
        if not key:
            continue
        if error is None or error == "not found":
            done.add(key)
        else:
            tries[key] += 1
    left = [b for b in boards if board_key(b) not in done and tries[board_key(b)] < MAX_TRIES]
    return sorted(left, key=lambda b: tries[board_key(b)])


# ---------- what is kept ----------

def qualifying_sentence(posting: Posting, evidence: str) -> tuple[str, str]:
    """The posting's whole sentence behind the verdict (the checker shortens long ones), and where it is from."""
    for sentence in sentences(posting.description):
        if eligibility.quote(sentence) == evidence:
            return " ".join(sentence.split()), "text"
    return " ".join(posting.location.split()), "location"


def open_jobs(postings: list[Posting], candidate: eligibility.Candidate,
              facts: Sequence[dict[str, str]] = ()) -> list[dict]:
    leads = [Lead(p) for p in fb.select(postings)]
    fb.check_eligibility(leads, candidate, show_all=True, facts=facts)
    jobs = []
    for lead in leads:
        verdict = lead.eligibility
        if not verdict or verdict.verdict != eligibility.ELIGIBLE:
            continue
        p = lead.posting
        sentence, source = qualifying_sentence(p, verdict.evidence)
        jobs.append({"title": p.title, "url": p.url, "location": p.location, "posted": p.posted,
                     "reason": verdict.reason, "sentence": sentence, "sentence_from": source})
    return jobs


def kept_companies(records: Iterable[dict]) -> list[dict]:
    kept = {r["board"]: {"company": r.get("company", ""), "board": r["board"],
                         "slug": r.get("slug") or r["board"].partition(":")[2], "jobs": r["open"]}
            for r in records if r.get("open")}
    return sorted(kept.values(), key=lambda c: (c["company"].lower(), c["board"]))


def save_results(directory: Path, records: list[dict]) -> None:
    path = directory / RESULTS
    tmp = path.with_name(path.name + ".tmp")
    directory.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(kept_companies(records), indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def render_report(companies: list[dict], show: int = 3) -> str:
    out = []
    for c in companies:
        n = len(c["jobs"])
        out.append(f"{strip_control_chars(c['company'])}  ({c['board']}, {n} open to you)")
        for job in c["jobs"][:show]:
            source = "from the posting" if job["sentence_from"] == "text" else "from its location line"
            out += [f"  {job['title']}", f"  {job['url']}", f"  \"{job['sentence']}\" ({source})"]
        if n > show:
            out.append(f"  and {n - show} more (--format json lists them all)")
        out.append("")
    return "\n".join(out).rstrip()


def summary(records: list[dict], total: int, left: int) -> str:
    answered = {r["board"] for r in records if r.get("board") and "error" not in r}
    return (f"{total - left} of {total} boards done, {len(answered)} read, "
            f"{len(kept_companies(records))} companies with a job open to you.")


# ---------- the Companies table ----------

def find_kept(companies: list[dict], choice: str) -> dict:
    """The one kept company meant by a name, an ats:slug or a careers URL."""
    wanted = " ".join(choice.split()).lower()
    try:
        key = board_key(parse_board(choice))
    except ValueError:
        key = ""
    matches = [c for c in companies if c["board"] == key]
    matches = matches or [c for c in companies if " ".join(c["company"].split()).lower() == wanted]
    if not matches:
        raise ValueError(f"the sweep kept no company called {choice!r}; --report lists them")
    if len(matches) > 1:
        raise ValueError(f"{choice!r} has more than one board; name one of: {', '.join(c['board'] for c in matches)}")
    return matches[0]


def add_companies(path: Path, chosen: list[dict]) -> tuple[list[tuple[str, str]], list[str]]:
    """Append the chosen companies that are not in the table yet, by board or by name. Other rows stay as they are.

    Returns the (company, board) rows added and the names already there.
    """
    text = path.read_bytes().decode("utf-8-sig") if path.exists() else ""
    reader = csv.DictReader(text.splitlines())
    fields = list(reader.fieldnames or ["company", "board"])
    if not {"company", "board"} <= set(fields):
        raise ValueError(f"{path}: not a Companies table (it needs the columns company and board)")
    names: set[str] = set()
    keys: set[str] = set()
    for row in reader:
        names.add(" ".join((row["company"] or "").split()).lower())
        try:
            keys.add(board_key(parse_board(row["board"] or "")))
        except ValueError:
            pass
    added: list[tuple[str, str]] = []
    present: list[str] = []
    for c in chosen:
        company = " ".join(strip_control_chars(c["company"]).split())
        if c["board"] in keys or company.lower() in names:
            present.append(company)
            continue
        keys.add(c["board"])
        names.add(company.lower())
        added.append((company, f"{c['board'].partition(':')[0]}:{c['slug']}"))
    if added:
        newline = "\r\n" if "\r\n" in text else "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fields, lineterminator=newline)
            if not text:
                writer.writeheader()
            elif not text.endswith("\n"):
                f.write(newline)
            writer.writerows({"company": company, "board": board} for company, board in added)
    return added, present


# ---------- a board named by hand ----------

def named_board(company: str, spec: str) -> Board:
    company = " ".join(strip_control_chars(company).split())
    if not company:
        raise ValueError(f"give the company's name for {spec!r}")
    return parse_board(spec, company)


def check_boards(pairs: list[list[str]], get_json: GetJson) -> int:
    """Read each board once and say how many jobs are on it. Writes nothing."""
    status = 0
    for company, spec in pairs:
        try:
            board = named_board(company, spec)
            postings = fb.fetch_one(board, get_json, False)
        except Exception as exc:  # noqa: BLE001 - one odd board must not stop the others
            print(f"not readable: {strip_control_chars(company)}: {strip_control_chars(str(exc))}")
            status = 1
            continue
        print(f"readable: {board.company} ({board.ats}:{board.slug}), {len(postings)} open jobs")
        if postings:
            print(f"  for example: {postings[0].title}  {postings[0].url}")
    return status


def add_and_say(args: argparse.Namespace, choose: Callable[[], list[dict]]) -> int:
    if not args.companies and not args.profile:
        print("error: give --companies or --profile", file=sys.stderr)
        return 2
    table = Path(args.companies) if args.companies else Path(args.profile).parent / "companies.csv"
    try:
        added, present = add_companies(table, choose())
    except (OSError, ValueError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for company, board in added:
        print(f"added: {company} ({board})")
    for company in present:
        print(f"already there: {strip_control_chars(company)}")
    print(f"{len(added)} added to {table.resolve()}")
    return 0


# ---------- the sweep ----------

def sweep_part(part: list[Board], get_json: GetJson, candidate: eligibility.Candidate, journal: TextIO,
               workers: int, verbose: bool, facts: Sequence[dict[str, str]] = ()) -> bool:
    """Read one part, recording each board as it finishes. False when nothing could be reached."""
    unreachable: list[dict] = []
    answered = 0

    def on_board(board: Board, result: list[Posting] | Exception) -> None:
        nonlocal answered
        record: dict = {"board": board_key(board), "slug": board.slug, "company": board.company}
        if isinstance(result, Exception):
            record["error"] = fb.failure_kind(result)
            if record["error"] == "unreachable":
                unreachable.append(record)  # held back until it is clear the connection works
                return
        else:
            record |= {"roles": len(result), "open": open_jobs(result, candidate, facts)}
        answered += 1
        write_record(journal, record)

    fb.fetch_all(part, get_json, True, workers=workers, verbose=verbose, on_board=on_board)
    if not answered and len(unreachable) >= OUTAGE_MIN:
        return False
    for record in unreachable:
        write_record(journal, record)
    return True


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Sweep a long list of job boards for jobs open to you. Safe to stop: "
                                             "the next run continues where this one left off.")
    ap.add_argument("--profile", help="profile.md: decides which postings are open to you")
    ap.add_argument("--registry", default=registry.DEFAULT_OUT,
                    help=f"companies CSV from registry.py (default {registry.DEFAULT_OUT})")
    ap.add_argument("--dir", help=f"where progress and results are kept (default: {STATE_DIR}/ next to the profile)")
    ap.add_argument("--limit", type=int, metavar="N", help="read at most N boards in this run")
    ap.add_argument("--part", type=int, default=PART, help=f"boards between saves of the results (default {PART})")
    ap.add_argument("--restart", action="store_true", help="forget the progress so far and start again")
    only = ap.add_mutually_exclusive_group()
    only.add_argument("--report", action="store_true", help="only show the companies kept so far; fetch nothing")
    only.add_argument("--add", nargs="+", metavar="COMPANY",
                      help="add these kept companies (name, ats:slug or careers URL) to the Companies table; "
                           "fetch nothing. Only after the user said yes to each")
    only.add_argument("--check-board", nargs=2, action="append", metavar=("COMPANY", "BOARD"),
                      help="read one board (careers URL or ats:slug) once and count its jobs; writes nothing "
                           "(repeatable)")
    only.add_argument("--add-board", nargs=2, action="append", metavar=("COMPANY", "BOARD"),
                      help="add a company and its board (careers URL or ats:slug) to the Companies table; "
                           "fetch nothing (repeatable). Only after the user said yes to each")
    ap.add_argument("--companies",
                    help="Companies table for --add and --add-board (default: companies.csv next to the profile)")
    ap.add_argument("--format", choices=["table", "json"], default="table", help="format of --report")
    ap.add_argument("--timeout", type=float, default=fb.TIMEOUT, help=f"seconds per board (default {fb.TIMEOUT})")
    ap.add_argument("--workers", type=int, default=fb.WORKERS, help=f"boards fetched at once (default {fb.WORKERS})")
    ap.add_argument("--verbose", action="store_true", help="list every board that could not be read")
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    web = get_json or (lambda url: http_get_json(url, USER_AGENT, args.timeout))
    if args.check_board:
        return check_boards(args.check_board, web)
    if args.add_board:
        def by_hand() -> list[dict]:
            boards = [named_board(company, spec) for company, spec in args.add_board]  # all read before any is written
            return [{"company": b.company, "board": board_key(b), "slug": b.slug} for b in boards]

        return add_and_say(args, by_hand)
    if not args.dir and not args.profile:
        print("error: give --profile", file=sys.stderr)
        return 2
    directory = Path(args.dir) if args.dir else Path(args.profile).parent / STATE_DIR
    path = directory / JOURNAL
    if args.report:
        companies = kept_companies(read_journal(path))
        if args.format == "json":
            print(json.dumps(companies, indent=2, ensure_ascii=False))
        else:
            print(render_report(companies) or "No company with a job open to you has been found yet.")
        return 0
    if args.add:
        def from_sweep() -> list[dict]:
            companies = kept_companies(read_journal(path))
            # every name is looked up before anything is written, so one wrong name adds nothing
            return [find_kept(companies, choice) for choice in args.add]

        return add_and_say(args, from_sweep)
    if not args.profile:
        print("error: give --profile", file=sys.stderr)
        return 2
    try:
        candidate = eligibility.candidate_from_profile(args.profile)
        facts = eligibility.facts_beside(args.profile)
        if not Path(args.registry).exists():
            raise ValueError(f"no board list at {args.registry}; save one with registry.py --out {args.registry}")
        boards = read_companies(args.registry)
        if args.restart:
            path.unlink(missing_ok=True)
            (directory / RESULTS).unlink(missing_ok=True)
        records = read_journal(path)
        saved = next((r["candidate"] for r in records if "candidate" in r), None)
        if saved is not None and saved != candidate_record(candidate):
            raise ValueError("your profile's location, work authorization or 'Open to' changed since this sweep "
                             "started; add --restart to sweep again")
        todo = pending(boards, records)
        if args.limit is not None:
            todo = todo[:max(0, args.limit)]
        journal = open_journal(path)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    size = max(1, args.part)
    status = 0
    with journal:
        if saved is None:
            write_record(journal, {"candidate": candidate_record(candidate)})
        try:
            for start in range(0, len(todo), size):
                part = todo[start:start + size]
                if not sweep_part(part, web, candidate, journal, args.workers, args.verbose, facts):
                    print("error: none of these boards could be reached; check the connection and run this again",
                          file=sys.stderr)
                    status = 1
                    break
                records = read_journal(path)
                save_results(directory, records)
                print(f"{start + len(part)} of {len(todo)} in this run; "
                      f"{len(kept_companies(records))} companies kept so far", file=sys.stderr)
        except KeyboardInterrupt:
            print("Stopped. Run the same command to continue.", file=sys.stderr)
            status = 130

    records = read_journal(path)
    save_results(directory, records)
    left = len(pending(boards, records))
    print(summary(records, len(boards), left) + ("" if left else " Add --restart to sweep again."))
    print(f"Results: {(directory / RESULTS).resolve()} (--report shows them)")
    print(registry.CREDIT)
    return status


if __name__ == "__main__":
    sys.exit(main())
