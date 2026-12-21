---
description: Show today's job outreach status - follow-ups due, targets ready to send, and next actions from the last session
---

Use the job-outreach skill. Run Step 0 only, then stop and wait for me.

1. Find `profile.md` and the tracker as the skill's Setup section describes. If either is missing, say which one and suggest running `/job-outreach:init`. Do nothing else.
2. Read the Log table and the Targets table. Use today's date in the time zone from my profile.
3. Report, in this order and keep it short:
   - **Follow-ups due**: Status is Sent or Followed up and Follow-up is on or before today. Show company, role, channel and how many days overdue. For Followed up rows past their date, say they will be closed as "no reply" if I confirm.
   - **Ready to send**: targets with Status = Ready.
   - **Next**: the "Next" items from the last Log row.
   - **Counts**: how many targets are in each status.
4. Finish with one question: which of these should we do first.

Do not draft messages, search for new roles or write to the tracker in this command.
