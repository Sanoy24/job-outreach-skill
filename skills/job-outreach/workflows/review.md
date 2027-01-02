# Workflow: review (weekly)

Run when the user asks for a review, stats, reply rates or what is working. Suggest it once a week.

Input: an optional period. If none is given, use the last 7 days. Also show totals for all time.

1. Read the Targets and Log tables. With a local tracker, or the Targets tab saved as a temporary CSV, get the numbers from the script rather than counting by hand, once for the period and once for all time:

   ```
   python scripts/reply_rates.py --targets <tracker>/targets.csv [--since 7]
   ```

   With `--since`, the targets found and those closed before sending are still counted for all time, and the script says so: most rows have no date for them.

   Rows whose Contact says "they wrote first" (a recruiter started them), and Replied or Interview rows with no Sent date, are listed apart by the script and are in none of its counts except follow-ups due. By hand, do the same.

   The script also says whether the number of interviews means anything yet, always over all time: "too early to judge", "lower than usual" or "in the usual range". Only applications sent 14 or more days ago count, because younger ones have hardly had time for an answer. The usual range (3.5 to 6 in 100) comes from [people who track their search in one app](https://huntr.co/research/job-search-trends-q2-2026), mostly in North America, so call it rough.

   Count only what is in the tracker. If a number cannot be worked out from the data, say so instead of estimating.
2. Report:
   - **Funnel**: targets found, closed at the gate, sent, followed up, replied, interviews.
   - **Reply rate** by segment, by lead proof point and by contact channel (form only, founder email, email, LinkedIn, warm intro). Show the counts next to each rate, for example "1 of 4". Give a percentage only for 10 or more sent; under that, say there are too few to compare.
   - **Founder emails against form only**, once any founder email was sent: the two rates side by side. The script prints this line, and says "too few to judge" until both have 10 sent. Above that, still add that it is not proof: these companies were smaller, newer and picked by hand.
   - **Timing and eligibility**: replies by how long after posting the application went out, and by whether the location was confirmed first. The script prints both tables. These show what to change next week: newer postings, or asking before applying. A reply that was a rejection counts as a reply here, so say how many of them were (`rejected` in the JSON).
   - **Is it working?** The verdict above, first and in one line. "Too early": say so plainly, and do not recommend changing the CV, the roles or the proof points because nothing has come yet. "Lower than usual": look first at which jobs were picked (age, location, level), then at the top of the CV. Applying to several kinds of role is fine; never call it a problem by itself.
   - **Gate failures**: how many and the most common reasons.
   - **Overdue**: follow-ups past their date.
   - **What the CVs keep missing**, with a local tracker and three or more judged applications: `python scripts/cv_review.py gaps <tracker>/applications` (`workflows/judge.md`). At most three terms, and ask whether any is true and only missing from the master CV.
   - **Recruiters who wrote first**: list them apart, never in a reply rate or the funnel.
3. Give at most three recommendations, each tied to a number above. Under 10 sent, call it an early sign, not a pattern (for example "2 of 3 replies came from warm intros: ask for more intros").
4. Ask one question: **"What did you finish this week?"** Say they can skip it. Ask it in every review, also after they are hired and when there is nothing new to report. It should take two minutes.
5. Add one row to the Log table summarizing the review and the recommendations, then show the row. If they answered step 4, end "What happened" with `Finished:` and their answer in their own words, and say it is saved in the Log table (local: the full path of `log.csv`). If they skipped, write nothing about it and do not ask again.
6. If they answered, follow "Lines for the master CV" below.

Keep the whole report short enough to read in one minute.

## Lines for the master CV

The master CV is `cv.md` in a local tracker, or the document named "Job outreach CV". If there is none, say the answer is saved in the Log and stop (`workflows/init.md` builds one).

1. Propose at most two lines, using only what the answer says: no added number, tool, scope or result. If nothing in it belongs on a CV, say so and stop. If a line needs a fact the answer lacks (which project or job it was, a number), ask once, never guess. Without a reply, write the line without it or leave it out. Numbers go in only if the user gave them.
2. Check the lines before showing them. Save the answer, with anything they added when asked, as a temporary `answer.txt`, and only the proposed lines, one `- ` bullet each, as a temporary `lines.md`:

   ```
   python scripts/lint_message.py --channel form --source answer.txt lines.md
   ```

   Do not add the master CV or profile as sources: the lines must hold up against the answer alone. Fix every error, and each warning or keep the line with a reason. The script checks numbers and wording, not other facts, so compare every name, tool and result with the answer yourself. Without Python, do all of this by hand.
3. Show the lines and where each would go (the job or project heading), and ask whether to add them. Write only after a yes, only the lines they approved, and change nothing else in the CV. A line they edit is checked again, with their new words added to `answer.txt`. A new job or project heading needs its title, name and dates from the user, shown with the lines.
4. Say what was written and give the full path or document name. If the write fails, show the lines for them to paste.

## More like the one that answered

Run when a person at a company has replied (an automatic receipt does not count) and the user says yes to the offer, or when the user asks for companies like one that replied. Offer once per company. If the reply was a no, say so in the offer.

1. Note what is known about that company under four heads: size, product, tools, where they hire. Take it from its Targets row, its Hiring facts, the reply, its posting and its own site. Keep the source of each. A head with no source is "not known": never fill it from memory or a guess. Show this first.
2. Search for companies that share what is known, following `workflows/find.md` steps 2 and 3. Leave out every company already in the Targets table, whatever its status, Closed included. Suggest only a company with an open role that passed the gate.
3. Show at most five, as the table in `workflows/find.md` step 4 plus an **In common** column. Name each shared head with both facts and a link to the suggestion's source, for example "tools: both postings name Django". List only what a source says for both companies. A suggestion needs size, product or tools in common; where they hire alone is not enough, since every company that passed the gate shares it. If none qualifies, say so.
4. Add rows to the Targets table as in `workflows/find.md` step 5, with what is in common in the Hook column. Do not look up contacts or draft messages here.
