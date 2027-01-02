<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/wordmark-dark.svg">
  <img src="docs/assets/wordmark-light.svg" alt="job-outreach" width="440">
</picture>

### Find the jobs you can actually get.

An Agent Skill that finds the jobs that are real, open to you, and have someone to write to.<br>
Then it helps you reach the right person, with a CV that's true to you.

[![CI](https://github.com/Sanoy24/job-outreach-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/Sanoy24/job-outreach-skill/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-3.11.0-D92C35)](https://github.com/Sanoy24/job-outreach-skill/releases/latest)
[![Python](https://img.shields.io/badge/python-3.10%2B-1D1B38)](docs/scripts.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-FFC145)](LICENSE)

[Quick start](#quick-start) · [What you can ask](#what-you-can-ask) · [Install](#installation) · [Docs](#documentation) · [FAQ](#faq)

Works with **Claude Code**, **OpenAI Codex**, **Gemini CLI**, **GitHub Copilot**, **Cursor**, **OpenCode** and the **Claude app**.

<br>

In the demo it skips a ghost job and a US-only one, tailors a CV without inventing a missing skill, and fixes a message before it is sent.

<img src="docs/demo.gif" alt="Demo: Claude Code picks which of six jobs are worth applying to and skips a ghost job and a US-only one, then tailors a CV without inventing a missing skill, and fixes a message before it is sent" width="800">

</div>

## Why

Most job search tools help you apply to more jobs. But plenty of postings were never going to work: they only hire in one country, they were filled months ago, or your application lands where nobody reads it. Sending more doesn't fix that.

This skill asks four questions before you spend an evening on an application:

| Question | How it answers |
|---|---|
| **Can I actually get this job?** | Reads the full posting for location, visa and time-zone limits, and quotes the sentence that decides it. [More](docs/scripts.md#eligibility-check-can-you-actually-get-this-job) |
| **Is it real?** | Flags postings that are stale, reposted under a new ID or just a talent pool. [More](docs/scripts.md#ghost-job-radar-is-this-job-real) |
| **Who do I write to?** | Finds the team lead, a teammate or the recruiter, with their LinkedIn links. Never a guessed email. [More](docs/how-it-works.md#who-to-contact) |
| **Will they believe me?** | Builds the CV and message only from facts you gave it, and checks each number against them. [More](docs/cv-and-cover-letters.md) |

What's left is a short list for the week, with the next step for each:

```text
1. Ferncroft: Platform Engineer
   ✓ Remote EMEA, pass   ✓ posted 7 days ago   ✓ Ada Okafor, CTO
   Next: apply, then send

left out, not open to you: Quayside AI (US only)
left out, likely ghost: Northwind Labs (open 3.6 years: evergreen)
```

## Quick start

**1. Install**

Your CVs stay in a folder on your computer, or in your own spreadsheet if you choose one. This project has no server and collects nothing. (Your AI agent reads the files, so its provider's privacy terms apply.)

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

## What you can ask

Say it in plain words in any agent. The Claude Code plugin adds slash commands for the same things.

| Ask | What you get | Slash command |
|---|---|---|
| "set up my job search" | Your profile, master CV and tracker, built from your CVs | `/job-outreach:init` |
| "what's due today?" | Follow-ups due and the few jobs worth working on this week | `/job-outreach:today` |
| "send me this every morning at 8" | The brief run daily on your computer, with new jobs from your watched boards | `/job-outreach:morning` |
| "find me roles in …" | New postings, checked and added to your tracker | `/job-outreach:find` |
| "which foreign companies hire people from my country?" | A short list with the public result behind each one, as evidence, not a guarantee | `/job-outreach:people` |
| "who should I contact at Ferncroft?" | Up to three people, who to write to first, and a note to send | `/job-outreach:people` |
| "what do I reply to this recruiter?" | Who they are, what they want, what is missing, warning signs and a reply draft; your tracker changes only after your yes | `/job-outreach:recruiter` |
| "fix something first for Ferncroft" | A small open issue in their public code, their contribution rules checked first (it stops if they don't want such a change), and help while you make it; you open the pull request | `/job-outreach:fix-first` |
| "pitch Ferncroft, they have nothing posted for me" | One need from their public work with its source and date, the person to write to and a short message; your tracker changes only after your yes, and you send it | `/job-outreach:pitch` |
| "find startup founders to email" | Up to three small startups with a fresh role open to you. For the one you pick: one true finding in their product with its sources, a published address and a short message, after you apply; you confirm the claims and send it | `/job-outreach:founder-email` |
| "apply to Ferncroft" | A CV for that job, finished form answers, and a cover letter if the form takes one | `/job-outreach:apply` |
| "judge my CV for Ferncroft" | What the CV proves to someone reading it cold, with quotes, the fixes your master CV backs, and the real gaps (part of applying, too) | `/job-outreach:judge` |
| "submit the Ferncroft application" | The form filled in in a separate, empty browser, shown to you, and submitted only after your yes | `/job-outreach:submit` |
| "connect a browser" | Help connecting one your agent can use, or answers to paste if you'd rather not | `/job-outreach:browser` |
| "help me prepare for the interview" | A 5-minute brief and a practice round | `/job-outreach:interview` |
| "help recruiters find me" | What differs between your LinkedIn, GitHub, portfolio and CV, text to paste, and where to be listed | `/job-outreach:profiles` |
| "review my week" | Reply rates, what's working and what to change | `/job-outreach:review` |

## Installation

| Where | Install | Update |
|---|---|---|
| Coding agents (Claude Code, Codex, Cursor, Gemini CLI, Copilot, OpenCode, …) | `npx skills add Sanoy24/job-outreach-skill` | `npx skills update` (add `-g` for a user-wide install) |
| Claude Code, with `/job-outreach:*` slash commands | `/plugin marketplace add Sanoy24/job-outreach-skill` then `/plugin install job-outreach@job-outreach` | `/plugin marketplace update job-outreach` |
| Claude app (claude.ai, desktop) | Download `job-outreach-<version>.zip` from [Releases](https://github.com/Sanoy24/job-outreach-skill/releases/latest), then **Settings > Capabilities > Skills > Upload skill** | Upload the new zip |

[`npx skills`](https://github.com/vercel-labs/skills) installs into the current project by default. Add `-g` to install for your user, or `-a claude-code` (repeatable) to pick agents without the prompt. Start a new session after installing, since most agents load skills at startup.

In the Claude app, use an online tracker and connect the tool it lives in (for example Google Drive or Claude Sheets), so the skill can find it.

The scripts need Python 3.10+ where the agent runs commands. The rest of the skill works without them.

## What it won't do

- **No server.** Your CVs, profile and tracker stay with you; this project collects nothing.
- **No invented facts.** Years, titles and numbers come only from your Profile. Anything missing is asked, never assumed.
- **No guessed emails.** Only addresses seen published on a real page.
- **No scraping.** Public job board APIs and pages a person could open.
- **Human in the loop.** No application is submitted without your yes for that one, and you send every message yourself.
- **No spam.** One target at a time, one message per person, at most one follow-up.

## Documentation

| Guide | What's in it |
|---|---|
| [How it works](docs/how-it-works.md) | The pipeline, finding the right person, and where your data lives |
| [CVs, cover letters and receipts](docs/cv-and-cover-letters.md) | What gets checked, and the research behind the format |
| [Script reference](docs/scripts.md) | Every script, its options and example output |
| [How application screening works](docs/how-screening-works.md) | What Ashby, Greenhouse and HireVue say they check, and what the skill does about it |
| [Examples](skills/job-outreach/examples) | A target card, a CV and a cover letter |
| [Changelog](CHANGELOG.md) | What changed in each version |

## FAQ

<details>
<summary><b>Does it apply for me?</b></summary>
<br>

It can fill in the form, if your agent has a browser it can control. By default that is a clean one with none of your accounts, not your everyday browser ([what that does not protect](docs/how-it-works.md#filling-in-the-form)). Then it shows you what it entered and submits only after you say yes to that application. Consent boxes, legal and personal questions, logins and captchas stay with you.

No browser? It helps you connect one, or gives you every answer ready to paste. It never fills in LinkedIn forms, because LinkedIn doesn't allow automation, and you always send messages to people yourself.

</details>

<details>
<summary><b>Where does my data go?</b></summary>
<br>

Your CVs, profile and tracker stay in a folder on your computer, or in your own spreadsheet if you choose one. This project has no server and collects nothing. The AI agent you use does read those files, so its provider's privacy terms apply.

</details>

<details>
<summary><b>Which job boards does it search?</b></summary>
<br>

Scripts read Ashby, Greenhouse and Lever boards and the monthly "Who is hiring?" thread on Hacker News. For everything else, your agent searches the web, or you paste a link to any posting.

</details>

<details>
<summary><b>Does it cost anything?</b></summary>
<br>

The skill is free and open source. You need an AI agent that supports skills, and that may have its own cost.

</details>

<details>
<summary><b>Why a daruma?</b></summary>
<br>

A daruma is a Japanese good-luck doll. You paint one eye when you set a goal and the other when you reach it. Knock it over and it stands back up, which is most of what a job search is. Ours has one eye painted. The ✓ is for the day you get the job.

</details>

## Contributing

Bug reports, rule improvements from real job searches and new agent support are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and ground rules, and the [code of conduct](CODE_OF_CONDUCT.md). Please report security problems privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE) © 2026 Sanoy24 · The wordmark is set in [M PLUS Rounded 1c](https://fonts.google.com/specimen/M+PLUS+Rounded+1c) (SIL Open Font License).
