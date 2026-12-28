"""Sweep a long list of job boards in parts, and keep the companies with a job open to the candidate.

Meant for the list registry.py saves. Every finished board is written to a journal as soon as it is
read, so a sweep that is stopped (Ctrl+C, or the process killed) carries on from there on the next run.
"Open to the candidate" is the "eligible" verdict of eligibility.py for the profile; "unclear" postings
are not kept.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path
from typing import TextIO

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eligibility
import fetch_boards as fb
import registry
from boards import Board, Posting, read_companies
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


def open_jobs(postings: list[Posting], candidate: eligibility.Candidate) -> list[dict]:
    leads = [Lead(p) for p in fb.select(postings)]
    fb.check_eligibility(leads, candidate, show_all=True)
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
    kept = {r["board"]: {"company": r.get("company", ""), "board": r["board"], "jobs": r["open"]}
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


# ---------- the sweep ----------

def sweep_part(part: list[Board], get_json: GetJson, candidate: eligibility.Candidate, journal: TextIO,
               workers: int, verbose: bool) -> bool:
    """Read one part, recording each board as it finishes. False when nothing could be reached."""
    unreachable: list[dict] = []
    answered = 0

    def on_board(board: Board, result: list[Posting] | Exception) -> None:
        nonlocal answered
        record: dict = {"board": board_key(board), "company": board.company}
        if isinstance(result, Exception):
            record["error"] = fb.failure_kind(result)
            if record["error"] == "unreachable":
                unreachable.append(record)  # held back until it is clear the connection works
                return
        else:
            record |= {"roles": len(result), "open": open_jobs(result, candidate)}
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
    ap.add_argument("--report", action="store_true", help="only show the companies kept so far; fetch nothing")
    ap.add_argument("--format", choices=["table", "json"], default="table", help="format of --report")
    ap.add_argument("--timeout", type=float, default=fb.TIMEOUT, help=f"seconds per board (default {fb.TIMEOUT})")
    ap.add_argument("--workers", type=int, default=fb.WORKERS, help=f"boards fetched at once (default {fb.WORKERS})")
    ap.add_argument("--verbose", action="store_true", help="list every board that could not be read")
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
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
    if not args.profile:
        print("error: give --profile", file=sys.stderr)
        return 2
    try:
        candidate = eligibility.candidate_from_profile(args.profile)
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

    get_json = get_json or (lambda url: http_get_json(url, USER_AGENT, args.timeout))
    size = max(1, args.part)
    status = 0
    with journal:
        if saved is None:
            write_record(journal, {"candidate": candidate_record(candidate)})
        try:
            for start in range(0, len(todo), size):
                part = todo[start:start + size]
                if not sweep_part(part, get_json, candidate, journal, args.workers, args.verbose):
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
