"""Match postings against the Targets table."""

from __future__ import annotations

import csv
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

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
