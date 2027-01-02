# Workflow: init (set up the Job outreach tracker)

Run when the user wants to start or set up, when no tracker is found, or when an older setup is found (see Migrate).

The templates are in this skill's `templates/` folder. Never put anything personal in this skill's folder.

The goal is a finished setup in two replies from the user: their CVs, then one short message of answers. Read what you can instead of asking for it, and never ask for something a CV already says.

## 1. Look for what exists

Search as the Setup section in SKILL.md describes: a local `job-outreach-tracker` folder, or an online "Job outreach tracker". Also look for older setups: a `profile.md` on its own, or a tracker with Targets and Log but no Profile table, perhaps under another name.

- A complete tracker exists: if the user gave a CV, go to **Add a CV later**. Otherwise say it is set up, and offer to fill any `TODO` fields. If its Profile has no **Hiring me is easy** fields, also ask the four hiring questions in step 4, once, and add the answers.
- An older setup exists: follow **Migrate** together with the steps below, so the user still gets one message, not two rounds.
- Nothing exists: continue with step 2.

Never overwrite an existing file, tab or row.

## 2. Get the CVs

If the user already gave CVs (attached, pasted or as file paths), go straight to step 3. If the current folder has files that are clearly CVs (`cv` or `resume` in the name), name them and ask if those are the ones. Do not search other folders.

Otherwise send one message, and nothing else:

> Send me your CV. If you have more than one version, send them all and I'll combine them. A LinkedIn PDF export works too.
> I'll keep everything in this folder: `<full path>/job-outreach-tracker/`, plus a one-line note at `~/.job-outreach-tracker` with that path, so other sessions find it. Say "online" if you'd rather use a spreadsheet, or "no note" to skip the note.

Fill in the real path. Use the folder the session was opened in. Only if that is the home folder itself, a temporary or system folder, or a software project unrelated to the job search, use `~/job-outreach-tracker/` and say why in a few words.

In the Claude app, say it will be a spreadsheet named "Job outreach tracker" instead, if a connected tool can create one. If none can, say which connector is needed. With no CV at all, ask for their jobs, dates and what they built, in one message, and use the answer as the CV.

## 3. Read and combine them

Read every CV in full before writing anything. If a file has no readable text (a scan), say so and ask for another format. Then build the master CV in the structure of `templates/cv.template.md`:

- **Keep every true line.** Each job, project, skill and result from any CV goes in once, copied word for word.
- **Same fact, different wording:** keep the version with the most detail, whole. Do not blend two lines into a new one. If one has a number the other lacks and both clearly describe the same work, keep the line with the number.
- **Not sure it is the same fact:** keep both.
- **Different headline or summary per CV:** that shows which kinds of role the user goes for. Keep the most general one in the master and use the others as the suggested Target segments.
- **They disagree** on a date, job title, company name, degree or number: this is a conflict. Never pick a side, average, or take the newest file. It goes to the user in step 4.

Fill the Profile from the same facts: Basics, Experience, Stack, Links, and 3 to 6 Proof points (the strongest results that have a number). Work out total experience from the job dates, counting overlapping months once, and leave out internships and study unless the user says to count them.

## 4. Show it once, ask once

Send one message with three short parts. Leave out a part that is empty.

1. **What I have:** name, current role, exact years of experience and how you counted them, main stack, the proof points, and what was combined ("3 CVs, 4 jobs, 23 bullets, 9 duplicates removed"). A few lines, not the full CV.
2. **Your CVs disagree here:** a numbered list. For each, give what every CV says and which file says it, so the user can answer "1: the second one".
3. **Only you can tell me:** a numbered list with only the items no CV answered:
   - Where can you work without a visa, and do you need sponsorship elsewhere?
   - Remote, relocation, onsite in your city, or contract?
   - What kinds of roles do you want? (suggest segments from the CVs)
   - Anything on your CVs you don't want used, and any pay model you won't take?
   - How can a company hire you: as a contractor through your own business, through an employer-of-record it already uses, or as an employee where you are allowed to work?
   - How can you be paid: bank transfer, a named payment service?
   - What hours do you work, in your own time zone?
   - Would you start with a paid trial?

End by saying they can answer in one line, like "1: 2023, 2: no, 3: remote only", and skip any of them.

Rules:
- Write the answers as given. Never invent, round up or polish a fact.
- A vague answer about dates or years ("about 3") needs one follow-up for the exact dates.
- A skipped question becomes `TODO`. A skipped conflict stays out of the Profile and is marked `TODO` with both versions in the Profile, and the disputed detail is left out of the master CV.
- Never guess work authorization from a city, nationality or phone number.
- The last four answers go under **Hiring me is easy** in the Profile. Skipped ones become `TODO`, so they are not asked again as new questions.
- **Payment services:** before writing a service's name into the Profile, open that service's official supported-countries page and check that it can pay out to the user's country. Never answer this from memory. If the country is not listed, or you cannot open or read the page, leave the name out, say why, and ask how else they can be paid.

## 5. Save it

Write everything after that reply, without asking again:

- **Local:** create `job-outreach-tracker/` in the folder chosen in step 2 (if step 2's message was skipped, choose by the same rule and say the full path in the step 4 message) with `profile.md` from `profile.template.md` (drop its first paragraph), `cv.md`, and `targets.csv`, `log.csv`, `actions.csv`, `hiring_facts.csv` and `companies.csv` copied from the templates. Then write the tracker's full path to `~/.job-outreach-tracker` (one line, nothing else), so sessions in other folders find it, unless the user said "no note". Never write anything else outside the tracker folder.
- **Online:** create a spreadsheet or database named exactly "Job outreach tracker" with tabs Profile (columns Field, Value), Targets, Log, Actions, Hiring facts and Companies, using the columns in `templates/TRACKER.md`, plus a document named "Job outreach CV".

The user's own CV files are never edited, moved or deleted.

## Offer a voice file, once

Unless the Log says no, add one question to the Finish offer: "Want drafts to sound like you? Send 3 to 5 short texts you wrote without AI, on different subjects, or links to writing you like with one line on what to take from each, or let me pick from messages you typed to me here. Or skip."

Any one is enough. Show the messages you propose and keep only those they agree to; never look in other conversations or accounts. Prefer style models published before late 2022 and save the link and the line, not the text. Fill `voice.template.md` (drop its first paragraph), and save `voice.md` (online: a document named "Job outreach voice") once they confirm "How I write". On a no or a skip, write "No voice.md" in the Log under Lessons / decisions.

## Add a CV later

When the user gives a CV and a tracker already exists: compare it with the master CV by the rules in step 3, show only what is new and what disagrees, and add the new lines after the user confirms. If there is no master CV yet, build it now.

## Migrate

Move the older setup into one tracker without losing anything:

1. Treat the old profile as one more source in step 3: its facts are kept word for word, answers it already has are not asked again, and a disagreement with a CV is a conflict. In the step 4 message, also show what was found and what will move where. Change nothing before the user replies.
2. Online: rename the existing tracker to "Job outreach tracker" and add the missing tabs. Local: create the `job-outreach-tracker` folder and move the files into it. If the old log has "Next" text, leave out the Actions table here and offer the move as Step 0 in SKILL.md describes.
3. Copy the old profile into the Profile table. Drop its Tracker section, since the skill finds the tracker by name now. If the user attaches or pastes the old profile, use that.
4. Show the result and list anything that did not fit.

## Protect the data

For a local tracker inside a git repository, check `.gitignore` and offer to add `job-outreach-tracker/`.

## Finish

Add one Log row: today's date, "Set up the tracker" (or "Migrated to one tracker"), and under Lessons / decisions any `TODO` fields, plus "No note in the home folder" if the user said "no note". Add one open Actions row: "Run the find workflow".

Then say in a few lines: the full path of the tracker and master CV, that it is found from any folder, that each job now gets its own CV picked from the master, and any `TODO` left. End with the voice question above and one offer: "Want me to find jobs that fit now?" On a yes, run `workflows/find.md`. Companies to watch can be added any time; do not ask for them here.
