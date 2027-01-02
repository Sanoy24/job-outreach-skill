"""UTC offsets, time-zone requirements in postings, and the hours you share with a company.

python time_zones.py --profile profile.md --their-zone Europe/Berlin
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import NamedTuple
from zoneinfo import ZoneInfo

from ui import utf8_output

TZ_ABBR = {"est": -5, "edt": -4, "et": -5, "eastern": -5, "cst": -6, "cdt": -5, "ct": -6, "central": -6,
           "mst": -7, "mdt": -6, "mt": -7, "pst": -8, "pdt": -7, "pt": -8, "pacific": -8, "gmt": 0, "utc": 0,
           "bst": 1, "cet": 1, "cest": 2, "eet": 2, "eest": 3, "wat": 1, "cat": 2, "eat": 3, "sast": 2,
           "ist": 5.5, "sgt": 8, "jst": 9, "aest": 10, "aedt": 11}
TZ_TOKEN = r"(?:(?:UTC|GMT)\s*[+\-−]\s*\d{1,2}(?::\d{2})?|(?:UTC|GMT)|" + "|".join(sorted(
    (k.upper() for k in TZ_ABBR if len(k) <= 4), key=len, reverse=True)) + r")"
TZ_RANGE = re.compile(r"(?P<a>(?:UTC|GMT)\s*[+\-−]\s*\d{1,2}(?::\d{2})?|(?:UTC|GMT))\s*(?:to|-|–|—|and|through)\s*"
                      r"(?P<b>(?:UTC|GMT)?\s*[+\-−]\s*\d{1,2}(?::\d{2})?|(?:UTC|GMT))", re.IGNORECASE)
TZ_WITHIN = re.compile(r"(?:within|\+/-|±|plus or minus)\s*(?P<n>\d{1,2})\s*hours?\s*(?:of|from)\s*(?P<z>" + TZ_TOKEN + r")\b")
TZ_OVERLAP = re.compile(r"(?:overlap|work|available|working)\b[^.\n]{0,60}?\b(?P<z>(?-i:" + TZ_TOKEN +
                        r"|US|U\.S\.?)|US East Coast|US West Coast|European|Europe(?:an)?)\b[^.\n]{0,25}?\b(?:hours|time\s*zone|business hours|working hours)", re.IGNORECASE)
# "4 hours of overlap with EST." - no "hours" after the zone, so the pattern above misses it.
TZ_OVERLAP_WITH = re.compile(r"\boverlap\b[^.\n]{0,35}?\b(?:with|in)\s+(?:the\s+)?(?P<z>(?-i:" + TZ_TOKEN +
                             r")|US East Coast|US West Coast)\b", re.IGNORECASE)

# "4 hours of overlap", "a 2-hour overlap", "overlap of 3 to 4 hours". "Overlap 10am-2pm" is a time of day, not a count.
_COUNT = r"(\d{1,2})(?:\s*(?:-|–|to)\s*\d{1,2})?\s*\+?[\s-]*(?:hours?|hrs?)\b"
OVERLAP_COUNT = re.compile(_COUNT + r"['’]?\s+(?:(?:of|daily|minimum|per\s+day|a\s+day)\s+)*overlap|"
                           r"overlap\s+(?:(?:of|for|by|at\s+least|a\s+minimum\s+of)\s+)*" + _COUNT, re.IGNORECASE)
# A range that says where the team already is, or what they would like, rules nobody out.
TEAM_RANGE = re.compile(r"\b(?:spans?|spanning|spread|distributed|scattered|team(?:mates)?|colleagues|employees|customers|clients)\b|"
                        r"\bwe\s+(?:\w+\s+)?(?:work|live|operate|are)\b", re.IGNORECASE)
ASKED = re.compile(r"\b(?:must|need(?:s|ed)?|hir(?:e|es|ing)|looking\s+for|candidates?|applicants?|you|your|open\s+to)\b|"
                   r"(?<!not )\brequire", re.IGNORECASE)
PREFERRED = re.compile(r"\bprefer(?:red|ably|ence)?\b|\bideal(?:ly)?\b|\bnice\s+to\s+have\b|\ba\s+(?:plus|bonus)\b|"
                       r"\bnot\s+(?:strictly\s+)?required\b", re.IGNORECASE)
MUST = re.compile(r"\bmust\b|(?<!not )(?<!strictly )\brequire", re.IGNORECASE)


def parse_utc(text: str) -> float | None:
    """'UTC+3', 'GMT-5:30', '+3', '3' or plain 'UTC' -> hours east of UTC."""
    text = (text or "").replace("\u2212", "-")
    m = (re.search(r"(?:UTC|GMT)\s*([+-]\s*\d{1,2})(?::(\d{2}))?", text, re.IGNORECASE)
         or re.fullmatch(r"\s*([+-]?\d{1,2})(?::(\d{2}))?\s*", text)
         or re.search(r"\s*([+-]\s*\d{1,2})(?::(\d{2}))?", text))
    if not m:
        return 0.0 if re.search(r"\b(?:UTC|GMT)\b", text, re.IGNORECASE) else None
    hours = int(m.group(1).replace(" ", ""))
    minutes = int(m.group(2) or 0)
    return hours + (minutes / 60 if not m.group(1).lstrip().startswith("-") else -minutes / 60)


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


def time_zone_check(utc: float | None, sentence: str) -> tuple[bool, str] | None:
    """(fits, reason) if the sentence states a time-zone requirement, else None. A preference never rules you out."""
    found = _stated_time_zone(utc, sentence)
    if found and not found[0] and PREFERRED.search(sentence) and not MUST.search(sentence):
        return None
    return found


def _stated_time_zone(utc: float | None, sentence: str) -> tuple[bool, str] | None:
    if utc is None:
        return None
    you = f"you are UTC{utc:+g}"
    m = TZ_RANGE.search(sentence)
    if m and (ASKED.search(sentence) or not TEAM_RANGE.search(sentence)):
        a, b = zone_offset(m.group("a")), zone_offset(m.group("b"))
        if a is not None and b is not None:
            low, high = min(a, b), max(a, b)
            ok = low - 0.01 <= utc <= high + 0.01
            return ok, f"time zones UTC{low:+g} to UTC{high:+g}; {you}"
    m = TZ_WITHIN.search(sentence)
    if m:
        center, n = zone_offset(m.group("z")), int(m.group("n"))
        if center is not None:
            ok = abs(utc - center) <= n
            return ok, f"within {n}h of UTC{center:+g}; {you}"
    m = TZ_OVERLAP.search(sentence) or TZ_OVERLAP_WITH.search(sentence)
    if m:
        center = zone_offset(m.group("z"))
        if center is not None:
            need = 4.0
            stated = OVERLAP_COUNT.search(sentence)
            if stated:
                need = float(stated.group(1) or stated.group(2))
            if overlap_hours(utc, center) >= need:
                return True, f"{need:g}h overlap with UTC{center:+g} hours fits a normal day"
            have, end = flexible_overlap(utc, center)
            if have >= need:
                return True, (f"{need:g}h overlap with UTC{center:+g} hours: possible if you work until about "
                              f"{end % 24:02.0f}:00 your time")
            return False, f"needs {need:g}h overlap with UTC{center:+g} working hours; at most {have:g}h from {you}"
    return None


# ---------- the hours you share with a company ----------

IANA_NAME = re.compile(r"[A-Za-z_]+(?:/[A-Za-z0-9_+\-]+)+")
CLOCK = r"(\d{1,2})(?:[:.](\d{2}))?\s*([ap]\.?m\.?)?"
HOUR_RANGE = re.compile(rf"(?<![\d:+\-]){CLOCK}\s*(?:to|-|–|—|until)\s*{CLOCK}(?![\d:])", re.IGNORECASE)


class Overlap(NamedTuple):
    line: str  # "" when there is nothing true to say
    hours: float | None  # None when it could not be worked out
    spans: list[tuple[str, str]]  # ("15:00", "19:00"), company time
    note: str  # no overlap, what is missing, or clock changes not counted


def _hour_range(text: str) -> tuple[timedelta, timedelta] | None:
    """'10:00 to 19:00', '9-5' or '2pm - 10pm' as times after midnight. An end past midnight is over 24h."""
    found = list(HOUR_RANGE.finditer(text or ""))
    if len(found) != 1:  # none, or a split day or weekend hours: do not guess
        return None
    h1, m1, s1, h2, m2, s2 = found[0].groups()
    start, end, mins1, mins2 = int(h1), int(h2), int(m1 or 0), int(m2 or 0)
    for hour, minute, suffix in ((start, mins1, s1), (end, mins2, s2)):
        if minute > 59 or hour > 24 or (suffix and not 1 <= hour <= 12):
            return None
    if s1:
        start = start % 12 + (12 if s1[0].lower() == "p" else 0)
    if s2:
        end = end % 12 + (12 if s2[0].lower() == "p" else 0)
        if not s1 and s2[0].lower() == "p" and start < 12 and start + 12 < end:  # "1 to 9pm"
            start += 12
    elif s1 and 1 <= end <= 12:  # "9am to 5": the next 5 o'clock
        end = next(h for h in (end % 12, end % 12 + 12, end % 12 + 24) if h > start)
    elif not s1 and start <= 12 and 1 <= end <= 12 and end <= start < end + 12:  # "9 to 5"
        end += 12
    a, b = timedelta(hours=start, minutes=mins1), timedelta(hours=end, minutes=mins2)
    return a, b if b > a else b + timedelta(days=1)


def _zone(text: str) -> tuple[tzinfo | None, str]:
    """An IANA name or a UTC offset as a tzinfo, and a note if clock changes cannot be counted."""
    named = IANA_NAME.search(text)
    if named:
        try:
            return ZoneInfo(named.group()), ""
        except (KeyError, ValueError, OSError):  # unknown name, or Windows without the tzdata package
            pass
    offset = parse_utc(IANA_NAME.sub("", text))
    if offset is None or abs(offset) > 14:
        return None, f"no time zone data for {named.group()} (try: pip install tzdata)" if named else ""
    missing = f"; there is no time zone data for {named.group()}" if named else ""
    return timezone(timedelta(hours=offset)), f"Clock changes are not counted for UTC{offset:+g}{missing}."


def _clock(t: datetime) -> tuple[str, str]:
    if t.minute == 0 and t.hour in (0, 12):
        return ("noon" if t.hour else "midnight"), ""
    return f"{t.hour % 12 or 12}" + (f":{t.minute:02}" if t.minute else ""), "pm" if t.hour >= 12 else "am"


def _span(start: datetime, end: datetime) -> str:
    """'3 to 7 pm', '9:30 am to 1 pm', '9 am to noon'."""
    (a, x), (b, y) = _clock(start), _clock(end)
    first = a if x == y or not x else f"{a} {x}"
    return f"{first} to {b} {y}".rstrip()


def overlap_line(your_hours: str, your_zone: str, their_zone: str, their_hours: str = "09:00 to 17:00",
                 label: str = "", day: date | None = None, their_utc: str = "") -> Overlap:
    """The hours your working day shares with the company's on `day` (their date), in their time.

    Zones are IANA names ("Europe/Berlin") or offsets ("UTC+3"). Only an IANA name follows clock changes.
    `their_utc` is used when there is no data for `their_zone`. Days of the week are not compared.
    """
    def cannot(why: str) -> Overlap:
        return Overlap("", None, [], why)

    yours, theirs = _hour_range(your_hours), _hour_range(their_hours)
    if not yours:
        return cannot(f"cannot read your working hours ({your_hours!r}); give one range like 10:00 to 19:00")
    if not theirs:
        return cannot(f"cannot read their working hours ({their_hours!r}); give one range like 09:00 to 17:00")
    my_zone, my_note = _zone(your_zone or "")
    if not my_zone:
        return cannot(my_note or f"cannot read your time zone ({your_zone!r})")
    zone, note = _zone(their_zone or "")
    if not zone and their_utc:
        zone, note = _zone(f"{their_zone} {their_utc}")
    if not zone:
        return cannot(note or f"cannot read their time zone ({their_zone!r})")
    if my_note and IANA_NAME.search(your_zone):
        note = f"{note} {my_note}".strip()

    day = day or date.today()

    def window(on: date, hours: tuple[timedelta, timedelta], where: tzinfo) -> list[datetime]:
        midnight = datetime(on.year, on.month, on.day)
        return [(midnight + h).replace(tzinfo=where).astimezone(timezone.utc) for h in hours]

    their_start, their_end = window(day, theirs, zone)
    shared: list[list[datetime]] = []
    for shift in (-2, -1, 0, 1, 2):  # your day may fall on another date than theirs
        start, end = window(day + timedelta(days=shift), yours, my_zone)
        start, end = max(start, their_start), min(end, their_end)
        if start >= end:
            continue
        if shared and start <= shared[-1][1]:
            shared[-1][1] = max(shared[-1][1], end)
        else:
            shared.append([start, end])

    if not shared:
        return Overlap("", 0.0, [], f"No overlap between your working hours and theirs on {day}. {note}".strip())
    hours = sum((end - start).total_seconds() for start, end in shared) / 3600
    local = [(start.astimezone(zone), end.astimezone(zone)) for start, end in shared]
    named = IANA_NAME.search(their_zone)
    label = label or (named.group().split("/")[-1].replace("_", " ") if named else their_zone.strip())
    line = f"I overlap with your team {' and '.join(_span(*piece) for piece in local)} {label} time"
    return Overlap(line, hours, [(f"{a:%H:%M}", f"{b:%H:%M}") for a, b in local], note)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="The hours your working day shares with a company's.")
    p.add_argument("--profile", help="profile.md, for your working hours and time zone")
    p.add_argument("--hours", help='your working hours in your own time, e.g. "10:00 to 19:00"')
    p.add_argument("--zone", help="your time zone: Europe/Lisbon or UTC+3")
    p.add_argument("--their-zone", required=True, help="the company's time zone: Europe/Berlin or UTC+1")
    p.add_argument("--their-hours", default="09:00 to 17:00", help="their working hours (default: %(default)s)")
    p.add_argument("--their-utc", default="", help="their UTC offset, used if there is no data for --their-zone")
    p.add_argument("--label", default="", help='place name in the line (default: from the zone, "Berlin")')
    p.add_argument("--date", help="YYYY-MM-DD, for clock changes (default: today)")
    p.add_argument("--format", choices=("text", "json"), default="text")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    hours, zone = args.hours, args.zone
    try:
        day = date.fromisoformat(args.date) if args.date else date.today()
        if args.profile:  # imported here: eligibility imports this module
            from eligibility import filled_fields

            fields = filled_fields(args.profile)
            hours = hours or fields.get("working hours", "")
            zone = zone or fields.get("time zone (utc offset)", "") or fields.get("time zone", "")
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = overlap_line(hours or "", zone or "", args.their_zone, args.their_hours, args.label, day, args.their_utc)
    if args.format == "json":
        print(json.dumps({"date": day.isoformat(), **result._asdict()}, indent=2, ensure_ascii=False))
    else:
        if result.line:
            print(f"{result.line}\n  {result.hours:g} hours on {day}")
        if result.note:
            print(result.note)
    return 2 if result.hours is None else 0


if __name__ == "__main__":
    sys.exit(main())
