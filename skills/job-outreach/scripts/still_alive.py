"""Check whether the postings of your open applications are still up, gone, reposted or changed.

Read only: it reads the tracker and the postings, and writes and sends nothing.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import threading
import time
import urllib.error
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ghost_radar
from boards import BOARD_HOSTS, Board, Posting, api_url, parse_board, read_companies
from fetch_boards import PER_HOST, WORKERS, fetch_one
from tracker import APPLIED, company_key, normalize, normalize_url, parse_day, read_rows
from ui import Ui, clean_record, utf8_output
from web import FetchError, GetJson, http_get_json, http_get_page

USER_AGENT = "job-outreach-still-alive"
TIMEOUT = 60
STILL_UP, GONE, REPOSTED, CHANGED, UNCHECKED = "still up", "gone", "reposted", "changed", "could not check"

# Sites that show a login or bot wall, so what they answer says nothing about the posting.
WALLED = ("linkedin.com", "indeed.com", "glassdoor.com")
CLOSED_WORDS = ("no longer accepting applications", "no longer available", "no longer open", "position has been filled",
                "role has been filled", "job has expired", "posting has expired", "position is closed",
                "job is closed", "job not found")
LOGIN_PATHS = ("login", "log-in", "signin", "sign-in", "sign_in", "authwall")

GetPage = Callable[[str], tuple[str, str]]  # url to (final url, text)


# ---------- saved history ----------

def saved_rows(directory: Path) -> list[tuple[str, dict[str, str]]]:
    """Every (day, row) in the board snapshots, oldest first."""
    if not directory.is_dir():
        return []
    out = []
    for path in sorted(directory.iterdir()):
        if m := ghost_radar.SNAPSHOT_NAME.match(path.name):
            with path.open(encoding="utf-8", newline="") as fh:
                out += [(m.group(1), clean_record({k: v or "" for k, v in row.items() if isinstance(k, str)}))
                        for row in csv.DictReader(fh)]
    return out


def baseline(history: list[tuple[str, dict[str, str]]], job_id: str, sent: str) -> dict[str, str]:
    """The posting as saved when you applied: the last snapshot up to then, else the first one after."""
    mine = [(day, row) for day, row in history if row.get("id", "").lower() == job_id]
    before = [row for day, row in mine if sent and day <= sent]
    return before[-1] if before else (mine[0][1] if mine else {})


# ---------- the board ----------

def job_of(link: str) -> tuple[Board, str] | None:
    """The board and posting id a link on a job board names; the id is "" if it names no posting."""
    try:
        parts = urlsplit(link)
        if parts.netloc.lower() not in BOARD_HOSTS:
            return None
        board = parse_board(link)
    except ValueError:
        return None
    segments = [s for s in parts.path.split("/") if s]
    query = parse_qs(parts.query)
    if board.ats == "greenhouse":
        after = segments[segments.index("jobs") + 1:] if "jobs" in segments else []
        job_id = (after or query.get("gh_jid") or query.get("token") or [""])[0]
    else:
        job_id = segments[1] if len(segments) > 1 else ""
    return board, job_id.lower()


class Boards:
    """Each board is fetched once: its postings and the ids it holds but does not list, or why not."""

    def __init__(self, get_json: GetJson, sleep: Callable[[float], None]) -> None:
        self.get_json, self.sleep = get_json, sleep
        self.seen: dict[tuple[str, str], tuple[list[Posting], set[str]] | str] = {}

    def read(self, board: Board) -> tuple[list[Posting], set[str]] | str:
        key = (board.ats, board.slug.lower())
        if key not in self.seen:
            self.seen[key] = self._fetch(board)
        return self.seen[key]

    def _fetch(self, board: Board) -> tuple[list[Posting], set[str]] | str:
        raw: list = []

        def keep(url: str):
            raw.append(self.get_json(url))
            return raw[-1]

        try:
            postings = fetch_one(board, keep, with_text=True, sleep=self.sleep)
            data = raw[-1]
            jobs = data if board.ats.startswith("lever") else data.get("jobs")
            if not isinstance(jobs, list):  # an error reply must not read as an empty board
                return "the board's reply was not a list of jobs"
            unlisted = {str(j.get("id", "")).lower() for j in jobs if j.get("isListed") is False}
        except FetchError as exc:
            return str(exc)
        except Exception:  # noqa: BLE001 - an odd reply is "could not check", never a crash or "gone"
            return "the board's reply could not be read"
        return postings, unlisted


def _places(location: str) -> set[str]:
    return {ghost_radar.role_key("", "", part)[2] for part in (location or "").split(";")} - {""}


def _title(title: str) -> str:
    return ghost_radar.role_key("", title, "")[1]


def changes(saved: dict[str, str], now: Posting) -> list[str]:
    """What differs from the saved posting. A field that was not saved, or is now blank, cannot differ."""
    out = []
    old, new = saved.get("title", ""), now.title
    if old and new and _title(old) != _title(new):
        out.append(f"title was \"{old}\", now \"{new}\"")
    old, new = saved.get("location", ""), now.location
    if old and new and _places(old) != _places(new):
        out.append(f"location was \"{old}\", now \"{new}\"")
    old, new = saved.get("salary", ""), now.salary
    if old and new and normalize(old) != normalize(new):
        out.append(f"pay was \"{old}\", now \"{new}\"")
    return out


def judge_listed(now: Posting, saved: dict[str, str], row: dict[str, str]) -> tuple[str, str, str]:
    """(answer, reason, new link) for a posting still on the board under its own id."""
    was = saved.get("posted") or (row.get("Posted", "") if parse_day(row.get("Posted", "")) else "")
    if was and now.posted and now.posted > was[:10]:
        return REPOSTED, f"same posting, date moved from {was[:10]} to {now.posted}", now.url
    if differs := changes(saved, now):
        return CHANGED, "; ".join(differs), ""
    if not saved:
        return STILL_UP, "on the board; no saved copy to compare for changes", ""
    return STILL_UP, "on the board, same as saved", ""


def judge_missing(job_id: str, postings: list[Posting], saved: dict[str, str], row: dict[str, str],
                  history: list[tuple[str, dict[str, str]]]) -> tuple[str, str, str]:
    """(answer, reason, new link) for an id the board no longer lists."""
    title = saved.get("title") or row["Role"]
    location = saved.get("location", "")
    sent = row.get("Sent", "")[:10] if parse_day(row.get("Sent", "")) else ""
    mine = [day for day, r in history if r.get("id", "").lower() == job_id]

    def new_since(p: Posting) -> bool:
        if sent and p.posted and p.posted < sent:
            return False  # already up when you applied: another opening, not a repost
        theirs = [day for day, r in history if r.get("id", "").lower() == p.id.lower()]
        return not (mine and theirs) or (theirs[0] > mine[0] and theirs[0] >= mine[-1])

    same = [p for p in postings if _title(p.title) == _title(title)
            and (not location or _places(p.location) == _places(location)) and new_since(p)]
    if same and (location or len(same) == 1):
        p = max(same, key=lambda p: p.posted)
        note = "" if location else " (no saved location to compare)"
        return REPOSTED, f"old posting is off the board; \"{p.title}\" is up under a new id{note}", p.url
    reason = "the board answered and this posting is not on it"
    if same:
        reason += f"; {len(same)} postings with this title are up, check if one is the same role"
    return GONE, reason, ""


def check_board(candidates: list[tuple[Board, str]], row: dict[str, str], boards: Boards,
                history: list[tuple[str, dict[str, str]]]) -> tuple[str, str, str]:
    job_id = candidates[0][1]
    saved = baseline(history, job_id, row.get("Sent", "")[:10])
    listed: list[Posting] = []
    failed = ""
    for board, _ in candidates:
        result = boards.read(board)
        if isinstance(result, str):
            failed = result
            continue
        postings, unlisted = result
        for p in postings:
            if p.id.lower() == job_id:
                return judge_listed(p, saved, row)
        if job_id in unlisted:
            return UNCHECKED, "the board holds this posting but no longer lists it; open the link", ""
        listed += postings
    if failed:
        return UNCHECKED, failed, ""
    return judge_missing(job_id, listed, saved, row, history)


# ---------- any other page ----------

def check_page(link: str, role: str, get_page: GetPage) -> tuple[str, str, str]:
    """A page outside the job board APIs. Gone only on a 410, or a 404 from a site that otherwise answers."""
    parts = urlsplit(link)
    host = (parts.hostname or "").lower()
    if any(host == site or host.endswith("." + site) for site in WALLED):
        return UNCHECKED, f"{host} needs a login to read; open it yourself", ""
    try:
        final, text = get_page(link)
    except urllib.error.HTTPError as exc:
        if exc.code == 410:
            return GONE, "the page answers 410 Gone", ""
        if exc.code == 404 and parts.path.strip("/"):
            try:
                get_page(f"{parts.scheme}://{parts.netloc}/")
            except Exception:  # noqa: BLE001
                return UNCHECKED, "HTTP 404, and the site's home page could not be read either", ""
            return GONE, "the page answers 404 while the rest of the site loads", ""
        return UNCHECKED, f"HTTP {exc.code}", ""
    except Exception as exc:  # noqa: BLE001 - any failure to read is "could not check"
        return UNCHECKED, f"could not read the page: {getattr(exc, 'reason', exc)}", ""
    if any(word in urlsplit(final).path.lower() for word in LOGIN_PATHS):
        return UNCHECKED, "the link leads to a login page", ""
    page = " ".join(text.split()).lower()
    if said := next((words for words in CLOSED_WORDS if words in page), ""):
        return UNCHECKED, f"the page reads but says \"{said}\"; open it to see", ""
    if not role or normalize(role) not in page:
        return UNCHECKED, "the page reads but does not show the role title", ""
    return STILL_UP, "the page reads and shows the role title", ""


# ---------- all open applications ----------

def check_applications(folder: str | Path, get_json: GetJson | None = None, get_page: GetPage | None = None,
                       sleep: Callable[[float], None] = time.sleep) -> list[dict[str, str]]:
    """One answer per sent, not closed, row of Targets, in the table's order. Writes nothing.

    Sites are read at the same time. Applications on the same board or site wait for each other, so a board
    is still fetched once, and one job site gets at most PER_HOST requests at once.
    """
    folder = Path(folder)
    get_json = get_json or (lambda url: http_get_json(url, USER_AGENT, TIMEOUT))
    get_page = get_page or (lambda url: http_get_page(url, USER_AGENT, TIMEOUT))
    rows = [r for r in read_rows(str(folder / "targets.csv")) if r["Status"].lower() in APPLIED]
    history = saved_rows(folder / "board-history")
    try:
        watched = read_companies(str(folder / "companies.csv"))
    except (OSError, ValueError):
        watched = []  # optional: it only helps with links on a company's own site
    boards = Boards(get_json, sleep)
    saved_at: dict[str, dict[str, str]] = {}  # the first saved row for each posting link
    for _, r in history:
        if r.get("id") and r.get("url"):
            saved_at.setdefault(r["url"], r)
    saved_at = {normalize_url(url): r for url, r in reversed(saved_at.items())}  # reversed: the first one wins

    def look(row: dict[str, str]) -> tuple[str, str, Callable[[], tuple[str, str, str]]]:
        """(the site asked, what must wait for each other there, the check itself). No network yet."""
        link = row.get("Link", "")
        try:
            parts = urlsplit(link)
        except ValueError:  # such as "https://[company].com", left from a template
            return "", "", lambda: (UNCHECKED, "the saved link is not a valid web address", "")
        found = job_of(link)
        candidates = [found] if found and found[1] else []
        if not found:  # a company's own site: use its watched board when the posting id is known
            own = [b for b in watched if company_key(b.company) == company_key(row["Company"])]
            jid = parse_qs(parts.query).get("gh_jid", [""])[0]
            candidates = [(b, jid) for b in own if jid and b.ats == "greenhouse"]
            if not candidates and (saved := saved_at.get(normalize_url(link))):
                candidates = [(b, saved["id"].lower()) for b in own if b.ats == saved.get("ats")]
        if parts.scheme.lower() not in ("http", "https"):
            return "", "", lambda: (UNCHECKED, "no web link saved for this application", "")
        if candidates:
            board = candidates[0][0]
            return (urlsplit(api_url(board)).netloc.lower(), f"{board.ats}:{board.slug.lower()}",
                    lambda: check_board(candidates, row, boards, history))
        site = parts.netloc.lower()
        if site in BOARD_HOSTS:
            return "", "", lambda: (UNCHECKED, "the link does not name one posting", "")
        return site, site, lambda: check_page(link, row["Role"], get_page)

    jobs = [look(row) for row in rows]
    limits = {site: threading.Semaphore(PER_HOST) for site, _, _ in jobs}
    turns = {group: threading.Lock() for _, group, _ in jobs}

    def one(job: tuple[str, str, Callable[[], tuple[str, str, str]]]) -> tuple[str, str, str]:
        site, group, check = job
        with turns[group], limits[site]:
            return check()

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        answers = list(pool.map(one, jobs))
    return [clean_record({"company": row["Company"], "role": row["Role"], "status": row["Status"],
                          "link": row.get("Link", ""), "answer": answer[0], "reason": answer[1], "new_link": answer[2]})
            for row, answer in zip(rows, answers)]


# ---------- output ----------

MARK = {STILL_UP: "ok", CHANGED: "warn", REPOSTED: "warn", GONE: "no", UNCHECKED: "unclear"}


def render_table(results: list[dict[str, str]], ui: Ui) -> str:
    if not results:
        return "No open applications to check."
    rows = [[ui.status_cell(MARK[r["answer"]], f"{r['answer']}: {r['reason']}"),
             ui.link_cell(r["role"], r["new_link"] or r["link"]), r["company"]]
            + ([] if ui.color else [r["new_link"] or r["link"]]) for r in results]
    headers = ["Posting", "Role", "Company"] + ([] if ui.color else ["Link"])
    return ui.table(headers, rows, max_widths={0: 70, 1: 40, 2: 20}, shrink=[(1, 28), (2, 12), (0, 30)],
                    overflow_last=not ui.color)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Are the postings of your open applications still up?")
    ap.add_argument("--tracker", required=True, help="the local tracker folder")
    ap.add_argument("--format", choices=["table", "json"], default="table")
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None, get_page: GetPage | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    try:
        results = check_applications(args.tracker, get_json, get_page)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(results, indent=2, ensure_ascii=False) if args.format == "json" else render_table(results, Ui()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
