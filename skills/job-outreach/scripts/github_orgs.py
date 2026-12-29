#!/usr/bin/env python3
"""Find the GitHub organization of a watched company, leaving it out rather than guessing.

A company gets one of four answers:

  MATCHED    one organization passes a rule below
  NO_MATCH   no looked-at organization does; those seen are listed as "not confirmed"
  NOT_SURE   an organization's website is on the company's domain, but GitHub has not verified that it
             owns the domain (anyone can type any website into a profile), and no rule matches
  UNCHECKED  GitHub could not be read (network, rate limit, odd reply); nothing is concluded

Rules. An organization matches when either is true:

  1. Domain: the company's domain is known (--domain, or the domain column of companies.csv), GitHub
     marks the organization as verified (is_verified), and its website is on exactly that
     host ("www." ignored). A subdomain or another ending (.io for .com) is not the same host, and sites
     anyone can have a page on (github.io, linkedin.com, ...) never count. If several organizations
     pass, the one whose login is the board slug or whose name is the company's is taken; if that
     does not single one out, there is no match.
  2. Slug and name: the login equals the company's board slug (case ignored) AND the organization's name
     equals the company's name. This one is refused when the domain is known and the organization's
     website is on an unrelated domain.

Names are compared ignoring case, punctuation, spaces, "&" versus "and", and a trailing legal form
(Inc, LLC, Ltd, GmbH, ...). Words such as "Labs", "Technologies" or "HQ" stay: "Acme Labs" and "Acme"
are often different companies. A name alone, or a similar name, is never enough.

It uses GitHub's public API without a token (60 requests an hour, 10 searches a minute) and looks at
no more than 3 organizations per company and slug list. After a 403 or 429 it sends nothing more.
Everything GitHub returns was written by others: it is shown as data and never followed. Writes nothing.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boards import Board, read_companies
from ui import Ui, strip_control_chars, utf8_output
from web import FetchError, GetJson, fetch_json, http_get_json

API = "https://api.github.com"
USER_AGENT = "job-outreach-github-orgs"
TIMEOUT = 30
MAX_CANDIDATES = 3

MATCHED, NO_MATCH, NOT_SURE, UNCHECKED = "MATCHED", "NO_MATCH", "NOT_SURE", "UNCHECKED"
RATE_LIMITED = "GitHub's rate limit was hit; try again in an hour"
NOT_TRIED = "not tried: " + RATE_LIMITED

LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
LEGAL_FORMS = {"inc", "incorporated", "llc", "ltd", "limited", "gmbh", "corp", "corporation", "co", "plc", "bv"}
SHARED_HOSTS = ("github.com", "github.io", "gitlab.com", "gitlab.io", "linkedin.com", "twitter.com", "x.com",
                "facebook.com", "medium.com", "linktr.ee", "notion.site", "sites.google.com", "youtube.com",
                "discord.gg", "discord.com", "huggingface.co", "vercel.app", "netlify.app")


def name_key(name: str) -> str:
    """The form two company names are compared in; "" when nothing is left to compare."""
    text = unicodedata.normalize("NFKC", name or "").casefold().replace("&", " and ")
    words = re.findall(r"[^\W_]+", text.replace(".", ""))  # "B.V." is "bv"
    while len(words) > 1 and words[-1] in LEGAL_FORMS:
        words.pop()
    return "".join(words)


def domain_of(address: str) -> str:
    """The host of a website or domain without "www.", or "" when there is none."""
    address = (address or "").strip()
    try:
        host = urlsplit(address if "://" in address else "//" + address).hostname or ""
    except ValueError:
        return ""
    host = host.rstrip(".").removeprefix("www.")
    return host if "." in host and not any(c.isspace() for c in host) else ""


def _within(host: str, parent: str) -> bool:
    return host == parent or host.endswith("." + parent)


def _own_site(address: str) -> str:
    """domain_of, but "" for a page on a site anyone can have a page on."""
    host = domain_of(address)
    return "" if any(_within(host, shared) for shared in SHARED_HOSTS) else host


def _line(value: object) -> str:
    """Text from GitHub as one short line without control codes."""
    return " ".join(strip_control_chars(value).split())[:200] if isinstance(value, str) else ""


def _get_org(get_json: GetJson, login: str) -> dict | None:
    """The organization with that login, or None when there is none (a person's login is none)."""
    try:
        data = fetch_json(get_json, f"{API}/orgs/{login}")
    except FetchError as exc:
        if exc.status == 404:
            return None
        raise
    if not isinstance(data, dict) or not isinstance(data.get("login"), str) or not LOGIN.fullmatch(data["login"]):
        raise FetchError("unexpected reply from GitHub")
    login = data["login"]
    url = _line(data.get("html_url"))
    repos = data.get("public_repos")
    return {"org": login, "name": _line(data.get("name")),
            "url": url if url.startswith("https://github.com/") else f"https://github.com/{login}",
            "website": _line(data.get("blog")), "verified": data.get("is_verified") is True,
            "public_repos": repos if isinstance(repos, int) else None}


def _search(get_json: GetJson, company: str) -> list[str]:
    words = " ".join(re.sub(r'[":]', " ", company).split())  # no search qualifiers from a name
    query = urlencode({"q": f"{words} type:org", "per_page": 5})
    data = fetch_json(get_json, f"{API}/search/users?{query}")
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise FetchError("unexpected reply from GitHub")
    return [item["login"] for item in data["items"]
            if isinstance(item, dict) and isinstance(item.get("login"), str) and LOGIN.fullmatch(item["login"])]


def _evidence(org: dict, company: str, slugs: set[str], domain: str) -> str:
    """Why this organization is the company's, or "" when neither rule holds."""
    site = _own_site(org["website"])
    same_name = name_key(org["name"]) == name_key(company) != ""
    same_slug = org["org"].casefold() in slugs
    if domain and site == domain and org["verified"]:
        return f"its website is on {domain} and GitHub marks the organization as verified"
    if same_slug and same_name and not (domain and site and not _within(site, domain) and not _within(domain, site)):
        return f"its login is the job board slug ({org['org']}) and its name is {org['name']}"
    return ""


def _result(company: str, answer: str, evidence: str, org: dict | None = None,
            candidates: Sequence[dict] = ()) -> dict[str, Any]:
    org = org or {}
    return {"company": company, "answer": answer, "org": org.get("org", ""), "url": org.get("url", ""),
            "public_repos": org.get("public_repos"), "evidence": evidence,
            "candidates": [{k: c[k] for k in ("org", "name", "url", "website")} for c in candidates]}


def find_org(company: str, get_json: GetJson, slugs: Sequence[str] = (), domain: str = "") -> dict[str, Any]:
    """One company's answer. `slugs` are its job board slugs, `domain` its website's host."""
    wanted = {s.casefold() for s in slugs if LOGIN.fullmatch(s)}
    domain = _own_site(domain)
    seen: list[dict] = []
    tried: set[str] = set()

    def look(login: str) -> None:
        tried.add(login.casefold())
        if org := _get_org(get_json, login):
            seen.append(org)

    def preferred(org: dict) -> bool:
        return org["org"].casefold() in wanted or name_key(org["name"]) == name_key(company)

    try:
        for slug in sorted(wanted)[:MAX_CANDIDATES]:
            look(slug)
        # A slug organization that passes settles it without spending a search.
        passing = [o for o in seen if _evidence(o, company, wanted, domain)]
        if len(passing) == 1:
            return _result(company, MATCHED, _evidence(passing[0], company, wanted, domain), passing[0])
        keys = {name_key(company), *(name_key(s) for s in wanted)}
        found = sorted(_search(get_json, company), key=lambda login: name_key(login) not in keys)
        for login in found:
            if len(seen) >= MAX_CANDIDATES:
                break
            if login.casefold() not in tried:
                look(login)
    except FetchError as exc:
        reason = RATE_LIMITED if exc.status in (403, 429) else str(exc)
        return _result(company, UNCHECKED, reason, candidates=seen)

    passing = [o for o in seen if _evidence(o, company, wanted, domain)]
    if len(passing) > 1:
        passing = [o for o in passing if preferred(o)] or passing
    if len(passing) == 1:
        return _result(company, MATCHED, _evidence(passing[0], company, wanted, domain), passing[0])
    unverified = [o["org"] for o in seen if domain and _own_site(o["website"]) == domain and not o["verified"]]
    if not passing and unverified:
        why = (f"the website of {', '.join(unverified)} is on {domain}, "
               "but GitHub has not verified that it owns the domain")
        return _result(company, NOT_SURE, why, candidates=seen)
    if passing:
        why = "more than one organization fits, so none is picked"
    elif not seen:
        why = "no organization found"
    elif not domain and not wanted:
        why = "no domain or job board slug to confirm one with"
    else:
        why = "no organization found has enough evidence"
    return _result(company, NO_MATCH, why, candidates=seen)


def read_domains(path: str) -> dict[str, str]:
    """The optional domain column of companies.csv, by company name key; a company's first one counts."""
    domains: dict[str, str] = {}
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            key, domain = name_key(row.get("company") or ""), _own_site(row.get("domain") or "")
            if key and domain:
                domains.setdefault(key, domain)
    return domains


def find_orgs(boards: Sequence[Board], get_json: GetJson | None = None,
              domains: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """One answer per watched company (several boards of one company count once), in file order."""
    get_json = get_json or (lambda url: http_get_json(url, USER_AGENT, TIMEOUT))
    companies: dict[str, tuple[str, list[str]]] = {}
    for board in boards:
        companies.setdefault(name_key(board.company) or board.company, (board.company, []))[1].append(board.slug)
    results: list[dict[str, Any]] = []
    limited = False
    for company, slugs in companies.values():
        domain = (domains or {}).get(name_key(company), "")
        result = _result(company, UNCHECKED, NOT_TRIED) if limited else find_org(company, get_json, slugs, domain)
        limited = limited or result["evidence"] == RATE_LIMITED
        results.append(result)
    return results


# ---------- output ----------

MARK = {MATCHED: "ok", NO_MATCH: "no", NOT_SURE: "unclear", UNCHECKED: "unclear"}
LABEL = {MATCHED: "matched", NO_MATCH: "no match", NOT_SURE: "not sure", UNCHECKED: "could not check"}


def render_text(results: list[dict[str, Any]], ui: Ui) -> str:
    if not results:
        return "No watched companies to look up."
    out = []
    for r in results:
        out.append(f"{ui.marker(MARK[r['answer']])} {r['company']}: {LABEL[r['answer']]}")
        if r["org"]:
            repos = "" if r["public_repos"] is None else f", {r['public_repos']} public repos"
            out.append(f"    {r['url']}{repos}")
        out.append(f"    {r['evidence']}")
        for c in r["candidates"]:
            site = f", website {c['website']}" if c["website"] else ", no website"
            out.append(f"    not confirmed: {c['url']} (\"{c['name'] or c['org']}\"{site})")
    return "\n".join(out)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Which GitHub organization belongs to a company?")
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--tracker", help="the local tracker folder: look up every company in companies.csv")
    who.add_argument("--company", help="one company's name")
    ap.add_argument("--domain", default="", help="with --company: its website's domain, e.g. example.com")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    utf8_output()
    if args.domain and args.company is None:
        ap.error("--domain goes with --company")
    try:
        if args.company is None:
            table = str(Path(args.tracker) / "companies.csv")
            results = find_orgs(read_companies(table), get_json, read_domains(table))
        else:
            company = _line(args.company)
            if not name_key(company):
                raise ValueError("--company needs a name")
            if args.domain and not _own_site(args.domain):
                raise ValueError(f"not a company's own domain: {args.domain}")
            get_json = get_json or (lambda url: http_get_json(url, USER_AGENT, TIMEOUT))
            results = [find_org(company, get_json, domain=args.domain)]
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(results, indent=2, ensure_ascii=False) if args.format == "json" else render_text(results, Ui()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
