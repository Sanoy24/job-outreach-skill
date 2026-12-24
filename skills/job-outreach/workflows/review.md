# Workflow: review (weekly)

Run when the user asks for a review, stats, reply rates or what is working. Suggest it once a week.

Input: an optional period. If none is given, use the last 7 days. Also show totals for all time.

1. Read the Targets and Log tables. With a local tracker, or the Targets tab saved as a temporary CSV, get the numbers from the script rather than counting by hand, once for the period and once for all time:

   ```
   python scripts/reply_rates.py --targets <tracker>/targets.csv [--since 7]
   ```

   Count only what is in the tracker. If a number cannot be worked out from the data, say so instead of estimating.
2. Report:
   - **Funnel**: targets found, closed at the gate, sent, followed up, replied, interviews.
   - **Reply rate** by segment, by lead proof point and by contact channel (form only, email, LinkedIn, warm intro). Show the counts next to each rate, for example "1 of 4". Give a percentage only for 10 or more sent; under that, say there are too few to compare.
   - **Gate failures**: how many and the most common reasons.
   - **Overdue**: follow-ups past their date.
3. Give at most three recommendations, each tied to a number above. Under 10 sent, call it an early sign, not a pattern (for example "2 of 3 replies came from warm intros: ask for more intros").
4. Add one row to the Log table summarizing the review and the recommendations, then show the row.

Keep the whole report short enough to read in one minute.
