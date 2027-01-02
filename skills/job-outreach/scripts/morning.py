"""The morning run: check the watched boards and the postings you applied to, write today's brief to a file,
and do that every day.

    python scripts/morning.py run --tracker <folder>
    python scripts/morning.py install --tracker <folder> --at 08:00
    python scripts/morning.py status [--tracker <folder>]
    python scripts/morning.py uninstall

`run` writes <folder>/briefs/YYYY-MM-DD.md, and a line in briefs/runs.log when it starts and ends. `install` asks this computer to do that daily: Task
Scheduler on Windows, cron on macOS and Linux. Nothing is ever sent.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import brief
import eligibility
import fetch_boards
import ghost_radar
import roles
from boards import Posting, read_companies
from leads import Lead, as_dict
from still_alive import GetPage
from tracker import normalize, read_tracked
from ui import Ui, utf8_output
from web import GetJson, http_get_json

WINDOWS = os.name == "nt"
TASK = "job-outreach morning brief"  # the Windows task's name
TAG = f"# {TASK}"  # ends our crontab line
NEW_SHOWN = 8  # new jobs listed in the file; the rest are counted
ABROAD_SHOWN = 5  # office jobs abroad that do not mention a visa, named on their one line
RUN_LOG = "runs.log"  # in briefs/: a scheduled run has no screen, so this is the only trace of one that broke
SEEN = "seen.json"  # in board-history/: every posting a brief has read, with the day it first did
DAYS_CHECKED = 7  # how far back `status` looks for days without a brief


def _flat(text: str) -> str:
    return " ".join(text.split())


# ---------- run ----------

def title_words(profile: Path) -> tuple[list[str], list[str]]:
    """The profile's optional words to also keep and to skip in job titles; empty lists if not set."""
    try:
        fields = eligibility.profile_fields(str(profile))
    except (OSError, ValueError):  # no profile; an unreadable one is reported by the location check
        return [], []

    def words(label: str) -> list[str]:
        value = next((v for k, v in fields.items() if k.startswith(label)), "")
        return [w.strip() for w in re.split(r"[,;]", value) if w.strip()]

    return words("job titles to look for"), words("titles to skip")


def of_their_kind(leads: list[Lead], folder: Path, also: list[str], notes: list[str]) -> tuple[list[Lead], list[str]]:
    """The jobs of the user's kinds of work (or matching `also`), and a line counting the others."""
    families = roles.candidate_families(folder)
    if not families:
        notes.append("Your profile, CV and targets do not show what kind of work you do, "
                     "so no jobs were left out by kind.")
        return leads, []
    kept: list[Lead] = []
    others: Counter[str] = Counter()
    for lead in leads:
        title = lead.posting.title
        if roles.fits(title, families) or any(normalize(word) in normalize(title) for word in also):
            kept.append(lead)
        else:
            others[roles.family(title) or ""] += 1
    total = sum(others.values())
    if not total:
        return kept, []
    kinds = ", ".join(name for name, _ in others.most_common(3))
    more = " and more" if len(others) > 3 else ""
    return kept, [f"Left out {total} {'role' if total == 1 else 'roles'} of other kinds of work ({kinds}{more})."]


def no_visa_word(lead: Lead) -> bool:
    """An office job abroad that says nothing about a visa: possible, but rarely worth a line of its own."""
    return bool(lead.eligibility and lead.eligibility.verdict == eligibility.UNCLEAR
                and lead.eligibility.reason.endswith(eligibility.NO_VISA_WORD))


def abroad_line(leads: list[Lead]) -> list[str]:
    """Those jobs on one line, each with its link."""
    if not leads:
        return []
    named = "; ".join(_flat(f"{p.company}: {p.title}, {p.location} <{p.url}>")
                      for p in (lead.posting for lead in leads[:ABROAD_SHOWN]))
    more = f"; +{len(leads) - ABROAD_SHOWN} more" if len(leads) > ABROAD_SHOWN else ""
    return [f"Office jobs abroad that do not mention a visa ({len(leads)}): {named}{more}"]


def first_seen(folder: Path, postings: list[Posting], today: str, is_new: Callable[[Posting], bool],
               notes: list[str]) -> Callable[[Posting], bool]:
    """Whether a posting was first read today by this brief. On the first run that keeps the list, `is_new` decides.

    The board snapshots cannot tell: a search by hand saves every posting there, also those it never showed.
    """
    path = folder / "board-history" / SEEN
    try:
        known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    except (OSError, ValueError):
        known = None
    started = isinstance(known, dict)

    def key(p: Posting) -> str:
        return f"{p.company}|{ghost_radar.posting_key(as_dict(p, with_text=False))}"

    # "" is a posting that was there before the list began. One first read today is still new on a second run today.
    days = {key(p): today if started or is_new(p) else "" for p in postings} | (known if started else {})
    try:
        path.parent.mkdir(exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(days, indent=0), encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        notes.append(f"Which jobs this brief has shown could not be saved: {_flat(str(exc))}")
    return lambda p: days.get(key(p), today) == today


def new_jobs(folder: Path, get_json: GetJson, fitting: list[tuple[str, str, str, str]]) -> list[str]:
    """Markdown lines on jobs the watched boards did not show before today.
    Those jobs are also added to `fitting`, as (company, title, link, text)."""
    boards = read_companies(str(folder / "companies.csv"))
    if not boards:
        return []
    notes: list[str] = []
    candidate = None
    if (folder / "profile.md").exists():
        try:
            candidate = eligibility.candidate_from_profile(str(folder / "profile.md"))
        except (OSError, ValueError) as exc:
            notes.append(f"Jobs were not checked against your location: {_flat(str(exc))}")
    tracked = read_tracked(str(folder / "targets.csv"))
    postings, failed = fetch_boards.fetch_all(boards, get_json, with_text=True)
    if failed:
        notes.append(f"{failed} of {len(boards)} boards could not be read.")
    if failed == len(boards):
        return notes

    history = fetch_boards.update_history(str(folder / "board-history"), postings)
    title, exclude = title_words(folder / "profile.md")
    leads = [Lead(p) for p in fetch_boards.select(postings, exclude=exclude, tracked=tracked)]
    latest = history.days[-1] if history.days else ""  # "" if the snapshot could not be saved

    def is_new(p: Posting) -> bool:
        seen = history.roles.get(ghost_radar.role_key(p.company, p.title, p.location), {})
        sighting = seen.get(ghost_radar.posting_key(as_dict(p, with_text=False)))
        return sighting is None or sighting.first_seen == latest

    fresh = first_seen(folder, postings, date.today().isoformat(), is_new, notes)
    leads = [lead for lead in leads if fresh(lead.posting)]  # before the checks: they read every word of a posting
    if candidate:
        facts: list[dict[str, str]] = []
        try:
            facts = eligibility.facts_beside(str(folder / "profile.md"))
        except (OSError, ValueError) as exc:
            notes.append(f"Your Hiring facts could not be read: {_flat(str(exc))}")
        checked = leads
        leads, _ = fetch_boards.check_eligibility(leads, candidate, show_all=False, facts=facts)
        notes += fetch_boards.said_no(checked)
    leads, _ = fetch_boards.check_ghosts(leads, history, show_all=False)
    new = sorted(leads, key=fetch_boards.rank)
    new, left_out = of_their_kind(new, folder, title, notes)
    fitting += [(lead.posting.company, lead.posting.title, lead.posting.url, lead.posting.description)
                for lead in new]
    if len(history.days) == 1:
        notes.append("First check of these boards, so every open job counts as new.")
    if not new:
        return notes + ["No new jobs."] + left_out
    warnings = [_flat(line) for line in fetch_boards.injection_notes(new)]  # the jobs counted but not listed too
    abroad = [lead for lead in new if no_visa_word(lead)]
    new = [lead for lead in new if not no_visa_word(lead)]
    if not new:
        notes.append("No new jobs that look open to you.")
    for lead in new[:NEW_SHOWN]:
        p = lead.posting
        verdict = lead.eligibility.verdict if lead.eligibility else ""
        if lead.eligibility and verdict == eligibility.UNCLEAR:
            verdict += f": {lead.eligibility.reason}"
        parts = [f"{p.company}: {p.title}", p.location, verdict]
        notes.append(f"- {' | '.join(_flat(part) for part in parts if part)} <{_flat(p.url)}>")
    if len(new) > NEW_SHOWN:
        notes.append(f"- +{len(new) - NEW_SHOWN} more")
    return notes + abroad_line(abroad) + warnings + left_out


def fetched_once(get_json: GetJson) -> GetJson:
    """Remember each good reply, so a board both watched and applied to is fetched once in a run.
    A failure is not remembered: the next ask tries again."""
    replies: dict[str, object] = {}

    def get(url: str):
        key = url.lower()  # a link may spell the board's name in another case than the watch list
        if key not in replies:
            replies[key] = get_json(url)
        return replies[key]

    return get


def run(folder: Path, today: date | None, get_json: GetJson, get_page: GetPage | None = None) -> int:
    today = today or brief.local_today(folder)
    get_json = fetched_once(get_json)
    found: list[str] = []
    fitting: list[tuple[str, str, str, str]] = []
    if (folder / "companies.csv").exists():
        try:
            found = new_jobs(folder, get_json, fitting)
        except Exception as exc:  # noqa: BLE001 - nobody is watching; the brief must still be written
            found = [f"The job boards could not be checked: {_flat(str(exc))}"]
    alive, note = brief.check_postings(folder, get_json, get_page)
    code = 0
    try:
        data = brief.build(folder, today, fitting, alive)
        text = brief.render_text(data, Ui(io.StringIO(), color=False))
        if data["nothing_to_do"] and found:
            text = "Nothing due in the tracker."
    except (OSError, ValueError) as exc:  # said in the file too: a scheduled run has no screen
        text, code = f"The brief could not be built: {exc}", 2
    page = f"# Morning brief, {today.isoformat()}\n\n```text\n{text}\n```\n"
    if note:
        page += f"\n{note}\n"
    if found:
        page += "\n## New on watched boards\n\n" + "\n\n".join(found) + "\n"
    out = folder / "briefs" / f"{today.isoformat()}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(page + f"\nSaved to {out}")
    return code


def log_run(folder: Path, text: str) -> None:
    """One line in the run log. Never the reason a brief is not written."""
    try:
        (folder / "briefs").mkdir(exist_ok=True)
        with (folder / "briefs" / RUN_LOG).open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {_flat(text)}\n")
    except OSError:
        pass


def logged_run(folder: Path, today: date | None, get_json: GetJson, get_page: GetPage | None = None) -> int:
    log_run(folder, "started")
    try:
        code = run(folder, today, get_json, get_page)
    except Exception as exc:
        log_run(folder, f"failed: {type(exc).__name__}: {exc}")
        raise
    log_run(folder, "finished" if not code else "finished, but the brief could not be built")
    return code


def past_runs(folder: Path, today: date) -> list[str]:
    """What the briefs folder says about the last runs: the latest log line, and recent days without a brief."""
    written = {path.stem for path in (folder / "briefs").glob("????-??-??.md")}
    if not written:
        return ["No brief has been written yet."]
    lines = [f"Latest brief: {max(written)}."]
    days = [(today - timedelta(days=n)).isoformat() for n in range(DAYS_CHECKED, 0, -1)]
    if missing := [day for day in days if day > min(written) and day not in written]:
        lines.append(f"No brief for: {', '.join(missing)}.")
    try:
        log = (folder / "briefs" / RUN_LOG).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        log = []
    if log:
        lines.append(f"Last line of the run log: {log[-1]}")
    return lines


# ---------- every day ----------

def system(args: list[str], stdin: str | None = None) -> tuple[int, str, str]:
    """Every call to the operating system's scheduler goes through here, so tests can replace it."""
    done = subprocess.run(args, check=False, input=stdin, capture_output=True, encoding="utf-8", errors="surrogateescape")
    return done.returncode, done.stdout, done.stderr


def _checked(args: list[str], stdin: str | None = None) -> None:
    code, out, err = system(args, stdin)
    if code:
        raise OSError(f"{args[0]} failed: {_flat(err or out)}")


def windows_task(python: str, arguments: list[str], at: str) -> str:
    """A task definition, not /TR: it has no length limit, and can run on battery and after a missed time."""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{date.today().isoformat()}T{at}:00</StartBoundary>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT1H</ExecutionTimeLimit>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(python)}</Command>
      <Arguments>{escape(subprocess.list2cmdline(arguments))}</Arguments>
    </Exec>
  </Actions>
</Task>
"""


def crontab_lines() -> list[str]:
    code, out, err = system(["crontab", "-l"])
    if code and "no crontab" not in err.lower():  # never mistake a failed read for an empty crontab
        raise OSError(f"could not read your crontab: {_flat(err)}")
    return [] if code else out.splitlines()


def write_crontab(lines: list[str]) -> None:
    _checked(["crontab", "-"], "".join(f"{line}\n" for line in lines))


def installed_at() -> str | None:
    """The time the daily run is set for, "" if set but unreadable, None if not installed."""
    if WINDOWS:
        code, out, _ = system(["schtasks", "/Query", "/TN", TASK, "/XML"])
        if code:
            return None
        found = re.search(r"<StartBoundary>[^<]*T(\d\d:\d\d)", out)
        return found.group(1) if found else ""
    for line in crontab_lines():
        if line.rstrip().endswith(TAG):
            found = re.match(r"(\d+) (\d+) ", line)
            return f"{int(found.group(2)):02d}:{int(found.group(1)):02d}" if found else ""
    return None


def default_python() -> str:
    """This Python; on Windows its windowless twin, so no console flashes up every morning."""
    quiet = Path(sys.executable).with_name("pythonw.exe")
    return str(quiet) if WINDOWS and quiet.exists() else sys.executable


def install(folder: Path, at: str, python: str) -> None:
    if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", at):
        raise ValueError(f"--at must be HH:MM on a 24-hour clock, not {at!r}")
    folder = folder.resolve()
    if not (folder / "targets.csv").is_file():
        raise ValueError(f"{folder} is not a tracker: it has no targets.csv")
    hour, minute = (int(part) for part in at.split(":"))
    at = f"{hour:02d}:{minute:02d}"
    arguments = [str(Path(__file__).resolve()), "run", "--tracker", str(folder)]
    if WINDOWS:
        with tempfile.TemporaryDirectory() as tmp:
            xml = Path(tmp) / "task.xml"
            xml.write_text(windows_task(python, arguments, at), encoding="utf-16")
            _checked(["schtasks", "/Create", "/TN", TASK, "/XML", str(xml), "/F"])
        what = f'Windows task "{TASK}": {subprocess.list2cmdline([python, *arguments])}'
    else:
        command = shlex.join([python, *arguments]).replace("%", r"\%")  # cron reads a bare % as a new line
        line = f"{minute} {hour} * * * {command} >/dev/null 2>&1 {TAG}"
        if "\n" in line:
            raise ValueError("a path with a line break cannot go in a crontab")
        write_crontab([old for old in crontab_lines() if not old.rstrip().endswith(TAG)] + [line])
        what = f"crontab line: {line}"
    print(f"Registered to run daily at {at} by this computer's clock.\n{what}")


def uninstall() -> None:
    if installed_at() is None:
        print("Nothing to remove: the morning brief is not installed.")
        return
    if WINDOWS:
        _checked(["schtasks", "/Delete", "/TN", TASK, "/F"])
    else:
        write_crontab([line for line in crontab_lines() if not line.rstrip().endswith(TAG)])
    print("Removed the morning brief. Briefs already written are kept.")


def status(folder: Path | None = None) -> None:
    at = installed_at()
    if at is None:
        print("The morning brief is not installed.")
    else:
        print(f"The morning brief is installed and runs daily{f' at {at}' if at else ''}.")
    if folder:
        print("\n".join(past_runs(folder, brief.local_today(folder))))


# ---------- command line ----------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Write the daily brief to a file, by hand or every morning.")
    sub = ap.add_subparsers(dest="command", required=True)
    one = sub.add_parser("run", help="check the watched boards and write today's brief")
    one.add_argument("--tracker", required=True, help="the local tracker folder")
    one.add_argument("--today", type=date.fromisoformat, help="YYYY-MM-DD (default: today)")
    daily = sub.add_parser("install", help="run it every day on this computer")
    daily.add_argument("--tracker", required=True, help="the local tracker folder")
    daily.add_argument("--at", required=True, help="HH:MM, 24-hour, by this computer's clock")
    daily.add_argument("--python", help="the Python to run it with (default: this one)")
    sub.add_parser("uninstall", help="stop running it every day")
    state = sub.add_parser("status", help="is it installed, when does it run, and did it")
    state.add_argument("--tracker", help="the local tracker folder, to also show the last runs and missing days")
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None, get_page: GetPage | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    try:
        if args.command == "run":
            fetch = get_json or (lambda url: http_get_json(url, fetch_boards.USER_AGENT, fetch_boards.TIMEOUT))
            return logged_run(Path(args.tracker), args.today, fetch, get_page)
        if args.command == "install":
            install(Path(args.tracker), args.at, args.python or default_python())
        elif args.command == "uninstall":
            uninstall()
        else:
            status(Path(args.tracker) if args.tracker else None)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
