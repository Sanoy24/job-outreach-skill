"""When did the company itself post this job? Job feeds and copies show a later date, which hides an old posting."""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ghost_radar import say_age
from shortlist import LATE_DAYS
from still_alive import Boards, GetPage, job_of
from tracker import parse_day
from ui import Ui, utf8_output
from web import FetchError, GetJson, fetch_json, http_get_json, http_get_page

USER_AGENT = "job-outreach-posted-date"
TIMEOUT = 30
COPIES = ("arbeitnow.com", "arbeitnow.co.uk", "arbeitnow.nl", "arbeitnow.fr", "arbeitnow.ch", "himalayas.app", "jobicy.com",
          "linkedin.com", "indeed.com", "glassdoor.com", "remoteok.com", "remotive.com", "weworkremotely.com", "wellfound.com",
          "builtin.com", "ycombinator.com")
DATE_POSTED = re.compile(r'["\']?datePosted["\']?\s*(?:[:=]|content=)\s*["\'](\d{4}-\d{1,2}-\d{1,2})')  # schema.org JobPosting


class NotFound(RuntimeError):
    """No date, with the reason to show the user."""


def _host(link: str) -> str:
    return (urlsplit(link).hostname or "").lower()


def is_copy(link: str) -> bool:
    host = _host(link)
    return any(host == site or host.endswith("." + site) for site in COPIES)


def _board_date(link: str, get_json: GetJson) -> str | None:
    """From the Ashby, Greenhouse or Lever board the link names; None for any other link."""
    job = job_of(link)
    if not job:
        return None
    board, job_id = job
    if not job_id:
        raise NotFound("the link names a board, not one job")
    listed = Boards(get_json, time.sleep).read(board)
    if isinstance(listed, str):
        raise NotFound(listed)
    posting = next((p for p in listed[0] if p.id.lower() == job_id), None)
    if not posting:
        raise NotFound("the job is not on the company's board any more")
    return posting.posted


def _site_date(link: str, get_json: GetJson, get_page: GetPage) -> str:
    host, path = _host(link), [s for s in urlsplit(link).path.split("/") if s]
    if host == "apply.workable.com" and "j" in path[:-1]:
        account, code = path[0], path[path.index("j") + 1]
        return str(fetch_json(get_json, f"https://apply.workable.com/api/v1/accounts/{account}/jobs/{code}").get("published") or "")
    if host.endswith(".recruitee.com") and len(path) >= 2 and path[0] == "o":
        offers = fetch_json(get_json, f"https://{host}/api/offers/").get("offers") or []
        return next((str(o.get("published_at") or "") for o in offers if o.get("slug") == path[1]), "")
    if re.search(r"\.jobs\.personio\.(?:de|com)$", host) and len(path) >= 2 and path[0] == "job":
        _, xml = get_page(f"https://{host}/xml")
        for position in re.findall(r"<position>(.*?)</position>", xml, re.DOTALL):
            if re.search(rf"<id>\s*{re.escape(path[1])}\s*</id>", position):
                created = re.search(r"<createdAt>\s*([\d-]+)", position)
                return created.group(1) if created else ""
        return ""
    days = [d for d in map(parse_day, DATE_POSTED.findall(get_page(link)[1].replace('\\"', '"'))) if d]
    return min(days).isoformat() if days else ""


def posted_date(link: str, get_json: GetJson, get_page: GetPage) -> date:
    """The company's own date for a job. Raises NotFound when there is none."""
    if is_copy(link):
        raise NotFound(f"{_host(link)} is a copy; find the job on the company's own careers page and pass that link")
    try:
        text = _board_date(link, get_json)
        found = parse_day(_site_date(link, get_json, get_page) if text is None else text)
    except FetchError as exc:
        raise NotFound(str(exc)) from exc
    except urllib.error.HTTPError as exc:
        raise NotFound(f"HTTP {exc.code}") from exc
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        raise NotFound(f"could not read the page: {getattr(exc, 'reason', exc)}") from exc
    if not found:
        raise NotFound("the page does not state a date")
    return found


def check(link: str, today: date, get_json: GetJson, get_page: GetPage) -> dict:
    try:
        posted = posted_date(link, get_json, get_page)
    except NotFound as exc:
        return {"link": link, "posted": "", "days": None, "late": None, "reason": str(exc)}
    days = max(0, (today - posted).days)
    return {"link": link, "posted": posted.isoformat(), "days": days, "late": days > LATE_DAYS, "reason": ""}


def main(argv: list[str] | None = None, get_json: GetJson | None = None, get_page: GetPage | None = None) -> int:
    ap = argparse.ArgumentParser(description="When the company itself posted a job, from its own board or careers page.")
    ap.add_argument("link", nargs="+", help="the job on the company's own board or site, not on a job feed")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--today", help=argparse.SUPPRESS)  # YYYY-MM-DD, for tests
    args = ap.parse_args(argv)
    utf8_output()
    today = date.fromisoformat(args.today) if args.today else date.today()
    get_json = get_json or (lambda url: http_get_json(url, USER_AGENT, TIMEOUT))
    get_page = get_page or (lambda url: http_get_page(url, USER_AGENT, TIMEOUT))
    results = [check(link, today, get_json, get_page) for link in args.link]
    if args.format == "json":
        print(json.dumps(results, indent=2))
    else:
        ui = Ui()
        for r in results:
            mark = "unclear" if not r["posted"] else "warn" if r["late"] else "ok"
            text = (f"{r['posted']}, {say_age(r['days'])} ago" + (", late" if r["late"] else "")) if r["posted"] else r["reason"]
            print(f"{ui.marker(mark)} {text}  {r['link']}")
    return 0 if all(r["posted"] for r in results) else 3


if __name__ == "__main__":
    sys.exit(main())
