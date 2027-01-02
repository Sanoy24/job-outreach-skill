"""Check a receipts page: every claim has a link, the link opens, and the numbers are on it."""

from __future__ import annotations

import argparse
import html
import http.client
import json
import re
import sys
import urllib.error
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ui import Ui, strip_control_chars, truncate, utf8_output
from web import http_get_page
from writing_rules import NUMBER, numbers

USER_AGENT = "job-outreach-receipts/1.0"
URL = r"https?://(?:[^\s()<>]|\([^\s()<>]*\))+"  # brackets only in pairs, as in /wiki/Ruby_(language)
LINK = re.compile(rf"\[([^\]]+)\]\(({URL})\)|(?<!\w)({URL})")
BULLET = re.compile(r"^\s*[-*]\s+(\S.*)$")
LOGIN = re.compile(r"/(?:log-?in|sign-?in|auth|sso)\b", re.IGNORECASE)
BLOCKED = {401, 403, 405, 429, 999}  # often a refusal of scripts, not a dead page

GetPage = Callable[[str], tuple[str, str]]


@dataclass(frozen=True)
class Receipt:
    status: str  # a ui marker: "ok", "warn", "unclear" or "no"
    claim: str
    url: str
    detail: str


def read_claims(markdown: str) -> list[tuple[str, list[str]]]:
    """Each bullet's text without its links, and the links."""
    claims = []
    for line in strip_control_chars(markdown).splitlines():
        m = BULLET.match(line)
        if m:
            urls = [link.group(2) or link.group(3).rstrip(".,;:*_'\"") for link in LINK.finditer(m.group(1))]
            text = re.sub(r"\s+", " ", re.sub(r"\(\s*\)", "", LINK.sub("", m.group(1))).replace("**", "")).strip(" .:;,-")
            claims.append((text, urls))
    return claims


def page_text(source: str) -> str:
    source = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", source)
    return html.unescape(re.sub(r"<[^>]+>", " ", source))


def check_link(claim: str, url: str, get_page: GetPage) -> Receipt:
    try:
        final_url, source = get_page(url)
    except urllib.error.HTTPError as exc:
        if exc.code in BLOCKED:
            return Receipt("unclear", claim, url, f"the site refuses scripts (HTTP {exc.code}); open it signed out")
        return Receipt("no", claim, url, f"does not open (HTTP {exc.code})")
    except TimeoutError:
        return Receipt("unclear", claim, url, "too slow to answer; open it yourself")
    except (http.client.HTTPException, LookupError) as exc:
        return Receipt("unclear", claim, url, f"its answer could not be read ({type(exc).__name__}); open it yourself")
    except (OSError, ValueError) as exc:  # URLError is an OSError
        if isinstance(getattr(exc, "reason", None), TimeoutError):
            return Receipt("unclear", claim, url, "too slow to answer; open it yourself")
        return Receipt("no", claim, url, f"could not reach it: {getattr(exc, 'reason', exc)}")
    if LOGIN.search(final_url) and not LOGIN.search(url):
        return Receipt("no", claim, url, "asks for a login, so the reader cannot see it")
    on_page = numbers(page_text(source))
    missing = [m.group(0) for m in NUMBER.finditer(claim) if not numbers(m.group(0)) <= on_page]
    if missing:
        return Receipt("warn", claim, url, f"opens, but {', '.join(dict.fromkeys(missing))} is not on the page")
    return Receipt("ok", claim, url, "opens" + (", numbers found" if NUMBER.search(claim) else ""))


def check_page(markdown: str, get_page: GetPage) -> list[Receipt]:
    claims = read_claims(markdown)
    jobs = [(claim, url) for claim, urls in claims for url in urls]
    with ThreadPoolExecutor(max_workers=8) as pool:
        checked = dict(zip(jobs, pool.map(lambda job: check_link(job[0], job[1], get_page), jobs), strict=True))
    out = []
    for claim, urls in claims:
        out += [checked[claim, url] for url in urls] or [Receipt("no", claim, "", "no link: add proof or drop the claim")]
    return out


def render_text(receipts: list[Receipt], ui: Ui) -> str:
    out = []
    for r in receipts:
        out += [f"{ui.marker(r.status)} {truncate(r.claim, 90, ui.unicode)}",
                f"  {r.detail}" + (f"  {ui.style(r.url, 'grey')}" if r.url else "")]
    count = {status: sum(r.status == status for r in receipts) for status in ("ok", "warn", "unclear", "no")}
    parts = [("ok", f"{count['ok']} proven"), ("warn", f"{count['warn']} to check by eye"),
             ("unclear", f"{count['unclear']} to open yourself"), ("no", f"{count['no']} to fix")]
    return "\n".join([*out, "", ui.summary([p for p in parts if not p[1].startswith("0 ")])])


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Check a receipts page: every bullet has a link, the link opens, and the bullet's numbers are on it.")
    ap.add_argument("markdown", help="receipts page in Markdown")
    ap.add_argument("--timeout", type=float, default=20, help="seconds per link (default 20)")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    return ap


def main(argv: list[str] | None = None, get_page: GetPage | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    try:
        markdown = Path(args.markdown).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    receipts = check_page(markdown, get_page or (lambda url: http_get_page(url, USER_AGENT, args.timeout)))
    if not receipts:
        print("error: no bullets found; write each claim as a bullet with a link", file=sys.stderr)
        return 2
    print(json.dumps([asdict(r) for r in receipts], indent=2, ensure_ascii=False) if args.format == "json"
          else render_text(receipts, Ui()))
    return 1 if any(r.status == "no" for r in receipts) else 0


if __name__ == "__main__":
    sys.exit(main())
