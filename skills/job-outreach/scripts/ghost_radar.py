"""Flag postings that are stale, reposted or talent pools, using saved board history."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boards import BOARD_HOSTS
from ui import Ui, clean_record, utf8_output

FRESH, AGING, GHOST, UNKNOWN = "fresh", "aging", "likely ghost", "unknown"
SNAPSHOT_FIELDS = ["company", "ats", "id", "title", "location", "posted", "url", "salary"]
SNAPSHOT_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})\.csv$")

# Score at which a posting turns aging or likely ghost. Up to two years, age alone reaches only
# "aging": plenty of roles stay open for months and still hire. It takes a second signal.
AGING_AT, GHOST_AT = 0.5, 2.5

TITLE_POOL = re.compile(
    r"\btalent\s+(?:pool|community|network|pipeline)\b|\bgeneral\s+(?:application|interest)\b|"
    r"\bfuture\s+(?:opportunit|opening|role)|\bexpression\s+of\s+interest\b|\bopen\s+application\b|"
    r"\bevergreen\b|\bspeculative\b|\bdon['’]t\s+see\s+(?:a|the|your)\s+role\b",
    re.IGNORECASE)
TEXT_POOL = re.compile(
    r"\btalent\s+(?:pool|community|pipeline)\b|\balways\s+(?:looking|on\s+the\s+lookout)\b|"
    r"\bevergreen\s+(?:role|position|requisition|posting|opening)\b|\bno\s+(?:current|immediate)\s+(?:opening|vacanc)|"
    r"\bbuild(?:ing)?\s+(?:a|our)\s+(?:talent\s+)?pipeline\b|\bnot\s+(?:an?\s+)?(?:active|current)\s+(?:opening|vacancy|role)\b",
    re.IGNORECASE)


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
    counts: dict[str, dict[str, dict[str, int]]] = field(default_factory=dict)  # company -> day -> board -> open roles

    @property
    def empty(self) -> bool:
        return not self.days


# ---------- keys ----------

def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", " ", (text or "").casefold()).strip()


def role_key(company: str, title: str, location: str) -> tuple:
    return (_norm(company), _norm(title), _norm(location))


def board_of(row: dict) -> str:
    """Which of a company's boards a saved row came from: on a shared job site, the first part of the path says it."""
    host, _, path = re.sub(r"^https?://", "", (row.get("url") or "").lower()).partition("/")
    return f"{row.get('ats', '')}:{host}" + (f"/{path.partition('/')[0]}" if host in BOARD_HOSTS else "")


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
                boards = history.counts.setdefault(company, {}).setdefault(day, {})
                boards[board_of(row)] = boards.get(board_of(row), 0) + 1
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


def shrinking(history: History, company: str) -> str:
    """'open roles down 45% in 6 weeks' when the company's board shrank sharply, else ''."""
    counts = history.counts.get(company) or {}
    if len(counts) < 2:
        return ""
    days = sorted(counts)
    latest = days[-1]
    window = [d for d in days[:-1] if 0 < (date.fromisoformat(latest) - date.fromisoformat(d)).days <= 90]
    if not window:
        return ""

    def on_boards_read_now(day: str) -> int:
        """Roles open that day on the boards that answered last time: one that failed is not a cut in jobs."""
        return sum(n for board, n in counts[day].items() if board in counts[latest])

    peak_day = max(window, key=on_boards_read_now)
    peak, now = on_boards_read_now(peak_day), on_boards_read_now(latest)
    if peak >= 5 and now <= peak * 0.7:
        weeks = max(1, (date.fromisoformat(latest) - date.fromisoformat(peak_day)).days // 7)
        return f"{company} roles down {round(100 * (peak - now) / peak)}% in {weeks} week{'s' if weeks > 1 else ''}"
    return ""


def _repost_signal(posting: dict, sightings: dict[str, Sighting], age: int | None, tracked: int | None,
                   today: date) -> tuple[int, str]:
    """How often the role was reposted, and the signal text."""
    mine = sightings.get(posting_key(posting))
    my_first = mine.first_seen if mine else today.isoformat()
    earlier = sum(1 for key, s in sightings.items() if key != posting_key(posting) and s.last_seen < my_first)
    if earlier:
        return earlier, "reposted " + {1: "once", 2: "twice"}.get(earlier, f"{earlier} times") + " under a new ID"
    if mine and len(mine.posted) > 1:
        return 1, f"date reset from {mine.posted[0]}"
    if age is not None and tracked is not None and tracked > age + 14:
        # Seen before the date it claims: the date was reset before our first look.
        return 1, f"listed {say_age(tracked)}, dated {say_age(age)}"
    return 0, ""


def _age_signal(age: int | None) -> tuple[float, str]:
    """Tech roles often take one to three months to fill, so age counts only after 90 days.

    Past two years a listing is evergreen, not a vacancy someone is filling now.
    """
    if age is None or age <= 90:
        return 0, ""
    if age > 730:
        return GHOST_AT, f"open {say_age(age)}: evergreen"
    return (2 if age > 180 else 1), f"open {say_age(age)}"


def _wording_signal(title: str, text: str) -> tuple[float, str]:
    if TITLE_POOL.search(title):
        return 3, "talent-pool title"
    m = TEXT_POOL.search(text)
    return (1, f"talent-pool wording: \u201c{m.group(0)}\u201d") if m else (0, "")


def check(posting: dict, history: History, today: date | None = None) -> Verdict:
    today = today or date.today()
    company, title = posting.get("company", ""), posting.get("title", "")
    sightings = history.roles.get(role_key(company, title, posting.get("location", "")), {})
    age = _days(posting.get("posted") or "", today)
    first_seen = min((s.first_seen for s in sightings.values()), default="")
    tracked = _days(first_seen, today) if first_seen else None

    reposts, repost_text = _repost_signal(posting, sightings, age, tracked, today)
    if tracked is not None and (age is None or tracked > age):
        age = tracked  # our own history goes back further than the posted date
    shrink_text = shrinking(history, company)
    found = [_age_signal(age), (min(reposts, 2), repost_text),
             _wording_signal(title, posting.get("description") or ""), (0.5 if shrink_text else 0, shrink_text)]
    score = sum(points for points, _ in found)
    signals = [text for _, text in found if text]

    if score >= GHOST_AT:
        return Verdict(GHOST, "; ".join(signals[:2]), signals, age, reposts)
    if score >= AGING_AT:
        return Verdict(AGING, "; ".join(signals[:2]), signals, age, reposts)
    if age is None:
        return Verdict(UNKNOWN, "no posting date and not in your history yet", signals, None, reposts)
    return Verdict(FRESH, f"posted {say_age(age)} ago" if age else "posted today", signals, age, reposts)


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
    n = Counter(v.verdict for v in verdicts)
    parts = [("ok", f"{n[FRESH]} fresh"), ("warn", f"{n[AGING]} aging"), ("no", f"{n[GHOST]} likely ghost")]
    if n[UNKNOWN]:
        parts.append(("unclear", f"{n[UNKNOWN]} no date"))
    return parts


def render_table(results: list[tuple[dict, Verdict]], ui: Ui, history: History) -> str:
    rows = []
    for p, v in sorted(results, key=lambda r: (ORDER[r[1].verdict], r[1].age_days or 0)):
        url = p.get("url", "")
        rows.append([
            ui.status_cell(MARK[v.verdict], v.reason),
            ui.link_cell(p.get("title", ""), url),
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


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Flag postings that are stale, reposted or talent pools.")
    ap.add_argument("--history", help="folder of snapshots from fetch_boards.py --snapshot")
    ap.add_argument("--postings", help="JSON from fetch_boards.py --format json ('-' for stdin); "
                                       "default: the latest snapshot in --history")
    ap.add_argument("--show", choices=["all", "fresh", "aging", "ghost"], default="all")
    ap.add_argument("--today", help=argparse.SUPPRESS)  # YYYY-MM-DD, for tests
    ap.add_argument("--format", choices=["table", "json"], default="table")
    return ap


def read_postings(source: str | None, directory: str | None, history: History) -> list[dict]:
    """Postings from a JSON file or stdin, or else from the latest snapshot."""
    if source:
        return json.loads(sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8"))
    if history.empty or not directory:
        raise ValueError("give --postings, or --history with at least one snapshot")
    with (Path(directory) / f"{history.days[-1]}.csv").open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    try:
        today = date.fromisoformat(args.today) if args.today else date.today()
        history = load_history(args.history)
        postings = read_postings(args.postings, args.history, history)
    except (OSError, ValueError) as exc:  # a JSON error is a ValueError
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
