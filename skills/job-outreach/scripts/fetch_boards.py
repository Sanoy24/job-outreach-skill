"""Fetch open roles from public job boards and print the ones not tracked yet."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eligibility  # noqa: E402
import ghost_radar  # noqa: E402
from boards import Board, Posting, fetch_board, parse_board, read_companies  # noqa: E402
from leads import Lead, as_dict, render_csv, render_json, render_table  # noqa: E402
from tracker import Tracked, normalize, normalize_url, read_tracked  # noqa: E402
from ui import Ui, utf8_output  # noqa: E402
from web import FetchError, GetJson, http_get_json  # noqa: E402

USER_AGENT = "job-outreach-board-fetch"
TIMEOUT = 60  # Ashby sends full descriptions; large boards can take 30s+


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


def fetch_all(boards: list[Board], get_json: GetJson, with_text: bool) -> tuple[list[Posting], int]:
    """Postings from every board that answered, and how many did not."""
    postings: list[Posting] = []
    failures = 0
    for board in boards:
        try:
            postings += fetch_board(board, get_json, with_text=with_text)
        except FetchError as exc:
            failures += 1
            print(f"warning: {board.company}: {exc}", file=sys.stderr)
    return postings, failures


def check_eligibility(leads: list[Lead], candidate: eligibility.Candidate, show_all: bool) -> tuple[list[Lead], int]:
    """Add eligibility verdicts; returns the leads to show and how many were hidden."""
    for lead in leads:
        p = lead.posting
        lead.eligibility = eligibility.check(candidate, p.location, p.description, p.remote)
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
    except OSError as exc:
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
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    with_text = bool(args.with_text or args.profile or args.snapshot)  # both checks read the posting text
    try:
        candidate = eligibility.candidate_from_profile(args.profile) if args.profile else None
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
                                   with_text)
    since = date.today() - timedelta(days=args.since) if args.since is not None else None
    leads = [Lead(p) for p in select(postings, title=args.title, exclude=args.exclude, location=args.location,
                                     since=since, tracked=tracked)]
    stats = f"checked {len(boards) - failures} of {len(boards)} boards, {len(postings)} open roles"
    hidden_ineligible = hidden_ghosts = 0
    if candidate:
        leads, hidden_ineligible = check_eligibility(leads, candidate, args.show_ineligible)
    if args.snapshot:
        history = update_history(args.snapshot, postings)
        leads, hidden_ghosts = check_ghosts(leads, history, args.show_ghosts)
        stats += "; " + ghost_radar.history_note(history, short=True)
    leads.sort(key=rank)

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
