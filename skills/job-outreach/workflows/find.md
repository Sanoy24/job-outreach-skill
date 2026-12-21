# Workflow: find (new targets)

Run when the user asks to find roles, targets or companies.

Input: an optional focus (a role, location or segment). If none is given, use the segments and hard filters from the profile.

1. Read `profile.md` and the Targets table first. Skip any company and role already in the tracker, including Closed ones.
2. Search, in this order:
   - If `companies.csv` exists next to the profile, run this skill's board fetch script on it (see "Finding targets" in SKILL.md). Use the focus and the profile's filters as `--title`, `--exclude` and `--location` keywords, and pass `--targets` if the tracker is a CSV.
   - If the profile lists HN "Who is hiring" queries, run this skill's HN helper script with `--profile` and `--targets`, adding the focus as an extra `--query`.
   - Then the other sources in "Finding targets".

   Confirm every posting on the live job board, not an aggregator copy.
3. Run each new posting through Step 1, the eligibility gate. Stop at 10 postings checked.
4. Show the results as one table: Company, Role, Link, Eligibility (pass or fail with the reason), Segment. Passes first.
5. Add the rows to the Targets table: passes as To research, fails as Closed with the reason in notes. Say what was written.
6. Ask which passing target to take through steps 2 to 4.

Do not look up contacts or draft messages in this workflow.
