"""Today's brief: follow-ups due, to-dos due, what is stuck and jobs to work on, with a rough time for each.
It also names a company you closed that now has a job worth another look.

    python scripts/brief.py --tracker <folder>

Reads only local files and writes nothing.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eligibility import candidate_from_profile
from shortlist import shortlist
from tracker import (
    CLOSE_REASONS,
    FINAL,
    REOPENABLE,
    close_reason,
    normalize,
    parse_day,
    read_actions,
    read_rows,
)
from ui import Ui, clean_record, display_width, truncate, utf8_output

# Rough minutes by kind of work. A job's kind is its next step on the shortlist.
MINUTES = {"follow up": 10, "to-do": 15, "stuck": 5, "apply": 30, "draft": 20, "check": 10}
# (key, heading, most lines shown), so the whole brief fits on one screen.
SECTIONS = (("follow_ups", "Follow-ups due", 4), ("actions", "To-dos", 3),
            ("stuck", "Stuck: waiting, and the date has come or there is none", 2), ("second_chances", "Worth another look: closed before (nothing reopens without your yes)", 2),
            ("jobs", "Jobs to work on", 3))
MAX_WIDTH = 100


def _flat(text: str) -> str:
    """One line: a tracker cell may hold line breaks and tabs."""
    return " ".join((text or "").split())


def _item(text: str, kind: str, due: date | None, today: date, **extra: str) -> dict:
    return {"text": _flat(text), "due": due.isoformat() if due else "",
            "days_late": (today - due).days if due else None, "minutes": MINUTES[kind], **extra}


def _oldest_first(items: list[dict]) -> list[dict]:
    """Most overdue first, undated last; otherwise the table's order."""
    return sorted(items, key=lambda i: i["due"] or "9999")


def follow_ups(rows: list[dict[str, str]], today: date) -> list[dict]:
    items = []
    for row in rows:
        due = parse_day(row.get("Follow-up", ""))
        if row["Status"].lower() in ("sent", "followed up") and due and due <= today:
            items.append(_item(f"{row['Company']}: {row['Role']}", "follow up", due, today,
                               company=_flat(row["Company"]), role=_flat(row["Role"]),
                               status=_flat(row["Status"]), actions=[]))
    return _oldest_first(items)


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


def second_chances(rows: list[dict[str, str]], postings: Sequence[tuple[str, str, str]], today: date) -> list[dict]:
    """A job at a company closed for a reason that can go away, one per company.

    The job is an open target on the shortlist, or one of `postings` (company, title, link) just found
    on the boards. Never a company closed for location or turned down by the user, or one already in
    progress. An older tracker has no close reasons, so it gets none.
    """
    closed: dict[str, str] = {}
    out: set[str] = set()
    for row in rows:
        company, status = normalize(row["Company"]), row["Status"].lower()
        reason = close_reason(row) if status == "closed" else ""
        if reason in REOPENABLE:
            closed[company] = reason
        elif reason in FINAL or status in ("sent", "followed up", "replied", "interview"):
            out.add(company)
    found = [(p.company, p.role, p.link) for p in shortlist(rows, today)[0]]
    items = []
    for company, role, link in [*found, *postings]:
        key = normalize(company)
        if key in closed and key not in out:
            out.add(key)
            reason = closed[key]
            items.append(_item(f"{company}: {role} - closed before: {CLOSE_REASONS[reason]}", "check", None, today,
                               company=_flat(company), role=_flat(role), link=_flat(link), reason=reason))
    return items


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


def build(folder: Path, today: date, postings: Sequence[tuple[str, str, str]] = ()) -> dict:
    """`postings` are new jobs that fit, as (company, title, link); only the morning run has them."""
    rows = read_rows(str(folder / "targets.csv"))
    todo, stuck = actions_and_stuck(read_actions(folder / "actions.csv"), today)
    due = follow_ups(rows, today)
    shown = due[:SECTIONS[0][2]]  # a follow-up past the cap must not swallow its to-do
    todo, stuck = merge_actions(shown, todo), merge_actions(shown, stuck)
    if not (folder / "actions.csv").exists():
        todo = last_next(folder, today)  # one long text about many things, so never merged
    again = second_chances(rows, postings, today)
    cap = next(cap for key, _, cap in SECTIONS if key == "second_chances")
    listed = {(i["company"], i["role"]) for i in again[:cap]}  # a job is listed once
    work = [i for i in jobs(rows, today) if (i["company"], i["role"]) not in listed]
    found = {"follow_ups": due, "actions": todo, "stuck": stuck, "second_chances": again, "jobs": work}
    brief: dict = {"today": today.isoformat(), "nothing_to_do": not any(found.values())}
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
            if item.get("actions"):
                also = "; ".join(a["text"] for a in item["actions"])
                out.append(f"    {truncate('to-do: ' + also, width - 4, ui.unicode)}")
        if more:
            out.append(ui.style(f"  +{more} more", "grey"))
    return "\n".join(out)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Today's brief from a local tracker: what is due, stuck and worth working on.")
    ap.add_argument("--tracker", required=True, help="the local tracker folder")
    ap.add_argument("--today", help="YYYY-MM-DD (default: today in the profile's time zone)")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    folder = Path(args.tracker)
    try:
        today = date.fromisoformat(args.today) if args.today else local_today(folder)
        brief = build(folder, today)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(brief, indent=2, ensure_ascii=False) if args.format == "json" else render_text(brief, Ui()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
