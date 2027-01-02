# Workflow: morning brief

Run when the user asks for the brief every morning ("send me this every morning at 8"), or asks to change, check or stop it. Nothing is ever sent: a morning run only writes drafts and files.

It needs a local tracker. With an online tracker only, say so and stop.

## 1. Confirm the time

Ask the user to confirm the time and time zone before setting anything up. Both kinds of scheduler use this computer's clock: if the user's time zone differs from it, convert, and say both times.

## 2. Set it up

Use one of the two, never both.

**Your own scheduler**, only if it can run you on this computer, read the local tracker, keep going after this session closes and does not expire. Check its current documentation; do not rely on memory. A cloud task cannot read local files, and a task that lives inside one session or expires does not fit. (In Claude Code, a local scheduled task in the desktop app fits; `/loop` and cloud routines do not.) Create a daily task with this prompt, with the real paths filled in:

```
Run "python <skill folder>/scripts/morning.py run --tracker <tracker>", then follow <skill folder>/workflows/today.md. Send nothing.
```

Tell the user what it needs (usually the app open and the computer awake) and to run it once now and approve its permissions, so a later run does not stop at a prompt.

**The computer's scheduler**, otherwise (needs Python):

```
python scripts/morning.py install --tracker <tracker> --at HH:MM
```

Show what it registered. Each morning it checks the watched boards and the postings of open applications, and writes `briefs/YYYY-MM-DD.md` in the tracker. New jobs of other kinds of work are left out, worked out from the profile, CV and targets (`roles.py`), so don't ask the user for job titles. Only if they say a job is missing or unwanted, add an optional line under Targets in profile.md: "- Job titles to look for: …" (kept as well) or "- Titles to skip: …" (removed), words separated by commas. It does not draft messages: the drafts are written when the user opens a session and asks what's due. Say this, and where the file is.

- Windows: runs while the user is logged on; a missed time runs when the computer is next available.
- macOS and Linux (cron): a time the computer is off or asleep is skipped. macOS may block cron from reading folders such as Documents.

Then run it once, `python scripts/morning.py run --tracker <tracker>`, and show the result.

## Change, check or stop

- **New time**: confirm it, then run `install` again (it replaces the old one), or edit your own task.
- **Is it on, or is a day missing?** `python scripts/morning.py status --tracker <tracker>`, and look in your own scheduler. It names recent days without a brief and the last line of `briefs/runs.log`. A day with no line there: the run never started, most likely because the computer was off. "started" with no end: it was cut off. "failed" says why.
- **"Stop the morning brief"**: remove your own task if there is one, and run `python scripts/morning.py uninstall`. Say what was removed, or that there was nothing to remove.
