"""Can this candidate actually get this job? Location, work authorization, sponsorship, time zone.

Reads a posting's location field and full text, and the candidate's country, time zone,
work authorization and openness to relocation (from profile.md or flags). Gives a verdict
per posting: eligible, not eligible, or unclear, always with the sentence it is based on.
It never guesses: anything it cannot decide is "unclear" for the agent to read.

    python fetch_boards.py --companies companies.csv --with-text --format json > postings.json
    python eligibility.py --profile profile.md --postings postings.json
    python eligibility.py --country Ethiopia --utc +3 --open-to remote,relocation \\
        --location "Remote (EMEA)" --text posting.txt

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import geo  # noqa: E402
from ui import Ui, clean_record  # noqa: E402

ELIGIBLE, NOT_ELIGIBLE, UNCLEAR = "eligible", "not eligible", "unclear"


@dataclass
class Candidate:
    country: str
    utc: float | None = None
    authorized: set[str] = field(default_factory=set)  # countries the candidate may work in without sponsorship
    remote: bool = True
    relocation: bool = False

    def can_work_in(self, places: set[str]) -> bool:
        return any(geo.covers(places, c) for c in self.authorized | {self.country})


@dataclass
class Verdict:
    verdict: str
    reason: str
    evidence: str = ""
    checks: list[str] = field(default_factory=list)


# ---------- candidate ----------

def parse_utc(text: str) -> float | None:
    """'UTC+3', 'GMT-5:30', '+3', '3' or plain 'UTC' -> hours east of UTC."""
    text = (text or "").replace("\u2212", "-")
    m = (re.search(r"(?:UTC|GMT)\s*([+-]\s*\d{1,2})(?::(\d{2}))?", text, re.I)
         or re.fullmatch(r"\s*([+-]?\d{1,2})(?::(\d{2}))?\s*", text)
         or re.search(r"\s*([+-]\s*\d{1,2})(?::(\d{2}))?", text))
    if not m:
        return 0.0 if re.search(r"\b(?:UTC|GMT)\b", text, re.I) else None
    hours = int(m.group(1).replace(" ", ""))
    minutes = int(m.group(2) or 0)
    return hours + (minutes / 60 if not m.group(1).lstrip().startswith("-") else -minutes / 60)


def candidate_from_profile(path: str) -> Candidate:
    """Read Basics from profile.md: 'City, country', 'Time zone', 'Work authorization', 'Open to'."""
    fields = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*[-*]\s*([^:]{2,60}):\s*(.*)$", line)
        if m:
            value = m.group(2).strip()
            # An unfilled template line holds a "(for example ...)" placeholder: treat it as blank.
            fields.setdefault(m.group(1).strip().lower(), "" if value.startswith("(") else value)
    location = fields.get("city, country", "") or fields.get("country", "")
    country = geo.canonical_country(location.split(",")[-1]) or geo.canonical_country(location)
    if not country:
        raise ValueError(f"{path}: cannot read a country from 'City, country' ({location!r})")
    authorized = {p for p in geo.find_places(fields.get("work authorization", "")) if p in geo.COUNTRIES}
    open_to = fields.get("open to", "").lower()
    return Candidate(
        country=country,
        utc=parse_utc(fields.get("time zone (utc offset)", "") or fields.get("time zone", "")),
        authorized=authorized | {country},
        remote="remote" in open_to or not open_to,
        relocation=bool(re.search(r"\breloc", open_to)),
    )


# ---------- posting text ----------

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
PLACE = r"(?P<place>[^.;:!?\n]{2,90})"

RESTRICT = [  # sentences that limit where the candidate must be
    re.compile(r"\b(?:must|need to|needs to|required to|should|have to)\s+(?:be\s+)?(?:currently\s+)?"
               r"(?:based|located|living|reside|residing|live|be in)\s+(?:in|within|out of)\s+(?:the\s+)?" + PLACE, re.I),
    re.compile(r"\b(?:open|available|limited|restricted)\s+(?:only\s+)?to\s+(?:candidates|applicants|residents|people|"
               r"those|individuals|employees)?\s*(?:who\s+(?:are|live)\s+)?(?:currently\s+)?(?:based\s+|located\s+|residing\s+)?"
               r"(?:in|from|of)\s+(?:the\s+)?" + PLACE, re.I),
    re.compile(r"\b(?:can|are able to|will)\s+only\s+(?:hire|employ|consider|accept)\s+(?:applications\s+|candidates\s+|"
               r"people\s+|employees\s+|applicants\s+)?(?:from|in|who are based in|based in|located in)\s+(?:the\s+)?" + PLACE, re.I),
    re.compile(r"\bonly\s+(?:accepting|considering|hiring)\s+(?:applications\s+|candidates\s+|applicants\s+)?"
               r"(?:from|in|based in|located in)\s+(?:the\s+)?" + PLACE, re.I),
    re.compile(r"\b(?:this|the)\s+(?:role|position|job|opportunity)\s+is\s+(?:a\s+)?(?:fully\s+)?(?:remote\s+)?"
               r"(?:role\s+|position\s+)?(?:based\s+)?(?:in|within|for candidates in)\s+(?:the\s+)?" + PLACE, re.I),
    re.compile(r"(?P<place>\b(?:US|U\.S\.|USA|United States|Canada|UK|United Kingdom|EU|Europe|EMEA|North America|"
               r"LATAM|APAC|Americas)\b)[- ](?:only|based only|residents only)\b"),
]
AUTHORIZATION = [
    re.compile(r"\b(?:must|need to|needs to|required to|should)\s+(?:be\s+)?(?:legally\s+)?(?:authori[sz]ed|eligible|"
               r"permitted|able)\s+to\s+(?:legally\s+)?work\s+(?:in|for)\s+(?:the\s+)?" + PLACE, re.I),
    re.compile(r"\b(?:work|employment)\s+authori[sz]ation\s+(?:in|for)\s+(?:the\s+)?" + PLACE, re.I),
    re.compile(r"\b(?:legally\s+)?authori[sz]ed\s+to\s+work\s+in\s+(?:the\s+)?" + PLACE, re.I),
]
US_PERSON = re.compile(r"\b(?:U\.?S\.?|United States)\s+(?:citizen(?:ship)?|person|national)s?\b|\bsecurity clearance\b|"
                       r"\b(?:secret|top secret|TS/SCI)\s+clearance\b|\bgreen card\b|\bITAR\b", re.I)
# Wording that names citizenship or green cards without requiring them.
US_PERSON_WELCOME = re.compile(r"\bgreen\s+cards?\s+(?:sponsorship|support|applications?|process(?:ing)?)\b|"
                               r"\bsponsor\w*\b[^.\n]{0,40}\bgreen\s+cards?\b|"
                               r"\b(?:U\.?S\.?\s+)?citizens?\s+(?:and|or)\s+non[- ]?citizens?\b", re.I)
NO_SPONSOR = re.compile(r"\b(?:unable|not able|cannot|can't|can not|do not|don't|does not|doesn't|will not|won't|not)\s+"
                        r"(?:to\s+)?(?:currently\s+)?(?:be\s+able\s+to\s+)?(?:provide|offer|sponsor|support)\b[^.\n]{0,50}"
                        r"\b(?:visa|sponsorship|work permits?|immigration)|\bno\s+(?:visa\s+)?sponsorship\b|"
                        r"\bwithout\s+(?:the\s+need\s+for\s+)?(?:current\s+or\s+future\s+|future\s+)?(?:visa\s+|employment\s+)?"
                        r"sponsorship\b|\bsponsorship\s+(?:is\s+)?not\s+(?:available|provided|offered)\b", re.I)
SPONSOR = re.compile(r"\b(?:visa|green\s+card)\s+sponsorship\b|\bsponsor(?:ship)?\s+(?:is\s+)?(?:available|provided|offered|possible)\b|"
                     r"\bwe\s+(?:will\s+|can\s+|do\s+)?sponsor\b|\bsponsor\s+(?:your\s+|work\s+)?visas?\b|"
                     r"\brelocation\s+(?:support|assistance|package|help|bonus|stipend)\b|\bhelp\s+(?:you\s+)?relocate\b", re.I)
NEGATION = re.compile(r"\b(?:no|not|unable|cannot|without)\b|\b\w+n['’]t\b", re.I)
# "we sponsor, but not for every role": sponsorship is possible, not guaranteed.
HEDGE = re.compile(r"\bevery\s+(?:role|position|candidate)\b|\ball\s+(?:roles|positions|candidates)\b|"
                   r"\bcase[- ]by[- ]case\b|\bin\s+some\s+cases\b|\bcertain\s+(?:roles|positions)\b|"
                   r"\bnot\s+(?:always|guaranteed)\b|\bmay\s+not\s+be\s+able\b", re.I)
# "Unable to sponsor for all roles" can mean none of them or not every one.
ALL_ROLES = re.compile(r"\ball\s+(?:roles|positions|candidates)\b", re.I)
PAY_SENTENCE = re.compile(r"\b(?:salary|compensation|pay\s+range|base\s+pay|pay\s+transparency|OTE)\b", re.I)
HYBRID = re.compile(r"\bhybrid\b|\bin[- ]office\b|\bon[- ]?site\b", re.I)
# Only phrases about where they hire. "Globally distributed team" describes the team, not hiring.
WORLDWIDE = re.compile(r"\bwork\s+from\s+anywhere\b|\banywhere\s+in\s+the\s+world\b|\bremote[- ]?\(?\s*(?:worldwide|global|"
                       r"anywhere)\b|\b(?:hire|hiring|employ|candidates?|applicants?)\b[^.\n]{0,30}\b(?:worldwide|globally|"
                       r"anywhere)\b|\bfrom\s+any\s+country\b|\bopen\s+(?:worldwide|globally)\b", re.I)
REMOTE_WORD = re.compile(r"\bremote\b|\bdistributed\b|\bwork from home\b", re.I)
ONSITE_ONLY = re.compile(r"\b(?:on[- ]?site|in[- ]office|in the office)\s+(?:only|role|position|\d\s*days)|\bnot\s+(?:a\s+)?remote\b|"
                         r"\bno\s+remote\b|\bhybrid\b", re.I)

TZ_ABBR = {"est": -5, "edt": -4, "et": -5, "eastern": -5, "cst": -6, "cdt": -5, "ct": -6, "central": -6,
           "mst": -7, "mdt": -6, "mt": -7, "pst": -8, "pdt": -7, "pt": -8, "pacific": -8, "gmt": 0, "utc": 0,
           "bst": 1, "cet": 1, "cest": 2, "eet": 2, "eest": 3, "wat": 1, "cat": 2, "eat": 3, "sast": 2,
           "ist": 5.5, "sgt": 8, "jst": 9, "aest": 10, "aedt": 11}
TZ_TOKEN = r"(?:(?:UTC|GMT)\s*[+\-−]\s*\d{1,2}(?::\d{2})?|(?:UTC|GMT)|" + "|".join(sorted(
    (k.upper() for k in TZ_ABBR if len(k) <= 4), key=len, reverse=True)) + r")"
TZ_RANGE = re.compile(r"(?P<a>(?:UTC|GMT)\s*[+\-−]\s*\d{1,2}(?::\d{2})?|(?:UTC|GMT))\s*(?:to|-|–|—|and|through)\s*"
                      r"(?P<b>(?:UTC|GMT)?\s*[+\-−]\s*\d{1,2}(?::\d{2})?|(?:UTC|GMT))", re.I)
TZ_WITHIN = re.compile(r"(?:within|\+/-|±|plus or minus)\s*(?P<n>\d{1,2})\s*hours?\s*(?:of|from)\s*(?P<z>" + TZ_TOKEN + r")\b")
TZ_OVERLAP = re.compile(r"(?:overlap|work|available|working)\b[^.\n]{0,60}?\b(?P<z>" + TZ_TOKEN +
                        r"|U\.?S\.?|US East Coast|US West Coast|European|Europe(?:an)?)\b[^.\n]{0,25}?\b(?:hours|time\s*zone|business hours|working hours)", re.I)
# "4 hours of overlap with EST." - no "hours" after the zone, so the pattern above misses it.
TZ_OVERLAP_WITH = re.compile(r"\boverlap\b[^.\n]{0,20}?\b(?:with|in)\s+(?:the\s+)?(?P<z>" + TZ_TOKEN +
                             r"|US East Coast|US West Coast)\b", re.I)


def zone_offset(token: str) -> float | None:
    t = token.strip().lower().replace("−", "-")
    if re.match(r"(?:utc|gmt)?\s*[+-]\s*\d{1,2}", t):
        return parse_utc(t)
    named = {"us east coast": -5, "u.s.": -6.5, "us": -6.5, "u.s": -6.5, "us west coast": -8, "european": 1, "europe": 1}
    return TZ_ABBR.get(t, named.get(t))


def overlap_hours(a: float, b: float) -> float:
    """Overlap of two 9-to-5 workdays at UTC offsets a and b."""
    start, end = max(9 - a, 9 - b), min(17 - a, 17 - b)
    return max(0.0, end - start)


EARLIEST, LATEST = 7, 23  # a flexible remote workday can start at 07:00 and end by 23:00 local time


def flexible_overlap(you: float, them: float) -> tuple[float, float]:
    """Most overlap you can get with their 9-to-5 if your 8-hour day sits anywhere in 07:00-23:00 local.

    Returns (hours of overlap, the local hour your day would end).
    """
    their_start, their_end = 9 - them, 17 - them          # their day in UTC
    best, best_end = 0.0, 17.0
    for start in range(EARLIEST, LATEST - 8 + 1):          # your possible start hours, local
        s, e = start - you, start + 8 - you                # your day in UTC
        o = max(0.0, min(e, their_end) - max(s, their_start))
        if o > best + 1e-9:
            best, best_end = o, start + 8
    return best, best_end


def place_list(sentence: str, m: re.Match) -> set[str]:
    """Places named in the matched phrase, or after it ("...the following countries: UK, Germany")."""
    places = geo.find_places(m.group("place"))
    return places or geo.find_places(sentence[m.end("place"):])


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE_SPLIT.split(text or "") if s.strip()]


def quote(sentence: str, limit: int = 180) -> str:
    s = " ".join(sentence.split())
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def check(candidate: Candidate, location: str, text: str = "", remote: bool | None = None) -> Verdict:
    """Decide eligibility for one posting."""
    checks: list[str] = []
    loc_places = geo.find_places(location)
    is_remote = (bool(remote) or bool(REMOTE_WORD.search(location or ""))) and not HYBRID.search(location or "")
    loc_specific = {p for p in loc_places if p != "Worldwide"}
    worldwide_quote = ""
    if WORLDWIDE.search(location or ""):
        worldwide_quote = location
    allowed: set[str] = set()
    allowed_quote = ""
    sponsor: bool | None = None
    sponsor_quote = ""
    unsure_quote = ""
    hedged = False
    tz_quote = ""

    for s in sentences(text):
        # Work authorization and US-person requirements.
        for rx in AUTHORIZATION:
            m = rx.search(s)
            if m:
                places = {p for p in place_list(s, m) if p != "Worldwide"}
                if places and not candidate.can_work_in(places):
                    return Verdict(NOT_ELIGIBLE, f"must be authorized to work in {geo.describe(places)}", quote(s))
        required = US_PERSON_WELCOME.sub(" ", s)
        m = US_PERSON.search(required)
        if m and not NEGATION.search(required[:m.start()][-25:]):
            if not candidate.can_work_in({"United States"}):
                return Verdict(NOT_ELIGIBLE, "requires US citizenship, clearance or US-person status", quote(s))
        # Where the candidate must be (pay-range sentences say who the pay applies to, not who can apply).
        for rx in ([] if PAY_SENTENCE.search(s) else RESTRICT):
            m = rx.search(s)
            if m:
                places = place_list(s, m)
                if places:
                    allowed |= places
                    allowed_quote = allowed_quote or s
        if WORLDWIDE.search(s) and not NEGATION.search(s) and not loc_specific:
            worldwide_quote = worldwide_quote or s
        # Sponsorship.
        if sponsor is None and NO_SPONSOR.search(s) and ALL_ROLES.search(s):
            unsure_quote = s
        elif HEDGE.search(s) and re.search(r"sponsor|visa", s, re.I):
            hedged = True
            if sponsor is not False:  # quote the hedge: it is the part the candidate needs to see
                sponsor, sponsor_quote = True, s
        elif NO_SPONSOR.search(s):
            sponsor, sponsor_quote = False, s
        elif SPONSOR.search(s) and sponsor is not False and not NEGATION.search(s):
            sponsor, sponsor_quote = True, s
        # Time zones.
        tz = time_zone_check(candidate, s)
        if tz:
            ok, why = tz
            if not ok:
                return Verdict(NOT_ELIGIBLE, why, quote(s))
            checks.append(why)
            tz_quote = tz_quote or s

    if allowed and "Worldwide" not in allowed:
        if not candidate.can_work_in(allowed):
            if not is_remote and sponsor and candidate.relocation:
                how = " (case by case)" if hedged else ""
                return Verdict(ELIGIBLE, f"relocation to {geo.describe(allowed)} with visa sponsorship{how}",
                               quote(sponsor_quote), checks)
            return Verdict(NOT_ELIGIBLE, f"only open to {geo.describe(allowed)}", quote(allowed_quote))
        return Verdict(ELIGIBLE, f"open to {geo.describe(allowed)}, which includes you", quote(allowed_quote), checks)

    if is_remote:
        region = {p for p in loc_places if p != "Worldwide"}
        if worldwide_quote or "Worldwide" in loc_places:
            return Verdict(ELIGIBLE, "remote worldwide", quote(worldwide_quote or location), checks)
        if region:
            if candidate.can_work_in(region):
                return Verdict(ELIGIBLE, f"remote within {geo.describe(region)}, which includes you", quote(location), checks)
            if sponsor and candidate.relocation:
                return Verdict(UNCLEAR, f"remote within {geo.describe(region)}; they mention sponsorship",
                               quote(sponsor_quote))
            return Verdict(NOT_ELIGIBLE, f"remote, but only within {geo.describe(region)}", quote(location))
        if not candidate.remote:
            return Verdict(NOT_ELIGIBLE, "remote role, and you are not open to remote", quote(location))
        if checks:
            return Verdict(ELIGIBLE, f"remote; {checks[0]}", quote(tz_quote), checks)
        return Verdict(UNCLEAR, "remote, but where they hire is not stated", quote(location or "no location given"))

    # On-site or hybrid.
    if not loc_places:
        return Verdict(UNCLEAR, "location not stated", quote(location or "no location given"))
    if candidate.can_work_in(loc_places):
        return Verdict(ELIGIBLE, f"on-site in {geo.describe(loc_places)}, where you can work", quote(location), checks)
    if not candidate.relocation:
        return Verdict(NOT_ELIGIBLE, f"on-site in {geo.describe(loc_places)}, and you are not open to relocation",
                       quote(location))
    if sponsor is True:
        how = "case by case" if hedged else "they sponsor visas or relocation"
        return Verdict(ELIGIBLE, f"on-site in {geo.describe(loc_places)}; visa sponsorship {how}"
                       if hedged else f"on-site in {geo.describe(loc_places)}; {how}", quote(sponsor_quote), checks)
    if sponsor is False:
        return Verdict(NOT_ELIGIBLE, f"on-site in {geo.describe(loc_places)} without visa sponsorship", quote(sponsor_quote))
    if unsure_quote:
        return Verdict(UNCLEAR, f"on-site in {geo.describe(loc_places)}; may not sponsor visas", quote(unsure_quote))
    return Verdict(UNCLEAR, f"on-site in {geo.describe(loc_places)}; visa sponsorship not mentioned", quote(location))


def time_zone_check(candidate: Candidate, s: str) -> tuple[bool, str] | None:
    if candidate.utc is None:
        return None
    you = f"you are UTC{candidate.utc:+g}"
    m = TZ_RANGE.search(s)
    if m:
        a, b = zone_offset(m.group("a")), zone_offset(m.group("b"))
        if a is not None and b is not None:
            low, high = min(a, b), max(a, b)
            ok = low - 0.01 <= candidate.utc <= high + 0.01
            return ok, f"time zones UTC{low:+g} to UTC{high:+g}; {you}"
    m = TZ_WITHIN.search(s)
    if m:
        center, n = zone_offset(m.group("z")), int(m.group("n"))
        if center is not None:
            ok = abs(candidate.utc - center) <= n
            return ok, f"within {n}h of UTC{center:+g}; {you}"
    m = TZ_OVERLAP.search(s) or TZ_OVERLAP_WITH.search(s)
    if m:
        center = zone_offset(m.group("z"))
        if center is not None:
            need = 4.0
            n = re.search(r"(\d{1,2})\s*(?:\+\s*)?hours?\s+(?:of\s+)?overlap|overlap\s+(?:of\s+)?(?:at\s+least\s+)?(\d{1,2})", s, re.I)
            if n:
                need = float(n.group(1) or n.group(2))
            if overlap_hours(candidate.utc, center) >= need:
                return True, f"{need:g}h overlap with UTC{center:+g} hours fits a normal day"
            have, end = flexible_overlap(candidate.utc, center)
            if have >= need:
                return True, (f"{need:g}h overlap with UTC{center:+g} hours: possible if you work until about "
                              f"{end % 24:02.0f}:00 your time")
            return False, f"needs {need:g}h overlap with UTC{center:+g} working hours; at most {have:g}h from {you}"
    return None


# ---------- CLI ----------

MARK = {ELIGIBLE: "ok", NOT_ELIGIBLE: "no", UNCLEAR: "unclear"}
HEADLINE = {ELIGIBLE: "Open to you", NOT_ELIGIBLE: "Not open to you", UNCLEAR: "Unclear: read the posting"}


def render_card(v: Verdict, ui: Ui) -> str:
    """One posting: the verdict first, then why, then the sentence it rests on."""
    status = MARK[v.verdict]
    out = [f"{ui.marker(status)} {ui.style(HEADLINE[v.verdict], 'bold')}", f"  {v.reason}"]
    if v.evidence:
        out.append(f"  {ui.style('evidence', 'grey')}  \u201c{v.evidence}\u201d" if ui.unicode
                   else f"  evidence  \"{v.evidence}\"")
    for note in v.checks:
        if note in v.reason:
            continue
        out.append(f"  {ui.style('checked ', 'grey')}  {note}")
    if v.verdict == UNCLEAR:
        out.append(ui.hint("the posting does not say; ask the recruiter before tailoring a CV"))
    return "\n".join(out)


def render_table(rows: list[tuple[dict, Verdict]], ui: Ui) -> str:
    order = {ELIGIBLE: 0, UNCLEAR: 1, NOT_ELIGIBLE: 2}
    rows = sorted(rows, key=lambda r: order[r[1].verdict])
    table_rows = []
    for posting, v in rows:
        title, url, status = posting.get("title", ""), posting.get("url", ""), MARK[v.verdict]
        table_rows.append([
            (f"{ui.symbol(status)} {v.reason}", f"{ui.marker(status)} {v.reason}",
             lambda t, s=status: ui.marker(s) + t[1:]),
            (title, ui.link(ui.style(title, "bold"), url), lambda t, u=url: ui.link(ui.style(t, "bold"), u)),
            posting.get("company", ""),
        ])
    out = [ui.table(["Can you get it?", "Role", "Company"], table_rows, max_widths={0: 56, 1: 46, 2: 20},
                    shrink=[(1, 32), (2, 12), (0, 32), (1, 24), (0, 22)])]
    counts = {k: sum(1 for _, v in rows if v.verdict == k) for k in (ELIGIBLE, NOT_ELIGIBLE, UNCLEAR)}
    out += ["", ui.summary([("ok", f"{counts[ELIGIBLE]} open to you"), ("unclear", f"{counts[UNCLEAR]} unclear"),
                            ("no", f"{counts[NOT_ELIGIBLE]} not open to you")])]
    if counts[UNCLEAR]:
        out.append(ui.hint("unclear ones need a human read; --format json shows the quoted evidence"))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check whether postings are open to a candidate's location and visa status.")
    ap.add_argument("--profile", help="profile.md (uses City, country; Time zone; Work authorization; Open to)")
    ap.add_argument("--country", help="candidate country (overrides the profile)")
    ap.add_argument("--utc", help="candidate UTC offset, e.g. +3")
    ap.add_argument("--authorized", default="", help="comma-separated countries the candidate can work in")
    ap.add_argument("--open-to", help="comma-separated: remote, relocation")
    ap.add_argument("--postings", help="JSON from fetch_boards.py --with-text --format json ('-' for stdin)")
    ap.add_argument("--location", help="one posting: its location field")
    ap.add_argument("--text", help="one posting: a file with its full text ('-' for stdin)")
    ap.add_argument("--remote", action="store_true", help="one posting: it is marked remote")
    ap.add_argument("--show", choices=["all", "eligible", "not", "unclear"], default="all")
    ap.add_argument("--format", choices=["table", "json"], default="table")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        cand = candidate_from_profile(args.profile) if args.profile else None
        if args.country:
            country = geo.canonical_country(args.country)
            if not country:
                raise ValueError(f"unknown country {args.country!r}")
            cand = Candidate(country=country, authorized={country}) if cand is None else cand
            cand.country = country
            cand.authorized |= {country}
        if cand is None:
            raise ValueError("give --profile or --country")
        if args.utc:
            cand.utc = parse_utc(args.utc)
            if cand.utc is None:
                raise ValueError(f"cannot read --utc {args.utc!r}; use an offset like +3 or -5:30")
        if args.authorized:
            cand.authorized |= {geo.canonical_country(c) for c in args.authorized.split(",") if geo.canonical_country(c)}
        if args.open_to is not None:
            cand.remote = "remote" in args.open_to.lower()
            cand.relocation = "reloc" in args.open_to.lower()
        if args.postings:
            raw = sys.stdin.read() if args.postings == "-" else Path(args.postings).read_text(encoding="utf-8")
            postings = [clean_record(p) for p in json.loads(raw)]
        elif args.location is not None or args.text:
            text = (sys.stdin.read() if args.text == "-" else Path(args.text).read_text(encoding="utf-8")) \
                if args.text else ""
            postings = [clean_record({"company": "", "title": "(this posting)", "location": args.location or "",
                                      "remote": args.remote, "description": text, "url": ""})]
        else:
            raise ValueError("give --postings, or --location/--text for one posting")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    results = [(p, check(cand, p.get("location", ""), p.get("description", ""), p.get("remote"))) for p in postings]
    wanted = {"all": None, "eligible": ELIGIBLE, "not": NOT_ELIGIBLE, "unclear": UNCLEAR}[args.show]
    if wanted:
        results = [r for r in results if r[1].verdict == wanted]
    if args.format == "json":
        print(json.dumps([{**{k: p.get(k) for k in ("company", "title", "location", "url", "id")},
                           "eligibility": asdict(v)} for p, v in results], indent=2, ensure_ascii=False))
    else:
        single = not args.postings and len(results) == 1
        print(render_card(results[0][1], Ui()) if single else render_table(results, Ui()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
