"""Fetch open roles from public ATS job boards and print the ones not tracked yet.

Supports Ashby, Greenhouse and Lever (US and EU). Uses only their public job
board APIs, one request per company. Standard library only.

Boards come from --companies (a CSV with columns company,board) and/or --board.
A board is a careers URL or ats:slug, for example:

    https://jobs.ashbyhq.com/acme      ashby:acme
    https://boards.greenhouse.io/acme  greenhouse:acme
    https://jobs.lever.co/acme         lever:acme
    https://jobs.eu.lever.co/acme      lever-eu:acme

Example:

    python fetch_boards.py --companies companies.csv --targets targets.csv \\
        --title backend --title python --exclude senior --location remote --since 30
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Iterable
from urllib.parse import parse_qsl, urlsplit

USER_AGENT = "job-outreach-board-fetch"
TIMEOUT = 60  # Ashby sends full descriptions; large boards can take 30s+

API_URLS = {
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}",
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
    "lever-eu": "https://api.eu.lever.co/v0/postings/{slug}?mode=json",
}

BOARD_HOSTS = {
    "jobs.ashbyhq.com": "ashby",
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "job-boards.eu.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.eu.lever.co": "lever-eu",
}


@dataclass(frozen=True)
class Board:
    company: str
    ats: str
    slug: str


@dataclass
class Posting:
    company: str
    title: str
    location: str
    remote: bool
    posted: str  # YYYY-MM-DD or ""
    url: str
    ats: str


# ---------- parsing input ----------

def parse_board(spec: str, company: str = "") -> Board:
    """Turn a careers URL or ats:slug into a Board."""
    spec = spec.strip()
    if "://" in spec:
        parts = urlsplit(spec)
        ats = BOARD_HOSTS.get(parts.netloc.lower())
        segments = [s for s in parts.path.split("/") if s]
        if ats is None or not segments:
            raise ValueError(f"not a supported job board URL: {spec}")
        slug = segments[0]
        if ats == "greenhouse" and slug == "embed":  # boards.greenhouse.io/embed/job_board?for=slug
            match = re.search(r"(?:^|&)for=([^&]+)", parts.query)
            if not match:
                raise ValueError(f"cannot find board slug in: {spec}")
            slug = match.group(1)
    else:
        ats, sep, slug = spec.partition(":")
        ats = ats.strip().lower()
        slug = slug.strip()
        if not sep or ats not in API_URLS or not slug:
            raise ValueError(f"expected a board URL or one of {', '.join(API_URLS)}:slug, got {spec!r}")
    return Board(company=company.strip() or slug, ats=ats, slug=slug)


def read_companies(path: str) -> list[Board]:
    boards = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for line_no, row in enumerate(csv.DictReader(f), start=2):
            spec = (row.get("board") or "").strip()
            if not spec or spec.startswith("#"):
                continue
            try:
                boards.append(parse_board(spec, row.get("company") or ""))
            except ValueError as exc:
                raise ValueError(f"{path}:{line_no}: {exc}") from None
    return boards


# ---------- normalizing API responses ----------

def _day(value) -> str:
    if isinstance(value, (int, float)):  # Lever: milliseconds since epoch
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).date().isoformat()
    if isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}", value):
        return value[:10]
    return ""


def _join(locations: Iterable[str]) -> str:
    seen = []
    for loc in locations:
        loc = (loc or "").strip()
        if loc and loc not in seen:
            seen.append(loc)
    return "; ".join(seen)


def parse_ashby(data: dict, board: Board) -> list[Posting]:
    postings = []
    for job in data.get("jobs", []):
        if job.get("isListed") is False:
            continue
        location = _join([job.get("location", "")] + [s.get("location", "") for s in job.get("secondaryLocations") or []])
        remote = bool(job.get("isRemote")) or str(job.get("workplaceType", "")).lower() == "remote"
        postings.append(Posting(board.company, job.get("title", "").strip(), location, remote,
                                _day(job.get("publishedAt")), job.get("jobUrl") or job.get("applyUrl", ""), board.ats))
    return postings


def parse_greenhouse(data: dict, board: Board) -> list[Posting]:
    postings = []
    for job in data.get("jobs", []):
        location = (job.get("location") or {}).get("name", "")
        postings.append(Posting(board.company, job.get("title", "").strip(), location.strip(),
                                "remote" in location.lower(),
                                _day(job.get("first_published") or job.get("updated_at")),
                                job.get("absolute_url", ""), board.ats))
    return postings


def parse_lever(data: list, board: Board) -> list[Posting]:
    postings = []
    for job in data:
        cats = job.get("categories") or {}
        location = _join(cats.get("allLocations") or [cats.get("location", "")])
        remote = str(job.get("workplaceType", "")).lower() == "remote" or "remote" in location.lower()
        postings.append(Posting(board.company, job.get("text", "").strip(), location, remote,
                                _day(job.get("createdAt")), job.get("hostedUrl", ""), board.ats))
    return postings


PARSERS = {"ashby": parse_ashby, "greenhouse": parse_greenhouse, "lever": parse_lever, "lever-eu": parse_lever}


# ---------- fetching ----------

def http_get_json(url: str, timeout: float = TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def fetch_board(board: Board, get_json: Callable[[str], object] = http_get_json) -> list[Posting]:
    url = API_URLS[board.ats].format(slug=board.slug)
    try:
        data = get_json(url)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise RuntimeError(f"board not found, check the slug ({board.ats}:{board.slug})") from None
        raise RuntimeError(f"HTTP {exc.code} from {url}") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"could not reach {url}: {getattr(exc, 'reason', exc)}") from None
    except json.JSONDecodeError:
        raise RuntimeError(f"unexpected non-JSON response from {url}") from None
    return PARSERS[board.ats](data, board)


# ---------- filtering ----------

def _norm(text: str) -> str:
    return " ".join((text or "").lower().split())


ID_PARAMS = ("id", "gh_jid")  # query params that identify a posting (HN items, embedded Greenhouse jobs)


def _norm_url(url: str) -> str:
    """Compare URLs by host and path, keeping only query params that identify a posting."""
    parts = urlsplit((url or "").strip().lower())
    keep = [f"{k}={v}" for k, v in parse_qsl(parts.query) if k in ID_PARAMS]
    base = f"{parts.netloc.removeprefix('www.')}{parts.path}".rstrip("/")
    return f"{base}?{'&'.join(keep)}" if keep else base


def read_tracked(path: str) -> tuple[set[str], set[tuple[str, str]]]:
    """Return (links, (company, role) pairs) already in the Targets table."""
    links, pairs = set(), set()
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row.get("Link"):
                links.add(_norm_url(row["Link"]))
            if row.get("Company") and row.get("Role"):
                pairs.add((_norm(row["Company"]), _norm(row["Role"])))
    return links, pairs


def matches(p: Posting, title: list[str], exclude: list[str], location: list[str], since: date | None) -> bool:
    t = _norm(p.title)
    if title and not any(_norm(k) in t for k in title):
        return False
    if any(_norm(k) in t for k in exclude):
        return False
    if location:
        loc = _norm(p.location)
        if not any(_norm(k) in loc or (_norm(k) == "remote" and p.remote) for k in location):
            return False
    if since and p.posted and p.posted < since.isoformat():
        return False
    return True


def select(postings: Iterable[Posting], *, title=(), exclude=(), location=(), since=None,
           tracked: tuple[set, set] = (set(), set())) -> list[Posting]:
    links, pairs = tracked
    out, seen = [], set()
    for p in postings:
        key = _norm_url(p.url)
        if key in links or (_norm(p.company), _norm(p.title)) in pairs or key in seen:
            continue
        if matches(p, list(title), list(exclude), list(location), since):
            seen.add(key)
            out.append(p)
    out.sort(key=lambda p: (p.posted or "0000"), reverse=True)
    return out


# ---------- output ----------

FIELDS = ["company", "title", "location", "remote", "posted", "url", "ats"]


def render(postings: list[Posting], fmt: str) -> str:
    if fmt == "json":
        return json.dumps([asdict(p) for p in postings], indent=2)
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(asdict(p) for p in postings)
        return buf.getvalue().rstrip("\n")
    if not postings:
        return "No new matching postings."
    lines = []
    for p in postings:
        where = p.location or ("Remote" if p.remote else "location not listed")
        lines.append(f"{p.posted or '----------'}  {p.company} - {p.title}\n            {where}\n            {p.url}")
    return "\n".join(lines) + f"\n\n{len(postings)} new matching posting(s)."


# ---------- CLI ----------

def utf8_output() -> None:
    """Postings contain any Unicode; don't crash on consoles with a narrow default encoding."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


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
    ap.add_argument("--timeout", type=float, default=TIMEOUT, help=f"seconds per board (default {TIMEOUT})")
    return ap


def main(argv: list[str] | None = None, get_json: Callable[[str], object] | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    if get_json is None:
        get_json = lambda url: http_get_json(url, args.timeout)  # noqa: E731
    try:
        boards = read_companies(args.companies) if args.companies else []
        boards += [parse_board(spec) for spec in args.board]
        tracked = read_tracked(args.targets) if args.targets else (set(), set())
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not boards:
        print("error: no boards given; use --companies or --board", file=sys.stderr)
        return 2

    postings, failures = [], 0
    for board in boards:
        try:
            postings += fetch_board(board, get_json)
        except RuntimeError as exc:
            failures += 1
            print(f"warning: {board.company}: {exc}", file=sys.stderr)

    since = date.today() - timedelta(days=args.since) if args.since is not None else None
    selected = select(postings, title=args.title, exclude=args.exclude, location=args.location,
                      since=since, tracked=tracked)
    print(render(selected, args.format))
    print(f"Checked {len(boards) - failures} of {len(boards)} boards, {len(postings)} open roles.", file=sys.stderr)
    return 1 if failures == len(boards) else 0


if __name__ == "__main__":
    sys.exit(main())
