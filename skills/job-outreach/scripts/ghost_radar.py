"""Ghost-job radar: is this posting likely to lead to a hire, or is it stale, reposted or a talent pool?

Signals, all of them hints rather than proof:
- Age: how long the role has been open. The posted date, or how long it has been in your own
  board history if that is longer (companies reset posted dates when they repost).
- Reposts: the same role (company, title, location) coming back under a new ID, or its
  posted date moving forward while it stayed open.
- Talent-pool wording: "general application", "talent community", "always looking".
- A shrinking company: its open roles down sharply over recent weeks.

History comes from `fetch_boards.py --snapshot DIR`, which saves each run as DIR/YYYY-MM-DD.csv.
With no history, only age and wording are used, and the output says so.

    python ghost_radar.py --history board-history --postings postings.json
    python ghost_radar.py --history board-history            # judge the latest snapshot

Standard library only. Python 3.10+.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ui import Ui, clean_record  # noqa: E402

FRESH, AGING, GHOST, UNKNOWN = "fresh", "aging", "likely ghost", "unknown"
SNAPSHOT_FIELDS = ["company", "ats", "id", "title", "location", "posted", "url"]
SNAPSHOT_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})\.csv$")

# Score at which a posting turns aging or likely ghost. Up to two years, age alone reaches only
# "aging": plenty of roles stay open for months and still hire. It takes a second signal.
AGING_AT, GHOST_AT = 0.5, 2.5

TITLE_POOL = re.compile(
    r"\btalent\s+(?:pool|community|network|pipeline)\b|\bgeneral\s+(?:application|interest)\b|"
    r"\bfuture\s+(?:opportunit|opening|role)|\bexpression\s+of\s+interest\b|\bopen\s+application\b|"
    r"\bevergreen\b|\bspeculative\b|\bdon['’]t\s+see\s+(?:a|the|your)\s+role\b",
    re.I)
TEXT_POOL = re.compile(
    r"\btalent\s+(?:pool|community|pipeline)\b|\balways\s+(?:looking|on\s+the\s+lookout)\b|"
    r"\bevergreen\s+(?:role|position|requisition|posting|opening)\b|\bno\s+(?:current|immediate)\s+(?:opening|vacanc)|"
    r"\bbuild(?:ing)?\s+(?:a|our)\s+(?:talent\s+)?pipeline\b|\bnot\s+(?:an?\s+)?(?:active|current)\s+(?:opening|vacancy|role)\b",
    re.I)


@dataclass
class Verdict:
    verdict: str
    reason: str
    signals: list[str] = field(default_factory=list)
    age_days: int | None = None
    reposts: int = 0


@dataclass
class Sighting:
    first_seen: str
    last_seen: str
    posted: list[str] = field(default_factory=list)  # posted dates as seen, in order


@dataclass
class History:
    days: list[str] = field(default_factory=list)                        # snapshot dates, sorted
    roles: dict[tuple, dict[str, Sighting]] = field(default_factory=dict)  # role key -> posting key -> sighting
    counts: dict[str, dict[str, int]] = field(default_factory=dict)       # company -> day -> open roles

    @property
    def empty(self) -> bool:
        return not self.days


# ---------- keys ----------

def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def role_key(company: str, title: str, location: str) -> tuple:
    return (_norm(company), _norm(title), _norm(location))


def posting_key(p: dict) -> str:
    return str(p.get("id") or "") or (p.get("url") or "").rstrip("/").lower()


# ---------- snapshots ----------

def save_snapshot(directory: str | Path, postings: list[dict], today: date | None = None) -> Path:
    """Write today's postings to DIR/YYYY-MM-DD.csv, merged with an earlier run the same day."""
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{(today or date.today()).isoformat()}.csv"
    rows: dict[tuple, dict] = {}
    if path.exists():
        with path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                rows[(row.get("company", ""), posting_key(row))] = row
    for p in postings:
        rows[(p.get("company", ""), posting_key(p))] = {k: str(p.get(k) or "") for k in SNAPSHOT_FIELDS}
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SNAPSHOT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows.values())
    tmp.replace(path)
    return path


def load_history(directory: str | Path | None) -> History:
    history = History()
    if not directory or not Path(directory).is_dir():
        return history
    files = sorted((m.group(1), f) for f in Path(directory).iterdir() if (m := SNAPSHOT_NAME.match(f.name)))
    for day, path in files:
        history.days.append(day)
        with path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                company = row.get("company", "")
                history.counts.setdefault(company, {})
                history.counts[company][day] = history.counts[company].get(day, 0) + 1
                ids = history.roles.setdefault(role_key(company, row.get("title", ""), row.get("location", "")), {})
                s = ids.get(posting_key(row))
                if s is None:
                    s = ids[posting_key(row)] = Sighting(day, day)
                s.last_seen = day
                if row.get("posted") and (not s.posted or s.posted[-1] != row["posted"]):
                    s.posted.append(row["posted"])
    return history


# ---------- the check ----------

def _days(a: str, b: date) -> int | None:
    try:
        return (b - date.fromisoformat(a[:10])).days
    except ValueError:
        return None


def say_age(days: int) -> str:
    if days < 14:
        return f"{days} day{'s' if days != 1 else ''}"
    if days < 60:
        return f"{days // 7} weeks"
    if days < 365:
        return f"{days // 30} months"
    years = round(days / 365, 1)
    return "1 year" if years == 1 else f"{years:g} years"


def shrinking(history: History, company: str, today: date) -> str:
    """'open roles down 45% in 6 weeks' when the company's board shrank sharply, else ''."""
    counts = history.counts.get(company) or {}
    if len(counts) < 2:
        return ""
    days = sorted(counts)
    latest = days[-1]
    window = [d for d in days[:-1] if 0 < (date.fromisoformat(latest) - date.fromisoformat(d)).days <= 90]
    if not window:
        return ""
    peak_day = max(window, key=lambda d: counts[d])
    peak, now = counts[peak_day], counts[latest]
    if peak >= 5 and now <= peak * 0.7:
        weeks = max(1, (date.fromisoformat(latest) - date.fromisoformat(peak_day)).days // 7)
        return f"{company} roles down {round(100 * (peak - now) / peak)}% in {weeks} week{'s' if weeks > 1 else ''}"
    return ""


def check(posting: dict, history: History, today: date | None = None) -> Verdict:
    today = today or date.today()
    title, text = posting.get("title", ""), posting.get("description", "") or ""
    score, signals = 0.0, []

    # How long it has really been open: the posted date, or our own history if that goes further back.
    age = _days(posting.get("posted") or "", today)
    reposts = 0
    sightings = history.roles.get(role_key(posting.get("company", ""), title, posting.get("location", ""))) or {}
    mine = sightings.get(posting_key(posting))
    first_seen = min((s.first_seen for s in sightings.values()), default="")
    tracked = _days(first_seen, today) if first_seen else None
    my_first = mine.first_seen if mine else today.isoformat()
    earlier = [s for k, s in sightings.items() if k != posting_key(posting) and s.last_seen < my_first]
    if earlier:
        reposts = len(earlier)
        signals.append("reposted " + {1: "once", 2: "twice"}.get(reposts, f"{reposts} times") + " under a new ID")
    elif mine is not None and len(mine.posted) > 1:
        reposts = 1
        signals.append(f"date reset from {mine.posted[0]}")
    elif age is not None and tracked is not None and tracked > age + 14:
        reposts = 1  # we saw it before the date it claims: the date was reset before our first look
        signals.append(f"listed {say_age(tracked)}, dated {say_age(age)}")
    if tracked is not None and (age is None or tracked > age):
        age = tracked
    score += min(reposts, 2)

    if age is not None:
        # Tech roles often take one to three months to fill, so age counts only after 90 days.
        # Past two years a listing is evergreen, not a vacancy someone is filling now.
        if age > 730:
            score += GHOST_AT
            signals.insert(0, f"open {say_age(age)}: evergreen")
        elif age > 90:
            score += 2 if age > 180 else 1
            signals.insert(0, f"open {say_age(age)}")

    if TITLE_POOL.search(title):
        score += 3
        signals.append("talent-pool title")
    elif (m := TEXT_POOL.search(text)):
        score += 1
        signals.append(f"talent-pool wording: \u201c{m.group(0)}\u201d")

    shrink = shrinking(history, posting.get("company", ""), today)
    if shrink:
        score += 0.5
        signals.append(shrink)

    if score >= GHOST_AT:
        verdict = GHOST
    elif score >= AGING_AT:
        verdict = AGING
    elif age is None:
        return Verdict(UNKNOWN, "no posting date and not in your history yet", signals, None, reposts)
    else:
        verdict = FRESH
    if verdict == FRESH:
        reason = f"posted {say_age(age)} ago" if age else "posted today"
    else:
        reason = "; ".join(signals[:2])
    return Verdict(verdict, reason, signals, age, reposts)


# ---------- output ----------

MARK = {FRESH: "ok", AGING: "warn", GHOST: "no", UNKNOWN: "unclear"}
ORDER = {FRESH: 0, UNKNOWN: 1, AGING: 2, GHOST: 3}


def history_note(history: History, short: bool = False) -> str:
    if history.empty:
        return ("no board history yet, so age and wording only" if short else
                "no board history yet: age and wording only. Run fetch_boards.py --snapshot DIR regularly to catch reposts.")
    n = len(history.days)
    span = (date.fromisoformat(history.days[-1]) - date.fromisoformat(history.days[0])).days
    if n == 1:
        return "first snapshot saved; reposts show from the next run" if short else \
            "history: 1 snapshot. Reposts and date resets show from the next run on another day."
    return f"history of {n} snapshots over {say_age(span)}"


def summary_parts(verdicts: list[Verdict]) -> list[tuple[str, str]]:
    n = {k: sum(1 for v in verdicts if v.verdict == k) for k in MARK}
    parts = [("ok", f"{n[FRESH]} fresh"), ("warn", f"{n[AGING]} aging"), ("no", f"{n[GHOST]} likely ghost")]
    if n[UNKNOWN]:
        parts.append(("unclear", f"{n[UNKNOWN]} no date"))
    return parts


def render_table(results: list[tuple[dict, Verdict]], ui: Ui, history: History) -> str:
    rows = []
    for p, v in sorted(results, key=lambda r: (ORDER[r[1].verdict], r[1].age_days or 0)):
        status, title, url = MARK[v.verdict], p.get("title", ""), p.get("url", "")
        rows.append([
            (f"{ui.symbol(status)} {v.reason}", f"{ui.marker(status)} {v.reason}", lambda t, s=status: ui.marker(s) + t[1:]),
            (title, ui.link(ui.style(title, "bold"), url), lambda t, u=url: ui.link(ui.style(t, "bold"), u)),
            p.get("company", ""),
            (p.get("posted") or "-", ui.style(p.get("posted") or "-", "grey")),
        ] + ([] if ui.color else [url]))
    headers = ["Is it real?", "Role", "Company", "Posted"] + ([] if ui.color else ["Link"])
    out = [ui.table(headers, rows, max_widths={0: 60, 1: 46, 2: 20, 3: 10},
                    shrink=[(1, 32), (2, 12), (0, 30), (1, 24)], overflow_last=not ui.color)]
    out += ["", ui.summary(summary_parts([v for _, v in results])) + ui.style(f"  ({history_note(history)})", "grey")]
    out.append(ui.hint("signals, not proof: before tailoring a CV for a ! or ✗, check the role is still being filled"
                       if ui.unicode else "signals, not proof: check a flagged role is still being filled"))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Flag postings that are stale, reposted or talent pools.")
    ap.add_argument("--history", help="folder of snapshots from fetch_boards.py --snapshot")
    ap.add_argument("--postings", help="JSON from fetch_boards.py --format json ('-' for stdin); "
                                       "default: the latest snapshot in --history")
    ap.add_argument("--show", choices=["all", "fresh", "aging", "ghost"], default="all")
    ap.add_argument("--today", help=argparse.SUPPRESS)  # YYYY-MM-DD, for tests
    ap.add_argument("--format", choices=["table", "json"], default="table")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        today = date.fromisoformat(args.today) if args.today else date.today()
        history = load_history(args.history)
        if args.postings:
            raw = sys.stdin.read() if args.postings == "-" else Path(args.postings).read_text(encoding="utf-8")
            postings = json.loads(raw)
        elif not history.empty:
            with (Path(args.history) / f"{history.days[-1]}.csv").open(encoding="utf-8", newline="") as fh:
                postings = list(csv.DictReader(fh))
        else:
            raise ValueError("give --postings, or --history with at least one snapshot")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    results = [(p, check(p, history, today)) for p in map(clean_record, postings)]
    wanted = {"all": None, "fresh": FRESH, "aging": AGING, "ghost": GHOST}[args.show]
    if wanted:
        results = [r for r in results if r[1].verdict == wanted]
    if args.format == "json":
        print(json.dumps([{**{k: p.get(k) for k in ("company", "title", "location", "posted", "url", "id")},
                           "ghost": asdict(v)} for p, v in results], indent=2, ensure_ascii=False))
    else:
        print(render_table(results, Ui(), history))
    return 0


if __name__ == "__main__":
    sys.exit(main())
