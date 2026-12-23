"""UTC offsets, and whether a time-zone requirement in a posting fits the candidate."""

from __future__ import annotations

import re

TZ_ABBR = {"est": -5, "edt": -4, "et": -5, "eastern": -5, "cst": -6, "cdt": -5, "ct": -6, "central": -6,
           "mst": -7, "mdt": -6, "mt": -7, "pst": -8, "pdt": -7, "pt": -8, "pacific": -8, "gmt": 0, "utc": 0,
           "bst": 1, "cet": 1, "cest": 2, "eet": 2, "eest": 3, "wat": 1, "cat": 2, "eat": 3, "sast": 2,
           "ist": 5.5, "sgt": 8, "jst": 9, "aest": 10, "aedt": 11}
TZ_TOKEN = r"(?:(?:UTC|GMT)\s*[+\-−]\s*\d{1,2}(?::\d{2})?|(?:UTC|GMT)|" + "|".join(sorted(
    (k.upper() for k in TZ_ABBR if len(k) <= 4), key=len, reverse=True)) + r")"
TZ_RANGE = re.compile(r"(?P<a>(?:UTC|GMT)\s*[+\-−]\s*\d{1,2}(?::\d{2})?|(?:UTC|GMT))\s*(?:to|-|–|—|and|through)\s*"
                      r"(?P<b>(?:UTC|GMT)?\s*[+\-−]\s*\d{1,2}(?::\d{2})?|(?:UTC|GMT))", re.IGNORECASE)
TZ_WITHIN = re.compile(r"(?:within|\+/-|±|plus or minus)\s*(?P<n>\d{1,2})\s*hours?\s*(?:of|from)\s*(?P<z>" + TZ_TOKEN + r")\b")
TZ_OVERLAP = re.compile(r"(?:overlap|work|available|working)\b[^.\n]{0,60}?\b(?P<z>" + TZ_TOKEN +
                        r"|U\.?S\.?|US East Coast|US West Coast|European|Europe(?:an)?)\b[^.\n]{0,25}?\b(?:hours|time\s*zone|business hours|working hours)", re.IGNORECASE)
# "4 hours of overlap with EST." - no "hours" after the zone, so the pattern above misses it.
TZ_OVERLAP_WITH = re.compile(r"\boverlap\b[^.\n]{0,20}?\b(?:with|in)\s+(?:the\s+)?(?P<z>" + TZ_TOKEN +
                             r"|US East Coast|US West Coast)\b", re.IGNORECASE)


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
    """(fits, reason) if the sentence states a time-zone requirement, else None."""
    if utc is None:
        return None
    you = f"you are UTC{utc:+g}"
    m = TZ_RANGE.search(sentence)
    if m:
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
            stated = re.search(r"(\d{1,2})\s*(?:\+\s*)?hours?\s+(?:of\s+)?overlap|"
                               r"overlap\s+(?:of\s+)?(?:at\s+least\s+)?(\d{1,2})", sentence, re.IGNORECASE)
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
