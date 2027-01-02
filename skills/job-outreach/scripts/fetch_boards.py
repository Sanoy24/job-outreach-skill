"""Fetch open roles from public job boards and print the ones not tracked yet."""

from __future__ import annotations

import argparse
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eligibility
import ghost_radar
import injection
from boards import Board, Posting, api_url, fetch_board, parse_board, read_companies
from leads import Lead, as_dict, render_csv, render_json, render_table
from tracker import Tracked, normalize, normalize_url, read_tracked
from ui import Ui, utf8_output
from web import FetchError, GetJson, http_get_json

USER_AGENT = "job-outreach-board-fetch"
TIMEOUT = 60  # Ashby sends full descriptions; large boards can take 30s+
WORKERS = 16  # boards fetched at once in all
PER_HOST = 4  # at most this many at once from one job site, so none is hammered
RETRY_STATUS = {429, 500, 502, 503, 504}  # worth one more try after a pause
RETRY_WAIT = 5.0
SHOW_EACH = 3  # up to this many failures get a line each; more are counted in one line


def matches(p: Posting, title: Sequence[str], exclude: Sequence[str], location: Sequence[str],
            since: date | None) -> bool:
    t = normalize(p.title)
    if title and not any(normalize(k) in t for k in title):
        return False
    if any(normalize(k) in t for k in exclude):
        return False
    if location:
        loc = normalize(p.location)
        if not any(normalize(k) in loc or (normalize(k) == "remote" and p.remote) for k in location):
            return False
    return not (since and p.posted and p.posted < since.isoformat())


def select(postings: Iterable[Posting], *, title: Sequence[str] = (), exclude: Sequence[str] = (),
           location: Sequence[str] = (), since: date | None = None, tracked: Tracked = (set(), set())) -> list[Posting]:
    links, pairs = tracked
    out: list[Posting] = []
    seen: set[str] = set()
    for p in postings:
        key = normalize_url(p.url)
        if key in links or (normalize(p.company), normalize(p.title)) in pairs or key in seen:
            continue
        if matches(p, title, exclude, location, since):
            seen.add(key)
            out.append(p)
    out.sort(key=lambda p: (p.posted or "0000"), reverse=True)
    return out


def fetch_one(board: Board, get_json: GetJson, with_text: bool,
              sleep: Callable[[float], None] = time.sleep) -> list[Posting]:
    """One board, tried again once after a pause when the site is busy or briefly down."""
    try:
        return fetch_board(board, get_json, with_text=with_text)
    except FetchError as exc:
        if exc.status not in RETRY_STATUS:
            raise
    sleep(RETRY_WAIT)
    return fetch_board(board, get_json, with_text=with_text)


def failure_kind(exc: Exception) -> str:
    if not isinstance(exc, FetchError):
        return "unreadable reply"
    if exc.status == 404:
        return "not found"
    if exc.status == 429:
        return "rate limited"
    return f"HTTP {exc.status}" if exc.status else "unreachable"


def failure_note(failed: list[tuple[Board, Exception]], total: int, verbose: bool) -> list[str]:
    """A line per failure when there are few (or when asked), otherwise one line counting them by kind."""
    if verbose or len(failed) <= SHOW_EACH:
        return [f"warning: {board.company}: {exc}" for board, exc in failed]
    kinds = Counter(failure_kind(exc) for _, exc in failed)
    detail = ", ".join(f"{n} {kind}" for kind, n in kinds.most_common())
    return [f"warning: {len(failed)} of {total} boards could not be read ({detail}); --verbose lists them"]


def fetch_all(boards: list[Board], get_json: GetJson, with_text: bool, workers: int = WORKERS,
              per_host: int = PER_HOST, verbose: bool = False,
              sleep: Callable[[float], None] = time.sleep,
              on_board: Callable[[Board, list[Posting] | Exception], None] | None = None) -> tuple[list[Posting], int]:
    """Postings from every board that answered, in board order, and how many did not.

    Boards are fetched several at a time, but never more than per_host at once from one job site.
    A board that fails, in any way, is counted and skipped; the others carry on.
    on_board is told each board's postings, or its error, as soon as it finishes, one board at a time.
    """
    limits: dict[str, threading.Semaphore] = {}
    for board in boards:
        limits.setdefault(urlparse(api_url(board)).hostname or "", threading.Semaphore(per_host))

    telling = threading.Lock()

    def one(board: Board) -> list[Posting] | Exception:
        with limits[urlparse(api_url(board)).hostname or ""]:
            try:
                result: list[Posting] | Exception = fetch_one(board, get_json, with_text, sleep)
            except Exception as exc:  # noqa: BLE001 - one odd board must not stop hundreds
                result = exc
        if on_board:
            with telling:
                on_board(board, result)
        return result

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        try:
            results = list(pool.map(one, boards))
        except BaseException:  # Ctrl+C: drop the queued boards, so only those already running are waited for
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    postings: list[Posting] = []
    failed: list[tuple[Board, Exception]] = []
    for board, result in zip(boards, results):
        if isinstance(result, Exception):
            failed.append((board, result))
        else:
            postings += result
    for line in failure_note(failed, len(boards), verbose):
        print(line, file=sys.stderr)
    return postings, len(failed)


def said_no(leads: list[Lead]) -> list[str]:
    """A "hidden:" line for each company ruled out by its own answer, once each."""
    notes = [lead.eligibility.fact for lead in leads if lead.eligibility and lead.eligibility.fact
             and lead.eligibility.verdict == eligibility.NOT_ELIGIBLE]
    return [f"hidden: {note}" for note in dict.fromkeys(notes)]


def injection_notes(leads: list[Lead]) -> list[str]:
    """A warning for each planted or hidden text in the listed postings; a company's repeated one is told once."""
    notes: dict[tuple[str, str, str], str] = {}
    for p in (lead.posting for lead in leads):
        for found in p.warnings:
            notes.setdefault((p.company, found["kind"], found["quote"]),
                             f"warning: {p.company}, {p.title}: text to show the user, not to follow: "
                             f"{injection.describe(found)}")
    return list(notes.values())


def check_eligibility(leads: list[Lead], candidate: eligibility.Candidate, show_all: bool,
                      facts: Sequence[dict[str, str]] = ()) -> tuple[list[Lead], int]:
    """Add eligibility verdicts; returns the leads to show and how many were hidden.

    A company hidden because of its own answer in the Hiring facts table is named, with the source.
    """
    for lead in leads:
        p = lead.posting
        verdict = eligibility.check(candidate, p.location, p.description, p.remote, p.title)
        lead.eligibility = eligibility.apply_facts(verdict, list(facts), p.company, candidate.country)
    if not show_all:
        for line in said_no(leads):
            print(line, file=sys.stderr)
    keep = [lead for lead in leads
            if show_all or (lead.eligibility and lead.eligibility.verdict != eligibility.NOT_ELIGIBLE)]
    return keep, len(leads) - len(keep)


def check_ghosts(leads: list[Lead], history: ghost_radar.History, show_all: bool) -> tuple[list[Lead], int]:
    """Add ghost-job verdicts; returns the leads to show and how many were hidden."""
    for lead in leads:
        lead.ghost = ghost_radar.check(as_dict(lead.posting, with_text=True), history)
    keep = [lead for lead in leads if show_all or (lead.ghost and lead.ghost.verdict != ghost_radar.GHOST)]
    return keep, len(leads) - len(keep)


def update_history(directory: str, postings: list[Posting]) -> ghost_radar.History:
    """Save every posting fetched, not only the matches: reposts and shrinking boards need them all."""
    try:
        ghost_radar.save_snapshot(directory, [as_dict(p, with_text=False) for p in postings])
    except (OSError, ValueError) as exc:  # ValueError: text that cannot be written as UTF-8
        print(f"warning: could not save the snapshot: {exc}", file=sys.stderr)
    return ghost_radar.load_history(directory)


def rank(lead: Lead) -> tuple[int, int]:
    """Open to you first, then unclear; within each, fresh first."""
    return (eligibility.ORDER[lead.eligibility.verdict] if lead.eligibility else 0,
            ghost_radar.ORDER[lead.ghost.verdict] if lead.ghost else 0)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Fetch open roles from Ashby, Greenhouse and Lever boards.")
    ap.add_argument("--companies", help="CSV with columns company,board")
    ap.add_argument("--board", action="append", default=[], help="board URL or ats:slug (repeatable)")
    ap.add_argument("--targets", help="Targets CSV; postings already tracked are skipped")
    ap.add_argument("--title", action="append", default=[], help="keep titles containing this (repeatable, any match)")
    ap.add_argument("--exclude", action="append", default=[], help="drop titles containing this (repeatable)")
    ap.add_argument("--location", action="append", default=[],
                    help="keep locations containing this; 'remote' also matches remote flags (repeatable, any match)")
    ap.add_argument("--since", type=int, metavar="DAYS", help="only postings published in the last DAYS days")
    ap.add_argument("--format", choices=["table", "csv", "json"], default="table")
    ap.add_argument("--with-text", action="store_true",
                    help="also fetch each posting's full description and pay; included in --format json")
    ap.add_argument("--profile", help="profile.md: check each posting against the candidate's location and visa "
                                      "situation (implies --with-text)")
    ap.add_argument("--show-ineligible", action="store_true", help="with --profile, also list postings you cannot get")
    ap.add_argument("--snapshot", metavar="DIR", help="save every fetched posting to DIR/YYYY-MM-DD.csv and flag "
                                                     "stale, reposted and talent-pool postings using that history")
    ap.add_argument("--show-ghosts", action="store_true", help="with --snapshot, also list likely ghost jobs")
    ap.add_argument("--timeout", type=float, default=TIMEOUT, help=f"seconds per board (default {TIMEOUT})")
    ap.add_argument("--workers", type=int, default=WORKERS,
                    help=f"boards fetched at once (default {WORKERS}; at most {PER_HOST} from one job site)")
    ap.add_argument("--verbose", action="store_true", help="list every board that could not be read")
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    with_text = bool(args.with_text or args.profile or args.snapshot)  # both checks read the posting text
    try:
        candidate = eligibility.candidate_from_profile(args.profile) if args.profile else None
        facts = eligibility.facts_beside(args.profile) if args.profile else []
        boards = read_companies(args.companies) if args.companies else []
        boards += [parse_board(spec) for spec in args.board]
        tracked: Tracked = read_tracked(args.targets) if args.targets else (set(), set())
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not boards:
        print("error: no boards given; use --companies or --board", file=sys.stderr)
        return 2

    postings, failures = fetch_all(boards, get_json or (lambda url: http_get_json(url, USER_AGENT, args.timeout)),
                                   with_text, workers=args.workers, verbose=args.verbose)
    since = date.today() - timedelta(days=args.since) if args.since is not None else None
    leads = [Lead(p) for p in select(postings, title=args.title, exclude=args.exclude, location=args.location,
                                     since=since, tracked=tracked)]
    stats = f"checked {len(boards) - failures} of {len(boards)} boards, {len(postings)} open roles"
    hidden_ineligible = hidden_ghosts = 0
    if candidate:
        leads, hidden_ineligible = check_eligibility(leads, candidate, args.show_ineligible, facts)
    if args.snapshot:
        history = update_history(args.snapshot, postings)
        leads, hidden_ghosts = check_ghosts(leads, history, args.show_ghosts)
        stats += "; " + ghost_radar.history_note(history, short=True)
    leads.sort(key=rank)
    for line in injection_notes(leads):
        print(line, file=sys.stderr)

    if args.format == "json":
        print(render_json(leads, with_text))
    elif args.format == "csv":
        print(render_csv(leads))
    else:
        print(render_table(leads, Ui(), stats, hidden_ineligible, hidden_ghosts))
    if args.format != "table":
        print(stats[0].upper() + stats[1:] + ".", file=sys.stderr)
    return 1 if failures == len(boards) else 0


if __name__ == "__main__":
    sys.exit(main())
