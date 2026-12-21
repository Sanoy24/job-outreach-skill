# Tracker setup

The tracker is the skill's memory. Each session starts by reading it and ends by writing a log row. Use whatever you already work in: Google Sheets, a Notion database, Airtable or the two CSV files in this folder. Whatever you pick, your agent needs a tool that can read and write it (a connector or MCP server, or plain file access for CSV).

You need two tables.

## Targets

One row per company and role.

| Column | What goes in it |
|---|---|
| Company | Company name |
| Role | Exact role title from the posting |
| Contact | Person and channel, or "Form only" |
| Lead proof | Which proof point from your profile to lead with |
| Status | To research, Ready, Sent, Followed up, Replied, Interview, Closed |
| Eligibility | Location, years, pay, time zone, and pass or fail |
| Segment | Which of your segments it belongs to |
| Hook | Why them, why you, in one or two lines |
| Link | Application URL |
| Posted | Date the role was posted, if known |
| Sent | Date you applied or sent the message |
| Follow-up | Date to follow up (Sent + 5 days by default) |
| Reply / notes | Form questions, what happened, why it was closed |

Tip: make Status a dropdown so you can filter by Ready and Sent.

## Log

One row per session.

| Column | What goes in it |
|---|---|
| Date | Session date |
| What happened | Sent, drafted, found |
| Lessons / decisions | Rules learned, targets closed and why, choices you made |
| Next | Concrete next actions and follow-up dates |

The "Next" column of the last row is where the next session picks up.
