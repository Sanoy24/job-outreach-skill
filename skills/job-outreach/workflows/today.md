# Workflow: today (status)

Run when the user asks what's due, what's next, for a status, or starts a session without a specific request. This is Step 0 only. Stop afterwards and wait.

1. Find the Job outreach tracker as the skill's Setup section describes. If either is missing, say which one and suggest the init workflow. Do nothing else.
2. Read the Log, Targets and Actions tables. Use today's date in the time zone from the profile.
3. Report, in this order and keep it short:
   - **Follow-ups due**: Status is Sent or Followed up and Follow-up is on or before today. Show company, role, channel and how many days overdue. For Followed up rows past their date, say they will be closed as "no reply" if the user confirms. For form-only rows, say there is no channel yet and offer one more search for a contact (see "Form-only targets" in SKILL.md).
   - **Work these this week**: with a local tracker, run `python scripts/shortlist.py --targets <tracker>/targets.csv`. It picks up to 5 open targets that are real, open to the user and have a way in, best first, with the next step for each. Show it as a table: Target (linked), Open to you, Real?, Way in, Next. Then one line on what was left out and why. With an online tracker, save the Targets tab as a temporary CSV first, or rank by the same rules: Ready first, then the fewest open questions, then the newest posting.
   - **Next**: the open actions, overdue and due ones first. Without an Actions table, the "Next" items from the last Log row, and offer to move them (see Step 0 in SKILL.md).
   - **Counts**: how many targets are in each status.
4. Finish with one question: whether to start with the first follow-up due or, if none is due, the first target on the shortlist.

Do not draft messages, search for new roles or write to the tracker in this workflow.
