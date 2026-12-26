<div align="center">

# job-outreach

**Find the jobs you can actually get.**

An Agent Skill that finds the jobs that are real, open to you, and have someone to write to.
Then it helps you reach the right person, with a CV that's true to you.

Works with Claude Code, OpenAI Codex, Gemini CLI, GitHub Copilot, Cursor, OpenCode and the Claude app.

[![CI](https://github.com/Sanoy24/job-outreach-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/Sanoy24/job-outreach-skill/actions/workflows/ci.yml)
![Version](https://img.shields.io/badge/version-2.11.1-blue)
![Agents](https://img.shields.io/badge/agents-Claude%20%7C%20Codex%20%7C%20Gemini%20%7C%20Copilot%20%7C%20Cursor%20%7C%20OpenCode-d97757)
![Agent Skill](https://img.shields.io/badge/Agent%20Skill-compatible-6b5bd2)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[Quick start](#quick-start) · [Workflows](#workflows) · [Install](#installation) · [Shortlist](#weekly-shortlist-apply-to-a-few-well) · [Contacts](#who-to-contact) · [CV](#tailored-cv-and-cover-letter) · [How it works](#how-it-works) · [Configuration](#configuration) · [Development](#development)

<br>

<img src="docs/demo.gif" alt="Demo: Claude Code picks which of six jobs are worth applying to and skips a ghost job and a US-only one, then tailors a CV without inventing a missing skill, and fixes a message before it is sent" width="800">

</div>

---

## Why

Most job search tools help you apply to more jobs. But plenty of postings were never going to work: they only hire in one country, they were filled months ago, or your application lands where nobody reads it. Sending more doesn't fix that.

This skill asks four questions before you spend an evening on an application:

| Question | How it answers |
|---|---|
| **Can I actually get this job?** | Reads the full posting for location, visa and time-zone limits, and quotes the sentence that decides it. [More](#eligibility-check-can-you-actually-get-this-job) |
| **Is it real?** | Flags postings that are stale, reposted under a new ID or just a talent pool. [More](#ghost-job-radar-is-this-job-real) |
| **Who do I write to?** | Finds the team lead, a teammate or the recruiter, with their LinkedIn links. Never a guessed email. [More](#who-to-contact) |
| **Will they believe me?** | Builds the CV and message only from facts you gave it, and checks each number against them. [More](#tailored-cv-and-cover-letter) |

What's left is a [short list for the week](#weekly-shortlist-apply-to-a-few-well), with the next step for each. A tracker remembers everything between sessions, and you send every message yourself.

## Quick start

**1. Install**

```bash
npx skills add Sanoy24/job-outreach-skill
```

It asks which agents you use and installs for each (Claude Code, Codex, Cursor, Gemini CLI, Copilot, OpenCode and more). Using the Claude app instead? See [Installation](#installation).

**2. Give it your CVs**

```text
> set up my job search, here are my CVs: backend.pdf, fullstack.pdf, ai.docx
```

One CV or several, it doesn't matter. It combines them into one master CV, removes the duplicates, asks you wherever they disagree, and fills in your profile. Then it asks the few things a CV can't say, like where you can work and what you want, in one message.

Everything is saved in your **Job outreach tracker**: a `job-outreach-tracker` folder in the folder you're working in, or a spreadsheet with that name in Google Sheets, Claude Sheets, Notion or Airtable. The skill finds it again from any folder, so there's nothing to configure.

**3. Start a session**

```text
> what's due today?
> find backend roles open to remote EMEA
```

## Workflows

The skill has seven built-in workflows (in [`workflows/`](skills/job-outreach/workflows)). Any agent runs them when you ask in plain words. Claude Code also gets slash commands for them through the plugin.

| Ask | Claude Code | What it does |
|---|---|---|
| "set up my job search" | `/job-outreach:init` | Builds your profile, master CV and tracker from the CVs you give it, one or several. Moves an older setup over without overwriting anything. |
| "what's due today?" | `/job-outreach:today` | Follow-ups due, the few targets worth working on this week with the next step for each, and next actions from the last session. Read only. |
| "tailor my CV for Ferncroft" | `/job-outreach:apply [company]` | A CV for this posting picked from your master CV, checked for ATS parsing, keyword coverage and filler, plus a cover letter if needed. Both rendered to PDF. Application form questions get finished answers to paste. |
| "find me roles in …" | `/job-outreach:find [focus]` | Searches job boards for new postings, skips ones already tracked, runs each through the eligibility gate and adds them to the tracker. Up to 10 per run. |
| "who should I contact at Ferncroft?" | `/job-outreach:people [company]` | Up to three people there (the team lead, a teammate, the recruiter) with their LinkedIn links, who to contact first and why, and a ready connection note. |
| "help me prepare for the Ferncroft interview" | `/job-outreach:interview [company]` | A 5-minute brief: what they care about, your evidence for each point, likely questions, questions to ask, and a practice round. |
| "review my week" | `/job-outreach:review [period]` | Funnel, reply rates by segment, proof point and channel, gate failures and up to three recommendations. Logs the review. Defaults to the last 7 days. |

## Board fetch script

A standalone, standard-library Python script that pulls open roles from **Ashby**, **Greenhouse** and **Lever** (US and EU) job boards through their public APIs and prints only the postings you aren't tracking yet. The find workflow runs it for you when your tracker has a Companies table. Both scripts print UTF-8 and exit non-zero only when nothing could be fetched.

```bash
python skills/job-outreach/scripts/fetch_boards.py \
    --companies companies.csv --targets targets.csv \
    --title backend --title python --exclude senior \
    --location remote --since 30
```

`companies.csv` lists one board per row, as a careers URL or `ats:slug`:

```csv
company,board
Acme,https://jobs.ashbyhq.com/acme
Beta,greenhouse:beta
Gamma,https://jobs.eu.lever.co/gamma
```

| Option | Effect |
|---|---|
| `--companies FILE`, `--board SPEC` | Boards to check. `--board` can be repeated. |
| `--targets FILE` | Skip postings already in the Targets table (by link, or by company and role). |
| `--title`, `--exclude` | Keep titles containing any `--title` keyword; drop titles containing any `--exclude` keyword. |
| `--location` | Keep locations containing any keyword. `remote` also matches postings flagged remote. |
| `--since DAYS` | Only postings published in the last DAYS days. |
| `--with-text` | Also fetch each posting's full description, its ID and the salary where the board publishes it (included in `--format json`). |
| `--profile FILE` | Check every posting against your location, work authorization, time zone and what you're open to (reads the Basics in `profile.md`; implies `--with-text`). Postings not open to you are hidden and counted. |
| `--show-ineligible` | With `--profile`, also list the postings not open to you, with the reason. |
| `--snapshot DIR` | Save every fetched posting to `DIR/YYYY-MM-DD.csv` and run the ghost-job radar on the results, using that history (implies `--with-text`). Likely ghosts are hidden and counted. |
| `--show-ghosts` | With `--snapshot`, also list the likely ghosts, with the reason. |
| `--format table\|csv\|json` | Output format (default `table`). |
| `--timeout SECONDS` | Per-board timeout (default 60; large Ashby boards are slow). |

A board that fails prints a warning and the run carries on. The script exits with code 1 only if every board fails.

## Eligibility check: can you actually get this job?

Most "remote" roles are remote within one country, and a lot of applications go to postings that never could have worked out. `eligibility.py` reads a posting's location and full text and answers that before you spend time on it: ✓ open to you, ✗ not open to you, or ? unclear. It quotes the sentence each verdict rests on, so you can check it.

```text
$ python skills/job-outreach/scripts/eligibility.py --profile profile.md --location "Remote" --remote --text posting.txt
✗ Not open to you
  time zones UTC-8 to UTC-6; you are UTC+3
  evidence  “We're looking for people (in the US/Canada - GMT -8 to GMT -6) that like deep ownership.”
```

It understands:

- country and region lists ("Remote, Poland", "EMEA", "open to candidates based in North America")
- work authorization and US-person or clearance requirements
- visa sponsorship, including "not for every role" hedges
- time-zone windows and required overlap ("4 hours of overlap with EST")
- hybrid and on-site roles

Pay-range sentences ("this range is for residents of the US") are not read as hiring limits. Use `fetch_boards.py --profile` to run it on every posting from your boards, or pass `--postings` with that script's JSON. Without a profile, use `--country`, `--utc`, `--authorized` and `--open-to`. Keyword rules miss things, so read a ? yourself, and a ✗ when the stakes are high.

## Ghost-job radar: is this job real?

Some postings stay up for months after the role is filled or frozen. Some are reposted to look new, and some are talent pools that no one is hiring from. `ghost_radar.py` marks each posting ✓ fresh, ! aging or ✗ likely ghost, and gives the reason. An example with made-up companies:

```text
$ python skills/job-outreach/scripts/ghost_radar.py --history board-history --postings found.json
Is it real?                              Role                           Company         Posted
✓ posted 4 days ago                      Data Engineer                  Quillstone      2026-12-19
! Brightloom roles down 40% in 11 weeks  Platform Engineer              Brightloom      2026-12-03
! reposted once under a new ID           Backend Engineer               Ferncroft       2026-12-17
✗ open 1.1 years; talent-pool title      Talent Community: Engineering  Ferncroft       2025-11-18
✗ open 3.6 years: evergreen              Senior Fullstack Engineer      Northwind Labs  2023-05-23

✓ 1 fresh  ! 2 aging  ✗ 2 likely ghost  (history of 2 snapshots over 2 months)
→ signals, not proof: before tailoring a CV for a ! or ✗, check the role is still being filled
```

Signals:

| Signal | What counts |
|---|---|
| Age | Open more than 90 days, or 180 days. Past two years, a listing is treated as evergreen rather than a role being filled now. |
| Reposts | The same company, title and location coming back under a new ID, or a posted date that moved forward while the role stayed open. |
| Talent-pool wording | "General application", "talent community" or "expression of interest" in the title; "always looking" or "evergreen role" in the text. |
| A shrinking board | The company's open roles down 30% or more within 90 days. |

Age is measured from the posted date or from your own history, whichever goes further back, because a reset date can hide an old role. Up to two years, age alone only gives a !. A ✗ needs a second signal.

No job board shows how a role's listing changed over time, so the radar builds its own history. Run `fetch_boards.py --snapshot <tracker>/board-history/` each time you search. Each run saves every posting it fetched, not only the ones that matched. Reposts and shrinking boards show from the second run on another day. Before that, only age and wording are used, and the output says so.

These are signals, not proof. Before tailoring a CV for a ! or ✗, check the role is still being filled.

## Weekly shortlist: apply to a few, well

`shortlist.py` reads your Targets table and picks the few worth your time this week: real, open to you, and with a way in. It says what to do next for each, and what it left out and why. The today workflow runs it for you. An example with made-up companies:

```text
$ python skills/job-outreach/scripts/shortlist.py --targets targets.csv
Work these 4 this week

1. Ferncroft: Platform Engineer
   ✓ Remote EMEA, pass   ✓ posted 7 days ago   ✓ Ada Okafor, CTO
   Next: apply, then send  https://jobs.example.com/ferncroft/platform

2. Larkfield Labs: Backend Engineer (Python)
   ✓ UTC+0 to UTC+4   ✓ posted 2 weeks ago   ! form only
   Next: apply  https://jobs.example.com/larkfield/backend

3. Brightloom: Platform Engineer
   ✓ remote worldwide   ✓ posted 4 days ago   ✓ Lena Fischer, LinkedIn note
   Next: pick a proof point  https://jobs.example.com/brightloom/platform

4. Quillstone: Data Engineer
   ? time zone not stated   ! reposted once under a new ID   ? no one yet
   Next: check it is open to you  https://jobs.example.com/quillstone/data

left out, not open to you: Quayside AI (US only)
left out, likely ghost: Northwind Labs (open 3.6 years: evergreen)
```

Targets marked Ready come first, since only the sending is left. Then come the ones with the fewest open questions, then the newest. A posting's age is worked out again on every run, so an old "fresh" verdict doesn't hide a role that has gone stale. Use `--limit N` to show more than 5, or `--format json`.

## Who to contact

Name a company and get people to reach out to. No LinkedIn export and no login needed: the agent searches the posting, the company's team page and public search results. An example with made-up people:

> **who should I contact at Ferncroft about the Platform Engineer role?**
>
> | | Who | Role | Why them |
> |---|---|---|---|
> | ✓ | [Ada Okafor](https://www.linkedin.com/in/example) | Engineering Manager, Payments | Runs the team this role is in (company team page) |
> | ✓ | [Lena Fischer](https://www.linkedin.com/in/example) | Platform Engineer | Does this job today; wrote about the checkout rebuild in October |
> | ? | [Omar Haddad](https://www.linkedin.com/in/example) | Technical Recruiter | Hires engineers there, from one search result |
>
> Start with Ada: the role reports to that team.

✓ means a second source confirms they work there. ? means only one search result does, so check the profile first. People who look like they've left are dropped, and links are never built from a name. If nobody can be confirmed, you get a LinkedIn search link instead of a guess. It needs an agent with web search.

## HN "Who is hiring" helper

Finds the current month's [Ask HN: Who is hiring?](https://news.ycombinator.com/submitted?id=whoishiring) thread through the public HN Algolia API, runs your saved queries and prints new top-level job posts. Posts matching several queries rank first, and companies already in your tracker are flagged.

```bash
python skills/job-outreach/scripts/hn_hiring.py \
    --profile profile.md --targets targets.csv \
    --exclude "no visa sponsorship" --exclude "us only"
```

Queries live in your Profile, under Targets (in `profile.md` for a local tracker):

```markdown
HN "Who is hiring" queries (one per line, used by the HN helper script):

- remote worldwide
- visa sponsorship
```

| Option | Effect |
|---|---|
| `--profile FILE`, `--query TEXT` | Queries to run. `--query` can be repeated and adds to the profile's list. |
| `--targets FILE` | Skip posts already tracked by link; flag companies already in the tracker. |
| `--require`, `--exclude` | Post text must contain every `--require` keyword; drop posts containing any `--exclude` keyword. |
| `--month YYYY-MM`, `--thread ID` | Search an earlier thread instead of the latest. |
| `--full` | Include the full post text. |
| `--format table\|csv\|json` | Output format (default `table`). |

## Tailored CV and cover letter

The apply workflow writes a CV for one posting from your **master CV** (every true bullet, kept in your tracker), then checks it before you see it:

- **Facts only from the master.** It chooses and orders your bullets and uses the posting's words where the fact is the same ("Postgres" to "PostgreSQL"). It never adds a skill, number or title. When the posting asks for something you don't have, it asks you instead of inventing it.
- **ATS parsing.** One column, standard headings, contact details in the body, no tables, images or icons. Rendered to a real text PDF (selectable text in reading order, never an image), or to .docx with real Word styles when a form asks for Word.
- **Keywords.** The posting's must-have terms are checked against the CV. A missing term that is in your master CV is an error (add it). One that isn't is a gap the skill asks you about.
- **A cover letter only when the form has a place for it.** The form is read first, optional fields included, on Ashby, Greenhouse, Lever, Recruitee and Workable. Other sites are opened in the browser, or you are asked. The letter opens with the match, answers the posting's main requirements in 150 to 250 words, and has the same header as your CV. If the form says not to use AI, you still get your answers, with a caution that quotes the form.
- **No filler.** "Results-driven", "proven track record", "I am confident that", hedged years and the like are errors, in the CV and the cover letter.
- **No invented numbers.** Every number in the CV must be in your master CV. Every number in a cover letter or message must be in your master CV, profile or the posting (`--source`). Anything else is an error. The cover letter's other claims are each traced to a master CV line before it is rendered.

No tool can promise an ATS "pass", since every company configures its own. These checks cover what decides it in practice.

<details>
<summary>Why these format choices</summary>

- **Layout matters more than file type.** Multi-column layouts, tables and text boxes scramble the reading order in both PDF and Word. Headers and footers are often not read at all, so contact details go in the body ([Jobscan](https://www.jobscan.co/blog/20-ats-friendly-resume-templates/), [Santa Clara University career center](https://www.scu.edu/careercenter/toolkit/job-scan-common-ats-resume-formatting-mistakes/)).
- **Text PDF by default, .docx for Taleo and iCIMS.** Greenhouse, Lever, Ashby and Workday parse text-based PDFs well. Taleo and older iCIMS setups handle plain Word files more reliably. The workflow picks the format from the application link ([HRLens](https://www.hrlens.io/articles/pdf-or-word-resume-for-ats), [ATSGrade](https://www.atsgrade.com/blog/resume-file-format-pdf-vs-docx-ats-2026)). The failure case is an image-only PDF, which yields no text, so the renderer only writes real text.
- **Standard headings, one date format, standard fonts at 10 to 12 pt.** The PDF uses Helvetica, with a Unicode map on each font so every parser reads characters such as ·, ’ and é exactly. Contact links are clickable.
- **Length.** For entry-level candidates, shorter CVs win more interviews in [Jobscan's data](https://www.jobscan.co/blog/page-length-is-not-what-recruiters-say-they-prefer/). Recruiters reading finalists spend longer on two pages ([ResumeGo study](https://www.fastcompany.com/90271521/are-one-page-or-two-page-resumes-better)). Hence one page under 5 years of experience and at most two otherwise.
- **Cover letters: short, specific, matching.** In [ResumeGo's field experiment](https://www.resumego.net/research/cover-letters/) (7,287 applications, 2019 to 2020), a letter tailored to the job got 53% more callbacks than no letter, and a generic one far less. In its survey, 84% of recruiters spend under a minute on a letter, and poor writing and generic text hurt far more than formatting. ResumeGo sells resume services, and the study predates AI-written letters. The same header as the CV, a full date and a named recipient follow university career centers ([Boston University](https://careers.bu.edu/resources/cover-letters/), [Boston College](https://bc.edu/bc-web/offices/studentaffairs/sites/careers/prepare/cover-letter.html)).
- **Checked with a real parser.** Generated PDFs were extracted with [pypdf](https://pypi.org/project/pypdf/): all text in reading order, every character exact, all links found.

</details>

```bash
python skills/job-outreach/scripts/cv_check.py cv.md --keywords "Python, PostgreSQL, AWS" --master job-outreach-tracker/cv.md --years 3
python skills/job-outreach/scripts/lint_message.py --channel cover --years 3 cover-letter.md
python skills/job-outreach/scripts/render.py cv.md -o Sam-Rivera-CV-Ferncroft.pdf     # or .docx, --style classic
python skills/job-outreach/scripts/render.py cover-letter.md --cv cv.md -o Sam-Rivera-Cover-Letter-Ferncroft.pdf
python skills/job-outreach/scripts/form_fields.py https://jobs.ashbyhq.com/<company>/<job>   # what the form asks for
```

See [`example-cv.md`](skills/job-outreach/examples/example-cv.md) and [`example-cover-letter.md`](skills/job-outreach/examples/example-cover-letter.md).

## Receipts page: proof for every claim

For the one or two jobs you want most, the apply workflow can make a one-page PDF with each claim next to a link that proves it, plus one real thing you noticed in their product. `check_receipts.py` checks the page before you send it:

```text
$ python skills/job-outreach/scripts/check_receipts.py receipts.md
✓ Checkout service: handles about 40,000 orders a month
  opens, numbers found  https://example.com/paylane-case-study
! Invoice importer: cut import time by 35%
  opens, but 35% is not on the page  https://example.com/importer
✗ Webhook tester: open source, used by 3 teams
  does not open (HTTP 404)  https://example.com/webhook-tester

✓ 1 proven  ! 1 to check by eye  ✗ 1 to fix
```

It opens each link signed out, as the reader would, so it also catches pages behind a login. It exits with code 1 if anything needs fixing.

## Reply rates: what is working?

`reply_rates.py` counts replies by segment, proof point and channel from your Targets table. The review workflow uses it.

```text
$ python skills/job-outreach/scripts/reply_rates.py --targets targets.csv
Reply rates  all time

9 targets, 0 closed before sending, 3 sent, 1 replied, 1 reached an interview
! 1 follow-up due

Segment  Replied  Waiting  Rate
Fintech  1 of 3   1        too few

Lead proof        Replied  Waiting  Rate
Checkout service  0 of 2   1        too few
Invoice importer  1 of 1   -        too few

Channel    Replied  Waiting  Rate
email      1 of 1   -        too few
form only  0 of 1   -        too few
LinkedIn   0 of 1   1        too few

→ no percentage under 10 sent: one reply would swing it too far
```

Percentages only appear from 10 messages sent. Below that, one reply would swing the rate too far to mean anything. `--since DAYS` limits it to recent messages. For closed targets, the reply is read from your notes ("rejected after interview", "no reply").

## Message linter

Checks a draft against the writing rules before you send it. The agent runs it on every draft, and you can run it yourself.

```bash
python skills/job-outreach/scripts/lint_message.py --channel email --not-applied --profile profile.md draft.txt
```

```text
LinkedIn DM: 46 words, 249 characters
error: bullets: bullet list on line(s) 4, 5; write sentences
error: banned-phrase: "I'd love to": "I'd love to"
error: applied-claim: says an application was sent, but it was not: "I've applied"
warning: questions: 2 questions; use one plain question or none
```

| Channel | Limit | Notes |
|---|---|---|
| `email` | under 120 words | first line must be `Subject: ...` |
| `dm` | under 100 words | no subject |
| `note` | 200 characters (300 with `--premium`) | warns on any ask beyond connecting |
| `followup` | under 60 words | warns on "just bumping this" |
| `form` | none | bullet lists allowed |

**Errors** (exit code 1): length limits, em dashes, bullet lists, banned phrases ("I'd love to", short-call asks, "passionate", "literally", "world-class"), a missing or unexpected subject, claiming an application with `--not-applied`, and claiming more years than the profile states (`--profile` for a local tracker, `--years N` for an online one). **Warnings**: template phrases, spaced dashes, more than one question, sentences over 30 words, asks in connection notes, and bump-only follow-ups.

## How it works

```mermaid
flowchart LR
    T[(Tracker)] -->|session start| S0[Read log and due follow-ups]
    S0 --> S1{Eligibility gate}
    S1 -->|fail| X[Close with reason]
    S1 -->|pass| S2[Official application route]
    S2 --> S3[Verified contact route]
    S3 --> S4[Draft for that channel]
    S4 --> S5[Update tracker]
    S5 -->|session end| T
    X --> T
```

| Step | What happens |
|---|---|
| **0. Resume** | Reads the tracker's latest log row, follow-ups due and targets marked Ready |
| **1. Eligibility** | Checks for duplicates, then location, years, time zone, pay model and whether the posting is still live |
| **2. Apply** | Finds the official route (Ashby, Greenhouse, Lever, Workable, forms) and lists its questions |
| **3. Contact** | Warm intro, then published email, then confirmed LinkedIn, then "form only". Never guessed. |
| **4. Draft** | Email under 120 words, DM under 100, connection note under 200 characters, or exact form answers |
| **5. Track** | Status, dates and notes. One follow-up after 5 days, closed after 7 more with no reply. |

Each target produces one card, with clickable links and a single order of actions:

> **Ferncroft - Platform Engineer**
> Eligibility: pass. Remote EMEA, 2+ years, salary posted. Still open on the live board.
>
> **Do this now**
> 1. Apply: [Platform Engineer at Ferncroft](https://jobs.example.com/ferncroft/platform) (careers page form, no login).
> 2. Then send: email to Ada Okafor, CTO, cto@ferncroft.example (published on the team page).
>
> **Message** (email, 68 words, linter passed)
> ```
> Subject: Platform Engineer (remote EMEA)
>
> Hi Ada,
> ...
> ```
>
> Tracker: row set to Ready. Follow up: 5 days after you send it.

More examples in [`example-card.md`](skills/job-outreach/examples/example-card.md).

## Guardrails

- **No invented facts.** Years, titles and numbers come only from your Profile. Anything missing is asked, never assumed.
- **No guessed emails.** Only addresses seen published on a real page.
- **No scraping.** Public job board APIs and pages a person could open.
- **Human in the loop.** The skill drafts. You review and send every message yourself.
- **No spam.** One target at a time, one message per person, at most one follow-up.

## Installation

| Where | Install | Update |
|---|---|---|
| Coding agents (Claude Code, Codex, Cursor, Gemini CLI, Copilot, OpenCode, …) | `npx skills add Sanoy24/job-outreach-skill` | `npx skills update` (add `-g` for a user-wide install) |
| Claude Code, with `/job-outreach:*` slash commands | `/plugin marketplace add Sanoy24/job-outreach-skill` then `/plugin install job-outreach@job-outreach` | `/plugin marketplace update job-outreach` |
| Claude app (claude.ai, desktop) | Download `job-outreach-<version>.zip` from [Releases](https://github.com/Sanoy24/job-outreach-skill/releases/latest), then **Settings > Capabilities > Skills > Upload skill** | Upload the new zip |

[`npx skills`](https://github.com/vercel-labs/skills) installs into the current project by default. Add `-g` to install for your user, or `-a claude-code` (repeatable) to pick agents without the prompt. Start a new session after installing, since most agents load skills at startup.

In the Claude app, use an online tracker and connect the tool it lives in (for example Google Drive or Claude Sheets), so the skill can find it.

The scripts need Python 3.10+ where the agent runs commands. The rest of the skill works without them.

## Configuration

Everything personal lives in the **Job outreach tracker**. Nothing personal goes in the skill, so updating the skill never touches your data.

| Table | Purpose | Local (`job-outreach-tracker/`) | Online ("Job outreach tracker") |
|---|---|---|---|
| Profile | The only facts allowed in messages, plus your filters and preferences | `profile.md` | Profile tab (Field, Value) |
| Targets | One row per company and role | `targets.csv` | Targets tab |
| Log | One row per session; the last row is where the next session picks up | `log.csv` | Log tab |
| Companies | Job boards to watch (optional) | `companies.csv` | Companies tab |
| Master CV | Every true bullet; tailored CVs pick from it | `cv.md` | a document named "Job outreach CV" |

The skill looks for `./job-outreach-tracker/`, then the path in the note `~/.job-outreach-tracker` (written at setup), then `~/job-outreach-tracker/`, then an online tracker with that name. Columns are in [`TRACKER.md`](skills/job-outreach/templates/TRACKER.md).

> [!IMPORTANT]
> Keep a local tracker out of git repositories. It holds personal data. `job-outreach-tracker/` is ignored in this repo.

## Project structure

```text
.
├── .claude-plugin/
│   ├── plugin.json           # plugin manifest
│   └── marketplace.json      # enables /plugin marketplace add
├── commands/                 # Claude Code wrappers: /job-outreach:init, :today, :find, :people, :apply, :interview, :review
├── skills/job-outreach/      # the Agent Skill (what gets installed)
│   ├── SKILL.md              # the pipeline
│   ├── workflows/            # init, today, find, people, apply, interview, review
│   ├── templates/            # profile, tracker docs, CSV tables
│   ├── scripts/fetch_boards.py  # Ashby, Greenhouse and Lever fetcher
│   ├── scripts/eligibility.py   # location, visa and time-zone check with quoted evidence
│   ├── scripts/ghost_radar.py   # stale, reposted and talent-pool postings, from board history
│   ├── scripts/shortlist.py     # the few targets worth working on this week
│   ├── scripts/reply_rates.py   # replies by segment, proof point and channel
│   ├── scripts/hn_hiring.py     # HN "Who is hiring" helper
│   ├── scripts/lint_message.py  # checks drafts and cover letters against the writing rules
│   ├── scripts/form_fields.py   # what an application form asks for, cover letter included
│   ├── scripts/cv_check.py      # ATS parsing, keyword coverage and filler checks for CVs
│   ├── scripts/check_receipts.py # opens every link on a receipts page and looks for its numbers
│   ├── scripts/render.py        # Markdown CV or cover letter to a text PDF or .docx
│   │                            # the other files in scripts/ are shared modules, not commands
│   └── examples/             # example output cards
├── scripts/
│   ├── validate.py           # package checks (run in CI)
│   └── build.py              # builds the uploadable zip
├── tests/                    # unit tests (no network)
└── .github/                  # CI and release workflows, issue and PR templates, Dependabot
```

## Development

Requires Python 3.10+. Standard library only.

```bash
python scripts/validate.py              # frontmatter, workflows, commands, file references, templates, versions
python -m unittest discover -s tests    # unit tests, no network
python scripts/build.py                 # writes dist/job-outreach-<version>.zip
```

**Releasing**

1. Bump `version` in `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` and the README badge.
2. Add the release to [`CHANGELOG.md`](CHANGELOG.md).
3. Tag and push: `git tag v<version> && git push origin v<version>`.

The release workflow validates the package, checks the tag matches the version, builds the zip and publishes a GitHub release.

## Contributing

Bug reports, rule improvements from real job searches and new agent support are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and ground rules, and the [code of conduct](CODE_OF_CONDUCT.md). Please report security problems privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE) © 2026 Sanoy24
