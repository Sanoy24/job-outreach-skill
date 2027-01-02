"""Read open roles from the public Ashby, Greenhouse and Lever job board APIs."""

from __future__ import annotations

import csv
import html
import re
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit

import injection
from ui import clean_record
from web import FetchError, GetJson, fetch_json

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
    "boards.eu.greenhouse.io": "greenhouse",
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
    warnings: list[dict] = field(default_factory=list)  # injection.find() results: show them, never follow them


def parse_board(spec: str, company: str = "") -> Board:
    """Turn a careers URL or ats:slug into a Board."""
    spec = spec.strip()
    if "://" in spec:
        parts = urlsplit(spec)
        ats = BOARD_HOSTS.get(parts.netloc.lower())
        segments = [s for s in parts.path.split("/") if s]
        if ats is None or not segments:
            raise ValueError(f"not a supported job board URL: {spec}")
        slug = unquote(segments[0])  # "Scale%20Up" is the board "Scale Up"
        if ats == "greenhouse" and slug == "embed":  # boards.greenhouse.io/embed/job_board?for=slug
            match = re.search(r"(?:^|&)for=([^&]+)", parts.query)
            if not match:
                raise ValueError(f"cannot find board slug in: {spec}")
            slug = unquote(match.group(1))
    else:
        ats, sep, slug = spec.partition(":")
        ats = ats.strip().lower()
        slug = slug.strip()
        if not sep or ats not in API_URLS or not slug:
            raise ValueError(f"expected a board URL or one of {', '.join(API_URLS)}:slug, got {spec!r}")
    return Board(company=company.strip() or slug, ats=ats, slug=slug)


def read_companies(path: str) -> list[Board]:
    boards = []
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        for line_no, row in enumerate(csv.DictReader(f), start=2):
            spec = (row.get("board") or "").strip()
            if not spec or spec.startswith("#"):
                continue
            try:
                boards.append(parse_board(spec, row.get("company") or ""))
            except ValueError as exc:
                raise ValueError(f"{path}:{line_no}: {exc}") from exc
    return boards


def _day(value: object) -> str:
    if isinstance(value, (int, float)):  # Lever: milliseconds since epoch
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).date().isoformat()
    if isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}", value):
        return value[:10]
    return ""


BLOCK_TAGS = re.compile(r"<\s*(?:br|/?(?:p|div|h[1-6]|ul|ol|table|tr|section|article|blockquote)|/(?:td|th))(?:\s[^<>]*)?/?>",
                        re.IGNORECASE)


def html_to_text(raw: str, escaped: bool = False) -> str:
    """HTML (Greenhouse sends it HTML-escaped once more) to plain text with line breaks."""
    text = html.unescape(raw or "") if escaped else (raw or "")
    text = re.sub(r"<\s*li[^>]*>", "\n- ", text, flags=re.IGNORECASE)
    text = BLOCK_TAGS.sub("\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    lines = [" ".join(line.split()) for line in text.splitlines()]
    out: list[str] = []
    blank = False
    for line in lines:
        if line:
            out.append(line)
            blank = False
        elif not blank and out:
            out.append("")
            blank = True
    return "\n".join(out).strip()


def text_warnings(raw: str, plain: str) -> list[dict]:
    """What injection.find sees in the posting's HTML, where hidden elements still show, and in its plain text."""
    lines = re.sub(r"(?=<\s*li\b)", "\n", raw or "", flags=re.IGNORECASE)  # role lines must start a line
    found = injection.find(BLOCK_TAGS.sub(lambda m: m.group() + "\n", lines))
    kinds = {f["kind"] for f in found}
    return found + [f for f in injection.find(plain) if f["kind"] not in kinds]


def _money(amount: float) -> str:
    return f"{amount:,.0f}"


def _join(locations: Iterable[str]) -> str:
    seen: list[str] = []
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
        raw = job.get("descriptionHtml") or ""
        text = (job.get("descriptionPlain") or "").strip() or html_to_text(raw)
        postings.append(Posting(board.company, job.get("title", "").strip(), location, remote,
                                _day(job.get("publishedAt")), job.get("jobUrl") or job.get("applyUrl", ""), board.ats,
                                id=str(job.get("id", "")), salary=pay, description=text,
                                warnings=text_warnings(raw, text)))
    return postings


def _greenhouse_pay(ranges: list[dict] | None) -> str:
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
        raw = html.unescape(job.get("content") or "")
        text = html_to_text(raw)
        postings.append(Posting(board.company, job.get("title", "").strip(), location.strip(),
                                "remote" in location.lower(),
                                _day(job.get("first_published") or job.get("updated_at")),
                                job.get("absolute_url", ""), board.ats,
                                id=str(job.get("id", "")), salary=_greenhouse_pay(job.get("pay_input_ranges")),
                                description=text, warnings=text_warnings(raw, text)))
    return postings


def parse_lever(data: list, board: Board) -> list[Posting]:
    postings = []
    for job in data:
        cats = job.get("categories") or {}
        location = _join(cats.get("allLocations") or [cats.get("location", "")])
        remote = str(job.get("workplaceType", "")).lower() == "remote" or "remote" in location.lower()
        sections = [job.get("descriptionPlain") or html_to_text(job.get("description", ""))]
        raw = [job.get("description") or ""]
        for item in job.get("lists") or []:
            raw.append(f"<h3>{item.get('text', '')}</h3><ul>{item.get('content', '')}</ul>")
        raw.append(job.get("additional") or "")
        for item in job.get("lists") or []:
            sections.append(f"{item.get('text', '').strip()}\n{html_to_text(item.get('content', ''))}".strip())
        sections.append(job.get("additionalPlain") or html_to_text(job.get("additional", "")))
        pay = job.get("salaryRange") or {}
        salary = ""
        if pay.get("min") is not None and pay.get("max") is not None:
            interval = str(pay.get("interval", "")).replace("-salary", "").replace("-", " ")
            salary = f"{pay.get('currency', '')} {_money(pay['min'])}-{_money(pay['max'])} {interval}".strip()
        text = "\n\n".join(x.strip() for x in sections if x and x.strip())
        postings.append(Posting(board.company, job.get("text", "").strip(), location, remote,
                                _day(job.get("createdAt")), job.get("hostedUrl", ""), board.ats,
                                id=str(job.get("id", "")), salary=salary,
                                description=text, warnings=text_warnings("\n".join(raw), text)))
    return postings


PARSERS: dict[str, Callable[[Any, Board], list[Posting]]] = {
    "ashby": parse_ashby, "greenhouse": parse_greenhouse, "lever": parse_lever, "lever-eu": parse_lever,
}


def api_url(board: Board, with_text: bool = False) -> str:
    url = API_URLS[board.ats].format(slug=quote(board.slug, safe=""))
    extra = TEXT_PARAMS[board.ats] if with_text else ""
    if extra:
        url += ("&" if "?" in url else "?") + extra
    return url


def fetch_board(board: Board, get_json: GetJson, with_text: bool = False) -> list[Posting]:
    try:
        data = fetch_json(get_json, api_url(board, with_text))
    except FetchError as exc:
        if exc.status == 404:
            raise FetchError(f"board not found, check the slug ({board.ats}:{board.slug})", 404) from exc
        raise
    return [Posting(**clean_record(asdict(p))) for p in PARSERS[board.ats](data, board)]
