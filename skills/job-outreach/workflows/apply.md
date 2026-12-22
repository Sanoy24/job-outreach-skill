# Workflow: apply (tailored CV and cover letter)

Run when the user asks for a CV, resume or cover letter for a role, or when a target's application form asks for a CV upload or a cover letter.

The aim is a CV that parses cleanly in any ATS, matches the posting's terms where they are true, and reads well to the person who opens it next. No tool can promise an ATS "pass"; every company configures its own. Never claim a score.

## 0. Before starting

- The target has passed the eligibility gate, and the posting was read in full on the live board.
- The **master CV** exists: `cv.md` in a local tracker, or a document named "Job outreach CV" next to an online tracker. It holds every true bullet. If it is missing, offer to build it from the user's existing CV (file, paste or LinkedIn export) with `templates/cv.template.md`, copying facts word for word, then confirm it with the user. Never write a tailored CV without a master.

## 1. Read the posting like the screener will

List, in the posting's exact spelling:
- **Must-haves**: skills, tools, years and qualifications stated as required.
- **Nice-to-haves**.
- **Their words for the work**: the problems, products and terms they use ("payments reconciliation", "LLM evals", "on-call").
- **Seniority and scope**: what the person in the role owns.

## 2. Map evidence, then ask about gaps

For each must-have, find the master CV bullet that proves it. Show the map in one short table: term, evidence bullet (or "gap").

For every gap, ask the user once: "The posting asks for X. Have you used it? Where?" Add it only with a real answer, and add it to the master CV too. A gap stays a gap otherwise. Never add a skill, tool or number to make a match.

## 3. Write the tailored CV

Start from the master and change only what is listed here:

- **Choose and order.** Per role, keep the 3 to 5 bullets that best match the posting, strongest first. Drop the rest for this version. Keep every role, title and date exactly as in the master: no upgraded titles, no stretched dates, no hidden gaps.
- **Use their words where the fact is the same.** "Postgres" can become "PostgreSQL" if that is the posting's spelling. "Built REST APIs" can become "Built REST APIs for payment processing" if that is what it was. Never swap one technology for another.
- **Bullets**: action verb first, then what was built or changed, then the result with a number from the master. One line, at most two. No "Responsible for", no first person, no adjectives about the user.
- **Summary**: two or three sentences for this role. Who the user is (title and years from the Profile, exact), what they have built that matches this posting, and the stack. No "passionate", "results-driven", "proven track record" or other filler. It should be false for any other candidate.
- **Skills**: only true skills, grouped (Languages, Frameworks, Databases, Cloud and tools). Put the posting's terms first. Write an acronym in full once if the posting does ("Amazon Web Services (AWS)").
- **Layout**: `templates/cv.template.md` structure, standard headings, one column, no tables, no icons, contact details in the body. One page under 5 years of experience, two at most otherwise.

## 4. Check it

Save it and run this skill's CV checker:

```
python scripts/cv_check.py <draft>/cv.md --keywords "<must-haves, comma separated>" --master <master cv.md> (--profile <tracker>/profile.md | --years N)
```

Fix every error. For each warning, fix it or keep the line with a reason. A keyword it reports as a gap stays out unless the user confirmed it. Then read the CV once as the hiring manager: every bullet should make them want to ask about it.

## 5. Cover letter (only when asked, or when the form has a field for it)

150 to 250 words, three short paragraphs, plain text:

1. **Why them**: one specific thing from the posting or product, and what in it the user wants to work on. Not "I am excited to apply".
2. **Proof**: one or two facts from the master CV that answer their biggest need, with numbers. Do not repeat the CV line by line. Say what the fact means for their problem.
3. **Close**: one plain sentence on what the user would do first or wants to talk about. No "I am confident that", no "Thank you for your consideration".

Address the person found in the contact route by name. Otherwise use "Hello [Company] team". Sign with the user's name only. Lint it:

```
python scripts/lint_message.py --channel cover (--profile <tracker>/profile.md | --years N) cover-letter.md
```

## 6. Render and hand over

Render both to PDF with this skill's renderer. It writes a real text PDF (selectable text in reading order, never an image), which every ATS can parse:

```
python scripts/render.py cv.md -o First-Last-CV-Company.pdf
python scripts/render.py cover-letter.md -o First-Last-Cover-Letter-Company.pdf
```

Use `--paper letter` for US and Canadian employers. If the form asks for Word, render the same file to `.docx` instead (the output name's extension picks the format).

Local tracker: save the Markdown and PDF files in `applications/<company>-<role>/` inside the tracker folder (for example `job-outreach-tracker/applications/ferncroft-platform-engineer/`), never next to it. Online: hand them over as files. Note the file names in the target's "Reply / notes" cell.

Show: the keyword map (present, added, gaps), the cover letter text, and the file names. The application card's step 1 then says which files to upload. If Python is not available, follow the same rules by hand and say the checks were not run.
