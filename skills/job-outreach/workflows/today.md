# Workflow: today (status)

Run when the user asks what's due, what's next, for a status, or starts a session without a specific request. This is Step 0 only. Stop afterwards and wait.

1. Find the Job outreach tracker as the skill's Setup section describes. If either is missing, say which one and suggest the init workflow. Do nothing else.
2. Read the Log table and the Targets table. Use today's date in the time zone from the profile.
3. Report, in this order and keep it short:
   - **Follow-ups due**: Status is Sent or Followed up and Follow-up is on or before today. Show company, role, channel and how many days overdue. For Followed up rows past their date, say they will be closed as "no reply" if the user confirms. For form-only rows, say there is no channel yet and offer one more search for a contact (see "Form-only targets" in SKILL.md).
   - **Ready to send**: targets with Status = Ready.
   - **Next**: the "Next" items from the last Log row.
   - **Counts**: how many targets are in each status.
4. Finish with one question: which of these to do first.

Do not draft messages, search for new roles or write to the tracker in this workflow.
