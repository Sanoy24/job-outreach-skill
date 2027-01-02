# The Job outreach tracker

The tracker is the skill's memory and the only place your personal data lives. Each session starts by reading it and ends by updating the actions and writing a log row. The skill finds it by name, so you never paste a link.

Pick one of two forms:

- **Local folder** (coding agents such as Claude Code, Codex, Cursor): a folder named `job-outreach-tracker`, in the folder you set it up in. A one-line note in your home folder (`~/.job-outreach-tracker`) holds its path, so sessions opened in any other folder find it too. If you move the folder yourself, update that path or ask the agent to. It holds `profile.md`, `targets.csv`, `log.csv`, `actions.csv` and optionally `hiring_facts.csv` and `companies.csv`, copied from this folder's templates. The board fetch script adds `board-history/`, one CSV per search day, which the ghost-job radar reads.
- **Online** (the Claude app, or if you prefer a spreadsheet): a spreadsheet or database named exactly **Job outreach tracker** in Google Sheets, Claude Sheets, Notion or Airtable, with one tab per table below. The agent needs a connector that can read and write it.

Keep a local tracker out of git repositories. It holds personal data.

## Profile

Your facts, filters and preferences. Messages may only use facts written here.

- Local: `profile.md`, copied from `profile.template.md`.
- Online: a tab with two columns, **Field** and **Value**, one row per field of `profile.template.md`. Repeat a field for multiple values, for example one "Proof point" row per proof point and one "Experience" row per job.

## Targets

One row per company and role.

| Column | What goes in it |
|---|---|
| Company | Company name |
| Role | Exact role title from the posting |
| Contact | Person and channel, or "Form only". Starts with "Founder email:" once one was sent (`workflows/founder-email.md`) |
| Lead proof | Which proof point from your profile to lead with |
| Status | To research, Ready, Sent, Followed up, Replied, Interview, Closed |
| Eligibility | Location, years, pay, time zone, and pass or fail |
| Segment | Which of your segments it belongs to |
| Hook | Why them, why you, in one or two lines |
| Link | Application URL |
| Posted | Date the company posted the role, if known. Not the date a job feed listed it |
| Sent | Date you applied or sent the message |
| Follow-up | Date to follow up (Sent + 5 days by default) |
| Reply / notes | Form questions, what happened, why it was closed |
| Ghost check | Optional. The ghost-job radar's verdict and reason, for example "! reposted once under a new ID" |
| Close reason | For a Closed row: experience, role-filled, timing, location, no-reply, user-declined or other. The brief suggests another look only for the first three. Empty or missing means unknown, and is never suggested. After experience, only a job that states years you have (in the Profile) comes back |
| Close date | For a Closed row: the day it was closed, YYYY-MM-DD |

Tip: make Status a dropdown so you can filter by Ready and Sent.

## Log

One row per session.

| Column | What goes in it |
|---|---|
| Date | Session date |
| What happened | Sent, drafted, found. A weekly review also keeps the answer to "What did you finish this week?" here, after `Finished:`, in your own words |
| Lessons / decisions | Rules learned, targets closed and why, choices you made |

Older trackers also have a **Next** column. Keep it and its text. Without an Actions table, the last row's "Next" is where the next session picks up; once that table exists, leave "Next" empty.

## Actions

One row per to-do. The open rows are where the next session picks up.

| Column | What goes in it |
|---|---|
| What | The action, in a few words |
| Target | Company (add the role if it has more than one), or empty |
| Due | Date as YYYY-MM-DD, or empty |
| Waiting for | Who or what blocks it, such as "their reply" or "your CV review", or empty |
| Done | Empty while open; the date when done or dropped |

- Local: `actions.csv`. Online: a tab named **Actions**.

## Hiring facts

What a company has really said about hiring in a country, or a public result showing that someone living there works for it (the Source says which): one row per answer. Add a new row when the answer changes and keep the old one.

| Column | What goes in it |
|---|---|
| Company | Company name, as in Targets |
| Country | The country the answer is about |
| Hires | yes or no |
| Pays how | How they pay people there, such as contractor invoice or employer of record, or empty |
| Source | Where the answer came from, such as "email reply from their recruiter" or a careers page link |
| Date | Date of the answer as YYYY-MM-DD |

A row needs a company, country, yes or no, source and date. Without them it is not used. A fact whose Source is just a public link can be shared with other users (`tracker.py --export-facts`).

- Local: `hiring_facts.csv`. Online: a tab named **Hiring facts**.

## Master CV (optional)

Every true bullet of your career, from `cv.template.md`. Tailored CVs only ever pick from it, so keep it complete and honest.

- Local: `cv.md` in the tracker folder. Tailored versions go in `applications/<company>-<role>/` inside the tracker folder, with the judge's files in its `review/` subfolder.
- Online: a document named exactly **Job outreach CV**.

## Saved answers (optional)

Facts you gave for application forms that are not on your CV, such as a salary figure or when you started coding, so you are never asked twice.

Save each as a short note, not a finished sentence, so there is nothing to paste: date, fact in fragments, any limit on its use ("only if asked", "not for roles at X"). Numbers as digits. Keep your own words only as a marked quote, there for your meaning and tone, not to paste again. A made-up example:

```
- 2026-03-14 | wallet app; 3 processes wrote 1 balance; locks | only if asked
  quote (meaning and tone, not to paste): "the locks were the fun part"
```

An older file with finished sentences works as it is: they are read as facts. It is never rewritten without your yes. The agent may offer once to turn it into notes; a no is final.

- Local: `answers.md` in the tracker folder.
- Online: extra rows in the Profile tab, one note per row, same parts.

## Voice (optional)

How you write, so drafts sound like you: your own short texts, messages you typed to the agent and agreed to keep, or links to writing you like. It is private, never quoted in a message and never a source of facts. Layout: `voice.template.md`.

- Local: `voice.md` in the tracker folder.
- Online: a document named exactly **Job outreach voice**.

## Companies (optional)

Job boards to watch, for the board fetch script.

| Column | What goes in it |
|---|---|
| company | Company name |
| board | Careers URL (Ashby, Greenhouse or Lever) or `ats:slug` |
| domain | Optional: the company's own website domain, e.g. `acme.example`. Used to find its GitHub organization |
