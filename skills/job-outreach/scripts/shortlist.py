"""Pick the few targets worth working on this week, with the reasons."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ghost_radar
from tracker import contact_channel, parse_day, read_rows
from ui import Ui, truncate, utf8_output

FAILS = re.compile(r"✗|\bfail|\bnot (?:eligible|open)\b|\bineligible\b", re.IGNORECASE)
UNCLEAR = re.compile(r"^\s*\?|\bunclear\b", re.IGNORECASE)
PASSES = re.compile(r"✓|\bpass|\beligible\b|\bopen to\b", re.IGNORECASE)
GHOST = re.compile(r"✗|\bghost\b|\bevergreen\b", re.IGNORECASE)
AGING = re.compile(r"^\s*!|\baging\b|\brepost", re.IGNORECASE)
FORM_ONLY = "form only"
NOT_CHECKED = "not checked"
LATE_DAYS = 14  # a rule of thumb: by then the first applicants have usually been read
PROBLEMS = {"ok": 0, "warn": 1, "unclear": 1, "no": 2}


@dataclass(frozen=True)
class Check:
    status: str  # a ui marker: "ok", "warn", "unclear" or "no"
    text: str


@dataclass(frozen=True)
class Pick:
    company: str
    role: str
    link: str
    ready: bool
    open_to_you: Check
    real: Check
    way_in: Check
    proof: str
    posted: str
    late: bool  # real, but posted over LATE_DAYS ago
    next: str

    @property
    def left_out(self) -> str:
        """Why this target is not worth the time, or ""."""
        if self.open_to_you.status == "no":
            return "not open to you"
        return "likely ghost" if self.real.status == "no" else ""


# ---------- the checks ----------

def _short(text: str) -> str:
    """A cell's note without the marker or the pass/fail word it starts with."""
    return re.sub(r"^\s*(?:[✓✗?!]|(?:pass|fail)(?:ed)?\b)[\s:,.;-]*", "", text, flags=re.IGNORECASE)


def check_open(eligibility: str) -> Check:
    if not eligibility:
        return Check("unclear", NOT_CHECKED)
    for status, pattern, fallback in (("no", FAILS, "no"), ("unclear", UNCLEAR, "unclear"), ("ok", PASSES, "yes")):
        if pattern.search(eligibility):
            return Check(status, _short(eligibility) or fallback)
    return Check("unclear", eligibility)


def check_real(row: dict[str, str], today: date) -> Check:
    """The saved radar verdict or the posting's age today, whichever is worse."""
    saved = row.get("Ghost check", "")
    denied = re.sub(r"\b(?:not|no|never)\s+(?:\w+\s+){0,2}(?:ghost|evergreen)\b", "", saved, flags=re.IGNORECASE)
    if GHOST.search(denied) and not saved.startswith("✓"):
        return Check("no", _short(saved) or "likely ghost")
    posting = {"company": row["Company"], "title": row["Role"], "posted": row.get("Posted", "")}
    now = ghost_radar.check(posting, ghost_radar.History(), today)
    if now.verdict == ghost_radar.GHOST:
        return Check("no", now.reason)
    if AGING.search(saved):
        return Check("warn", _short(saved) or "aging")
    if now.verdict == ghost_radar.UNKNOWN:
        return Check("ok", _short(saved)) if saved.startswith("✓") else Check("unclear", "no posting date")
    return Check(ghost_radar.MARK[now.verdict], now.reason)


def is_late(posted: str, today: date) -> bool:
    day = parse_day(posted)
    return day is not None and (today - day).days > LATE_DAYS


def check_way_in(contact: str) -> Check:
    channel = contact_channel(contact)
    if not channel:
        return Check("unclear", "no one yet")
    if channel == "form only":
        return Check("warn", FORM_ONLY)
    who = [part.strip() for part in contact.split(",") if "@" not in part and "://" not in part]
    return Check("ok", ", ".join(who[:2]) or contact)  # name and title; the address is in the tracker


def next_step(ready: bool, open_to_you: Check, real: Check, way_in: Check, proof: str, late: bool = False) -> str:
    if open_to_you.status == "unclear":
        return "check it is open to you" if open_to_you.text == NOT_CHECKED else "ask if they can hire you, before applying"
    if real.status != "ok":
        return "check it is still open"
    if way_in.status == "unclear":
        return "find who to contact"
    if ready and way_in.text == FORM_ONLY:
        return "apply, but look once more for a person: it is late" if late else "apply"
    if ready:
        return "apply, then send"
    return "draft it" if proof else "pick a proof point"


def judge(row: dict[str, str], today: date) -> Pick:
    ready = row["Status"].lower() == "ready"
    open_to_you, real = check_open(row.get("Eligibility", "")), check_real(row, today)
    way_in, proof = check_way_in(row.get("Contact", "")), row.get("Lead proof", "")
    late = real.status == "ok" and is_late(row.get("Posted", ""), today)
    step = next_step(ready, open_to_you, real, way_in, proof, late)
    if late:
        real = Check("warn", f"{real.text}, late")
    return Pick(row["Company"], row["Role"], row.get("Link", ""), ready, open_to_you, real, way_in, proof,
                row.get("Posted", ""), late, step)


def _rank(pick: Pick) -> tuple[bool, int, int]:
    """Ready ones first (only the sending is left), then the fewest open questions, then the newest."""
    problems = sum(PROBLEMS[c.status] for c in (pick.open_to_you, pick.real, pick.way_in)) + (not pick.proof)
    posted = parse_day(pick.posted)
    return not pick.ready, problems, -(posted.toordinal() if posted else 0)


def shortlist(rows: list[dict[str, str]], today: date) -> tuple[list[Pick], list[Pick]]:
    """Open targets worth working on, best first, and the ones left out."""
    picks = [judge(row, today) for row in rows if row["Status"].lower() in ("", "to research", "ready")]
    return sorted((p for p in picks if not p.left_out), key=_rank), [p for p in picks if p.left_out]


# ---------- output ----------

def _block(number: int, pick: Pick, ui: Ui) -> list[str]:
    title = ui.link(ui.style(f"{pick.company}: {pick.role}", "bold"), pick.link)
    checks = "   ".join(f"{ui.marker(c.status)} {truncate(c.text, 40, ui.unicode)}"
                        for c in (pick.open_to_you, pick.real, pick.way_in))
    link = f"  {pick.link}" if pick.link and not ui.color else ""  # in color, the title is the link
    return [f"{number}. {title}", f"   {checks}", f"   Next: {pick.next}{link}", ""]


def _left_out_lines(left_out: list[Pick]) -> list[str]:
    lines = []
    for why in ("not open to you", "likely ghost"):
        names = [f"{p.company} ({(p.open_to_you if why == 'not open to you' else p.real).text})"
                 for p in left_out if p.left_out == why]
        if names:
            lines.append(f"left out, {why}: " + ", ".join(names[:4])
                         + (f" and {len(names) - 4} more" if len(names) > 4 else ""))
    return lines


def render_text(picks: list[Pick], left_out: list[Pick], limit: int, ui: Ui) -> str:
    shown = picks[:limit]
    if shown:
        out = [ui.heading("Work this one this week" if len(shown) == 1 else f"Work these {len(shown)} this week"), ""]
        out += [line for i, pick in enumerate(shown, start=1) for line in _block(i, pick, ui)]
    else:
        out = ["Nothing on the shortlist. Run a search to find new targets.", ""]
    notes = [f"{len(picks) - len(shown)} more after these"] if len(picks) > len(shown) else []
    out += [ui.style(note, "grey") for note in notes + _left_out_lines(left_out)]
    return "\n".join(out).rstrip()


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Pick the few open targets worth working on this week, best first.")
    ap.add_argument("--targets", required=True, help="targets.csv")
    ap.add_argument("--limit", type=int, default=5, help="how many to show (default 5)")
    ap.add_argument("--today", help=argparse.SUPPRESS)  # YYYY-MM-DD, for tests
    ap.add_argument("--format", choices=["text", "json"], default="text")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    utf8_output()
    if args.limit < 1:
        ap.error("--limit must be at least 1")
    try:
        today = date.fromisoformat(args.today) if args.today else date.today()
        picks, left_out = shortlist(read_rows(args.targets), today)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps({"shortlist": [asdict(p) for p in picks[:args.limit]], "more": max(0, len(picks) - args.limit),
                          "left_out": [{**asdict(p), "why": p.left_out} for p in left_out]}, indent=2, ensure_ascii=False))
    else:
        print(render_text(picks, left_out, args.limit, Ui()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
