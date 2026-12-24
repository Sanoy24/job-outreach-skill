# Workflow: find (new targets)

Run when the user asks to find roles, targets or companies.

Input: an optional focus (a role, location or segment). If none is given, use the segments and hard filters from the profile.

1. Read the Profile and Targets tables first. Skip any company and role already in the tracker, including Closed ones.
2. Search, in this order:
   - If the tracker has a Companies table, run this skill's board fetch script on it (see "Finding targets" in SKILL.md). Use the focus and the Profile's filters as `--title`, `--exclude` and `--location` keywords, and pass `--targets`. Pass `--profile` (a local tracker) so postings not open to the user's location or visa status are dropped before anything else, with `--format json` to read each verdict's quoted evidence. Pass `--snapshot <tracker>/board-history/` (a local tracker) to save the run and flag stale, reposted and talent-pool postings.
   - If the Profile lists HN "Who is hiring" queries, run this skill's HN helper script with them and `--targets`, adding the focus as an extra `--query`.
   - Then the other sources in "Finding targets".

   Confirm every posting on the live job board, not an aggregator copy.
3. Run each new posting through Step 1, the eligibility gate. Postings from other sources go through `scripts/eligibility.py` too. Stop after 10 postings checked, counting the ones that turn out closed or failing. Say how many more leads are left, and how many the checker dropped as not open to the user.
   - If a source needs the user's login (for example YC's Work at a Startup), say so, give the link, and continue with public sources.
4. Show the results as one table: Company, Role, Link, Eligibility (pass or fail with the reason), Real? (the radar's verdict and reason, when it ran), Segment. Passes first, fresh before aging.
5. Add the rows to the Targets table: passes as To research, gate fails as Closed with the reason in notes, so later searches skip them. Likely ghosts go in as Closed with "likely ghost:" and the radar's reason, unless the user wants them. Do not add postings that were already gone (404 or closed). List those in one line. Put the radar's verdict and reason in the Ghost check column. If an older tracker does not have that column, add it at the end, after asking. Say what was written.
6. Name the best one or two passing targets and why, and ask which to take through steps 2 to 4. The aim is a few good applications, not many.

Do not look up contacts or draft messages in this workflow.
