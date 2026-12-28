# Plan

[← Back to the README](../README.md)

What gets built next, cut into small tasks. The goal: **find the remote jobs that will actually hire you, wherever you live.**

**Next task: 1.2** · Done: 1 of 38

## How to work on it

One task per session. A short session costs fewer tokens, and nothing is lost between them, because this file remembers where things stand.

**To start**, open a new session in this repo and say `continue`. That means: do the next unticked task, from top to bottom. (If your agent does not know this file yet, say "continue docs/plan.md".)

**In the session:**

1. If the last session left a task half done (uncommitted changes, or a note under the task), finish that one first. Otherwise take the first unticked task.
2. Read this section and that task. Open the files that task lists, not the whole project.
3. Build only that task. Anything else worth doing goes under [Found along the way](#found-along-the-way).
4. Check it against "Done when". Then run `python scripts/validate.py`, `python -m unittest discover -s tests` and `python -m ruff check .`.
5. Tick the task here and update the "Next task" line. If the next session needs to know something, add one line under the task.
6. Add a line under `[Unreleased]` in the changelog when users will notice the change. Commit it all together, say in a line or two what was done and what comes next, then stop.

If a task turns out too big for one session, split it here first (1.4a, 1.4b) and do the first part.

**Every task keeps these rules:** no invented facts, standard library only in the skill's scripts, no personal data in this repo, nothing sent or submitted without the user's yes. Tests use made-up people and companies.

Paths below are inside `skills/job-outreach/` unless they start with `docs/`.

## Progress

| Step | What you get | Tasks | Status |
|---|---|---|---|
| 1 | [A daily brief with jobs open to you](#1-daily-brief) | 9 | In progress |
| 2 | [A "hiring me is easy" note](#2-hiring-me-is-easy) | 4 | |
| 3 | [Companies that really hire where you live](#3-who-really-hires-here) | 7 | |
| 4 | [Forms filled in for you, submitted with your yes](#4-form-filling) | 5 | |
| 5 | [Record once, use many times](#5-record-once) | 3 | |
| 6 | [Is that job still alive?](#6-still-alive) | 2 | |
| 7 | [Is this recruiter real?](#7-recruiter-check) | 4 | |
| 8 | [Fix something before you apply](#8-fix-something-first) | 4 | |

Each step is useful alone and ends with a release. The order can change.

## 1. Daily brief

Every morning: new jobs open to you, follow-ups with the message ready, and whatever is stuck. Some days it says there is nothing to do.

- [x] **1.1 Get a big list of job boards.** A script downloads an open list of company boards and keeps the ones we can read (Ashby, Greenhouse, Lever).
  - Source: the [career-ops employer registry](https://github.com/career-ops-hq/career-ops/tree/main/employers), CC BY 4.0. Credit it in the script's output and the docs.
  - Read: `scripts/boards.py`, `scripts/web.py`
  - Done when: one command saves the list with no duplicates, and a second run reuses the saved copy.
  - Note: `scripts/registry.py` saves 13,290 boards (`company,board,careers_url,added`, readable by `read_companies`) in about a minute, 8 downloads at a time. Greenhouse EU boards are read by the US API, so they stay `greenhouse`.
- [ ] **1.2 Fetch hundreds of boards safely.** Fetch several at a time, with a limit per job site, and carry on when one fails.
  - Read: `scripts/fetch_boards.py`, `scripts/web.py`
  - Done when: 300 boards finish in a few minutes, failures are counted in one line, and the time is written here.
- [ ] **1.3 Sweep the big list.** Go through it in parts that can stop and resume, and keep the companies with at least one job open to the user.
  - Read: `scripts/fetch_boards.py`, `scripts/eligibility.py`, 1.1 and 1.2
  - Done when: a stopped sweep continues where it left off, and each kept company shows the job and the sentence that qualified it.
- [ ] **1.4 Add the good ones to the watch list.** Show what the sweep found and add the companies the user agrees to.
  - Read: `workflows/find.md`, `templates/TRACKER.md`
  - Done when: approved companies are in the Companies table once each, and nothing is added without a yes.
- [ ] **1.5 Give to-dos their own table.** An Actions table (what, which target, due date, waiting for) replaces the long "Next" text that is copied from log row to log row.
  - Read: `templates/TRACKER.md`, `scripts/tracker.py`, Step 0 and "End of session" in `SKILL.md`
  - Done when: a new tracker has the table, an older one still works, and its last "Next" text can be moved over once the user agrees.
- [ ] **1.6 Build the brief.** A script puts together new jobs, follow-ups due and stuck items, with a rough time for each.
  - Read: `scripts/shortlist.py`, `scripts/tracker.py`, `scripts/ui.py`, 1.5
  - Done when: it fits on one screen, has `--format json`, and says so plainly when there is nothing to do.
- [ ] **1.7 Use it in "what's due today?"** The agent shows the brief and has the follow-up messages written and checked.
  - Read: `workflows/today.md`, "Follow-ups" in `SKILL.md`
  - Done when: the user only has to read, change and send.
- [ ] **1.8 Run it every morning.** One sentence sets it up ("send me this every morning at 8"), using the agent's own scheduler, or the computer's when it has none.
  - Read: 1.6, and the scheduler's current documentation
  - Done when: it runs by itself on Windows and on one other system, and "stop the morning brief" removes it.
- [ ] **1.9 Use it for three days, then release.** Run it on a real search, fix what gets in the way, write the docs.
  - Done when: three morning briefs were useful, and the version is out.

## 2. Hiring me is easy

A company may like you and still worry about contracts, payment and time zones. Two lines in the email, or one page, answer that first.

- [ ] **2.1 Ask for the facts once.** How you can be hired, how you can be paid, your working hours, whether you would start with a paid trial.
  - Read: `templates/profile.template.md`, `workflows/init.md`
  - Done when: they are in the Profile, and a payment service is only named after checking its own country list.
- [ ] **2.2 Work out the overlap.** Turn both time zones into one line ("I overlap with your team 3 to 7 pm Berlin time"), clock changes included.
  - Read: `scripts/time_zones.py`
  - Done when: tests cover summer and winter, and a time zone with a half hour.
- [ ] **2.3 Write the note and the page.** A template for each, built only from the Profile. It is not legal advice and does not pretend to be.
  - Read: `templates/receipts.template.md`, `scripts/render.py`
  - Done when: an example page looks right as a PDF, and missing facts are left out.
- [ ] **2.4 Use it where it helps, then release.** In emails and form answers to companies in another country, never when the posting already settles it.
  - Read: Step 4 in `SKILL.md`, `workflows/apply.md` step 6
  - Done when: an example email has it, stays under the word limit and passes the linter.

## 3. Who really hires here

"Remote worldwide" often is not. Better proof is a real answer from the company, or someone from your country already working there.

- [ ] **3.1 Remember every answer.** A Hiring facts table: company, country, yes or no, how they pay, where that came from, the date. It stays in the user's own tracker.
  - Read: `templates/TRACKER.md`, `scripts/tracker.py`
  - Done when: each row needs a source and a date, and older trackers still work.
- [ ] **3.2 Fill it in as you go.** When a reply, rejection or careers page settles the question, offer to save it.
  - Read: Steps 1 and 5 in `SKILL.md`
  - Done when: "they said they can't hire in my country" becomes a row after a yes.
- [ ] **3.3 Check it before anything else.** The eligibility check and the job finder read this table first.
  - Read: `scripts/eligibility.py`, `scripts/fetch_boards.py`
  - Done when: a known "no" is dropped with its source shown, and an old answer is marked for a second look.
- [ ] **3.4 Find people from your country at foreign companies.** Public search results only. No LinkedIn login and no scripts on LinkedIn.
  - Read: `workflows/people.md`
  - Done when: a search gives a short list of companies, each with the public result behind it, and people who seem to have left are dropped.
- [ ] **3.5 Watch those companies.** Find their job boards and offer to add them to the watch list.
  - Read: `workflows/find.md`, 1.4 and 3.4
  - Done when: the next daily brief includes their jobs.
- [ ] **3.6 More like the one that answered.** After a real reply, look for similar companies by size, product, tools and where they hire.
  - Read: `workflows/review.md`, `scripts/reply_rates.py`
  - Done when: each suggestion says what it has in common and passed the usual checks.
- [ ] **3.7 Second chances, then release.** Save why a target was closed in a form a script can read, and tell the user when that reason goes away.
  - Read: `scripts/shortlist.py`, `scripts/tracker.py`, 1.6
  - Done when: a company closed for years required comes back when it posts a job that fits, and one that rejected the user for location does not.

## 4. Form filling

The agent fills in the form in a browser, reads it back to you, and submits only after your yes for that application. A first draft is written but not tested. It is on the maintainer's local `form-filling` branch, so 4.1 starts by bringing it up to date with `main`.

- [ ] **4.1 Make a clean browser the default.** A separate browser that starts empty, with none of your accounts. Your everyday browser only if you ask for it.
  - Read: the draft `workflows/browser.md` and `workflows/submit.md`
  - Done when: the setup starts Playwright with `--isolated`, and the docs say what that does not protect.
- [ ] **4.2 Tighten the rules.** Stay on the application's site, attach only that application's files, never type passwords, codes, bank details or ID numbers, close the browser at the end.
  - Read: the same drafts
  - Done when: each rule is one plain line, and the docs do not call it a sandbox.
- [ ] **4.3 Test on a practice form.** A local page with the awkward parts: a CV that overwrites fields, a cut-off answer, a consent box, a second page, a "Continue" button that submits.
  - Done when: the agent handles all of them and stops before submitting.
- [ ] **4.4 Test on real forms without submitting.** One each on Ashby, Greenhouse, Lever, Recruitee and Workable, with made-up details and no file uploads.
  - Done when: a small table here says what worked on each.
- [ ] **4.5 Use it for one real application, then release.**
  - Done when: the user approved it, the site confirmed it, and the tracker was updated.

## 5. Record once

Some applications wait for days because they need a short video or voice recording.

- [ ] **5.1 Write the script.** One short introduction from the master CV, with a part that changes for each company.
  - Read: `workflows/apply.md` step 6, `templates/cv.template.md`
  - Done when: it reads aloud in the time the form allows, and every fact has a source.
- [ ] **5.2 Show it on screen.** A local page that scrolls the text at speaking speed. No upload, no account.
  - Done when: it opens offline, and speed and text size can be changed.
- [ ] **5.3 Put recordings together, then release.** The brief groups everything waiting for a recording into one sitting.
  - Read: 1.5 and 1.6
  - Done when: three waiting applications show as one item with all three scripts ready.

## 6. Still alive

- [ ] **6.1 Check the jobs you applied to.** Is the posting still up, gone, reposted or changed?
  - Read: `scripts/ghost_radar.py`, `scripts/boards.py`
  - Done when: each open application gets one of those answers, and a page that cannot be read says "could not check", never "gone".
- [ ] **6.2 Use it in the brief, then release.**
  - Read: 1.6 and "Follow-ups" in `SKILL.md`
  - Done when: a job that was taken down changes the suggested follow-up, and nothing is closed without a yes.

## 7. Recruiter check

- [ ] **7.1 Paste a message, get an answer.** Who they are, what they want, what is missing (pay, company, contract), and a reply to send.
  - Read: `workflows/people.md`, Step 4 in `SKILL.md`
  - Done when: it says what was verified and what was not, and never calls someone real without a second source.
- [ ] **7.2 Know the warning signs.** Upfront fees, moving to a private chat, a company name that does not match the email address, ID or bank details asked for early.
  - Done when: each sign has an example and a harmless message does not set it off.
- [ ] **7.3 Check take-home code before opening it.** A script reads the files without running them and points out code that starts by itself, install scripts and hidden text.
  - Read: Microsoft's [write-up of fake interview malware](https://microsoft.com/en-us/security/blog/2026/03/11/contagious-interview-malware-delivered-through-fake-developer-job-interviews)
  - Done when: it runs nothing from the project, tests use harmless samples, and the result says "no known tricks found", never "safe".
- [ ] **7.4 Connect it, then release.** Replies update the tracker after a yes.
  - Done when: a real recruiter message goes from paste to reply and tracker in one go.

## 8. Fix something first

For one or two favourite companies a month: solve a small real problem in their public code, then apply with a link to it.

- [ ] **8.1 Find companies with public code.** Match watched companies to their GitHub organization.
  - Read: `scripts/web.py`, `templates/companies.csv`
  - Done when: a wrong match is left out instead of guessed.
- [ ] **8.2 Pick a problem worth fixing.** Open, not taken, small, in the user's languages, in a project that accepts outside help.
  - Done when: it suggests at most three, each with the reason and a rough size.
- [ ] **8.3 Do it properly.** Read the project's rules first, including its rules on AI help. The user understands, reviews and submits the change themselves.
  - Done when: the workflow stops if the project does not want such changes.
- [ ] **8.4 Mention it in the application, then release.** One plain sentence with the link, and whether it was merged.
  - Read: `workflows/apply.md`, `workflows/people.md`
  - Done when: an unmerged fix is never described as merged.

## Later

Not planned in detail yet.

- Share hiring facts between users: facts about companies, never about people, each with proof and a date.
- A two-minute weekly question, "what did you finish?", that keeps the master CV growing after you are hired.
- Pitch a company on a role it has not posted.

## Found along the way

Nothing yet. Add one line here, with the date, instead of fixing it in the middle of another task.
