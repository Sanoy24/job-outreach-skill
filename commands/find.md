---
description: Find new job targets that match your profile and run them through the eligibility gate
argument-hint: "[role, location or segment]"
---

Use the job-outreach skill to find new targets.

Focus: $ARGUMENTS

If the focus is empty, use the segments and hard filters from my profile.

1. Read `profile.md` and the Targets table first. Skip any company and role already in the tracker, including Closed ones.
2. If `companies.csv` exists next to my profile, run the skill's board fetch script on it first (see "Finding targets"), using the focus and my profile's filters as `--title`, `--exclude` and `--location` keywords, and `--targets` pointing at my Targets CSV if I use one. If my profile lists HN "Who is hiring" queries, run the skill's HN helper script with `--profile` and `--targets`, adding the focus as an extra `--query`. Then search the other sources in "Finding targets". Confirm every posting on the live job board, not an aggregator copy.
3. Run each new posting through Step 1, the eligibility gate. Stop at 10 postings checked.
4. Show the results as one table: Company, Role, Link, Eligibility (pass or fail with the reason), Segment. Passes first.
5. Add the rows to the Targets table: passes as To research, fails as Closed with the reason in notes. Tell me what was written.
6. Ask which passing target to take through steps 2 to 4.

Do not look up contacts or draft messages in this command.
