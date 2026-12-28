"""Download the career-ops employer registry and keep the boards this skill can read.

The registry (https://github.com/career-ops-hq/career-ops/tree/main/employers) is an open list of
company job boards, licensed CC BY 4.0. This script keeps its Ashby, Greenhouse and Lever rows, drops
retired ones and duplicates, and saves them as a companies CSV that fetch_boards.py --companies reads.
A saved copy younger than --max-age days is reused instead of downloading again.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ui import utf8_output
from web import FetchError, GetJson, fetch_json, http_get_json, http_get_page

USER_AGENT = "job-outreach-registry"
TIMEOUT = 30
LISTING_URL = "https://api.github.com/repos/career-ops-hq/career-ops/contents/employers/boards/{ats}"
CREDIT = ("Board list: career-ops employer registry, CC BY 4.0, by Santiago Fernández de Valderrama "
          "and contributors (https://github.com/career-ops-hq/career-ops/tree/main/employers).")
READABLE = ("ashby", "greenhouse", "lever")
FIELDS = ["company", "board", "careers_url", "added"]
DEFAULT_OUT = "board-registry.csv"
MAX_AGE_DAYS = 7
WORKERS = 8  # files downloaded at once, all from one host

GetText = Callable[[str], str]


def to_row(entry: dict) -> dict[str, str] | None:
    """One registry line as a companies CSV row, or None if this skill cannot read that board."""
    ats, slug = str(entry.get("ats", "")).lower(), str(entry.get("board", "")).strip()
    if ats not in READABLE or not slug or entry.get("retired"):
        return None
    if ats == "lever" and entry.get("region") == "eu":
        ats = "lever-eu"
    # Greenhouse EU boards are served by the same API as US ones, so they stay "greenhouse".
    return {"company": str(entry.get("name") or slug).strip(), "board": f"{ats}:{slug}",
            "careers_url": str(entry.get("careers_url", "")).strip(), "added": str(entry.get("added", ""))}


def parse_lines(text: str) -> Iterable[dict]:
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict):
            yield entry


def collect(entries: Iterable[dict]) -> list[dict[str, str]]:
    """Readable rows, once each (same ATS and board id, case ignored), sorted by company."""
    rows: dict[str, dict[str, str]] = {}
    for entry in entries:
        row = to_row(entry)
        if row:
            rows.setdefault(row["board"].lower(), row)
    return sorted(rows.values(), key=lambda r: (r["company"].lower(), r["board"].lower()))


def _lines(get_text: GetText, url: str) -> list[dict]:
    try:
        return list(parse_lines(get_text(url)))
    except OSError as exc:  # URLError, HTTPError and timeouts are OSErrors
        raise FetchError(f"could not download {url}: {exc}") from exc


def download(get_json: GetJson, get_text: GetText, workers: int = WORKERS) -> list[dict[str, str]]:
    urls = [item["download_url"]
            for ats in READABLE for item in fetch_json(get_json, LISTING_URL.format(ats=ats))
            if item.get("type") == "file" and item.get("name", "").endswith(".ndjson")]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        parts = list(pool.map(lambda url: _lines(get_text, url), urls))
    return collect(entry for part in parts for entry in part)


def save(rows: list[dict[str, str]], path: Path) -> None:
    """Write via a temporary file, so a failed run never leaves half a list."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)


def age_days(path: Path, now: datetime | None = None) -> float:
    now = now or datetime.now(timezone.utc)
    return (now.timestamp() - path.stat().st_mtime) / 86400


def count_rows(path: Path) -> int:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return sum(1 for _ in csv.DictReader(f))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Save the open career-ops list of Ashby, Greenhouse and Lever boards.")
    ap.add_argument("--out", default=DEFAULT_OUT, help=f"CSV to write (default {DEFAULT_OUT})")
    ap.add_argument("--max-age", type=float, default=MAX_AGE_DAYS, metavar="DAYS",
                    help=f"reuse a saved copy younger than this (default {MAX_AGE_DAYS})")
    ap.add_argument("--refresh", action="store_true", help="download again even if a recent copy is saved")
    ap.add_argument("--timeout", type=float, default=TIMEOUT, help=f"seconds per request (default {TIMEOUT})")
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None, get_text: GetText | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    out = Path(args.out)
    if out.exists() and not args.refresh and age_days(out) < args.max_age:
        print(f"Using the saved list in {out}: {count_rows(out)} boards, "
              f"{age_days(out):.1f} days old (--refresh to download again).")
        print(CREDIT)
        return 0
    get_json = get_json or (lambda url: http_get_json(url, USER_AGENT, args.timeout))
    get_text = get_text or (lambda url: http_get_page(url, USER_AGENT, args.timeout)[1])
    try:
        rows = download(get_json, get_text)
    except FetchError as exc:
        kept = f"; the saved copy in {out} was kept" if out.exists() else ""
        print(f"error: {exc}{kept}", file=sys.stderr)
        return 1
    if not rows:
        print("error: the registry had no Ashby, Greenhouse or Lever boards; nothing saved", file=sys.stderr)
        return 1
    save(rows, out)
    counts = {ats: sum(1 for r in rows if r["board"].split(":")[0].startswith(ats)) for ats in READABLE}
    print(f"Saved {len(rows)} boards to {out} (" + ", ".join(f"{n} {ats}" for ats, n in counts.items()) + ").")
    print(CREDIT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
