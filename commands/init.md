---
description: Set up job outreach in a folder - create profile.md and the tracker from the templates, then fill in the profile with you
argument-hint: "[folder, default current folder]"
---

Use the job-outreach skill to set up a new workspace.

Folder: $ARGUMENTS

If the folder is empty, use the current working folder. Never use the skill's own folder: personal data must stay out of it.

The templates are in the job-outreach skill's `templates/` folder (inside the plugin: `${CLAUDE_PLUGIN_ROOT}/skills/job-outreach/templates/`).

## 1. Check what exists

Look for `profile.md`, `targets.csv`, `log.csv` and `companies.csv` in the folder. Never overwrite an existing file. If some exist, say which, and only create the missing ones. If `profile.md` exists, read it and offer to fill in its empty fields instead of starting over.

## 2. Choose the tracker

Ask one question: CSV files in this folder (the default), or a tracker that already exists in Google Sheets, Notion, Airtable or another tool.

- CSV: copy `templates/targets.csv` and `templates/log.csv` into the folder.
- Other tool: ask for the link and check you can read and write it. Its tables need the columns in `templates/TRACKER.md`. Offer to add missing columns. Do not create the CSV files.

## 3. Create the profile

Copy `templates/profile.template.md` to `profile.md` and remove its first paragraph (the copy instructions).

If I give a CV or LinkedIn export, read it first and pre-fill what it states. Show me the pre-filled fields and ask me to confirm them before writing.

Then go through the sections one at a time, in this order: Basics, Experience, Stack, Proof points, Links, Targets. For each section, ask only for the fields still empty, in one short message, and wait for my answer.

Rules while filling it in:
- Write my answers as I give them. Never invent, round up or polish a fact.
- Years of experience must be exact. If my answer is vague ("about 3"), ask for the dates.
- Each proof point needs a concrete number. If one has none, ask for it or leave a `TODO` note.
- I can skip any field. Mark skipped fields `TODO` so later sessions ask again.

Fill in the Tracker section with the CSV folder path or the link.

## 3b. Company watchlist

Copy `templates/companies.csv` into the folder. Ask if there are companies I already want to watch. For each one, find its careers page and add a row with the company name and the board URL (Ashby, Greenhouse or Lever only; note others in the profile's Targets section instead). Skip this if I have none yet.

## 4. Protect the data

If the folder is inside a git repository, check `.gitignore`. If `profile.md`, `targets.csv`, `log.csv` or `companies.csv` are not ignored, warn me and offer to add them.

## 5. First log row

Add one row to the Log table: today's date, "Set up profile and tracker", any `TODO` fields under Lessons / decisions, and Next: "Run /job-outreach:find".

## 6. Wrap up

Show the files created, list the remaining `TODO` fields, and suggest `/job-outreach:find` as the next step.
