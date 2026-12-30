# How it works

[← Back to the README](../README.md)

## The pipeline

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
| **0. Resume** | Reads the tracker's latest log rows, open actions, follow-ups due and targets marked Ready |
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

More examples in [`example-card.md`](../skills/job-outreach/examples/example-card.md).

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

## Filling in the form

Say "submit the Ferncroft application". The agent opens the form in a clean browser, uploads your CV, fills in the prepared answers, then reads the form back to you:

> **Ferncroft - Platform Engineer: filled in, not submitted**
>
> | Field | What's in it |
> |---|---|
> | CV | Sam-Rivera-CV-Ferncroft.pdf |
> | Salary | EUR 60,000 a year |
> | Why Ferncroft? | "Your post says..." (58 words, as prepared) |
>
> **Yours to fill in:** the privacy consent box (required).
>
> Submit this application to Ferncroft?

It presses the button only after your yes, and each application needs its own. You handle logins, captchas, consent boxes and legal or personal questions. LinkedIn forms are always yours, since [LinkedIn doesn't allow automated activity](https://www.linkedin.com/help/linkedin/answer/a1341387).

Some sites check that the visitor is real, and that check can fail in a browser built into the agent's app. The agent then moves once to a separate clean window, where you answer the check and press submit yourself. It never tries to get around the check. If the site refuses that window too, you get the answers to paste into your own browser.

This needs a browser your agent can control. By default it is a clean one: [Playwright](https://github.com/microsoft/playwright-mcp) started with `--isolated`, a separate window with none of your accounts, whose cookies and logins are gone when it closes. Your everyday browser is used only if you ask. If you have no browser to use, it asks whether you want to connect one. If you'd rather not, you get every answer ready to paste.

A clean browser does not protect everything. It still runs on your computer and your internet connection, so sites see your IP address. The agent sees what you type or log into in that window. Files it attaches are your real files. Pages run their own scripts and can try to steer the agent. It is not a sandbox.

## Your data: the tracker

Everything personal lives in the **Job outreach tracker**. Nothing personal goes in the skill, so updating the skill never touches your data.

| Table | Purpose | Local (`job-outreach-tracker/`) | Online ("Job outreach tracker") |
|---|---|---|---|
| Profile | The only facts allowed in messages, plus your filters and preferences | `profile.md` | Profile tab (Field, Value) |
| Targets | One row per company and role | `targets.csv` | Targets tab |
| Log | One row per session: what happened and what was decided | `log.csv` | Log tab |
| Actions | To-dos with a target, due date and what they wait for; the next session picks up here | `actions.csv` | Actions tab |
| Hiring facts | What companies have said about hiring in your country, with source and date | `hiring_facts.csv` | Hiring facts tab |
| Companies | Job boards to watch (optional) | `companies.csv` | Companies tab |
| Master CV | Every true bullet; tailored CVs pick from it | `cv.md` | a document named "Job outreach CV" |
| Voice | How you write, for tone only, never facts (optional) | `voice.md` | a document named "Job outreach voice" |

The skill looks for `./job-outreach-tracker/`, then the path in the note `~/.job-outreach-tracker` (written at setup), then `~/job-outreach-tracker/`, then an online tracker with that name. Columns are in [`TRACKER.md`](../skills/job-outreach/templates/TRACKER.md).

> [!IMPORTANT]
> Keep a local tracker out of git repositories. It holds personal data. `job-outreach-tracker/` is ignored in this repo.
