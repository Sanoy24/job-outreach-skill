"""Work out reply rates from the Targets table: by segment, proof point, channel, timing and eligibility."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shortlist import LATE_DAYS, check_open
from tracker import APPLIED, contact_channel, parse_day, read_rows
from ui import Cell, Ui, utf8_output

SENT_STATUSES = set(APPLIED)
WAITING_STATUSES = {"sent", "followed up"}
NO_REPLY = re.compile(r"\bno (?:reply|response|answer)\b|\bnever replied\b", re.IGNORECASE)
REPLY = re.compile(r"\brepl(?:y|ied)\b|\breject(?:ed|ion)\b|\bdeclined\b|\binterview", re.IGNORECASE)
INTERVIEW = re.compile(r"\binterview(?:ed|s)?\b", re.IGNORECASE)
NO_INTERVIEW = re.compile(r"\b(?:no|without|before|not)\s+(?:an?\s+|any\s+|the\s+)?interview(?:ed|s)?\b", re.IGNORECASE)
INBOUND = re.compile(r"\bthey wrote first\b", re.IGNORECASE)  # in Contact, as workflows/recruiter.md writes it
EARLY_DAYS = 3
ENOUGH = 10  # fewer sent than this and one reply swings the rate too far to compare


@dataclass
class Rate:
    name: str
    sent: int = 0
    replied: int = 0
    waiting: int = 0

    @property
    def percent(self) -> int:
        return round(100 * self.replied / self.sent) if self.sent else 0


@dataclass
class Report:
    found: int
    closed_before_sending: int
    sent: int
    replied: int
    interviews: int
    overdue: int
    segments: list[Rate]
    proofs: list[Rate]
    channels: list[Rate]
    timing: list[Rate]  # days from posting to sending
    eligibility: list[Rate]
    inbound: list[str]  # rows the other side started, in none of the numbers above but overdue


def was_sent(row: dict[str, str]) -> bool:
    return bool(row.get("Sent")) or row["Status"].lower() in SENT_STATUSES


def got_reply(row: dict[str, str]) -> bool:
    """A closed row keeps no status of its reply, so its notes decide."""
    status = row["Status"].lower()
    if status in ("replied", "interview"):
        return True
    notes = row.get("Reply / notes", "")
    return status == "closed" and not NO_REPLY.search(notes) and bool(REPLY.search(notes))


def got_interview(row: dict[str, str]) -> bool:
    return row["Status"].lower() == "interview" or (
        got_reply(row) and bool(INTERVIEW.search(NO_INTERVIEW.sub("", row.get("Reply / notes", "")))))


def wrote_first(row: dict[str, str]) -> bool:
    """Marked in Contact, or answered with nothing sent: rows saved before the marker existed."""
    unsent = not row.get("Sent") and row["Status"].lower() in ("replied", "interview")
    return unsent or bool(INBOUND.search(row.get("Contact", "")))


def rates(rows: list[dict[str, str]], name_of: Callable[[dict[str, str]], str]) -> list[Rate]:
    groups: dict[str, Rate] = {}
    for row in rows:
        name = name_of(row) or "not recorded"
        rate = groups.setdefault(name.casefold(), Rate(name))
        rate.sent += 1
        rate.replied += got_reply(row)
        rate.waiting += row["Status"].lower() in WAITING_STATUSES
    return sorted(groups.values(), key=lambda r: (-r.sent, r.name.casefold()))


def timing(row: dict[str, str]) -> str:
    """How long after the posting went up the application was sent."""
    posted, sent = parse_day(row.get("Posted", "")), parse_day(row.get("Sent", ""))
    if not posted or not sent or sent < posted:
        return "dates not known"
    days = (sent - posted).days
    if days <= EARLY_DAYS:
        return f"within {EARLY_DAYS} days"
    return f"{EARLY_DAYS + 1} to {LATE_DAYS} days" if days <= LATE_DAYS else f"over {LATE_DAYS} days"


def eligibility(row: dict[str, str]) -> str:
    return {"ok": "confirmed open to you", "no": "not open to you"}.get(check_open(row.get("Eligibility", "")).status,
                                                                        "not confirmed")


def build_report(rows: list[dict[str, str]], today: date, since_days: int | None = None) -> Report:
    own = [row for row in rows if not wrote_first(row)]
    inbound = [row for row in rows if wrote_first(row)]
    sent = [row for row in own if was_sent(row)]
    if since_days is not None:
        start = today - timedelta(days=since_days)
        sent, inbound = ([row for row in group if (day := parse_day(row.get("Sent", ""))) and day >= start]
                         for group in (sent, inbound))
    overdue = [row for row in rows if row["Status"].lower() in WAITING_STATUSES
               and (due := parse_day(row.get("Follow-up", ""))) and due <= today]
    return Report(
        found=len(own),
        closed_before_sending=sum(row["Status"].lower() == "closed" and not was_sent(row) for row in own),
        sent=len(sent), replied=sum(map(got_reply, sent)), interviews=sum(map(got_interview, sent)), overdue=len(overdue),
        segments=rates(sent, lambda row: row.get("Segment", "")),
        proofs=rates(sent, lambda row: row.get("Lead proof", "")),
        channels=rates(sent, lambda row: contact_channel(row.get("Contact", ""))),
        timing=rates(sent, timing),
        eligibility=rates(sent, eligibility),
        inbound=[f"{row['Company']}: {row['Role']} ({row['Status']})" for row in inbound],
    )


# ---------- output ----------

def _rate_table(title: str, group: list[Rate], ui: Ui) -> str:
    rows: list[list[Cell]] = []
    for r in group:
        percent = f"{r.percent}%" if r.sent >= ENOUGH else "too few"
        rows.append([r.name, f"{r.replied} of {r.sent}", str(r.waiting) if r.waiting else "-",
                     percent if r.sent >= ENOUGH else (percent, ui.style(percent, "grey"))])
    return ui.table([title, "Replied", "Waiting", "Rate"], rows, max_widths={0: 44}, shrink=[(0, 16)])


def founder_line(channels: list[Rate]) -> str:
    """Founder emails next to form-only applications, or "" when no founder email was sent."""
    by_name = {r.name: r for r in channels}
    founder, form = (by_name.get(name, Rate(name)) for name in ("founder email", "form only"))
    if not founder.sent:
        return ""
    counts = f"Founder emails: {founder.replied} of {founder.sent} replied; form only: {form.replied} of {form.sent}"
    if min(founder.sent, form.sent) < ENOUGH:
        return f"{counts}. Too few to judge: it takes {ENOUGH} sent of each."
    return f"{counts} ({founder.percent}% and {form.percent}%)."


def render_text(report: Report, ui: Ui, since_days: int | None) -> str:
    period = f"sent in the last {since_days} days" if since_days is not None else "all time"
    table = f"{report.found} targets, {report.closed_before_sending} closed before sending"
    outcome = f"{report.sent} sent, {report.replied} replied, {report.interviews} reached an interview"
    totals = [f"{table}, {outcome}"] if since_days is None else [outcome, f"All time, not this period: {table}"]
    out = [ui.heading("Reply rates", period), "", *totals]
    if report.overdue:
        out.append(f"{ui.marker('warn')} {report.overdue} follow-up{'s' if report.overdue > 1 else ''} due")
    if report.inbound:
        out += ["", f"Recruiters wrote first (or nothing sent), not counted above ({len(report.inbound)}):",
                *(f"  {line}" for line in report.inbound)]
    if not report.sent:
        return "\n".join([*out, "", "Nothing sent in this period, so there are no rates yet."])
    groups = (("Segment", report.segments), ("Lead proof", report.proofs), ("Channel", report.channels),
              ("Sent after posting", report.timing), ("Eligibility", report.eligibility))
    for title, group in groups:
        out += ["", _rate_table(title, group, ui)]
    if line := founder_line(report.channels):
        out += ["", line]
    if any(r.sent < ENOUGH for _, group in groups for r in group):
        out += ["", ui.hint(f"no percentage under {ENOUGH} sent: one reply would swing it too far")]
    return "\n".join(out)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Reply rates by segment, proof point, channel, timing and eligibility, from the Targets table.")
    ap.add_argument("--targets", required=True, help="targets.csv")
    ap.add_argument("--since", type=int, metavar="DAYS", help="only messages sent in the last DAYS days (default: all)")
    ap.add_argument("--today", help=argparse.SUPPRESS)  # YYYY-MM-DD, for tests
    ap.add_argument("--format", choices=["text", "json"], default="text")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    try:
        today = date.fromisoformat(args.today) if args.today else date.today()
        report = build_report(read_rows(args.targets), today, args.since)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(asdict(report), indent=2, ensure_ascii=False) if args.format == "json"
          else render_text(report, Ui(), args.since))
    return 0


if __name__ == "__main__":
    sys.exit(main())
