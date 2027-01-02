# Workflow: judge (a cold review of the CV, then only true fixes)

Run after `workflows/apply.md` step 4 for every tailored CV, or when the user asks to judge, score or review a CV against a posting. Skip it only when the user wants a quick or batch run.

The writer knows what the user has done, so it reads proof into lines that do not show it. A reviewer who sees only the CV and the posting cannot. Three roles, kept apart:

| Role | Sees | Does |
|---|---|---|
| Reviewer (a separate agent, `agents/cv-reviewer.md`) | Posting, criteria, CV. Never the master CV | Says what the CV proves, with quotes |
| `scripts/cv_review.py` | Everything | Confirms the quotes, then looks in the master CV for what was not found |
| You | Everything | Fix only what the master CV backs |

This copies how screening works where it is documented: a recruiter sets a few criteria, a tool marks each one with the line that proves it, and a person skims. It is not any company's ATS. Never give a score, a percentage or a chance of passing.

## 1. Criteria, from the posting alone

Write them from the posting before looking at the CV again, so the CV does not shape them. Save as `review/criteria.json` in the application folder:

```json
[
  {"id": "c1", "kind": "must", "need": "Has run services on a cloud platform such as AWS or GCP",
   "quote": "Experience with cloud infrastructure, such as AWS or GCP", "terms": ["AWS", "GCP", "Google Cloud"]}
]
```

- 6 to 12, at most 15. `must` is what the posting requires or the job's main work, `nice` is the rest.
- One thing each: "Python and AWS" is two criteria.
- Checkable on a CV by a stranger: "has led a team", never "is a strong leader". Leave out what a CV cannot show.
- Keep the posting's "or": any one of the named options meets it.
- `quote` is the posting's own words. `terms` are words that would show it in the master CV, other names for the same thing included.
- Leave out location, visa and time zone. The eligibility gate has settled those.

`posting.txt` must hold only the posting's text. Notes or facts about the user in it would reach the reviewer: move them out first.

## 2. Send it to the reviewer

```
python scripts/cv_review.py packet --cv cv.md --posting posting.txt --criteria review/criteria.json -o review/packet.md
```

**The reviewer is always a separate agent, never you.** Starting it is part of what the user asked for, both when they ask for a judged CV and when they ask for an application. So start it without asking again, also when your own instructions say to start agents only on request: this is that request. Having written the CV, you cannot read it cold.

Start a new agent as the reviewer: `cv-reviewer` if it is installed, otherwise any fresh agent told to follow `agents/cv-reviewer.md` exactly. Give it the packet's full path and nothing else: not who wrote the CV, not the master CV, not what you hope or worry about. Never use an agent that carries this conversation. If you can choose its model, a different one from yours is better, since models favor text like their own.

Save its JSON as `review/review-1.json`, unchanged. Only if you have no tool that starts an agent, or starting one failed: say so, and offer the packet to paste into a new chat together with `agents/cv-reviewer.md`. Save the JSON that comes back. If the user does not want that, skip the review and say the CV was not judged. Never fill in the verdicts yourself.

## 3. Check it, then fix

```
python scripts/cv_review.py check --cv cv.md --posting posting.txt --criteria review/criteria.json --review review/review-1.json --master <master cv.md>
```

It stops if a criterion's quote is not in the posting or a verdict is missing: fix that first. A "meets" whose quote is not on the CV counts as unclear.

For each point not shown, must-haves first:

| The script says | Do |
|---|---|
| `add?` with a master CV line | If the line really answers it, bring it in, in place of a weaker bullet |
| `reword?` with a master CV line | The proof is on the CV but did not come across. Go back to what the master says: name the thing, what was done, the result |
| only listed | Show it in use, if a master line does. If none does, leave it in Skills and ask the user where they used it |
| `ask` | The master CV names the skill but no work done with it. Look in `answers.md`. If that has no example either, keep it in Skills and ask the user for one |
| `gap` | Leave it out. Think once about other words for it in the master CV, then list it for the user |

The lines are matched by words (shown after "has:"), so read them: a hit is not proof. Never write a line because the reviewer wants one. Everything in `workflows/apply.md` step 3 still holds: no new skill, number, scope or tool, and no skill moved from one job to another.

Then the skim. If "Reads as" is not the posting's role and level, fix the headline and the first bullets, within the real titles. If "Remembered" misses the best match, move it up. "Main doubt" is for the user to know. Answer it on the CV only with a fact. If the reviewer lists something missing from the criteria that matters, add it to the criteria.

Leave alone every line that already proves something. Rewriting it again makes it more generic, not better.

Run `cv_check.py` again as in step 4 of `workflows/apply.md`, and fix every error. Look at each `wrong-job` and `lost-limit` warning: the claim must be true as it is now written.

## 4. Once more at most

If nothing changed, stop. If something did, do step 2 with a **new** reviewer (never the first one, and do not mention the earlier review), save `review/review-2.json` and check it with `--previous review/review-1.json`.

"Lost since the last review" on a line you changed means the change did harm: undo it. On a line you did not change it is one reader differing from another, so leave it.

"Borderline" means both reviewers quoted the same line and disagreed. The script does not know which lines you edited. If you did not edit that line, your edits did not change the verdict, so do not report it as an improvement. If you did, treat it as the result of your edit.

A change that moved no verdict has not earned its place. Undo it if it cost something: a line that was there before, or the page limit. Keep it only when it is a plain correction to what the master CV says.

Then stop, whatever is left. What remains after two reviews is a gap in the experience, not in the wording.

## 5. Tell the user

- One line first: is this worth sending, and why. Worth sending: most must-haves are shown and none of the open ones is a hard requirement (a degree, a license, years). A stretch: say which must-haves are gaps. When a hard requirement or most must-haves are gaps, say so before writing the letter and the answers, and ask whether to go on. The choice is theirs.
- A table: Requirement, Verdict (✓ shown, ? unclear, ! only listed, ✗ gap), Proof or what is missing.
- What the review changed, one line per change. Name any line edited or undone after the last review, since no reviewer saw that version as a whole.
- The reviewer's main doubt, in one line.
- One ask for the gaps, joined with the one in `workflows/apply.md` step 2: "Not on your CV: Kubernetes. Have you used it anywhere?" A yes with a real example goes into the master CV first, then into this one.

A CV that was not made here works the same way. Without a master CV, skip the script's check: confirm by hand that each quote is on the CV, and only suggest changes, as questions.

## What keeps coming up

```
python scripts/cv_review.py gaps <tracker>/applications
```

It counts what past reviews asked for and did not find. Show it in the weekly review (`workflows/review.md`) from three reviewed applications on. A term that keeps coming back is either true and missing from the master CV (ask), or the most useful thing to learn or build next.
