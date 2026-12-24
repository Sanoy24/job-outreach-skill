"""Read the Targets table, and match postings against it."""

from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from ui import clean_record

Tracked = tuple[set[str], set[tuple[str, str]]]  # links, and (company, role) pairs


def normalize(text: str) -> str:
    return " ".join((text or "").lower().split())


ID_PARAMS = ("id", "gh_jid")  # query params that identify a posting (HN items, embedded Greenhouse jobs)


def normalize_url(url: str) -> str:
    """Compare URLs by host and path, keeping only query params that identify a posting."""
    parts = urlsplit((url or "").strip().lower())
    keep = [f"{k}={v}" for k, v in parse_qsl(parts.query) if k in ID_PARAMS]
    base = f"{parts.netloc.removeprefix('www.')}{parts.path}".rstrip("/")
    return f"{base}?{'&'.join(keep)}" if keep else base


def read_tracked(path: str) -> Tracked:
    """Links and (company, role) pairs already in the Targets table."""
    links: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row.get("Link"):
                links.add(normalize_url(row["Link"]))
            if row.get("Company") and row.get("Role"):
                pairs.add((normalize(row["Company"]), normalize(row["Role"])))
    return links, pairs


# How a Contact cell says the person is reached, first match wins.
CHANNELS = (
    ("form only", re.compile(r"\bform[ -]only\b", re.IGNORECASE)),
    ("warm intro", re.compile(r"\bwarm\b|\bintro\b|\breferr", re.IGNORECASE)),
    ("email", re.compile(r"@\w|\be-?mail\b", re.IGNORECASE)),
    ("LinkedIn", re.compile(r"\blinkedin\b|\bDM\b|\bconnection note\b", re.IGNORECASE)),
)


def contact_channel(contact: str) -> str:
    """The channel a Contact cell describes, "other" if it names none, or "" if it is empty."""
    if not contact.strip():
        return ""
    return next((name for name, pattern in CHANNELS if pattern.search(contact)), "other")


def read_rows(path: str) -> list[dict[str, str]]:
    """Every Targets row with a company, as trimmed text without control codes."""
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = {"Company", "Role", "Status"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: not a Targets table (no {', '.join(sorted(missing))} column)")
        rows = [{k: (v or "").strip() for k, v in clean_record(row).items() if isinstance(k, str)} for row in reader]
    return [row for row in rows if row["Company"]]


def parse_day(text: str) -> date | None:
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None
