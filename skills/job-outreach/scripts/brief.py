"""Today's brief: follow-ups due, to-dos due, what is stuck and jobs to work on, with a rough time for each.
It puts every intro waiting to be recorded into one item, and names a company you closed that now has a job worth another look.
Given the answers of still_alive.py, it says which applications' postings were taken down, reposted or changed.

    python scripts/brief.py --tracker <folder> [--check-postings]
    python scripts/brief.py --tracker <folder> --keep-open <company> <role> [--link <link>]

Reads only local files, unless --check-postings also reads the postings of open applications.

--keep-open records your no to closing an application whose posting is gone, in <folder>/kept_open.csv, so
the brief stops asking until the row changes or the posting is back. That record is all this writes:
--keep-open adds it, and --check-postings drops it once the posting is up again.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eligibility import candidate_from_profile
from intro_script import check
from posting_facts import sentences
from shortlist import shortlist
from still_alive import CHANGED, GONE, REPOSTED, STILL_UP, GetPage, check_applications
from tracker import (
    APPLIED,
    CLOSE_REASONS,
    FINAL,
    REOPENABLE,
    close_reason,
    company_key,
    contact_channel,
    normalize,
    parse_day,
    read_actions,
    read_rows,
)
from ui import Ui, clean_record, display_width, truncate, utf8_output
from web import GetJson
from writing_rules import profile_years

# Rough minutes by kind of work. A job's kind is its next step on the shortlist.
MINUTES = {"follow up": 10, "to-do": 15, "stuck": 5, "gone": 5, "apply": 30, "draft": 20, "check": 10}
TAKE_MINUTES = 3  # setup and retakes, for each intro recorded
UNSENT = ("", "to research", "ready")  # statuses of an open target that is not sent yet
RECORDABLE = (*UNSENT, "replied", "interview")  # they can be asked for a video after applying, too
# What a to-do's "Waiting for" says when it waits for a recording. A video call is not one.
RECORDING = re.compile(r"\b(?:record(?:ing)?s?|voice|video(?![ -]?(?:call|chat|interview|meeting)))\b", re.IGNORECASE)
# (key, heading, most lines shown), so the whole brief fits on one screen.
SECTIONS = (("follow_ups", "Follow-ups due", 4), ("taken_down", "Posting taken down (nothing closes without your yes)", 3),
            ("actions", "To-dos", 3),
            ("stuck", "Stuck: waiting, and the date has come or there is none", 2), ("second_chances", "Worth another look: closed before (nothing reopens without your yes)", 2),
            ("recordings", "Recordings", 1), ("jobs", "Jobs to work on", 3))
MAX_WIDTH = 100
NUMBER_WORDS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
_COUNT = rf"(?:\d{{1,2}}|\b(?:{'|'.join(NUMBER_WORDS)})\b)"
# "5 years", "5+ yrs", "3-5 years": the first number is the least asked for.
YEARS_ASKED = re.compile(rf"(?<![\d.])({_COUNT})\s*(\+|plus\b)?(?:\s*(?:-|\u2013|\u2014|to\b)\s*{_COUNT}\s*\+?)?"
                         r"\s*(?:years?|yrs?)\b", re.IGNORECASE)
REQUIREMENT = re.compile(r"\bexperience\b|\brequir|\bminimum\b|\bat least\b", re.IGNORECASE)
FOUNDER = re.compile(r"\b(?:co-?)?founders?\b", re.IGNORECASE)
SECOND_SENT = re.compile(r"\bsecond follow-?up sent\b", re.IGNORECASE)  # in the notes, as SKILL.md Step 5 writes it
KEPT = "kept_open.csv"  # in the tracker folder: your no to closing an application whose posting is gone
KEPT_COLUMNS = ["Company", "Role", "Link", "Row", "Said on"]


def _flat(text: str) -> str:
    """One line: a tracker cell may hold line breaks and tabs."""
    return " ".join((text or "").split())


def _item(text: str, kind: str, due: date | None, today: date, **extra: str) -> dict:
    return {"text": _flat(text), "due": due.isoformat() if due else "",
            "days_late": (today - due).days if due else None, "minutes": MINUTES[kind], **extra}


def _oldest_first(items: list[dict]) -> list[dict]:
    """Most overdue first, undated last; otherwise the table's order."""
    return sorted(items, key=lambda i: i["due"] or "9999")


def second_follow_up(row: dict[str, str]) -> bool:
    """One more follow-up is allowed: an email straight to a founder, followed up once and not twice."""
    contact = row.get("Contact", "")
    to_founder = contact_channel(contact) == "founder email" or (
        contact_channel(contact) == "email" and bool(FOUNDER.search(contact)))
    return row["Status"].lower() == "followed up" and to_founder and not SECOND_SENT.search(row.get("Reply / notes", ""))


def follow_ups(rows: list[dict[str, str]], today: date) -> list[dict]:
    items = []
    for row in rows:
        due = parse_day(row.get("Follow-up", ""))
        if row["Status"].lower() in ("sent", "followed up") and due and due <= today:
            items.append(_item(f"{row['Company']}: {row['Role']}", "follow up", due, today,
                               company=_flat(row["Company"]), role=_flat(row["Role"]),
                               status=_flat(row["Status"]), link=_flat(row.get("Link", "")), actions=[],
                               second_follow_up=second_follow_up(row), posting="", posting_reason="", new_link="", suggestion=""))
    return _oldest_first(items)


def undated(rows: list[dict[str, str]]) -> list[str]:
    """Sent applications whose Follow-up cell holds something that is not a date: they would never come due."""
    return [f"{_flat(row['Company'])}: {_flat(row['Role'])} ({_flat(row['Follow-up'])})" for row in rows
            if row["Status"].lower() in ("sent", "followed up") and re.search(r"\d", row.get("Follow-up", ""))
            and not parse_day(row["Follow-up"])]


def check_postings(folder: Path, get_json: GetJson | None = None,
                   get_page: GetPage | None = None) -> tuple[list[dict[str, str]], str]:
    """(still_alive answers, "") from the network, or ([], one line saying why there are none)."""
    try:
        alive = check_applications(folder, get_json, get_page)
    except Exception as exc:  # noqa: BLE001 - the brief must still be written
        return [], f"The postings of your open applications could not be checked: {_flat(str(exc))}"
    try:
        forget_returned(folder, alive)
    except (OSError, ValueError, csv.Error):
        pass  # the record stays; the answers are still good
    return alive, ""


def _suggestion(status: str, kept: bool = False) -> str:
    """What to do about a posting that was taken down. `kept`: you already said no to closing it."""
    step = {"sent": "do not call it open; check in or ask if it was filled",
            "followed up": "no second follow-up"}.get(status.lower(), "ask your contact if it is still open")
    return f"{step}; {'kept open, as you said' if kept else 'close as role-filled only on your yes'}"


def _application(row: dict) -> tuple[str, str, str]:
    """Which application an item or a still_alive answer is about. The link tells two openings apart."""
    return normalize(row["company"]), normalize(row["role"]), _flat(row["link"])


# ---------- your no to closing ----------

def _fingerprints(rows: list[dict[str, str]]) -> dict[tuple[str, str, str], str]:
    """Each application's row as it is now, so that any edit to it can be told. Empty cells do not count."""
    seen: dict[tuple[str, str, str], list] = {}
    for row in rows:
        key = _application({"company": row["Company"], "role": row["Role"], "link": row.get("Link", "")})
        seen.setdefault(key, []).append(sorted((k, _flat(v)) for k, v in row.items() if k and _flat(v or "")))
    return {key: hashlib.sha256(json.dumps(cells).encode("utf-8")).hexdigest()[:16] for key, cells in seen.items()}


def _read_kept(folder: Path) -> list[dict[str, str]]:
    path = folder / KEPT
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        return [{column: row.get(column) or "" for column in KEPT_COLUMNS} for row in csv.DictReader(f)]


def _write_kept(folder: Path, records: list[dict[str, str]]) -> None:
    with (folder / KEPT).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, KEPT_COLUMNS)
        writer.writeheader()
        writer.writerows(records)


def _record_key(record: dict[str, str]) -> tuple[str, str, str]:
    return _application({"company": record["Company"], "role": record["Role"], "link": record["Link"]})


def kept_open(folder: Path, rows: list[dict[str, str]]) -> set[tuple[str, str, str]]:
    """The applications you said no to closing, whose rows have not changed since."""
    now = _fingerprints(rows)
    return {_record_key(r) for r in _read_kept(folder) if now.get(_record_key(r)) == r["Row"]}


def keep_open(folder: Path, company: str, role: str, link: str | None, today: date) -> str:
    """Record a no to closing one sent application. Returns one line saying so."""
    rows = read_rows(str(folder / "targets.csv"))
    found = [r for r in rows if r["Status"].lower() in APPLIED and _pair(r) == (normalize(company), normalize(role))
             and (link is None or _flat(r.get("Link", "")) == _flat(link))]
    if not found:
        raise ValueError(f"no sent application for {company}: {role} in targets.csv")
    links = {_flat(r.get("Link", "")) for r in found}
    if len(links) > 1:
        raise ValueError(f"{company}: {role} has more than one opening; name one with --link")
    link = links.pop()
    key = _application({"company": company, "role": role, "link": link})
    record = {"Company": _flat(found[0]["Company"]), "Role": _flat(found[0]["Role"]), "Link": link,
              "Row": _fingerprints(rows)[key], "Said on": today.isoformat()}
    _write_kept(folder, [r for r in _read_kept(folder) if _record_key(r) != key] + [record])
    return f"Kept open: {record['Company']}: {record['Role']}. Not asked again unless the row or its posting changes."


def forget_returned(folder: Path, alive: Sequence[dict[str, str]]) -> None:
    """Drop the no for a posting that is up again, so a later removal is asked about. "Could not check" keeps it."""
    back = {_application(a) for a in alive if a["answer"] in (STILL_UP, CHANGED, REPOSTED)}
    records = _read_kept(folder)
    left = [r for r in records if _record_key(r) not in back]
    if len(left) < len(records):
        _write_kept(folder, left)


def mark_postings(due: list[dict], alive: Sequence[dict[str, str]],
                  kept: set[tuple[str, str, str]] = frozenset()) -> None:
    """Put each posting's answer on its follow-up. Only a gone posting changes what is suggested."""
    answers = {_application(a): a for a in alive}
    for item in due:
        if answer := answers.get(_application(item)):
            item.update(posting=answer["answer"], posting_reason=answer["reason"], new_link=answer["new_link"])
            if answer["answer"] == GONE:
                item["kept_open"] = _application(item) in kept
                item["suggestion"] = _suggestion(item["status"], item["kept_open"])
                item["second_follow_up"] = False  # never chase a role that is gone


def taken_down(shown: list[dict], alive: Sequence[dict[str, str]], today: date,
               kept: set[tuple[str, str, str]] = frozenset()) -> list[dict]:
    """Gone postings that no shown follow-up already tells of; those you kept open come last."""
    told = {_application(f) for f in shown}
    items = [_item(f"{a['company']}: {a['role']} ({a['status']})", "gone", None, today, company=_flat(a["company"]),
                   role=_flat(a["role"]), status=_flat(a["status"]), link=_flat(a["link"]), posting=a["answer"],
                   posting_reason=a["reason"], new_link="", kept_open=_application(a) in kept,
                   suggestion=_suggestion(a["status"], _application(a) in kept))
             for a in alive if a["answer"] == GONE and _application(a) not in told]
    return sorted(items, key=lambda i: i["kept_open"])  # a new question is never pushed past the cap


def actions_and_stuck(actions: list[dict[str, str]], today: date) -> tuple[list[dict], list[dict]]:
    """Open to-dos that are yours to do now, and those waiting on someone with no later date to wake them."""
    todo, stuck = [], []
    for row in actions:
        due = parse_day(row.get("Due", ""))
        if due and due > today:
            continue
        target, waiting = row.get("Target", ""), row.get("Waiting for", "")
        text = f"{target}: {row['What']}" if target and target.lower() not in row["What"].lower() else row["What"]
        extra = {"target": _flat(target), "waiting_for": _flat(waiting)}
        if waiting:
            stuck.append(_item(f"{text} (waiting for {waiting})", "stuck", due, today, **extra))
        else:
            todo.append(_item(text, "to-do", due, today, **extra))
    return _oldest_first(todo), _oldest_first(stuck)


def _about(action: dict, follow_up: dict) -> bool:
    """The to-do's target is this company (a role may follow it), or its text names the company."""
    company = follow_up["company"].lower()
    target = action["target"].lower()
    if not company:
        return False
    if target.startswith(company):  # "Acme - Developer" is Acme, "Acme Labs" is not
        rest = target[len(company):].strip()
        return not rest or rest[0] in "-:,(/|\u2013\u2014" or rest == follow_up["role"].lower()
    return bool(re.search(rf"(?<!\w){re.escape(follow_up['company'])}(?!\w)", action["text"]))


def merge_actions(shown: list[dict], items: list[dict]) -> list[dict]:
    """Move each to-do about a shown follow-up under it, so one target appears once. Returns the rest."""
    rest = []
    for item in items:
        matches = [f for f in shown if _about(item, f)]
        if matches:  # several roles at one company: prefer the one the to-do names
            max(matches, key=lambda f: f["role"].lower() in f"{item['target']} {item['text']}".lower())["actions"].append(item)
        else:
            rest.append(item)
    return rest


def jobs(rows: list[dict[str, str]], today: date) -> list[dict]:
    items = []
    for pick in shortlist(rows, today)[0]:
        kind = next((k for k in ("apply", "draft") if pick.next.startswith(k)), "check")
        items.append(_item(f"{pick.company}: {pick.role} - {pick.next}", kind, None, today, company=_flat(pick.company),
                           role=_flat(pick.role), next=pick.next, link=_flat(pick.link)))
    return items


def years_asked(text: str) -> int | None:
    """The most years a job's text asks for, or None if it states none.

    A number of years counts with a "+" or in a sentence about a requirement or experience.
    """
    found = []
    for sentence in sentences(text):
        for match in YEARS_ASKED.finditer(sentence):
            if match.group(2) or REQUIREMENT.search(sentence):
                count = match.group(1).lower()
                found.append(int(count) if count.isdigit() else NUMBER_WORDS.index(count) + 1)
    return max(found, default=None)


def second_chances(rows: list[dict[str, str]], postings: Sequence[Sequence[str]], today: date,
                   years: float | None = None) -> list[dict]:
    """A job at a company closed for a reason that can go away, one per company.

    The job is an open target on the shortlist, or one of `postings` (company, title, link) just found
    on the boards, with the posting's text as a fourth value if it was read. Never a company closed for
    location or turned down by the user, or one already in progress. After a close for experience, the
    job must state years asked (in its Eligibility cell or posting) that are within `years`, the
    user's own. An older tracker has no close reasons, so it gets none.
    """
    closed: dict[str, tuple[str, str]] = {}  # company: (reason, close date or "")
    out: set[str] = set()
    for row in rows:
        company, status = company_key(row["Company"]), row["Status"].lower()
        reason = close_reason(row) if status == "closed" else ""
        if reason in REOPENABLE:
            if closed.get(company, ("",))[0] != "experience":  # the years still have to fit
                closed[company] = reason, _flat(row.get("Close date", ""))
        elif reason in FINAL or status in APPLIED:
            out.add(company)
    eligibility = {(r["Company"], r["Role"], r.get("Link", "")): r.get("Eligibility", "") for r in rows}
    found = [(p.company, p.role, p.link, eligibility.get((p.company, p.role, p.link), ""))
             for p in shortlist(rows, today)[0]]
    items = []
    for company, role, link, *text in [*found, *postings]:
        key = company_key(company)
        if key in closed and key not in out:
            reason, day = closed[key]
            if reason == "experience":
                asked = years_asked(text[0] if text else "")
                if years is None or asked is None or asked > years:
                    continue
            out.add(key)
            when = f" on {day}" if parse_day(day) else ""
            items.append(_item(f"{company}: {role} - closed before{when}: {CLOSE_REASONS[reason]}", "check", None, today,
                               company=_flat(company), role=_flat(role), link=_flat(link), reason=reason))
    return items


def _key(text: str) -> str:
    """Letters and digits only, so "applications/acme-developer" is the folder for Acme, Developer."""
    return re.sub(r"[\W_]+", "", text.casefold())


def _pair(row: dict) -> tuple[str, str]:
    return normalize(row["Company"]), normalize(row["Role"])


def _targets_of(action: dict, rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """The targets still open for a recording that a to-do is about. A role it names narrows them, even to none."""
    about = [r for r in rows if _about(action, {"company": _flat(r["Company"]), "role": _flat(r["Role"])})]
    said = _key(f"{action['target']} {action['text']}")
    named = [r for r in about if _key(r["Role"]) and _key(r["Role"]) in said]
    return [r for r in named or about if r["Status"].lower() in RECORDABLE]


def _heading(path: Path) -> str:
    """The "<Company>, <Role>" of the script's "# Intro:" line, as a key; "" when there is none."""
    try:
        found = re.match(r"\s*#[ \t]+Intro:(.*)", path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError):
        return ""
    return _key(found.group(1)) if found else ""


def _scripts(folder: Path, rows: list[dict[str, str]]) -> dict[tuple[str, str], Path]:
    """Each target's intro.md, found by its folder's name, or by its "# Intro:" line when the name is
    shortened. A line that names only the company counts when one open target has that company."""
    paths = sorted(folder.glob("applications/*/intro.md"))
    folders = {_key(path.parent.name): path for path in paths}
    found = {_pair(r): folders[_key(r["Company"] + r["Role"])] for r in rows
             if _key(r["Company"] + r["Role"]) in folders}
    for path in (p for p in paths if p not in found.values()):
        heading = _heading(path)
        if not heading:
            continue
        about = [r for r in rows if _key(r["Company"] + r["Role"]) == heading]
        if not about:
            company = [r for r in rows if _key(r["Company"]) == heading and r["Status"].lower() in RECORDABLE]
            about = company if len(company) == 1 else []
        for row in about:
            found.setdefault(_pair(row), path)
    return found


def _script(path: Path | None) -> tuple[str, int]:
    """What must be fixed before this intro can be recorded ("" if nothing), and its spoken seconds."""
    if path is None:
        return "no script yet", 0
    try:
        result = check(path)
    except (OSError, UnicodeDecodeError):
        return "cannot be read", 0
    if not result["words"]:
        problem = "empty"
    elif not result["fits"]:
        problem = "too long"
    elif result["unsourced"]:
        problem = f"unsourced: {', '.join(result['unsourced'])}"
    else:
        problem = ""
    return problem, result["seconds_estimated"]


def _quoted(path: str) -> str:
    return path if re.fullmatch(r"[\w./:\\~-]+", path) else f'"{path}"'


def recordings(folder: Path, rows: list[dict[str, str]], stuck: list[dict],
               today: date) -> tuple[list[dict], list[dict], set[tuple[str, str]]]:
    """One item for every intro still to record, the stuck to-dos it does not cover, and its targets.

    An intro waits when its target has an intro.md, or an open to-do waiting for a recording, and is not sent
    yet, or has replied or reached an interview. For the last two, an intro.md alone does not count once a
    recording to-do for the target is done: it was sent.
    """
    files = _scripts(folder, rows)
    _, finished = actions_and_stuck(read_actions(folder / "actions.csv", done=True), date.max)
    sent = {_pair(r) for action in finished if RECORDING.search(action["waiting_for"])
            for r in _targets_of(action, rows) if r["Status"].lower() not in UNSENT}
    waiting = {_pair(r): r for r in rows
               if r["Status"].lower() in RECORDABLE and _pair(r) in files and _pair(r) not in sent}
    rest, dates = [], []
    for action in stuck:
        found = _targets_of(action, rows) if RECORDING.search(action["waiting_for"]) else []
        if not found:
            rest.append(action)
            continue
        if not any(_pair(r) in waiting for r in found):
            waiting[_pair(found[0])] = found[0]
        if action["due"]:
            dates.append(date.fromisoformat(action["due"]))
    if not waiting:
        return [], rest, set()
    scripts = []
    for row in (r for r in rows if waiting.get(_pair(r)) is r):
        path = files.get(_pair(row))
        problem, seconds = _script(path)
        scripts.append({"company": _flat(row["Company"]), "role": _flat(row["Role"]),
                        "path": path.as_posix() if path else "", "ready": not problem, "problem": problem,
                        "seconds_estimated": seconds})
    companies = [s["company"] for s in scripts]

    def name(script: dict) -> str:
        company = script["company"]
        return f"{company} ({script['role']})" if companies.count(company) > 1 else company

    ready = [s for s in scripts if s["ready"]]
    fix = "; ".join(f"{name(s)}: {s['problem']}" for s in scripts if not s["ready"])
    if ready:
        many = "s in one sitting" if len(ready) > 1 else ""
        text = f"Record {len(ready)} intro{many}: {', '.join(name(s) for s in ready)}"
        paths = " ".join(_quoted(s["path"]) for s in ready)
        page = _quoted((folder / "applications" / "recordings.html").as_posix())
        command = f"python scripts/prompter.py {paths} -o {page} --open"
        minutes = math.ceil(sum(s["seconds_estimated"] for s in ready) / 60) + TAKE_MINUTES * len(ready)
    else:
        text = f"Fix before recording: {fix}"
        command, minutes = "", MINUTES["stuck"] * len(scripts)
    item = _item(text, "to-do", min(dates, default=None), today, command=command, fix_first=fix, scripts=scripts)
    item["minutes"] = minutes
    return [item], rest, set(waiting)


def last_next(folder: Path, today: date) -> list[dict]:
    """For a tracker without an Actions table: the last log row's "Next" text, as one to-do.
    A date at its start is the due date."""
    log = folder / "log.csv"
    if not log.exists():
        return []
    with log.open(newline="", encoding="utf-8-sig") as f:
        rows = [clean_record(row) for row in csv.DictReader(f) if any(row.values())]
    text = _flat(rows[-1].get("Next") or "") if rows else ""
    dated = re.match(r"(\d{4}-\d{2}-\d{2})(?!\d)\s*[:,\-\u2013\u2014]?\s*", text)
    due = parse_day(dated.group(1)) if dated else None
    if due:
        if due > today:
            return []
        text = text[dated.end():] or text
    return [_item(f"Last log's Next: {text}", "to-do", due, today, target="", waiting_for="")] if text else []


def build(folder: Path, today: date, postings: Sequence[Sequence[str]] = (),
          alive: Sequence[dict[str, str]] = ()) -> dict:
    """`postings` are new jobs that fit, as (company, title, link, text); only the morning run has them.
    `alive` is what still_alive.check_applications answered, if the postings were checked."""
    rows = read_rows(str(folder / "targets.csv"))
    todo, stuck = actions_and_stuck(read_actions(folder / "actions.csv"), today)
    due = follow_ups(rows, today)
    kept = kept_open(folder, rows)
    mark_postings(due, alive, kept)
    record, stuck, recording = recordings(folder, rows, stuck, today)
    shown = due[:SECTIONS[0][2]]  # a follow-up past the cap must not swallow its to-do
    todo, stuck = merge_actions(shown, todo), merge_actions(shown, stuck)
    if not (folder / "actions.csv").exists():
        todo = last_next(folder, today)  # one long text about many things, so never merged
    profile = folder / "profile.md"
    try:
        years = profile_years(str(profile)) if profile.exists() else None
    except (OSError, ValueError):
        years = None
    again = second_chances(rows, postings, today, years)
    again = [i for i in again if (normalize(i["company"]), normalize(i["role"])) not in recording]
    cap = next(cap for key, _, cap in SECTIONS if key == "second_chances")
    listed = {(i["company"], i["role"]) for i in again[:cap]}  # a job is listed once
    work = [i for i in jobs(rows, today) if (i["company"], i["role"]) not in listed
            and (normalize(i["company"]), normalize(i["role"])) not in recording]
    found = {"follow_ups": due, "taken_down": taken_down(shown, alive, today, kept), "actions": todo, "stuck": stuck, "second_chances": again,
             "recordings": record, "jobs": work}
    unread = undated(rows)
    brief: dict = {"today": today.isoformat(), "nothing_to_do": not any(found.values()) and not unread,
                   "unreadable_follow_ups": unread}
    for key, _, cap in SECTIONS:
        brief[key] = {"items": found[key][:cap], "more": max(0, len(found[key]) - cap)}
    brief["minutes_shown"] = sum(i["minutes"] for key, _, _ in SECTIONS for i in brief[key]["items"])
    return brief


def local_today(folder: Path) -> date:
    """Today in the profile's time zone, or by this computer's clock if the profile does not give one."""
    try:
        utc = candidate_from_profile(str(folder / "profile.md")).utc
    except (OSError, ValueError):
        utc = None
    return date.today() if utc is None else (datetime.now(timezone.utc) + timedelta(hours=utc)).date()


# ---------- output ----------

def _when(item: dict) -> str:
    days = item["days_late"]
    if days is None:
        return ""
    return "due today" if days == 0 else f"{days} day{'s' if days > 1 else ''} late"


def _posting_lines(item: dict, width: int, ui: Ui) -> list[str]:
    """What the posting check adds under an item. Nothing for one still up or not checked."""
    answer, reason = item.get("posting", ""), item.get("posting_reason", "")
    if answer == GONE:
        lines = [f"posting gone: {reason}", item["suggestion"]]
    elif answer == REPOSTED:
        return ["    posting reposted, the follow-up can point to the new link:", f"    {item['new_link']}"]
    elif answer == CHANGED:
        lines = [f"posting changed: {reason}"]
    else:
        return []
    return [f"    {truncate(line, width - 4, ui.unicode)}" for line in lines]


def render_text(brief: dict, ui: Ui) -> str:
    if brief["nothing_to_do"]:
        return "Nothing to do today."
    width = min(ui.width, MAX_WIDTH)
    out = [ui.heading(f"Brief for {brief['today']}", f"about {brief['minutes_shown']} min for what is shown (rough)")]
    for key, title, _ in SECTIONS:
        items, more = brief[key]["items"], brief[key]["more"]
        if not items:
            continue
        out += ["", ui.heading(title)]
        for item in items:
            tail = "  ".join(t for t in (_when(item), f"~{item['minutes']} min") if t)
            room = max(20, width - display_width(tail) - 4)
            out.append(f"  {truncate(item['text'], room, ui.unicode)}  {ui.style(tail, 'grey')}")
            out += _posting_lines(item, width, ui)
            if item.get("second_follow_up"):
                out.append("    founder email: one second follow-up, then close it")
            if item.get("actions"):
                also = "; ".join(a["text"] for a in item["actions"])
                out.append(f"    {truncate('to-do: ' + also, width - 4, ui.unicode)}")
            if item.get("command"):
                if item["fix_first"]:
                    out.append(f"    {truncate('fix first: ' + item['fix_first'], width - 4, ui.unicode)}")
                out.append(f"    {item['command']}")  # never cut, so it can be copied
        if more:
            out.append(ui.style(f"  +{more} more", "grey"))
    if unread := brief["unreadable_follow_ups"]:
        out += ["", f"{ui.marker('warn')} Follow-up date not readable, so it never comes due. Write it as YYYY-MM-DD:",
                *(f"  {line}" for line in unread)]
    return "\n".join(out)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Today's brief from a local tracker: what is due, stuck and worth working on.")
    ap.add_argument("--tracker", required=True, help="the local tracker folder")
    ap.add_argument("--today", help="YYYY-MM-DD (default: today in the profile's time zone)")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--check-postings", action="store_true",
                    help="also read the postings of open applications over the network (default: local files only)")
    ap.add_argument("--keep-open", nargs=2, metavar=("COMPANY", "ROLE"),
                    help="record your no to closing an application whose posting is gone, then stop")
    ap.add_argument("--link", help="with --keep-open: which opening, when the role has more than one")
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None, get_page: GetPage | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    folder = Path(args.tracker)
    try:
        today = date.fromisoformat(args.today) if args.today else local_today(folder)
        if args.keep_open:
            print(keep_open(folder, *args.keep_open, args.link, today))
            return 0
        alive, note = check_postings(folder, get_json, get_page) if args.check_postings else ([], "")
        brief = build(folder, today, alive=alive)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if note:
        brief["posting_check_note"] = note
    if args.format == "json":
        print(json.dumps(brief, indent=2, ensure_ascii=False))
    else:
        print(render_text(brief, Ui()) + (f"\n{note}" if note else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
