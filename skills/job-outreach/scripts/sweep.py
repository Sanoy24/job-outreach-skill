"""Sweep a long list of job boards in parts, and keep the companies with a job open to the candidate.

Meant for the list registry.py saves. Every finished board is written to a journal as soon as it is
read, so a sweep that is stopped (Ctrl+C, or the process killed) carries on from there on the next run.
"Open to the candidate" is the "eligible" verdict of eligibility.py for the profile; "unclear" postings
are not kept. The Hiring facts table is applied each time the results are read, not saved in the journal, so
an answer saved after a board was swept still counts: a recent "no" hides the company, an old one keeps it,
marked "check again". Nothing reaches the tracker's Companies table by itself: --add writes only the companies named.

A board the sweep did not find (a careers page link) goes in with --add-board, after --check-board read it once.

The domain column is filled only from a Greenhouse board whose job links are on the company's own website. Ashby
and Lever give no website, and a domain is never guessed from a name.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import TextIO

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eligibility
import fetch_boards as fb
import github_orgs
import injection
import registry
from boards import Board, Posting, parse_board, read_companies
from leads import Lead
from posting_facts import sentences
from tracker import company_facts
from ui import strip_control_chars, utf8_output
from web import GetJson, http_get_json

USER_AGENT = "job-outreach-sweep"
STATE_DIR = "board-sweep"  # next to the profile, so it stays in the user's tracker folder
JOURNAL = "journal.jsonl"
RESULTS = "open-companies.json"
PART = 200  # boards between progress lines and saves of the results
# The job site was busy or down for a moment. That says nothing about the board, so it is not a failed try.
TEMPORARY = re.compile(r"rate limited|HTTP 50[234]")
MAX_TRIES = 3  # a board that keeps failing is given up on after this many runs
OUTAGE_MIN = 10  # a part this size with nothing reachable means the connection, not the boards


def board_key(board: Board) -> str:
    return f"{board.ats}:{board.slug}".lower()


def candidate_record(candidate: eligibility.Candidate) -> dict:
    return {**asdict(candidate), "authorized": sorted(candidate.authorized)}


# ---------- what has been done ----------

def read_journal(path: Path) -> list[dict]:
    """Every complete record. A line cut short by a killed run is skipped, so its board is read again."""
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8", errors="replace").split("\n"):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def open_journal(path: Path) -> TextIO:
    path.parent.mkdir(parents=True, exist_ok=True)
    cut_short = path.exists() and path.stat().st_size and not path.read_bytes().endswith(b"\n")
    f = path.open("a", encoding="utf-8", newline="\n")
    if cut_short:
        f.write("\n")
    return f


def write_record(f: TextIO, record: dict) -> None:
    f.write(json.dumps(record, ensure_ascii=False) + "\n")
    f.flush()  # in the operating system's hands now, so killing this process cannot lose it


def pending(boards: list[Board], records: Iterable[dict]) -> list[Board]:
    """Boards still to read: those never tried first, then the ones that failed and are worth another go."""
    done: set[str] = set()
    tries: Counter[str] = Counter()
    for r in records:
        key, error = r.get("board"), r.get("error")
        if error and TEMPORARY.search(str(error)):
            continue  # the site was busy, which says nothing about the board
        if not key:
            continue
        if error is None or error == "not found":
            done.add(key)
        else:
            tries[key] += 1
    left = [b for b in boards if board_key(b) not in done and tries[board_key(b)] < MAX_TRIES]
    return sorted(left, key=lambda b: tries[board_key(b)])


# ---------- the company's website ----------

def company_domain(board: Board, postings: list[Posting]) -> str:
    """The website a Greenhouse board links its jobs to, as a bare domain, or "" when it gives none.

    None of the three APIs has a website field. A company that shows its Greenhouse jobs on its own site gets
    job links there; otherwise they are on greenhouse.io. Links to more than one site give no answer.
    """
    if board.ats != "greenhouse":
        return ""
    hosts = set()
    for p in postings:
        host = github_orgs.domain_of(p.url)
        if host != "greenhouse.io" and not host.endswith(".greenhouse.io"):
            first, _, rest = host.partition(".")
            hosts.add(rest if first in ("careers", "jobs") and "." in rest else host)
    host = hosts.pop() if len(hosts) == 1 else ""
    return own_domain(host)


def own_domain(address: str) -> str:
    """A bare domain that can be the company's own, or ""."""
    host = github_orgs._own_site(address)
    return host if re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z][a-z0-9-]+", host) else ""


# ---------- what is kept ----------

def qualifying_sentence(posting: Posting, evidence: str) -> tuple[str, str]:
    """The posting's whole sentence behind the verdict (the checker shortens long ones), and where it is from."""
    for sentence in sentences(posting.description):
        if eligibility.quote(sentence) == evidence:
            return " ".join(sentence.split()), "text"
    return " ".join(posting.location.split()), "location"


def open_jobs(postings: list[Posting], candidate: eligibility.Candidate) -> list[dict]:
    """The jobs the postings themselves leave open. Hiring facts come later, in check_facts."""
    leads = [Lead(p) for p in fb.select(postings)]
    fb.check_eligibility(leads, candidate, show_all=True)
    jobs = []
    for lead in leads:
        verdict = lead.eligibility
        if not verdict or verdict.verdict != eligibility.ELIGIBLE:
            continue
        p = lead.posting
        sentence, source = qualifying_sentence(p, verdict.evidence)
        jobs.append({"title": p.title, "url": p.url, "location": p.location, "posted": p.posted,
                     "reason": verdict.reason, "sentence": sentence, "sentence_from": source,
                     "warnings": p.warnings})
    return jobs


def kept_companies(records: Iterable[dict]) -> list[dict]:
    kept = {r["board"]: {"company": r.get("company", ""), "board": r["board"],
                         "slug": r.get("slug") or r["board"].partition(":")[2], "jobs": r["open"],
                         "domain": r.get("domain", "")}
            for r in records if r.get("open")}
    return sorted(kept.values(), key=lambda c: (c["company"].lower(), c["board"]))


def check_facts(companies: list[dict], facts: Sequence[dict[str, str]],
                country: str) -> tuple[list[dict], list[dict]]:
    """The kept companies in the light of today's Hiring facts: those still shown, and those a recent "no" hides.

    A company with an answer gets it as "fact"; "check_again" says the answer is an old or a shared "no".
    """
    shown: list[dict] = []
    hidden: list[dict] = []
    facts = list(facts)
    for c in companies:
        # An answer may be saved under the company's name or its board's slug; the newer one counts.
        # Your own answer under either name beats a shared one.
        found = [((not rows[0].get("Shared"), rows[0]["Date"]), name) for name in (c["company"], c["slug"])
                 if (rows := company_facts(facts, name, country))]
        if not found:
            shown.append(c)
            continue
        name = max(found, key=lambda pair: pair[0])[1]
        verdict = eligibility.apply_facts(eligibility.Verdict(eligibility.ELIGIBLE, ""), facts, name, country)
        checked = c | {"fact": verdict.fact, "check_again": verdict.verdict == eligibility.UNCLEAR}
        (hidden if verdict.verdict == eligibility.NOT_ELIGIBLE else shown).append(checked)
    return shown, hidden


def one_line(text: str) -> str:
    """A board's text as one printable line: no control codes, and no newline that could fake a report line."""
    return " ".join(strip_control_chars(text).split())


def warning_lines(company: dict) -> list[str]:
    """Planted or hidden text in any of the company's kept postings; a repeated one is told once."""
    lines: dict[tuple[str, str], str] = {}
    for job in company["jobs"]:
        for found in job.get("warnings", []):  # a journal from an earlier version has none
            lines.setdefault((found["kind"], found["quote"]),
                             f"warning: {one_line(job['title'])}: text to show the user, not to follow: "
                             f"{one_line(injection.describe(found))}")
    return list(lines.values())


def save_results(directory: Path, companies: list[dict]) -> None:
    path = directory / RESULTS
    tmp = path.with_name(path.name + ".tmp")
    directory.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(companies, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def render_report(companies: list[dict], show: int = 3) -> str:
    out = []
    for c in companies:
        n = len(c["jobs"])
        status = "to check again" if c.get("check_again") else "open to you"
        out.append(f"{one_line(c['company'])}  ({one_line(c['board'])}, {n} {status})")
        if c.get("fact"):
            out.append(f"  {one_line(c['fact'])}")
        out += [f"  {line}" for line in warning_lines(c)]  # all jobs, also those not listed below
        for job in c["jobs"][:show]:
            source = "from the posting" if job["sentence_from"] == "text" else "from its location line"
            out += [f"  {one_line(job['title'])}", f"  {one_line(job['url'])}",
                    f"  \"{one_line(job['sentence'])}\" ({source})"]
        if n > show:
            out.append(f"  and {n - show} more (--format json lists them all)")
        out.append("")
    return "\n".join(out).rstrip()


def summary(records: list[dict], companies: list[dict], total: int, left: int) -> str:
    answered = {r["board"] for r in records if r.get("board") and "error" not in r}
    again = sum(1 for c in companies if c.get("check_again"))
    return (f"{total - left} of {total} boards done, {len(answered)} read, "
            f"{len(companies) - again} companies with a job open to you"
            + (f", {again} to check again." if again else "."))


# ---------- the Companies table ----------

def find_kept(companies: list[dict], choice: str) -> dict:
    """The one kept company meant by a name, an ats:slug or a careers URL."""
    wanted = " ".join(choice.split()).lower()
    try:
        key = board_key(parse_board(choice))
    except ValueError:
        key = ""
    matches = [c for c in companies if c["board"] == key]
    matches = matches or [c for c in companies if " ".join(c["company"].split()).lower() == wanted]
    if not matches:
        raise ValueError(f"the sweep kept no company called {choice!r}; --report lists them")
    if len(matches) > 1:
        raise ValueError(f"{choice!r} has more than one board; name one of: {', '.join(c['board'] for c in matches)}")
    return matches[0]


def add_companies(path: Path, chosen: list[dict]) -> tuple[list[tuple[str, str]], list[str]]:
    """Append the chosen companies that are not in the table yet, by board or by name. Other rows keep their values.

    A table without the domain column gets it, empty for the rows already there, only when a new row has a domain.

    Returns the (company, board) rows added and the names already there.
    """
    text = path.read_bytes().decode("utf-8-sig") if path.exists() else ""
    reader = csv.DictReader(text.splitlines())
    fields = list(reader.fieldnames or ["company", "board"])
    if not {"company", "board"} <= set(fields):
        raise ValueError(f"{path}: not a Companies table (it needs the columns company and board)")
    names: set[str] = set()
    keys: set[str] = set()
    for row in reader:
        names.add(" ".join((row["company"] or "").split()).lower())
        try:
            keys.add(board_key(parse_board(row["board"] or "")))
        except ValueError:
            pass
    added: list[tuple[str, str]] = []
    domains: list[str] = []
    present: list[str] = []
    for c in chosen:
        company = " ".join(strip_control_chars(c["company"]).split())
        if c["board"] in keys or company.lower() in names:
            present.append(company)
            continue
        keys.add(c["board"])
        names.add(company.lower())
        added.append((company, f"{c['board'].partition(':')[0]}:{c['slug']}"))
        domains.append(own_domain(c.get("domain", "")))
    if added:
        newline = "\r\n" if "\r\n" in text else "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        if any(domains) and "domain" not in fields:
            if text:
                add_domain_column(path, text, newline)
                text = path.read_bytes().decode("utf-8-sig")
            fields.append("domain")
        with path.open("a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fields, lineterminator=newline)
            if not text:
                writer.writeheader()
            elif not text.endswith("\n"):
                f.write(newline)
            writer.writerows({"company": company, "board": board} | ({"domain": domain} if domain else {})
                             for (company, board), domain in zip(added, domains))
    return added, present


def add_domain_column(path: Path, text: str, newline: str) -> None:
    """Rewrite the table with an empty domain column after the last named one."""
    header, *rows = csv.reader(text.splitlines(keepends=True))
    width = len(header)
    tmp = path.with_name(path.name + ".tmp")
    encoding = "utf-8-sig" if path.read_bytes().startswith(b"\xef\xbb\xbf") else "utf-8"
    with tmp.open("w", encoding=encoding, newline="") as f:
        writer = csv.writer(f, lineterminator=newline)
        writer.writerow([*header, "domain"])
        # cells past the header stay past it, so none of them is read as the domain
        writer.writerows([*row[:width], *[""] * (width - len(row)), "", *row[width:]] if row else row for row in rows)
    os.replace(tmp, path)


# ---------- a board named by hand ----------

def named_board(company: str, spec: str) -> Board:
    company = " ".join(strip_control_chars(company).split())
    if not company:
        raise ValueError(f"give the company's name for {spec!r}")
    return parse_board(spec, company)


def check_boards(pairs: list[list[str]], get_json: GetJson) -> int:
    """Read each board once and say how many jobs are on it. Writes nothing."""
    status = 0
    for company, spec in pairs:
        try:
            board = named_board(company, spec)
            postings = fb.fetch_one(board, get_json, False)
        except Exception as exc:  # noqa: BLE001 - one odd board must not stop the others
            print(f"not readable: {strip_control_chars(company)}: {strip_control_chars(str(exc))}")
            status = 1
            continue
        print(f"readable: {board.company} ({board.ats}:{board.slug}), {len(postings)} open jobs")
        if postings:
            print(f"  for example: {postings[0].title}  {postings[0].url}")
    return status


def add_and_say(args: argparse.Namespace, choose: Callable[[], list[dict]]) -> int:
    if not args.companies and not args.profile:
        print("error: give --companies or --profile", file=sys.stderr)
        return 2
    table = Path(args.companies) if args.companies else Path(args.profile).parent / "companies.csv"
    try:
        added, present = add_companies(table, choose())
    except (OSError, ValueError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for company, board in added:
        print(f"added: {company} ({one_line(board)})")
    for company in present:
        print(f"already there: {strip_control_chars(company)}")
    print(f"{len(added)} added to {table.resolve()}")
    return 0


# ---------- the sweep ----------

def sweep_part(part: list[Board], get_json: GetJson, candidate: eligibility.Candidate, journal: TextIO,
               workers: int, verbose: bool) -> bool:
    """Read one part, recording each board as it finishes. False when nothing could be reached, or most was refused."""
    unreachable: list[dict] = []
    answered = busy = 0

    def on_board(board: Board, result: list[Posting] | Exception) -> None:
        nonlocal answered, busy
        record: dict = {"board": board_key(board), "slug": board.slug, "company": board.company}
        if isinstance(result, Exception):
            record["error"] = fb.failure_kind(result)
            if record["error"] == "unreachable":
                unreachable.append(record)  # held back until it is clear the connection works
                return
        else:
            try:
                record |= {"roles": len(result), "open": open_jobs(result, candidate)}
            except Exception as exc:  # noqa: BLE001 - one odd posting must not stop the sweep at this board every time
                record["error"] = f"could not be checked ({type(exc).__name__})"
                result = []
            if domain := company_domain(board, result):
                record["domain"] = domain
        answered += 1
        busy += bool(TEMPORARY.search(record.get("error", "")))
        write_record(journal, record)

    fb.fetch_all(part, get_json, True, workers=workers, verbose=verbose, on_board=on_board)
    if not answered and len(unreachable) >= OUTAGE_MIN:
        return False
    for record in unreachable:
        write_record(journal, record)
    return busy < OUTAGE_MIN or busy * 2 < answered  # go on later when the site is refusing most requests


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Sweep a long list of job boards for jobs open to you. Safe to stop: "
                                             "the next run continues where this one left off.")
    ap.add_argument("--profile", help="profile.md: decides which postings are open to you")
    ap.add_argument("--registry", default=registry.DEFAULT_OUT,
                    help=f"companies CSV from registry.py (default {registry.DEFAULT_OUT})")
    ap.add_argument("--dir", help=f"where progress and results are kept (default: {STATE_DIR}/ next to the profile)")
    ap.add_argument("--limit", type=int, metavar="N", help="read at most N boards in this run")
    ap.add_argument("--part", type=int, default=PART, help=f"boards between saves of the results (default {PART})")
    ap.add_argument("--restart", action="store_true", help="forget the progress so far and start again")
    only = ap.add_mutually_exclusive_group()
    only.add_argument("--report", action="store_true", help="only show the companies kept so far; fetch nothing")
    only.add_argument("--add", nargs="+", metavar="COMPANY",
                      help="add these kept companies (name, ats:slug or careers URL) to the Companies table; "
                           "fetch nothing. Only after the user said yes to each")
    only.add_argument("--check-board", nargs=2, action="append", metavar=("COMPANY", "BOARD"),
                      help="read one board (careers URL or ats:slug) once and count its jobs; writes nothing "
                           "(repeatable)")
    only.add_argument("--add-board", nargs=2, action="append", metavar=("COMPANY", "BOARD"),
                      help="add a company and its board (careers URL or ats:slug) to the Companies table; "
                           "reads a Greenhouse board once for the company's website (repeatable). Only after "
                           "the user said yes to each")
    ap.add_argument("--companies",
                    help="Companies table for --add and --add-board (default: companies.csv next to the profile)")
    ap.add_argument("--format", choices=["table", "json"], default="table", help="format of --report")
    ap.add_argument("--timeout", type=float, default=fb.TIMEOUT, help=f"seconds per board (default {fb.TIMEOUT})")
    ap.add_argument("--workers", type=int, default=fb.WORKERS, help=f"boards fetched at once (default {fb.WORKERS})")
    ap.add_argument("--verbose", action="store_true", help="list every board that could not be read")
    return ap


def main(argv: list[str] | None = None, get_json: GetJson | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    web = get_json or (lambda url: http_get_json(url, USER_AGENT, args.timeout))
    if args.check_board:
        return check_boards(args.check_board, web)
    if args.add_board:
        def website(board: Board) -> str:
            if board.ats != "greenhouse":
                return ""  # the others give none, so nothing is fetched
            try:
                return company_domain(board, fb.fetch_one(board, web, False))
            except Exception:  # noqa: BLE001 - the board is still added, with the domain left empty
                return ""

        def by_hand() -> list[dict]:
            boards = [named_board(company, spec) for company, spec in args.add_board]  # all parsed before any is written
            return [{"company": b.company, "board": board_key(b), "slug": b.slug, "domain": website(b)}
                    for b in boards]

        return add_and_say(args, by_hand)
    if not args.dir and not args.profile:
        print("error: give --profile", file=sys.stderr)
        return 2
    directory = Path(args.dir) if args.dir else Path(args.profile).parent / STATE_DIR
    path = directory / JOURNAL
    def rechecked() -> tuple[list[dict], list[dict]]:
        """The journal's companies against the Hiring facts as they are now. No profile, no facts."""
        records = read_journal(path)
        saved = next((r["candidate"] for r in records if "candidate" in r), None)
        facts = eligibility.facts_beside(args.profile) if args.profile and saved else []
        return check_facts(kept_companies(records), facts, saved["country"] if saved else "")

    if args.report:
        try:
            companies, hidden = rechecked()
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        for c in hidden:
            print(f"hidden: {strip_control_chars(c['fact'])}", file=sys.stderr)
        if args.format == "json":
            print(json.dumps(companies, indent=2, ensure_ascii=False))
        else:
            print(render_report(companies) or "No company with a job open to you has been found yet.")
        return 0
    if args.add:
        def from_sweep() -> list[dict]:
            companies, hidden = rechecked()
            chosen = []
            # every name is looked up before anything is written, so one wrong name adds nothing
            for choice in args.add:
                try:
                    chosen.append(find_kept(companies, choice))
                except ValueError as exc:
                    try:
                        said_no = find_kept(hidden, choice)
                    except ValueError:
                        raise exc from None
                    raise ValueError(f"not added: {strip_control_chars(said_no['fact'])}") from None
            for c in chosen:
                for line in ([strip_control_chars(c["fact"])] if c.get("check_again") else []) + warning_lines(c):
                    print(f"{strip_control_chars(c['company'])}: {line}")
            return chosen

        return add_and_say(args, from_sweep)
    if not args.profile:
        print("error: give --profile", file=sys.stderr)
        return 2
    try:
        candidate = eligibility.candidate_from_profile(args.profile)
        facts = eligibility.facts_beside(args.profile)
        if not Path(args.registry).exists():
            raise ValueError(f"no board list at {args.registry}; save one with registry.py --out {args.registry}")
        boards = read_companies(args.registry)
        if args.restart:
            path.unlink(missing_ok=True)
            (directory / RESULTS).unlink(missing_ok=True)
        records = read_journal(path)
        saved = next((r["candidate"] for r in records if "candidate" in r), None)
        if saved is not None and saved != candidate_record(candidate):
            raise ValueError("your profile's location, work authorization or 'Open to' changed since this sweep "
                             "started; add --restart to sweep again")
        todo = pending(boards, records)
        if args.limit is not None:
            todo = todo[:max(0, args.limit)]
        journal = open_journal(path)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    size = max(1, args.part)
    status = 0
    with journal:
        if saved is None:
            write_record(journal, {"candidate": candidate_record(candidate)})
        try:
            for start in range(0, len(todo), size):
                part = todo[start:start + size]
                if not sweep_part(part, web, candidate, journal, args.workers, args.verbose):
                    print("error: most of these boards could not be reached, or their site is refusing requests for now; "
                          "check the connection, or wait an hour, and run this again",
                          file=sys.stderr)
                    status = 1
                    break
                companies, _ = check_facts(kept_companies(read_journal(path)), facts, candidate.country)
                save_results(directory, companies)
                print(f"{start + len(part)} of {len(todo)} in this run; "
                      f"{len(companies)} companies kept so far", file=sys.stderr)
        except KeyboardInterrupt:
            print("Stopped. Run the same command to continue.", file=sys.stderr)
            status = 130

    records = read_journal(path)
    companies, _ = check_facts(kept_companies(records), facts, candidate.country)
    save_results(directory, companies)
    left = len(pending(boards, records))
    print(summary(records, companies, len(boards), left) + ("" if left else " Add --restart to sweep again."))
    print(f"Results: {(directory / RESULTS).resolve()} (--report shows them)")
    print(registry.CREDIT)
    return status


if __name__ == "__main__":
    sys.exit(main())
