# Contributing

Thanks for helping. Bug reports, rule improvements from real job searches, and new agent support are all welcome.

## Ground rules

- **Never invent facts.** Every change must keep the skill's core promise: messages, CVs and cover letters use only what is in the user's profile and master CV.
- **No personal data.** Use made-up candidates and companies in examples, tests and issues. Never commit a real profile, tracker or CV.
- **Standard library only** for anything in `skills/job-outreach/scripts/`. The skill must run anywhere Python 3.10+ does, including the Claude app's sandbox.
- **Portable skill.** Nothing Claude Code specific inside `skills/job-outreach/` (the validator checks this). Claude Code wrappers live in `commands/`.

## Setup

```bash
git clone https://github.com/Sanoy24/job-outreach-skill.git
cd job-outreach-skill
python scripts/validate.py
python -m unittest discover -s tests
```

To try your changes in an agent, install from your checkout, for example `npx skills add ./ -a claude-code`.

## Project structure

```text
.
├── .claude-plugin/
│   ├── plugin.json           # plugin manifest
│   └── marketplace.json      # enables /plugin marketplace add
├── commands/                 # Claude Code wrappers: /job-outreach:init, :today, :find, :people, :apply, :judge, :submit, :browser, :interview, :profiles, :review
├── skills/job-outreach/      # the Agent Skill (what gets installed)
│   ├── SKILL.md              # the pipeline
│   ├── workflows/            # init, today, find, people, apply, judge, submit, browser, interview, profiles, review
│   ├── templates/            # profile, tracker docs, CSV tables
│   ├── data/                 # shared hiring facts, proposed by pull request
│   ├── scripts/fetch_boards.py  # Ashby, Greenhouse and Lever fetcher
│   ├── scripts/eligibility.py   # location, visa and time-zone check with quoted evidence
│   ├── scripts/ghost_radar.py   # stale, reposted and talent-pool postings, from board history
│   ├── scripts/shortlist.py     # the few targets worth working on this week
│   ├── scripts/reply_rates.py   # replies by segment, proof point and channel
│   ├── scripts/hn_hiring.py     # HN "Who is hiring" helper
│   ├── scripts/job_feeds.py     # new jobs from public job feeds, best fit first
│   ├── scripts/posted_date.py   # when the company itself posted a job
│   ├── scripts/lint_message.py  # checks drafts and cover letters against the writing rules
│   ├── scripts/form_fields.py   # what an application form asks for, cover letter included
│   ├── scripts/cv_check.py      # ATS parsing, keyword coverage and filler checks for CVs
│   ├── scripts/cv_review.py     # checks a cold reviewer's verdicts on a CV against the CV and the master CV
│   ├── scripts/profile_check.py # public profiles against the master CV and the targets
│   ├── agents/                  # the cold CV reviewer's instructions, also registered as a plugin agent
│   ├── scripts/check_receipts.py # opens every link on a receipts page and looks for its numbers
│   ├── scripts/render.py        # Markdown CV or cover letter to a text PDF or .docx
│   │                            # the other files in scripts/ are shared modules, not commands
│   └── examples/             # example output cards
├── scripts/
│   ├── validate.py           # package checks (run in CI)
│   └── build.py              # builds the uploadable zip
├── docs/                     # guides linked from the README, demo and logo
├── tests/                    # unit tests (no network)
└── .github/                  # CI and release workflows, issue and PR templates, Dependabot
```

## Making a change

1. Open an issue first for anything bigger than a small fix, so we can agree on the approach.
2. Create a branch, make the change, and add or update tests. Script changes need tests; rule changes in `SKILL.md` or `workflows/` should come with an example of the behaviour they fix.
3. Run `python scripts/validate.py` and `python -m unittest discover -s tests`. CI runs both on Linux and Windows.
4. Add a line under `## [Unreleased]` in `CHANGELOG.md`.
5. Open a pull request and fill in the template.

## Proposing shared hiring facts

`skills/job-outreach/data/shared_hiring_facts.csv` lists whether a company hires in a country, for every user of the skill. Users see each row as "shared by others, not verified by you". To propose rows:

1. Run `python skills/job-outreach/scripts/tracker.py --tracker <your tracker> --export-facts proposed.csv`. It reads your `hiring_facts.csv`, keeps the rows it can share, says what it dropped and why, and sends nothing.
2. Read every row yourself. The script cannot spot a person's name.
3. Fork the repo, add the rows under the header of the shared list, and open a pull request. Commit only those rows, never your tracker.

Rules for each row:

- **Proof URL required.** `Source` and `Proof` are the public link that shows the answer, readable without your account.
- **Public sources only,** such as a careers page or a posting. Nothing from an email, a message, a call or a private group.
- **Nothing about people:** no names, no profile links, no email addresses or handles. Facts about companies only.
- **One fact per row:** one company, one country, `yes` or `no`.
- **Date** as `YYYY-MM-DD`: the day you read the page.

## Writing style

Docs and messages follow the skill's own rules: plain words, short sentences, no em dashes, no filler. The message linter (`skills/job-outreach/scripts/lint_message.py`) is a good check for prose too.

## Releases

For maintainers:

1. Bump `version` in `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` and the README badge.
2. Move the entries under `## [Unreleased]` in `CHANGELOG.md` to the new version.
3. Tag and push: `git tag v<version> && git push origin v<version>`.

The release workflow validates the package, checks that the tag matches the version, builds the zip (`python scripts/build.py`) and publishes the GitHub release.
