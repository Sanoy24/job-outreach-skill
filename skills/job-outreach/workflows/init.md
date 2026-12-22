# Workflow: init (set up the Job outreach tracker)

Run when the user wants to start or set up, when no tracker is found, or when an older setup is found (see Migrate).

The templates are in this skill's `templates/` folder. Never put anything personal in this skill's folder.

## 1. Look for what exists

Search as the Setup section in SKILL.md describes: a local `job-outreach-tracker` folder, or an online "Job outreach tracker". Also look for older setups: a `profile.md` on its own, or a tracker with Targets and Log but no Profile table, perhaps under another name.

- A complete tracker exists: say so and stop. Offer to fill any empty Profile fields.
- An older setup exists: go to **Migrate**.
- Nothing exists: go to **Create**.

Never overwrite an existing file, tab or row.

## Create

Ask one question: local folder or online? Then stop and wait for the answer. Do not create any folder, file or spreadsheet before the user has answered.

- **Local** (default in a coding agent): create `~/job-outreach-tracker/`, or `./job-outreach-tracker/` if the user wants it in the current folder. Copy `profile.template.md` to `profile.md` (drop its first paragraph), plus `targets.csv`, `log.csv` and `companies.csv`.
- **Online** (default in the Claude app): create a spreadsheet or database named exactly "Job outreach tracker" with the connected tool, with tabs Profile (columns Field, Value), Targets, Log and Companies, using the columns in `templates/TRACKER.md`. If no connected tool can create one, say which connector is needed, or offer the local form.

Then fill in the Profile (below).

## Migrate

Move the older setup into one tracker without losing anything:

1. Show what was found and what will move where. Ask before changing anything.
2. Online: rename the existing tracker to "Job outreach tracker" and add the missing tabs. Local: create the `job-outreach-tracker` folder and move the files into it.
3. Copy every fact from the old profile into the Profile table, word for word. Drop its Tracker section, since the skill finds the tracker by name now. If the user attaches or pastes the old profile, use that.
4. Show the result and list anything that did not fit.

## Fill in the Profile

If the user gives a CV or LinkedIn export, read it first and pre-fill what it states. Show the pre-filled fields and ask the user to confirm them before writing.

Then go through the sections one at a time, in this order: Basics, Experience, Stack, Proof points, Links, Targets. Each message asks about one section only, and only for its empty fields. Wait for the answer before moving to the next section.

Rules:
- Write the answers as given. Never invent, round up or polish a fact.
- Years of experience must be exact. If the answer is vague ("about 3"), ask for the dates.
- Each proof point needs a concrete number. If one has none, ask for it or leave a `TODO` note.
- The user can skip any field. Mark skipped fields `TODO` so later sessions ask again.

Then offer to build the master CV: if the user has a CV file, paste or LinkedIn export, copy it into `templates/cv.template.md`'s structure word for word (`cv.md` locally, or a document named "Job outreach CV" online), and confirm it with them. Skip if they prefer to do it later.

Then ask if there are companies to watch. For each one, find its careers page and add a Companies row with the board URL (Ashby, Greenhouse or Lever only; note others in the Profile's extra sources).

## Protect the data

For a local tracker inside a git repository, check `.gitignore` and offer to add `job-outreach-tracker/`.

## Finish

Add one Log row: today's date, "Set up the tracker" (or "Migrated to one tracker"), any `TODO` fields under Lessons / decisions, and Next: "Run the find workflow". Show where the tracker is, list the remaining `TODO` fields, and suggest the find workflow.
