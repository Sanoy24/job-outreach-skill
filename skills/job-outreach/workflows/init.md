# Workflow: init (set up a workspace)

Run when the user wants to start, set up, or has no `profile.md` or tracker yet.

Input: a folder. If none is given, use the current working folder. Never use this skill's own folder: personal data must stay out of it.

The templates are in this skill's `templates/` folder.

## 1. Check what exists

Look for `profile.md`, `targets.csv`, `log.csv` and `companies.csv` in the folder. Never overwrite an existing file. If some exist, say which, and only create the missing ones. If `profile.md` exists, read it and offer to fill in its empty fields instead of starting over.

## 2. Choose the tracker

Ask one question: CSV files in this folder (the default), or a tracker that already exists in Google Sheets, Notion, Airtable or another tool.

- CSV: copy `templates/targets.csv` and `templates/log.csv` into the folder.
- Other tool: ask for the link and check you can read and write it. Its tables need the columns in `templates/TRACKER.md`. Offer to add missing columns. Do not create the CSV files.

## 3. Create the profile

Copy `templates/profile.template.md` to `profile.md` and remove its first paragraph (the copy instructions).

If the user gives a CV or LinkedIn export, read it first and pre-fill what it states. Show the pre-filled fields and ask the user to confirm them before writing.

Then go through the sections one at a time, in this order: Basics, Experience, Stack, Proof points, Links, Targets. For each section, ask only for the fields still empty, in one short message, and wait for the answer.

Rules while filling it in:
- Write the answers as given. Never invent, round up or polish a fact.
- Years of experience must be exact. If the answer is vague ("about 3"), ask for the dates.
- Each proof point needs a concrete number. If one has none, ask for it or leave a `TODO` note.
- The user can skip any field. Mark skipped fields `TODO` so later sessions ask again.

Fill in the Tracker section with the CSV folder path or the link.

## 4. Company watchlist

Copy `templates/companies.csv` into the folder. Ask if there are companies the user already wants to watch. For each one, find its careers page and add a row with the company name and the board URL (Ashby, Greenhouse or Lever only; note others in the profile's Targets section instead). Skip this if there are none yet.

## 5. Protect the data

If the folder is inside a git repository, check `.gitignore`. If `profile.md`, `targets.csv`, `log.csv` or `companies.csv` are not ignored, warn the user and offer to add them.

## 6. First log row

Add one row to the Log table: today's date, "Set up profile and tracker", any `TODO` fields under Lessons / decisions, and Next: "Run the find workflow".

## 7. Wrap up

Show the files created, list the remaining `TODO` fields, and suggest the find workflow as the next step.
