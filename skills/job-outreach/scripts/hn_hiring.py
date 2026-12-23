"""Search the Hacker News "Ask HN: Who is hiring?" thread for matching job posts.

Finds the latest thread (or the one for --month) through the public HN Algolia
API, runs each query, keeps only top-level comments (the job posts) and skips
posts already in the Targets table. Standard library only.

Queries come from --query and/or the profile's HN queries list:

    HN "Who is hiring" queries (one per line):

    - remote worldwide
    - visa sponsorship

Example:

    python hn_hiring.py --profile profile.md --targets targets.csv --exclude "US only"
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
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_boards import _norm, _norm_url, read_tracked, utf8_output  # noqa: E402
from ui import strip_control_chars  # noqa: E402

API = "https://hn.algolia.com/api/v1"
USER_AGENT = "job-outreach-hn-helper"
TIMEOUT = 30
HITS_PER_PAGE = 500
THREAD_PREFIX = "Ask HN: Who is hiring?"
PROFILE_HEADING = re.compile(r'hn\s+"?who is hiring"?\s+queries', re.IGNORECASE)


@dataclass
class Thread:
    id: str
    title: str
    created: str


@dataclass
class Post:
    id: str
    company: str
    headline: str
    posted: str
    url: str
    author: str
    queries: list[str] = field(default_factory=list)
    tracked_company: bool = False
    text: str = ""


# ---------- inputs ----------

def read_profile_queries(path: str) -> list[str]:
    """Read the bullet list under the 'HN "Who is hiring" queries' line in profile.md."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        if PROFILE_HEADING.search(line):
            queries = []
            for item in lines[i + 1:]:
                stripped = item.strip()
                if not stripped:
                    if queries:
                        break
                    continue
                if not re.match(r"[-*]\s", stripped):
                    break
                query = stripped[2:].strip()
                if query and not query.startswith("#"):
                    queries.append(query)
            return queries
    return []


def parse_month(value: str) -> str:
    """'2026-12' -> 'December 2026'."""
    try:
        return datetime.strptime(value, "%Y-%m").strftime("%B %Y")
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM, got {value!r}") from None


# ---------- text helpers ----------

def html_to_text(raw: str) -> str:
    text = re.sub(r"<p>|<br\s*/?>", "\n", raw or "", flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def headline_and_company(text: str) -> tuple[str, str]:
    """HN convention: first line is 'Company | Role | Location | ...'."""
    first = text.split("\n", 1)[0].strip()
    headline = first if len(first) <= 200 else first[:197] + "..."
    company = re.split(r"\s*\|\s*|\s+[–—-]\s+|\s+\(", first, maxsplit=1)[0].strip()
    return headline, company[:80]


# ---------- API ----------

def http_get_json(url: str, timeout: float = TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _get(get_json, path: str, params: dict):
    url = f"{API}/{path}?{urlencode(params)}"
    try:
        return get_json(url)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} from {url}") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"could not reach {url}: {getattr(exc, 'reason', exc)}") from None
    except json.JSONDecodeError:
        raise RuntimeError(f"unexpected non-JSON response from {url}") from None


def find_thread(get_json, month: str | None = None) -> Thread:
    """Latest 'Who is hiring?' thread, or the one titled with `month` ('December 2026')."""
    data = _get(get_json, "search_by_date", {"tags": "story,author_whoishiring", "hitsPerPage": 50})
    for hit in data.get("hits", []):
        title = hit.get("title", "")
        if title.startswith(THREAD_PREFIX) and (month is None or f"({month})" in title):
            return Thread(str(hit["objectID"]), title, (hit.get("created_at") or "")[:10])
    wanted = f" for {month}" if month else ""
    raise RuntimeError(f"no 'Who is hiring?' thread found{wanted}")


def search_thread(get_json, thread_id: str, query: str) -> list[dict]:
    hits, page = [], 0
    while True:
        data = _get(get_json, "search", {"tags": f"comment,story_{thread_id}", "query": query,
                                         "hitsPerPage": HITS_PER_PAGE, "page": page})
        hits += data.get("hits", [])
        page += 1
        if page >= data.get("nbPages", 0):
            return hits


# ---------- selecting ----------

def collect(get_json, thread: Thread, queries: list[str], *, require=(), exclude=(),
            tracked: tuple[set, set] = (set(), set())) -> list[Post]:
    links, pairs = tracked
    tracked_companies = {company for company, _ in pairs}
    posts: dict[str, Post] = {}
    for query in queries:
        for hit in search_thread(get_json, thread.id, query):
            if str(hit.get("parent_id")) != thread.id:  # replies, not job posts
                continue
            post_id = str(hit["objectID"])
            if post_id in posts:
                posts[post_id].queries.append(query)
                continue
            text = strip_control_chars(html_to_text(hit.get("comment_text", "")))
            low = _norm(text)
            if any(_norm(k) not in low for k in require) or any(_norm(k) in low for k in exclude):
                continue
            url = f"https://news.ycombinator.com/item?id={post_id}"
            if _norm_url(url) in links:
                continue
            headline, company = headline_and_company(text)
            posts[post_id] = Post(post_id, company, headline, (hit.get("created_at") or "")[:10], url,
                                  hit.get("author", ""), [query], _norm(company) in tracked_companies, text)
    # Posts matching more queries first, then newest first.
    return sorted(posts.values(), key=lambda p: (len(p.queries), p.posted), reverse=True)


# ---------- output ----------

FIELDS = ["company", "headline", "posted", "url", "queries", "tracked_company", "author", "id"]


def render(posts: list[Post], thread: Thread, fmt: str, full: bool) -> str:
    if fmt == "json":
        rows = [asdict(p) if full else {k: v for k, v in asdict(p).items() if k != "text"} for p in posts]
        return json.dumps({"thread": asdict(thread), "posts": rows}, indent=2)
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=FIELDS + (["text"] if full else []), lineterminator="\n",
                                extrasaction="ignore")
        writer.writeheader()
        for p in posts:
            row = asdict(p)
            row["queries"] = "; ".join(p.queries)
            writer.writerow(row)
        return buf.getvalue().rstrip("\n")
    lines = [f"{thread.title}  https://news.ycombinator.com/item?id={thread.id}", ""]
    if not posts:
        return "\n".join(lines + ["No new matching posts."])
    for p in posts:
        flag = "  [company already tracked]" if p.tracked_company else ""
        lines.append(f"{p.posted}  {p.headline}{flag}")
        lines.append(f"            matched: {', '.join(p.queries)}")
        lines.append(f"            {p.url}")
        if full:
            lines += [f"            | {line}" for line in p.text.splitlines()]
    lines.append(f"\n{len(posts)} new matching post(s).")
    return "\n".join(lines)


# ---------- CLI ----------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description='Search the HN "Who is hiring?" thread.')
    ap.add_argument("--query", action="append", default=[], help="search query (repeatable)")
    ap.add_argument("--profile", help='profile.md with an HN "Who is hiring" queries list')
    ap.add_argument("--targets", help="Targets CSV; posts already tracked are skipped")
    ap.add_argument("--require", action="append", default=[], help="post must contain this (repeatable, all)")
    ap.add_argument("--exclude", action="append", default=[], help="drop posts containing this (repeatable)")
    ap.add_argument("--month", type=parse_month, metavar="YYYY-MM", help="thread month (default latest)")
    ap.add_argument("--thread", help="thread id, skips the lookup")
    ap.add_argument("--full", action="store_true", help="include the full post text")
    ap.add_argument("--format", choices=["table", "csv", "json"], default="table")
    ap.add_argument("--timeout", type=float, default=TIMEOUT, help=f"seconds per request (default {TIMEOUT})")
    return ap


def main(argv: list[str] | None = None, get_json: Callable[[str], object] | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    if get_json is None:
        get_json = lambda url: http_get_json(url, args.timeout)  # noqa: E731
    try:
        queries = list(args.query) + (read_profile_queries(args.profile) if args.profile else [])
        tracked = read_tracked(args.targets) if args.targets else (set(), set())
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    queries = list(dict.fromkeys(q for q in queries if q.strip()))
    if not queries:
        print('error: no queries; use --query or add an HN "Who is hiring" queries list to the profile',
              file=sys.stderr)
        return 2

    try:
        thread = Thread(args.thread, f"HN thread {args.thread}", "") if args.thread else find_thread(get_json, args.month)
        posts = collect(get_json, thread, queries, require=args.require, exclude=args.exclude, tracked=tracked)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(render(posts, thread, args.format, args.full))
    print(f"Ran {len(queries)} quer{'y' if len(queries) == 1 else 'ies'} on {thread.title}.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
