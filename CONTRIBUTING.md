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
├── docs/                     # guides linked from the README, demo and logo
├── tests/                    # unit tests (no network)
└── .github/                  # CI and release workflows, issue and PR templates, Dependabot
```

## Making a change

What comes next is in [docs/plan.md](docs/plan.md), cut into small tasks.

1. Open an issue first for anything bigger than a small fix, so we can agree on the approach.
2. Create a branch, make the change, and add or update tests. Script changes need tests; rule changes in `SKILL.md` or `workflows/` should come with an example of the behaviour they fix.
3. Run `python scripts/validate.py` and `python -m unittest discover -s tests`. CI runs both on Linux and Windows.
4. Add a line under `## [Unreleased]` in `CHANGELOG.md`.
5. Open a pull request and fill in the template.

## Writing style

Docs and messages follow the skill's own rules: plain words, short sentences, no em dashes, no filler. The message linter (`skills/job-outreach/scripts/lint_message.py`) is a good check for prose too.

## Releases

For maintainers:

1. Bump `version` in `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` and the README badge.
2. Move the entries under `## [Unreleased]` in `CHANGELOG.md` to the new version.
3. Tag and push: `git tag v<version> && git push origin v<version>`.

The release workflow validates the package, checks that the tag matches the version, builds the zip (`python scripts/build.py`) and publishes the GitHub release.
