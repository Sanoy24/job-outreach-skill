"""Postings with their eligibility and ghost-job verdicts, and how they are printed."""

from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass

import eligibility
import ghost_radar
from boards import Posting
from ui import Cell, Ui

FIELDS = ["company", "title", "location", "remote", "posted", "url", "ats", "id", "salary"]


@dataclass
class Lead:
    posting: Posting
    eligibility: eligibility.Verdict | None = None
    ghost: ghost_radar.Verdict | None = None


@dataclass(frozen=True)
class Column:
    header: str
    cell: Callable[[Lead], Cell]
    max_width: int


def as_dict(p: Posting, with_text: bool) -> dict:
    d = asdict(p)
    if not with_text:
        d.pop("description")
    return d


def render_json(leads: list[Lead], with_text: bool) -> str:
    rows = []
    for lead in leads:
        row = as_dict(lead.posting, with_text)
        if lead.eligibility:
            row["eligibility"] = asdict(lead.eligibility)
        if lead.ghost:
            row["ghost"] = asdict(lead.ghost)
        rows.append(row)
    return json.dumps(rows, indent=2, ensure_ascii=False)


def render_csv(leads: list[Lead]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(as_dict(lead.posting, with_text=False) for lead in leads)
    return buf.getvalue().rstrip("\n")


PAY_PERIODS = {"month": "/mo", "week": "/wk", "day": "/day", "dai": "/day", "hour": "/hr"}
PAY_PERIOD = re.compile(r"\b(month|week|day|dai|hour)(?:ly)?\b", re.IGNORECASE)


def _pay_note(match: re.Match) -> str:
    """Keep only the pay period from a note such as '(Monthly Salary)'; yearly is the default and is dropped."""
    period = PAY_PERIOD.search(match.group(0))
    return PAY_PERIODS[period.group(1).lower()] if period else ""


def short_pay(salary: str) -> str:
    """'USD 405,000-485,000 (Annual Salary)' -> 'USD 405K-485K' for the table; JSON keeps the full text."""
    if not salary:
        return ""
    text = re.sub(r"\s*[•·|].*$", "", salary)
    text = re.sub(r"\s*\([^)]*\)|\s+per\s+(?:year|month|week|day|hour)\b(?:\s+wage)?", _pay_note, text, flags=re.IGNORECASE)
    text = re.sub(r"(\d{1,3}(?:,\d{3})+)(?:\.\d+)?",
                  lambda m: (f"{int(m.group(1).replace(',', '')) / 1000:g}K"), text)
    return re.sub(r"\s*[-–]\s*", "-", text).strip()


def _columns(leads: list[Lead], ui: Ui) -> list[Column]:
    checked, scanned = leads[0].eligibility is not None, leads[0].ghost is not None

    def verdict(lead: Lead) -> Cell:
        assert lead.eligibility
        return ui.status_cell(eligibility.MARK[lead.eligibility.verdict], lead.eligibility.reason)

    def real(lead: Lead) -> Cell:
        assert lead.ghost
        return ui.status_cell(ghost_radar.MARK[lead.ghost.verdict], lead.ghost.reason)

    def pay(lead: Lead) -> Cell:
        tint = "green" if lead.posting.salary else "grey"
        text = short_pay(lead.posting.salary) or "-"
        return text, ui.style(text, tint), lambda short: ui.style(short, tint)

    def location(lead: Lead) -> Cell:
        return lead.posting.location or ("Remote" if lead.posting.remote else "not listed")

    def posted(lead: Lead) -> Cell:
        day = lead.posting.posted or "-"
        return day, ui.style(day, "grey")

    columns = []
    if checked:
        columns.append(Column("Can you get it?", verdict, 48))
    if scanned:
        columns.append(Column("Is it real?", real, 34))
    columns.append(Column("Role", lambda lead: ui.link_cell(lead.posting.title, lead.posting.url), 46))
    columns.append(Column("Company", lambda lead: lead.posting.company, 20))
    if not checked:  # the eligibility reason already says where
        columns.append(Column("Location", location, 30))
    if any(lead.posting.salary for lead in leads):
        columns.append(Column("Pay", pay, 16))
    if not scanned:  # the radar's reason already says how old it is
        columns.append(Column("Posted", posted, 10))
    return columns


# Narrow terminal: who gives up width, in turn, and down to what. The reason is read
# first, so it stays whole longest; dates are never cut.
SHRINK_STAGES = [("Pay", 14), ("Location", 16), ("Role", 32), ("Company", 12), ("Is it real?", 24),
                 ("Can you get it?", 32), ("Role", 24), ("Can you get it?", 22), ("Is it real?", 16),
                 ("Location", 10), ("Company", 8)]


def _table(leads: list[Lead], ui: Ui) -> str:
    columns = _columns(leads, ui)
    headers = [c.header for c in columns]
    rows = [[c.cell(lead) for c in columns] for lead in leads]
    if not ui.color:  # no clickable titles: show the link, never truncated
        headers.append("Link")
        for row, lead in zip(rows, leads):
            row.append(lead.posting.url)
    return ui.table(headers, rows, max_widths={i: c.max_width for i, c in enumerate(columns)},
                    shrink=[(headers.index(h), floor) for h, floor in SHRINK_STAGES if h in headers],
                    overflow_last=not ui.color)


def _with_hidden(shown: int, hidden: int, label: str) -> str:
    return f"{shown + hidden} {label}" + (f" ({hidden} hidden)" if hidden else "")


def render_table(leads: list[Lead], ui: Ui, stats: str = "", hidden_ineligible: int = 0,
                 hidden_ghosts: int = 0) -> str:
    detail = ui.style(f"  ({stats})", "grey") if stats else ""
    if not leads:
        return f"{ui.marker('info')} No new matching roles{detail}" + "\n" + ui.hint(
            "widen the search: fewer --title words, drop --since, or add boards to companies.csv")
    summaries, hints = [], []
    if leads[0].eligibility:
        n = Counter(lead.eligibility.verdict for lead in leads if lead.eligibility)
        parts = [("ok", f"{n[eligibility.ELIGIBLE]} open to you"), ("unclear", f"{n[eligibility.UNCLEAR]} unclear")]
        if n[eligibility.NOT_ELIGIBLE] or hidden_ineligible:
            parts.append(("no", _with_hidden(n[eligibility.NOT_ELIGIBLE], hidden_ineligible, "not open to you")))
        summaries.append(ui.summary(parts))
        if hidden_ineligible:
            hints.append("--show-ineligible lists the roles not open to you, with the reason")
    if leads[0].ghost:
        n = Counter(lead.ghost.verdict for lead in leads if lead.ghost)
        parts = [("ok", f"{n[ghost_radar.FRESH]} fresh"), ("warn", f"{n[ghost_radar.AGING]} aging")]
        if n[ghost_radar.GHOST] or hidden_ghosts:
            parts.append(("no", _with_hidden(n[ghost_radar.GHOST], hidden_ghosts, "likely ghost")))
        if n[ghost_radar.UNKNOWN]:
            parts.append(("unclear", f"{n[ghost_radar.UNKNOWN]} no date"))
        summaries.append(ui.summary(parts))
        if hidden_ghosts:
            hints.append("--show-ghosts lists the likely ghosts, with the reason")
        elif n[ghost_radar.AGING]:
            hints.append("a ! is a signal, not proof: check the role is still being filled before tailoring a CV")
    if not summaries:
        summaries.append(ui.summary([("ok", f"{len(leads)} new matching role{'s' if len(leads) != 1 else ''}")]))
    if not hints:
        hints.append("role titles are links" if ui.color else "add --format json --with-text for full postings")
    summaries[-1] += detail
    return "\n".join([_table(leads, ui), "", *summaries, *map(ui.hint, hints)])
