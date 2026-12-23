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

Add --with-text to also fetch each posting's full description (and salary where the
board publishes it); --format json then includes it.

Add --profile profile.md to check each posting against the candidate's location and
visa situation (see eligibility.py). Postings they cannot get are hidden unless
--show-ineligible is given.
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Iterable
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ui import Ui, clean_record  # noqa: E402

USER_AGENT = "job-outreach-board-fetch"
TIMEOUT = 60  # Ashby sends full descriptions; large boards can take 30s+

API_URLS = {
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}",
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
    "lever-eu": "https://api.eu.lever.co/v0/postings/{slug}?mode=json",
}

# Extra query parameters that make each board include full text and pay.
TEXT_PARAMS = {
    "ashby": "includeCompensation=true",
    "greenhouse": "content=true&pay_transparency=true",
    "lever": "",
    "lever-eu": "",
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
    id: str = ""           # the board's own posting id, stable across fetches
    salary: str = ""       # as the board publishes it, or ""
    description: str = ""  # plain text; filled when fetched with --with-text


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


BLOCK_TAGS = re.compile(r"<\s*(?:br|/p|/div|/h[1-6]|/ul|/ol|/tr)\s*/?>", re.IGNORECASE)


def html_to_text(raw: str, escaped: bool = False) -> str:
    """HTML (Greenhouse sends it HTML-escaped once more) to plain text with line breaks."""
    text = html.unescape(raw or "") if escaped else (raw or "")
    text = re.sub(r"<\s*li[^>]*>", "\n- ", text, flags=re.IGNORECASE)
    text = BLOCK_TAGS.sub("\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    lines = [" ".join(line.split()) for line in text.splitlines()]
    out, blank = [], False
    for line in lines:
        if line:
            out.append(line)
            blank = False
        elif not blank and out:
            out.append("")
            blank = True
    return "\n".join(out).strip()


def _money(amount: float) -> str:
    return f"{amount:,.0f}"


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
        pay = (job.get("compensation") or {}).get("scrapeableCompensationSalarySummary") or ""
        postings.append(Posting(board.company, job.get("title", "").strip(), location, remote,
                                _day(job.get("publishedAt")), job.get("jobUrl") or job.get("applyUrl", ""), board.ats,
                                id=str(job.get("id", "")), salary=pay,
                                description=(job.get("descriptionPlain") or "").strip()
                                or html_to_text(job.get("descriptionHtml", ""))))
    return postings


def _greenhouse_pay(ranges) -> str:
    parts = []
    for r in ranges or []:
        low, high = r.get("min_cents"), r.get("max_cents")
        if low is None or high is None:
            continue
        label = html_to_text(r.get("title", "")).rstrip(":")
        parts.append(f"{r.get('currency_type', '')} {_money(low / 100)}-{_money(high / 100)}"
                     + (f" ({label})" if label else ""))
    return "; ".join(parts)


def parse_greenhouse(data: dict, board: Board) -> list[Posting]:
    postings = []
    for job in data.get("jobs", []):
        location = (job.get("location") or {}).get("name", "")
        postings.append(Posting(board.company, job.get("title", "").strip(), location.strip(),
                                "remote" in location.lower(),
                                _day(job.get("first_published") or job.get("updated_at")),
                                job.get("absolute_url", ""), board.ats,
                                id=str(job.get("id", "")), salary=_greenhouse_pay(job.get("pay_input_ranges")),
                                description=html_to_text(job.get("content", ""), escaped=True)))
    return postings


def parse_lever(data: list, board: Board) -> list[Posting]:
    postings = []
    for job in data:
        cats = job.get("categories") or {}
        location = _join(cats.get("allLocations") or [cats.get("location", "")])
        remote = str(job.get("workplaceType", "")).lower() == "remote" or "remote" in location.lower()
        sections = [job.get("descriptionPlain") or html_to_text(job.get("description", ""))]
        for item in job.get("lists") or []:
            sections.append(f"{item.get('text', '').strip()}\n{html_to_text(item.get('content', ''))}".strip())
        sections.append(job.get("additionalPlain") or html_to_text(job.get("additional", "")))
        pay = job.get("salaryRange") or {}
        salary = ""
        if pay.get("min") is not None and pay.get("max") is not None:
            interval = str(pay.get("interval", "")).replace("-salary", "").replace("-", " ")
            salary = f"{pay.get('currency', '')} {_money(pay['min'])}-{_money(pay['max'])} {interval}".strip()
        postings.append(Posting(board.company, job.get("text", "").strip(), location, remote,
                                _day(job.get("createdAt")), job.get("hostedUrl", ""), board.ats,
                                id=str(job.get("id", "")), salary=salary,
                                description="\n\n".join(x.strip() for x in sections if x and x.strip())))
    return postings


PARSERS = {"ashby": parse_ashby, "greenhouse": parse_greenhouse, "lever": parse_lever, "lever-eu": parse_lever}


# ---------- fetching ----------

def http_get_json(url: str, timeout: float = TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def api_url(board: Board, with_text: bool = False) -> str:
    url = API_URLS[board.ats].format(slug=board.slug)
    extra = TEXT_PARAMS[board.ats] if with_text else ""
    if extra:
        url += ("&" if "?" in url else "?") + extra
    return url


def fetch_board(board: Board, get_json: Callable[[str], object] = http_get_json,
                with_text: bool = False) -> list[Posting]:
    url = api_url(board, with_text)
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
    return [Posting(**clean_record(asdict(p))) for p in PARSERS[board.ats](data, board)]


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

FIELDS = ["company", "title", "location", "remote", "posted", "url", "ats", "id", "salary"]


def as_dict(p: Posting, with_text: bool) -> dict:
    d = asdict(p)
    if not with_text:
        d.pop("description")
    return d


def render(postings: list[Posting], fmt: str, with_text: bool = False, stats: str = "",
           verdicts: dict | None = None, hidden: int = 0, ghosts: dict | None = None,
           hidden_ghosts: int = 0) -> str:
    if fmt == "json":
        rows = []
        for p in postings:
            d = as_dict(p, with_text)
            if verdicts is not None:
                d["eligibility"] = asdict(verdicts[id(p)])
            if ghosts is not None:
                d["ghost"] = asdict(ghosts[id(p)])
            rows.append(d)
        return json.dumps(rows, indent=2, ensure_ascii=False)
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(as_dict(p, False) for p in postings)
        return buf.getvalue().rstrip("\n")
    return render_table(postings, Ui(), stats, verdicts, hidden, ghosts, hidden_ghosts)


VERDICT_MARK = {"eligible": "ok", "not eligible": "no", "unclear": "unclear"}
GHOST_MARK = {"fresh": "ok", "aging": "warn", "likely ghost": "no", "unknown": "unclear"}


PAY_PERIODS = {"month": "/mo", "week": "/wk", "day": "/day", "dai": "/day", "hour": "/hr"}
PAY_PERIOD = re.compile(r"\b(month|week|day|dai|hour)(?:ly)?\b", re.IGNORECASE)


def _pay_note(match: re.Match) -> str:
    """Keep only the pay period from a note such as '(Monthly Salary)'; yearly is the default and is dropped."""
    period = PAY_PERIOD.search(match.group(0))
    return PAY_PERIODS[period.group(1).lower()] if period else ""


def short_pay(salary: str) -> str:
    """'USD 405,000-485,000 (Annual Salary)' -> 'USD 405K-485K' for the table; JSON keeps the full text."""
    if not salary:
        return ""
    text = re.sub(r"\s*[•·|].*$", "", salary)
    text = re.sub(r"\s*\([^)]*\)|\s+per\s+(?:year|month|week|day|hour)\b(?:\s+wage)?", _pay_note, text, flags=re.IGNORECASE)
    text = re.sub(r"(\d{1,3}(?:,\d{3})+)(?:\.\d+)?",
                  lambda m: (f"{int(m.group(1).replace(',', '')) / 1000:g}K"), text)
    return re.sub(r"\s*[-–]\s*", "-", text).strip()


def render_table(postings: list[Posting], ui: Ui, stats: str = "", verdicts: dict | None = None,
                 hidden: int = 0, ghosts: dict | None = None, hidden_ghosts: int = 0) -> str:
    detail = ui.style(f"  ({stats})", "grey") if stats else ""
    if not postings:
        return f"{ui.marker('info')} No new matching roles{detail}" + "\n" + ui.hint(
            "widen the search: fewer --title words, drop --since, or add boards to companies.csv")
    def marked(status: str, reason: str):
        return (f"{ui.symbol(status)} {reason}", f"{ui.marker(status)} {reason}",
                lambda t: ui.marker(status) + t[1:])

    def verdict(p):
        return marked(VERDICT_MARK[verdicts[id(p)].verdict], verdicts[id(p)].reason)

    def real(p):
        return marked(GHOST_MARK[ghosts[id(p)].verdict], ghosts[id(p)].reason)

    def role(p):
        return (p.title, ui.link(ui.style(p.title, "bold"), p.url), lambda t: ui.link(ui.style(t, "bold"), p.url))

    def pay(p):
        text = short_pay(p.salary) or "-"
        tint = "green" if p.salary else "grey"
        return (text, ui.style(text, tint), lambda t: ui.style(t, tint))

    # (header, cell, widest). With a verdict, Location is left out: the reason already says where.
    columns = [
        ("Can you get it?", verdict, 48) if verdicts is not None else None,
        ("Is it real?", real, 34) if ghosts is not None else None,
        ("Role", role, 46),
        ("Company", lambda p: p.company, 20),
        ("Location", lambda p: p.location or ("Remote" if p.remote else "not listed"), 30)
        if verdicts is None else None,
        ("Pay", pay, 16) if any(p.salary for p in postings) else None,
        ("Posted", lambda p: (p.posted or "-", ui.style(p.posted or "-", "grey")), 10)
        if ghosts is None else None,  # the radar's reason already says how old it is
    ]
    columns = [c for c in columns if c]
    headers = [c[0] for c in columns]
    rows = [[c[1](p) for c in columns] for p in postings]
    if not ui.color:  # no clickable titles: show the link, never truncated
        headers.append("Link")
        for row, p in zip(rows, postings):
            row.append(p.url)
    caps = {i: c[2] for i, c in enumerate(columns)}
    # Narrow terminal: who gives up width, in turn, and down to what. The reason is read
    # first, so it stays whole longest; dates are never cut.
    at = {h: i for i, h in enumerate(headers)}
    stages = [("Pay", 14), ("Location", 16), ("Role", 32), ("Company", 12), ("Is it real?", 24),
              ("Can you get it?", 32), ("Role", 24), ("Can you get it?", 22), ("Is it real?", 16),
              ("Location", 10), ("Company", 8)]
    shrink = [(at[h], floor) for h, floor in stages if h in at]
    table = ui.table(headers, rows, max_widths=caps, shrink=shrink, overflow_last=not ui.color)
    lines = [table, ""]
    if verdicts is None and ghosts is None:
        lines.append(ui.summary([("ok", f"{len(postings)} new matching role{'s' if len(postings) != 1 else ''}")])
                     + detail)
    hints = []
    if verdicts is not None:
        counts = {k: sum(1 for p in postings if verdicts[id(p)].verdict == k) for k in VERDICT_MARK}
        parts = [("ok", f"{counts['eligible']} open to you"), ("unclear", f"{counts['unclear']} unclear")]
        if counts["not eligible"] or hidden:
            parts.append(("no", f"{counts['not eligible'] + hidden} not open to you"
                                + (f" ({hidden} hidden)" if hidden else "")))
        lines.append(ui.summary(parts) + ("" if ghosts is not None else detail))
        if hidden:
            hints.append("--show-ineligible lists the roles not open to you, with the reason")
    if ghosts is not None:
        counts = {k: sum(1 for p in postings if ghosts[id(p)].verdict == k) for k in GHOST_MARK}
        parts = [("ok", f"{counts['fresh']} fresh"), ("warn", f"{counts['aging']} aging")]
        if counts["likely ghost"] or hidden_ghosts:
            parts.append(("no", f"{counts['likely ghost'] + hidden_ghosts} likely ghost"
                                + (f" ({hidden_ghosts} hidden)" if hidden_ghosts else "")))
        if counts["unknown"]:
            parts.append(("unclear", f"{counts['unknown']} no date"))
        lines.append(ui.summary(parts) + detail)
        if hidden_ghosts:
            hints.append("--show-ghosts lists the likely ghosts, with the reason")
        elif counts["aging"]:
            hints.append("a ! is a signal, not proof: check the role is still being filled before tailoring a CV")
    if not hints:
        hints.append("role titles are links" if ui.color else "add --format json --with-text for full postings")
    return "\n".join(lines + [ui.hint(h) for h in hints])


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


def main(argv: list[str] | None = None, get_json: Callable[[str], object] | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    if get_json is None:
        get_json = lambda url: http_get_json(url, args.timeout)  # noqa: E731
    candidate = None
    try:
        if args.profile:
            import eligibility
            candidate = eligibility.candidate_from_profile(args.profile)
            args.with_text = True
        if args.snapshot:
            args.with_text = True  # talent-pool wording is in the posting text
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
            postings += fetch_board(board, get_json, with_text=args.with_text)
        except RuntimeError as exc:
            failures += 1
            print(f"warning: {board.company}: {exc}", file=sys.stderr)

    since = date.today() - timedelta(days=args.since) if args.since is not None else None
    selected = select(postings, title=args.title, exclude=args.exclude, location=args.location,
                      since=since, tracked=tracked)
    stats = f"checked {len(boards) - failures} of {len(boards)} boards, {len(postings)} open roles"
    verdicts, hidden, ghosts, hidden_ghosts = None, 0, None, 0
    if candidate is not None:
        verdicts = {id(p): eligibility.check(candidate, p.location, p.description, p.remote) for p in selected}
        if not args.show_ineligible:
            keep = [p for p in selected if verdicts[id(p)].verdict != "not eligible"]
            hidden, selected = len(selected) - len(keep), keep
    if args.snapshot:
        import ghost_radar
        try:  # every posting fetched, not only the ones shown: reposts and shrinking boards need the lot
            ghost_radar.save_snapshot(args.snapshot, [as_dict(p, False) for p in postings])
        except OSError as exc:
            print(f"warning: could not save the snapshot: {exc}", file=sys.stderr)
        history = ghost_radar.load_history(args.snapshot)
        ghosts = {id(p): ghost_radar.check(as_dict(p, True), history) for p in selected}
        if not args.show_ghosts:
            keep = [p for p in selected if ghosts[id(p)].verdict != ghost_radar.GHOST]
            hidden_ghosts, selected = len(selected) - len(keep), keep
        stats += "; " + ghost_radar.history_note(history, short=True)
    # Open to you first, then unclear; within each, fresh first. Stable, so newest first inside that.
    elig_order = {"eligible": 0, "unclear": 1, "not eligible": 2}
    selected.sort(key=lambda p: (elig_order[verdicts[id(p)].verdict] if verdicts else 0,
                                 ghost_radar.ORDER[ghosts[id(p)].verdict] if ghosts else 0))
    print(render(selected, args.format, with_text=args.with_text, stats=stats, verdicts=verdicts, hidden=hidden,
                 ghosts=ghosts, hidden_ghosts=hidden_ghosts))
    if args.format != "table":
        print(stats[0].upper() + stats[1:] + ".", file=sys.stderr)
    return 1 if failures == len(boards) else 0


if __name__ == "__main__":
    sys.exit(main())
