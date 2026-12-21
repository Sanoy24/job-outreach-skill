# Example cards

These use made-up companies and a made-up candidate. They show the output format, one that passes the gate and one that fails it.

## A target that passes

```
Larkfield Labs - Backend Engineer (Python)
Eligibility: pass. Remote, hiring UTC+0 to UTC+4 (candidate is UTC+3).
  Mid-level, no years stated. Salary posted. Still open on the live board.
1. Apply: https://jobs.example.com/larkfield/backend-engineer
   Form: name, email, CV, LinkedIn, "Why Larkfield?" (optional)
2. Reach out: Form only. No engineering lead found, and the careers page
   says applications go through the form.
3. Message ("Why Larkfield?"):
   Hi, I'm a backend engineer in Nairobi (UTC+3) with 3 years of Python
   and PostgreSQL. Most of my work has been payments APIs, including a
   checkout service handling about 40,000 orders a month. Your post says
   the team is rebuilding invoicing on Postgres, which is close to what I
   did last year. github.com/example
4. Tracker: added row, Status = Ready
Follow up: 5 days after the user says it's sent
```

## A target that fails

```
Quayside AI - Senior Platform Engineer
Eligibility: fail. Requires 7+ years of backend experience (candidate has 3).
Tracker: added row, Status = Closed, reason in notes. Nothing drafted.
```

## What a log row looks like

| Date | What happened | Lessons / decisions | Next |
|---|---|---|---|
| 2026-03-02 | Checked 6 targets, sent 2 (Larkfield form, Ferncroft email to CTO). | Quayside closed (7+ yrs). Ferncroft's CTO email is published on their site; Larkfield is form only. | Follow ups: Larkfield and Ferncroft Mar 7. Next search: HN thread, "remote EMEA". |
