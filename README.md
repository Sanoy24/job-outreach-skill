<div align="center">

# job-outreach

**An Agent Skill that runs your job search as a pipeline, not a chat.**

Works with Claude Code, OpenAI Codex, Gemini CLI, GitHub Copilot, Cursor, OpenCode and the Claude app.

Eligibility first. Verified contacts only. One message per channel. A tracker that remembers everything.

[![CI](https://github.com/Sanoy24/job-outreach-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/Sanoy24/job-outreach-skill/actions/workflows/ci.yml)
![Version](https://img.shields.io/badge/version-1.8.0-blue)
![Agents](https://img.shields.io/badge/agents-Claude%20%7C%20Codex%20%7C%20Gemini%20%7C%20Copilot%20%7C%20Cursor%20%7C%20OpenCode-d97757)
![Agent Skill](https://img.shields.io/badge/Agent%20Skill-compatible-6b5bd2)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[Quick start](#quick-start) · [Workflows](#workflows) · [Install](#installation) · [Scripts](#board-fetch-script) · [Linter](#message-linter) · [How it works](#how-it-works) · [Configuration](#configuration) · [Development](#development)

</div>

---

## Why

Job hunting from a chat window fails in predictable ways:

| Problem | What this skill does instead |
|---|---|
| Drafting a cover letter for a role that requires 7 years when you have 3 | Runs an **eligibility gate** before any writing happens |
| Emailing a role that only accepts applications through its ATS | Finds the **official application route** first |
| A "contact email" that turns out to be a guess from a name pattern | Uses **only verified routes**: warm intros, published emails, confirmed profiles |
| A long generic message pasted into a 200 character LinkedIn note | Drafts for **one channel at a time**, within that channel's limits |
| Every new session starting from zero | Treats a **tracker as memory**: read at the start, logged at the end |

## Quick start

**1. Install**

```bash
git clone https://github.com/Sanoy24/job-outreach-skill.git
python job-outreach-skill/scripts/install.py --agent auto
```

`--agent auto` installs for every supported agent it finds on your machine. Name them instead with `--agent codex --agent cursor`. Claude Code users can also install it as a plugin, and Claude app users can upload a zip. See [Installation](#installation).

**2. Set up your workspace**

From the folder you'll work in, ask your agent:

```text
> set up my job search
```

In Claude Code you can run `/job-outreach:init` instead. It creates `profile.md` and a CSV tracker (or connects one you already have in Sheets, Notion or Airtable), then walks you through the profile one section at a time: exact years of experience, stack, 3 to 6 proof points with real numbers, and your hard filters.

<details>
<summary>Setting up by hand instead</summary>

Copy [`profile.template.md`](skills/job-outreach/templates/profile.template.md) to `profile.md` and fill it in. Copy [`targets.csv`](skills/job-outreach/templates/targets.csv) and [`log.csv`](skills/job-outreach/templates/log.csv), or create the same tables in your own tool. Columns are in [`TRACKER.md`](skills/job-outreach/templates/TRACKER.md).

</details>

**3. Start a session**

```text
> what's due today?
> find backend roles open to remote EMEA
```

## Workflows

The skill has four built-in workflows (in [`workflows/`](skills/job-outreach/workflows)). Any agent runs them when you ask in plain words. Claude Code also gets slash commands for them through the plugin.

| Ask | Claude Code | What it does |
|---|---|---|
| "set up my job search" | `/job-outreach:init [folder]` | Creates `profile.md` and the tracker from the templates without overwriting anything, fills in the profile with you, and protects the files from git. |
| "what's due today?" | `/job-outreach:today` | Follow-ups due, targets ready to send, and next actions from the last session. Read only. |
| "find me roles in …" | `/job-outreach:find [focus]` | Searches job boards for new postings, skips ones already tracked, runs each through the eligibility gate and adds them to the tracker. Up to 10 per run. |
| "review my week" | `/job-outreach:review [period]` | Funnel, reply rates by segment, proof point and channel, gate failures and up to three recommendations. Logs the review. Defaults to the last 7 days. |

## Board fetch script

A standalone, standard-library Python script that pulls open roles from **Ashby**, **Greenhouse** and **Lever** (US and EU) job boards through their public APIs and prints only the postings you aren't tracking yet. The find workflow runs it for you when a `companies.csv` exists. Both scripts print UTF-8 and exit non-zero only when nothing could be fetched.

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
| `--format table\|csv\|json` | Output format (default `table`). |
| `--timeout SECONDS` | Per-board timeout (default 60; large Ashby boards are slow). |

A board that fails prints a warning and the run carries on. The script exits with code 1 only if every board fails.

## HN "Who is hiring" helper

Finds the current month's [Ask HN: Who is hiring?](https://news.ycombinator.com/submitted?id=whoishiring) thread through the public HN Algolia API, runs your saved queries and prints new top-level job posts. Posts matching several queries rank first, and companies already in your tracker are flagged.

```bash
python skills/job-outreach/scripts/hn_hiring.py \
    --profile profile.md --targets targets.csv \
    --exclude "no visa sponsorship" --exclude "us only"
```

Queries live in `profile.md`, under Targets:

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

**Errors** (exit code 1): length limits, em dashes, bullet lists, banned phrases ("I'd love to", short-call asks, "passionate", "literally", "world-class"), a missing or unexpected subject, claiming an application with `--not-applied`, and claiming more years than `--profile` states. **Warnings**: template phrases, spaced dashes, more than one question, sentences over 30 words, asks in connection notes, and bump-only follow-ups.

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

- **No invented facts.** Years, titles and numbers come only from `profile.md`. Anything missing is asked, never assumed.
- **No guessed emails.** Only addresses seen published on a real page.
- **No scraping.** Public job board APIs and pages a person could open.
- **Human in the loop.** The skill drafts. You review and send every message yourself.
- **No spam.** One target at a time, one message per person, at most one follow-up.

## Installation

The skill is a standard [Agent Skills](https://agentskills.io) folder (`SKILL.md` plus templates, workflows and scripts). The agents below all read the same folder; they only differ in where they look for it.

| Agent | `--agent` | User folder | Project folder |
|---|---|---|---|
| Claude Code | `claude` | `~/.claude/skills/` | `.claude/skills/` |
| OpenAI Codex | `codex` | `~/.agents/skills/` | `.agents/skills/` |
| Gemini CLI | `gemini` | `~/.gemini/skills/` | `.gemini/skills/` |
| GitHub Copilot (VS Code, CLI) | `copilot` | `~/.copilot/skills/` | `.github/skills/` |
| Cursor | `cursor` | `~/.cursor/skills/` | `.cursor/skills/` |
| OpenCode | `opencode` | `~/.config/opencode/skills/` | `.opencode/skills/` |

`~/.agents/skills/` (`--agent agents`) is also read by Gemini CLI, Cursor and OpenCode, so one copy there covers several agents.

<details>
<summary><b>Installer script (any agent)</b></summary>

```bash
python scripts/install.py --list                         # supported and detected agents
python scripts/install.py --agent auto                   # every agent found on this machine
python scripts/install.py --agent codex --agent cursor   # specific agents, user-wide
python scripts/install.py --agent all --project ~/code/my-repo   # into a repository
python scripts/install.py --agent auto                   # run again after git pull to update
python scripts/install.py --agent cursor --uninstall
```

It copies `skills/job-outreach/` and marks the copy as its own. It only replaces or removes copies it made. If you already have your own `job-outreach` skill in one of these folders, it stops. Use `--force` to back that copy up and replace it. Add `--dry-run` to see what would happen.

</details>

<details>
<summary><b>Claude Code plugin (adds slash commands)</b></summary>

```text
/plugin marketplace add Sanoy24/job-outreach-skill
/plugin install job-outreach@job-outreach
```

</details>

<details>
<summary><b>Claude app (claude.ai or desktop)</b></summary>

1. Download `job-outreach-<version>.zip` from the [latest release](https://github.com/Sanoy24/job-outreach-skill/releases/latest).
2. Open **Settings > Capabilities > Skills**, choose **Upload skill** and select the zip.

The Claude app has no local working folder, so it cannot find a `profile.md` next to you. For day-to-day use, build a personal copy with your profile inside and upload that instead:

```bash
python scripts/build.py --profile ~/job-search/profile.md
# optional: --tracker "Google Sheet https://... (tabs Targets and Log), via the Google Drive connector"
```

This writes `dist/job-outreach-personal-<version>.zip`, a plugin with your profile bundled and the skill pointed at your tracker (taken from the profile's Tracker section unless you pass `--tracker`). Upload it where you upload plugins in the Claude app. To update, rebuild after `git pull` or after changing your profile, and upload again. The zip contains your personal data: keep it to your own account.

</details>

<details>
<summary><b>Manual</b></summary>

Copy [`skills/job-outreach/`](skills/job-outreach) into the folder for your agent from the table above, for example `~/.agents/skills/job-outreach/`. The release zip contains the same folder.

</details>

Notes:

- Start a new session after installing; most agents load skills at startup.
- Gemini CLI asks before it activates a skill. On older versions, skills must be enabled in settings first.
- The scripts need Python 3.10+ on the machine where the agent runs commands. The rest of the skill works without them.

## Configuration

| File | Purpose | Lives in |
|---|---|---|
| `profile.md` | The only facts allowed in messages, plus your hard filters | Your working folder |
| `companies.csv` | Job boards to watch, for the board fetch script | Your working folder |
| Targets table | One row per company and role | Your tracker |
| Log table | One row per session, used to pick up where you left off | Your tracker |

> [!IMPORTANT]
> Keep `profile.md` and your tracker **outside** the skill folder. They contain personal data and are ignored by git in this repo.


## Project structure

```text
.
├── .claude-plugin/
│   ├── plugin.json           # plugin manifest
│   └── marketplace.json      # enables /plugin marketplace add
├── commands/                 # Claude Code wrappers: /job-outreach:init, :today, :find, :review
├── skills/job-outreach/      # the Agent Skill (what gets installed)
│   ├── SKILL.md              # the pipeline
│   ├── workflows/            # init, today, find, review
│   ├── templates/            # profile, tracker docs, CSV tables
│   ├── scripts/fetch_boards.py  # Ashby, Greenhouse and Lever fetcher
│   ├── scripts/hn_hiring.py     # HN "Who is hiring" helper
│   ├── scripts/lint_message.py  # checks drafts against the writing rules
│   └── examples/             # example output cards
├── scripts/
│   ├── install.py            # installs the skill for any supported agent
│   ├── validate.py           # package checks (run in CI)
│   └── build.py              # builds the uploadable zip
├── tests/                    # unit tests (no network)
└── .github/workflows/        # CI on push, release on tag
```

## Development

Requires Python 3.10+. Standard library only.

```bash
python scripts/validate.py              # frontmatter, workflows, commands, file references, templates, versions
python -m unittest discover -s tests    # unit tests: scripts and installer, no network
python scripts/build.py                 # writes dist/job-outreach-<version>.zip
python scripts/build.py --profile profile.md   # personal plugin zip for the Claude app
```

**Releasing**

1. Bump `version` in `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` and the README badge.
2. Add the release to [`CHANGELOG.md`](CHANGELOG.md).
3. Tag and push: `git tag v<version> && git push origin v<version>`.

The release workflow validates the package, checks the tag matches the version, builds the zip and publishes a GitHub release.

## License

[MIT](LICENSE) © 2026 Sanoy24
