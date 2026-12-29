# Workflow: review (weekly)

Run when the user asks for a review, stats, reply rates or what is working. Suggest it once a week.

Input: an optional period. If none is given, use the last 7 days. Also show totals for all time.

1. Read the Targets and Log tables. With a local tracker, or the Targets tab saved as a temporary CSV, get the numbers from the script rather than counting by hand, once for the period and once for all time:

   ```
   python scripts/reply_rates.py --targets <tracker>/targets.csv [--since 7]
   ```

   Rows whose Contact says "they wrote first" (a recruiter started them), and Replied or Interview rows with no Sent date, are listed apart by the script and are in none of its counts except follow-ups due. By hand, do the same.

   Count only what is in the tracker. If a number cannot be worked out from the data, say so instead of estimating.
2. Report:
   - **Funnel**: targets found, closed at the gate, sent, followed up, replied, interviews.
   - **Reply rate** by segment, by lead proof point and by contact channel (form only, email, LinkedIn, warm intro). Show the counts next to each rate, for example "1 of 4". Give a percentage only for 10 or more sent; under that, say there are too few to compare.
   - **Gate failures**: how many and the most common reasons.
   - **Overdue**: follow-ups past their date.
   - **Recruiters who wrote first**: list them apart, never in a reply rate or the funnel.
3. Give at most three recommendations, each tied to a number above. Under 10 sent, call it an early sign, not a pattern (for example "2 of 3 replies came from warm intros: ask for more intros").
4. Add one row to the Log table summarizing the review and the recommendations, then show the row.

Keep the whole report short enough to read in one minute.

## More like the one that answered

Run when a person at a company has replied (an automatic receipt does not count) and the user says yes to the offer, or when the user asks for companies like one that replied. Offer once per company. If the reply was a no, say so in the offer.

1. Note what is known about that company under four heads: size, product, tools, where they hire. Take it from its Targets row, its Hiring facts, the reply, its posting and its own site. Keep the source of each. A head with no source is "not known": never fill it from memory or a guess. Show this first.
2. Search for companies that share what is known, following `workflows/find.md` steps 2 and 3. Leave out every company already in the Targets table, whatever its status, Closed included. Suggest only a company with an open role that passed the gate.
3. Show at most five, as the table in `workflows/find.md` step 4 plus an **In common** column. Name each shared head with both facts and a link to the suggestion's source, for example "tools: both postings name Django". List only what a source says for both companies. A suggestion needs size, product or tools in common; where they hire alone is not enough, since every company that passed the gate shares it. If none qualifies, say so.
4. Add rows to the Targets table as in `workflows/find.md` step 5, with what is in common in the Hook column. Do not look up contacts or draft messages here.
