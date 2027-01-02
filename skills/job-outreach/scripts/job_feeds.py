"""Find new jobs on public job feeds, so a search does not stop at the boards the user watches.

Reads Arbeitnow (jobs in Europe that say they sponsor visas), Himalayas and Jobicy (remote jobs). Each lets
programs read its jobs and asks for a link back, so every job keeps the feed's link and name.
A feed's date is the day the feed listed the job, often later than the day the company posted it:
posted_date.py reads the company's own date.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from dataclasses import fields as dataclass_fields
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eligibility
import geo
import roles
from boards import Posting, html_to_text, text_warnings
from brief import years_asked
from cv_check import term_in
from fetch_boards import check_eligibility, injection_notes, select
from leads import Lead, render_csv, render_json, render_table
from morning import no_visa_word, of_their_kind, title_words
from tracker import Tracked, company_key, read_tracked
from ui import Ui, clean_record, utf8_output
from web import FetchError, GetJson, fetch_json, http_get_json
from writing_rules import profile_years

USER_AGENT = "job-outreach-feeds"
TIMEOUT = 30
SINCE = 7  # days
SHOWN = 30
MAX_PAGES = 5  # per search: the feeds are free, so a run stays small
AT_ONCE = 3  # searches at the same time on one feed
MAX_SEARCHES = 5  # job titles searched for on Himalayas
MANY_COUNTRIES = 20
PER_COMPANY = 2  # one application per company at a time, so a few of its jobs are enough to choose from


@dataclass
class Search:
    """What the feeds are asked for."""

    since: date
    country: str = ""
    titles: list[str] = field(default_factory=list)
    visa: bool = True  # Arbeitnow: only jobs that say they sponsor


@dataclass
class FeedPosting(Posting):
    raw: str = ""  # the job's HTML, checked for planted text only if the job is shown: that check is slow


def _day(value: object) -> str:
    """A feed's date (seconds since 1970, or ISO text) as YYYY-MM-DD, or ""."""
    try:
        if isinstance(value, (int, float)) or str(value).isdigit():
            return datetime.fromtimestamp(int(value), tz=timezone.utc).date().isoformat()  # type: ignore[call-overload]
    except (OverflowError, OSError, ValueError):
        return ""
    return str(value)[:10] if re.match(r"\d{4}-\d{2}-\d{2}", str(value or "")) else ""


def _posting(feed: str, job: dict, company: str, title: str, location: str, remote: bool, posted: object, url: str,
             raw: str, salary: str = "") -> Posting:
    raw = raw or ""
    text = html_to_text(raw)
    record = asdict(Posting(html.unescape(company or "").strip(), html.unescape(title or "").strip(), location, remote,
                            _day(posted), url or "", feed, id=str(job.get("id") or job.get("slug") or job.get("guid") or ""),
                            salary=salary, description=text))
    return FeedPosting(**clean_record(record), raw=raw)


def _pages(get_json: GetJson, url: Callable[[int], str], read: Callable[[dict], list[Posting]], since: date) -> Iterator[Posting]:
    """Postings from a feed that lists the newest first, until a page reaches jobs older than `since`."""
    for page in range(1, MAX_PAGES + 1):
        data = fetch_json(get_json, url(page))
        postings = read(data) if isinstance(data, dict) else []
        yield from postings
        days = [p.posted for p in postings if p.posted]
        if not days or min(days) < since.isoformat():
            return


COUNTRY_SITES = {"www.arbeitnow.nl": "Netherlands", "www.arbeitnow.fr": "France", "www.arbeitnow.ch": "Switzerland",
                 "www.arbeitnow.co.uk": "United Kingdom"}


def _town(job: dict) -> str:
    """Arbeitnow often names only a town; its country sites say which country that is in."""
    town = job.get("location") or ""
    country = COUNTRY_SITES.get(urlsplit(job.get("url") or "").netloc, "")
    return town if job.get("remote") or not country or geo.names_country(town) else ", ".join(filter(None, (town, country)))


def arbeitnow(search: Search, get_json: GetJson) -> Iterator[Posting]:
    visa = {"visa_sponsorship": "true"} if search.visa else {}

    def read(data: dict) -> list[Posting]:
        return [_posting("arbeitnow", j, j.get("company_name", ""), j.get("title", ""), _town(j),
                         bool(j.get("remote")), j.get("created_at"), j.get("url", ""), j.get("description") or "")
                for j in data.get("data") or []]

    return _pages(get_json, lambda page: f"https://www.arbeitnow.com/api/job-board-api?{urlencode({**visa, 'page': page})}",
                  read, search.since)


def _countries(names: list[str], country: str) -> str:
    """Where a Himalayas job hires. It can list 190 countries, so a long list names only the user's and a count."""
    if not names:
        return "Worldwide"
    if len(names) > MANY_COUNTRIES and country in names:
        return f"{country} and {len(names) - 1} other countries"
    return "; ".join(names)


def himalayas(search: Search, get_json: GetJson) -> Iterator[Posting]:
    def read(data: dict) -> list[Posting]:
        found = []
        for j in data.get("jobs") or []:
            pay = (f"{j.get('currency') or ''} {j['minSalary']:,.0f}-{j['maxSalary']:,.0f} {j.get('salaryPeriod') or ''}".strip()
                   if j.get("minSalary") and j.get("maxSalary") else "")
            found.append(_posting("himalayas", j, j.get("companyName", ""), j.get("title", ""),
                                  _countries([str(n) for n in j.get("locationRestrictions") or []], search.country), True,
                                  j.get("pubDate"), j.get("guid") or j.get("applicationLink", ""), j.get("description") or "", pay))
        return found

    where = {"country": search.country} if search.country else {"worldwide": "true"}

    def one(title: str) -> list[Posting]:
        return list(_pages(get_json, lambda page: "https://himalayas.app/jobs/api/search?"
                           + urlencode({"q": title, "sort": "recent", **where, "page": page}), read, search.since))

    with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
        for found in pool.map(one, search.titles):
            yield from found


def jobicy(search: Search, get_json: GetJson) -> Iterator[Posting]:
    regions = ["anywhere"] + [name.lower() for name in ("EMEA", "Europe", "APAC", "LATAM")
                              if search.country and geo.covers({name}, search.country)]
    for region in regions:  # without a region, 100 jobs are less than one day
        data = fetch_json(get_json, f"https://jobicy.com/api/jobs?{urlencode({'count': 100, 'geo': region})}")
        for j in (data.get("jobs") if isinstance(data, dict) else None) or []:
            yield _posting("jobicy", j, j.get("companyName", ""), j.get("jobTitle", ""), j.get("jobGeo") or "", True,
                           j.get("pubDate"), j.get("url", ""), j.get("jobDescription") or "")


FEEDS: dict[str, Callable[[Search, GetJson], Iterator[Posting]]] = {
    "arbeitnow": arbeitnow, "himalayas": himalayas, "jobicy": jobicy}
NAMES = {"arbeitnow": "Arbeitnow", "himalayas": "Himalayas", "jobicy": "Jobicy"}


def read_feeds(names: Sequence[str], search: Search, get_json: GetJson) -> tuple[list[Posting], dict[str, str]]:
    """Every feed's postings, and why a feed stopped early. What it sent before that is kept."""
    failed: dict[str, str] = {}

    def one(name: str) -> list[Posting]:
        found: list[Posting] = []
        try:
            found.extend(FEEDS[name](search, get_json))  # keeps what came before an error
        except FetchError as exc:
            failed[name] = str(exc)
        except Exception as exc:  # noqa: BLE001 - one odd reply must not stop the other feeds
            failed[name] = f"its reply could not be read ({type(exc).__name__})"
        return found

    with ThreadPoolExecutor(max_workers=len(names) or 1) as pool:
        return [p for found in pool.map(one, names) for p in found], failed


# ---------- selecting ----------

LEGAL_FORM = re.compile(r"[\s,]+(?:ltd|limited|inc|llc|llp|plc|corp|gmbh|ag|ug|se|sa|sas|sarl|bv|b\.v|nv|ab|aps|oy|srl|pty)\.?$",
                        re.IGNORECASE)


def same_job(company: str, title: str) -> tuple[str, str]:
    """A job's key across feeds and the tracker: "Ferncroft GmbH: Engineer (m/f/d)" is "Ferncroft: Engineer"."""
    company, title = (re.sub(r"\([^()]*\)|\[[^\[\]]*\]", " ", text or "") for text in (company, title))
    return company_key(LEGAL_FORM.sub("", company.strip())), " ".join(re.findall(r"\w+", title.casefold()))


def new_only(postings: list[Posting], tracked: Tracked) -> list[Posting]:
    seen = {same_job(company, role) for company, role in tracked[1]}
    out = []
    for p in postings:
        key = same_job(p.company, p.title)
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


COMMON_WORDS = {  # words that fill every text in that language
    "English": "the and you with for our are will this",
    "German": "und der die wir für mit ist das bei eine",
    "French": "les des et vous pour nous une dans avec est",
    "Dutch": "het een van voor wij met zijn jij aan ons",
    "Spanish": "los las para una con por que del nuestro",
    "Portuguese": "para uma com você não dos nossa que são",
    "Italian": "che per una con del sono della gli nostro",
}
COMMON = {name: frozenset(words.split()) for name, words in COMMON_WORDS.items()}
ENOUGH_WORDS = 40


def language(text: str) -> str:
    """The language a posting is written in, or "" when too short or not clear."""
    words = re.findall(r"[^\W\d_]+", text.lower())
    counts = sorted(((sum(w in common for w in words), name) for name, common in COMMON.items()), reverse=True)
    (most, name), (second, _) = counts[0], counts[1]
    return name if len(words) >= ENOUGH_WORDS and most >= 5 and most >= 1.5 * second else ""


def speaks(languages: str, posting: Posting) -> bool:
    """False only for a posting clearly written in a language the profile does not list."""
    written = language(posting.description)
    return not languages or not written or written.lower() in languages.lower()


# ---------- the best for this user first ----------

ABOVE = re.compile(r"\b(?:staff|principal|head|vp|vice president|director|chief|lead|manager|architect)\b", re.IGNORECASE)
SENIOR = re.compile(r"\b(?:senior|sr)\b", re.IGNORECASE)
BELOW = re.compile(r"\b(?:intern|internship|apprentice\w*|working student|werkstudent\w*|praktik\w*|trainee|stage|alternance)\b",
                   re.IGNORECASE)
ENOUGH_SKILLS = 6  # naming more of the user's skills than this says little more
ABOVE_YEARS = 6  # with fewer, staff, lead and manager titles are listed last


def level_gap(title: str, asked: int | None, years: float | None) -> int:
    """0 when a job's level suits the user's years, 1 when it may not, 2 when it clearly does not."""
    if years is None:
        return 0
    if (asked is not None and asked > years + 1) or (ABOVE.search(title) and years < ABOVE_YEARS) or (BELOW.search(title) and years >= 1):
        return 2
    return int(bool(SENIOR.search(title)) and asked is None and years < ABOVE_YEARS)


def skills(profile: Path) -> list[str]:
    """What the profile lists under Stack."""
    lines = [line.partition(":")[2] for line in roles.section(profile.read_text(encoding="utf-8"), "Stack")]
    return list(dict.fromkeys(t.strip() for line in lines for t in re.split(r"[,;/()]", line) if t.strip()))


@dataclass
class Fit:
    level: int = 0
    skills: list[str] = field(default_factory=list)  # the user's skills the job names


def fit_of(posting: Posting, own_skills: list[str], years: float | None) -> Fit:
    text = f"{posting.title}\n{posting.description}"
    asked = years_asked(posting.description) if years is not None else None
    return Fit(level_gap(posting.title, asked, years), [skill for skill in own_skills if term_in(skill, text)])


def rank(lead: Lead, fit: Fit) -> tuple[int, int, bool, int]:
    """A suitable level first, then open to the user, then the most of their skills."""
    return (fit.level, eligibility.ORDER[lead.eligibility.verdict] if lead.eligibility else 0, no_visa_word(lead),
            -min(len(fit.skills), ENOUGH_SKILLS))


def few_per_company(leads: list[Lead]) -> tuple[list[Lead], int]:
    """At most PER_COMPANY jobs of one company, and how many were left out."""
    seen: Counter[str] = Counter()
    kept = []
    for lead in leads:
        company = same_job(lead.posting.company, "")[0]
        seen[company] += 1
        if seen[company] <= PER_COMPANY:
            kept.append(lead)
    return kept, len(leads) - len(kept)


EXTRA_WORDS = re.compile(r"\b(?:freelance|senior|junior|intern|internship|contract|part[- ]time|remote)\b", re.IGNORECASE)


def searches(profile: Path, also: list[str]) -> list[str]:
    """Job titles to search for: the profile's own list, otherwise its segments, otherwise the jobs the user had."""
    def clean(titles: list[str]) -> list[str]:
        plain = (" ".join(EXTRA_WORDS.sub(" ", re.sub(r"[/-]", " ", t)).split()) for t in titles if roles.family(t))
        return list({t.casefold(): t for t in plain if t}.values())[:MAX_SEARCHES]

    return also or clean(roles.target_titles(profile)) or clean(roles.profile_titles(profile))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Find new jobs on public job feeds: " + ", ".join(NAMES.values()) + ".")
    ap.add_argument("--profile", help="profile.md: what to search for, and a check of each job against your location and visa "
                                      "situation. Himalayas and Jobicy are sent your country or region, and Himalayas the job titles")
    ap.add_argument("--targets", help="Targets CSV; jobs already tracked are skipped")
    ap.add_argument("--title", action="append", default=[],
                    help="job title to search for and keep (repeatable; default: from the profile)")
    ap.add_argument("--exclude", action="append", default=[], help="drop titles containing this (repeatable)")
    ap.add_argument("--since", type=int, default=SINCE, metavar="DAYS", help=f"listed in the last DAYS days (default {SINCE})")
    ap.add_argument("--feed", action="append", choices=list(FEEDS), help="read only this feed (repeatable; default: all)")
    ap.add_argument("--limit", type=int, default=SHOWN, help=f"show at most this many (default {SHOWN})")
    ap.add_argument("--show-ineligible", action="store_true", help="with --profile, also list jobs you cannot get")
    ap.add_argument("--format", choices=["table", "csv", "json"], default="table")
    ap.add_argument("--with-text", action="store_true", help="include each job's full text in --format json")
    ap.add_argument("--timeout", type=float, default=TIMEOUT, help=f"seconds per request (default {TIMEOUT})")
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    profile = Path(args.profile) if args.profile else None
    try:
        candidate = eligibility.candidate_from_profile(args.profile) if args.profile else None
        facts = eligibility.facts_beside(args.profile) if args.profile else []
        fields = eligibility.profile_fields(args.profile) if args.profile else {}
        tracked: Tracked = read_tracked(args.targets) if args.targets else (set(), set())
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    look_for, skip = title_words(profile) if profile else ([], [])
    titles = args.title or (searches(profile, look_for) if profile else [])
    if not titles:
        print("error: nothing to search for; use --title, or --profile with the kinds of job you want", file=sys.stderr)
        return 2

    since = date.today() - timedelta(days=args.since)
    visa = candidate is None or not candidate.can_work_in({"Germany"})  # most Arbeitnow jobs are there
    names = list(dict.fromkeys(args.feed or FEEDS))
    if not args.feed and visa and candidate and not candidate.relocation:
        names.remove("arbeitnow")  # office jobs abroad, for someone who would not move
    search = Search(since, candidate.country if candidate else "", titles, visa)
    postings, failed = read_feeds(names, search, get_json or (lambda url: http_get_json(url, USER_AGENT, args.timeout)))
    for name, why in failed.items():
        print(f"warning: {NAMES[name]}: {why}", file=sys.stderr)

    found = new_only(select(postings, title=args.title, exclude=[*args.exclude, *skip], since=since, tracked=tracked), tracked)
    notes: list[str] = []
    leads = [Lead(p) for p in found]
    if profile and not args.title:
        clear = [lead for lead in leads if roles.family(lead.posting.title)]  # a feed has every kind of job, so unsure means out
        unsure = len(leads) - len(clear)
        leads, notes = of_their_kind(clear, profile.parent, look_for, notes)
        if unsure:
            notes.append(f"Left out {unsure} whose title does not say what kind of work it is.")
    spoken = next((v for k, v in fields.items() if k.startswith("languages spoken")), "")
    readable = [lead for lead in leads if speaks(spoken, lead.posting)]
    if len(readable) < len(leads):
        notes.append(f"Left out {len(leads) - len(readable)} written in a language your profile does not list.")
    leads, hidden = readable, 0
    if candidate:
        leads, hidden = check_eligibility(leads, candidate, args.show_ineligible, facts)
    years = profile_years(args.profile) if args.profile else None
    own = skills(profile) if profile else []
    fits = {id(lead): fit_of(lead.posting, own, years) for lead in leads}
    if own:
        matching = [lead for lead in leads if fits[id(lead)].skills]
        if len(matching) < len(leads):
            notes.append(f"Left out {len(leads) - len(matching)} that name none of the skills in your profile's Stack.")
        leads = matching
    leads.sort(key=lambda lead: rank(lead, fits[id(lead)]))  # within each group, still the newest first
    leads, repeats = few_per_company(leads)
    if repeats:
        notes.append(f"Left out {repeats} more from companies already listed {PER_COMPANY} times.")
    if len(leads) > args.limit:
        notes.append(f"{len(leads) - args.limit} more not shown; --limit N shows more.")
        leads = leads[:args.limit]
    for lead in leads:
        p = lead.posting
        p.warnings = text_warnings(getattr(p, "raw", ""), p.description)
        lead.posting = Posting(**{f.name: getattr(p, f.name) for f in dataclass_fields(Posting)})
    for line in injection_notes(leads):
        print(line, file=sys.stderr)

    read = ", ".join(NAMES[name] for name in names if name not in failed) or "no feed"
    stats = f"read {len(postings)} jobs from {read}; listed here: the last {args.since} days"
    notes.append("The date is when the feed listed the job. posted_date.py <link on the company's own board> gives the company's.")
    if args.format == "json":
        print(render_json(leads, args.with_text))
    elif args.format == "csv":
        print(render_csv(leads))
    else:
        print(render_table(leads, Ui(), stats, hidden))
    for note in ([f"{stats[0].upper()}{stats[1:]}; {hidden} not open to you."] if args.format != "table" else []) + notes:
        print(note, file=sys.stderr)
    return 1 if len(failed) == len(names) and not postings else 0


if __name__ == "__main__":
    sys.exit(main())
