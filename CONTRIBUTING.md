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

## Making a change

1. Open an issue first for anything bigger than a small fix, so we can agree on the approach.
2. Create a branch, make the change, and add or update tests. Script changes need tests; rule changes in `SKILL.md` or `workflows/` should come with an example of the behaviour they fix.
3. Run `python scripts/validate.py` and `python -m unittest discover -s tests`. CI runs both on Linux, Windows and macOS.
4. Add a line under `## [Unreleased]` in `CHANGELOG.md`.
5. Open a pull request and fill in the template.

## Writing style

Docs and messages follow the skill's own rules: plain words, short sentences, no em dashes, no filler. The message linter (`skills/job-outreach/scripts/lint_message.py`) is a good check for prose too.

## Releases

Maintainers bump the version in `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` and the README badge, move the changelog entries under the new version, and push a `v<version>` tag. The release workflow builds the zip and publishes the GitHub release.
