# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.2.0] - 2026-12-21

### Added
- `/job-outreach:init` command: creates `profile.md` and the tracker from the templates without overwriting existing files, fills in the profile section by section, and warns if the files are not git-ignored.

### Changed
- README quick start uses `/job-outreach:init`. `/job-outreach:today` and the skill's Setup section point to it when files are missing.

## [1.1.0] - 2026-12-21

### Added
- Slash commands for Claude Code: `/job-outreach:today` (status and due follow-ups), `/job-outreach:find` (search and run the eligibility gate) and `/job-outreach:review` (weekly reply rates and recommendations).
- Validator checks for command files.

## [1.0.0] - 2026-12-21

### Added
- Claude Code plugin and marketplace manifests, so the skill installs with `/plugin`.
- Uploadable skill zip for the Claude app, built by `scripts/build.py` and attached to each GitHub release.
- `scripts/validate.py` and CI that check the frontmatter, file references, template headers and versions.
- Follow-up rules: one follow-up per target, then Closed after 7 days with no reply.
- Duplicate check against the Targets table before researching or adding a target.
- Short card format for targets that fail the eligibility gate.

### Changed
- Skill files moved to `skills/job-outreach/`.
- `profile.md` and the tracker live outside the skill folder, so personal data is never packaged.
- "Today" uses the time zone from the profile.
- Connection note limit set to 200 characters (free LinkedIn accounts).
- "Sheet" renamed to "table" so the skill reads the same for Sheets, Notion, Airtable or CSV.
