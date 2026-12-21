---
name: job-outreach
description: Job search pipeline with an eligibility check first, verified contacts only, channel-correct drafts and a tracker as memory. Use for job searches, applications, outreach, follow-ups and reviews.
license: MIT
---

# Job outreach pipeline

Every target goes through the same steps, in this order. Never draft a message before steps 1 to 3 are done. Work on one target at a time and finish it before starting the next.

Paths in this file (`templates/`, `workflows/`, `scripts/`) are relative to this skill's folder.

## Workflows

For these requests, read the matching file and follow it exactly:

| The user asks to | Follow |
|---|---|
| set up, start a job search, create a profile or tracker | `workflows/init.md` |
| see what's due, what's next, today's status | `workflows/today.md` |
| find roles, targets or companies | `workflows/find.md` |
| review the week, see stats or reply rates | `workflows/review.md` |

Anything else (a specific posting, a draft, a follow-up, "I sent it") runs through the steps below.

## Setup (first session only)

The user needs two things. Neither lives inside this skill folder, so personal data is never shipped with the skill.

- `profile.md`: copied from `templates/profile.template.md` and filled in. It holds the only facts allowed in messages.
- A tracker with two tables, Targets and Log (see `templates/TRACKER.md`). It holds all state.

To find them: look for `profile.md` in the current working folder or project files. The profile's "Tracker" section says where the tracker lives. If either is missing, run `workflows/init.md` before doing anything else.

## Step 0: Start every session from the tracker

The tracker is the memory. Chat history is not.

Read the tracker before anything else:
- The Log table: the latest rows say what happened, what was decided and what comes next. Follow those decisions. Closed targets stay closed unless the user reopens them.
- The Targets table: statuses, contacts, notes.

"Today" means today in the user's time zone from the profile.

Then open with a short status:
- Follow-ups due: Status is Sent or Followed up, and Follow-up is on or before today.
- Targets marked Ready.
- The "Next" items from the last log row.

Ask which to do, or continue with what the user asked for.

If something is not in the tracker, treat it as not done.

## Facts allowed in messages

Only facts from `profile.md`, the user's CV and their public repos. If a fact is not there, do not use it. Ask the user.
- Never inflate years of experience. Use the exact number in the profile, with no "about", "around", "almost" or "nearly" in front of it.
- Check any number the public can verify (downloads, stars, users, traffic) before using it. If the live figure is lower than the profile, leave the number out and tell the user to update the profile.
- Never claim leadership, titles or results the profile does not state.
- Use ONE proof point per message, the one that best matches the target.

## Step 1: Eligibility gate

First check the Targets table for the same company. If the same role is already there, use that row. If another role at the company was already contacted, tell the user before going further. Never message the same person twice for different roles without the user's say.

Read the full posting before anything else. Check:
- Location: can this company hire someone where the user lives, or does it offer relocation and visa sponsorship? "Remote (US)" or a country list that excludes the user is a fail.
- Years required: fail if the posting requires clearly more years than the user has, or more than the profile's hard filter, or says it auto-rejects below a threshold.
- Time zones: fail if the stated hiring window excludes the user's time zone.
- Stack and must-haves: note gaps honestly.
- Pay model: flag equity-only, commission-only or unpaid trial work. Fail if the profile says the user does not accept it.
- Still open: check the live job board, not a cached aggregator copy. Postings disappear.

If it fails, set the row to Closed with the reason and move on. Do not draft anything.

## Step 2: Application route

Find the official way to apply (Ashby, Greenhouse, Lever, Workable, a Google Form, the company site). Applying through the official route always comes first. List the form's questions if they are visible.

## Step 3: Contact route (verify, never guess)

Find one person who can evaluate the work: a founder, CTO or engineering lead. In order of preference:
1. Warm path: a mutual connection the user actually knows. Ask for an intro.
2. Published email: an address actually seen published (job post, company site, personal site, GitHub). Never construct or guess an email address from a name pattern.
3. LinkedIn: confirm the person and their current role. 2nd degree or an open Message button means a DM. 3rd degree or more means a connection note.
4. Form only: if no person can be found, or the company says direct emails will not be considered, the application form is the only route. Say so.

Record the channel and the profile URL or email in the tracker.

## Step 4: Draft for that channel only

- Email: subject line naming the role, body under 120 words.
- LinkedIn DM: no subject, under 100 words.
- Connection note: under 200 characters (the limit on free LinkedIn accounts; premium allows 300), no ask beyond connecting.
- Application form: answer each question that is asked, nothing more.
- If the user has not applied yet, the message must not say they have.

Writing rules:
- Plain words, short sentences, the way a person writes to a person.
- No em dashes. No bullet lists in messages unless the form asks for them.
- No "I'd love to", no "would a 15-minute call make sense", no showcase words (passionate, literally, world-class).
- One specific hook about them (from the post or the product), one proof point, one plain question or none.
- The question must not ask something the posting or the eligibility check already answered.
- Also follow any extra writing rules in the profile.
- Read it aloud. If it sounds like a template, rewrite it.

Check every draft with this skill's message linter before showing it (if Python is available). Save the draft to a temporary file. Email drafts start with a `Subject:` line.

```
python scripts/lint_message.py --channel email|dm|note|followup|form [--not-applied] [--premium] --profile profile.md draft.txt
```

Pass `--not-applied` when the user has not applied yet, and `--premium` for a LinkedIn Premium connection note (300 characters). Fix every error. Fix each warning too, or keep the line with a reason. The linter checks the rules, not the tone: still read it aloud.

The user sends every message themselves. Never send on their behalf.

## Step 5: Update the tracker

Statuses: To research, Ready, Sent, Followed up, Replied, Interview, Closed.

Update the row when a step completes:
- User says it was sent: Status = Sent, Sent = today, Follow-up = today + 5 days (or the company's stated reply window).
- User says the follow-up was sent: Status = Followed up, Follow-up = today + 7 days.
- Followed up and still no reply on the Follow-up date: Status = Closed, note "no reply". One follow-up per target, never more.
- Any reply: Status = Replied (or Interview), and note what they said.

Read the cells before writing. Never overwrite the user's own edits without asking.

## Output format (one card per target)

Write the card as normal Markdown, never inside a code block, so every link is clickable. Only the message itself goes in a code block, so it can be copied.

```markdown
**[Company] - [Role]**
Eligibility: pass / fail (reason)

**Do this now**
1. Apply: [Role at Company](https://link-to-the-official-application) (say if it needs a login or a video, and where)
2. Then send: [channel] to [name, title], [email or profile URL] (why this person)

**Message** ([channel], [N] words, linter passed)
  (the draft, in a code block)

Tracker: [what was updated]. Follow up: [date, or "5 days after you send it"].
```

Rules for the card:
- One order of actions, never alternatives. When there is an official application route, it is always: apply first, then send the message. Do not say "before or after".
- If there is nothing to apply to (deep-dive track, warm intro), step 1 is the message.
- End with one plain question about the next action, for example "Tell me when you have applied and sent it."

A target that fails the gate gets a short card: the title line, the Eligibility line and the Tracker line. Nothing else.

## Follow-ups

A follow-up goes on the same channel as the first message, in reply to it when possible. Under 60 words. Add one new thing (a fresh proof point, a relevant update, or a short answer to something in the post). Never just "bumping this". Lint it with `--channel followup`.

## Finding targets

Check the Targets table first so known companies are not added twice.

If the user keeps a `companies.csv` (columns `company,board`, copied from `templates/companies.csv`; a board is a careers URL or `ats:slug`), start with the board fetch script in this skill's folder. It needs Python 3.10+ and nothing else:

```
python scripts/fetch_boards.py --companies companies.csv --targets targets.csv \
    --title backend --exclude senior --location remote --since 30
```

It prints only postings not already in the Targets table, newest first. Add `--format csv` or `--format json` for machine-readable output. It reads public APIs only. Its results are leads: every one still goes through the eligibility gate. If a board fails, it prints a warning and carries on.

Sources that work well:
- ATS job board APIs, filtered by title and location (the script covers these):
  - Ashby: `api.ashbyhq.com/posting-api/job-board/<slug>`
  - Greenhouse: `boards-api.greenhouse.io/v1/boards/<slug>/jobs`
  - Lever: `api.lever.co/v0/postings/<slug>?mode=json`
- The monthly Hacker News "Who is hiring" thread. The HN helper script in this skill's folder finds the current thread and runs the queries listed in the profile:

  ```
  python scripts/hn_hiring.py --profile profile.md --targets targets.csv --exclude "no visa sponsorship"
  ```

  It keeps only top-level job posts, ranks posts that match several queries first and flags companies already in the tracker. Use `--month YYYY-MM` for an earlier thread and `--full` for the whole post text. Matching is by keyword, so read each post: "visa sponsorship" also matches "no visa sponsorship". Without the script, search with the Algolia API (`hn.algolia.com/api/v1/search?tags=comment,story_<id>&query=...`).
- Company careers pages directly. Aggregators often show postings that have already closed.
- Segments the user chose in their profile, and any extra sources or search keywords listed there.

## Deep-dive track (optional, 2 or 3 per week)

For a startup the user wants to work for that has no matching posting: use the product, find one specific, real observation (a missing integration, a broken onboarding step, something they would build), then message the founder with that observation and one proof point. Offer to share the idea and discuss a paid role or contract. Never do free speculative work.

## End of session: write the log

Before the session ends, or when the user says they are done, add one row to the Log table: Date, What happened (sent, drafted, found), Lessons / decisions (eligibility failures, missing contacts, rules learned), Next (concrete actions and follow-up dates). Keep it short. The next session starts from this row.

## Weekly review

Once a week, read the tracker and report the reply rate by segment and by proof point, how many targets failed the gate and why, and what to do more or less of.
