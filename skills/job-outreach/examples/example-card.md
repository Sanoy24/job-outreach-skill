# Example cards

These use made-up companies and a made-up candidate (3 years of experience, based in Nairobi, UTC+3). They show the output format: a form-only target, a target with a verified email, and one that fails the gate. Cards are plain Markdown so links stay clickable. Only the message goes in a code block, so it can be copied.

---

**Larkfield Labs - Backend Engineer (Python)**
Eligibility: pass. Remote, hiring UTC+0 to UTC+4. Mid-level, no years stated. Salary posted. Still open on the live board.

**Do this now**
1. Apply: [Backend Engineer at Larkfield Labs](https://jobs.example.com/larkfield/backend-engineer). The form asks for name, email, CV, LinkedIn and "Why Larkfield?" (optional).
2. Then send: nothing else. Form only: no engineering lead found, and the careers page says applications go through the form.

**Message** (answer to "Why Larkfield?", 56 words, linter passed)

```
Hi, I'm a backend engineer in Nairobi (UTC+3) with 3 years of Python and PostgreSQL. Most of my work has been payments APIs, including a checkout service handling about 40,000 orders a month. Your post says the team is rebuilding invoicing on Postgres, which is close to what I did last year. github.com/example
```

Tracker: added row, Status = Ready. Follow up: 5 days after you submit it.

Tell me when you have submitted the form.

---

**Ferncroft - Platform Engineer**
Eligibility: pass. Remote EMEA, 2+ years, salary posted. Still open on the live board.

**Do this now**
1. Apply: [Platform Engineer at Ferncroft](https://jobs.example.com/ferncroft/platform) (careers page form, no login).
2. Then send: email to Ada Okafor, CTO, cto@ferncroft.example (published on the company's team page; she runs hiring for a 12-person team).

**Message** (email, 68 words, linter passed)

```
Subject: Platform Engineer (remote EMEA)

Hi Ada,

Your post says Ferncroft is moving checkout for its marketplaces onto one platform. I built the checkout service at Paylane, which handles about 40,000 orders a month with 99.9% uptime over 2025.

I have 3 years of backend work in Python and PostgreSQL, and I am in Nairobi (UTC+3).

Which part of the platform would this role own first?

Sam Rivera
github.com/example
```

Tracker: row set to Ready with the contact and notes. Follow up: 5 days after you send it.

Tell me when you have applied and sent the email.

---

**Quayside AI - Senior Platform Engineer**
Eligibility: fail. Requires 7+ years of backend experience (candidate has 3).
Tracker: added row, Status = Closed, reason in notes. Nothing drafted.

---

## What a log row looks like

| Date | What happened | Lessons / decisions |
|---|---|---|
| 2026-03-02 | Checked 6 targets, sent 2 (Larkfield form, Ferncroft email to CTO). | Quayside closed (7+ yrs). Ferncroft's CTO email is published on their site; Larkfield is form only. |

## What the Actions rows look like

| What | Target | Due | Waiting for | Done |
|---|---|---|---|---|
| Follow up | Larkfield | 2026-03-07 | | |
| Follow up | Ferncroft | 2026-03-07 | | |
| Search the HN thread for "remote EMEA" | | | | |
