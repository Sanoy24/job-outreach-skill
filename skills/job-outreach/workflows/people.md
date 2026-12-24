# Workflow: people (who to contact at a company)

Run when the user asks who to contact, message or ask for a referral at a company, and for Step 3 of the pipeline.

Input: a company, and the role if there is one. If the company is missing, ask for it. The user should not have to supply anything else.

1. Check the Targets table. If the company already has a contact, show that one first, and search again only if the user wants someone else.
2. Decide who to look for, from the role:
   - **The lead**: runs the team the role is in (engineering manager, head of engineering). At a company of up to about 30 people, the technical founder or CTO.
   - **A teammate**: does the same job on that team. Often the most likely to answer, and can refer.
   - **The recruiter**: hires for that function.
3. Search. This should take a minute or two: run the first searches at the same time, use at most 8 searches and page loads in total, and stop as soon as each kind has a good match. Two good people now beat three perfect ones later.
   - The posting itself. Some name the hiring manager or recruiter.
   - The company's team, about or handbook page.
   - Web search limited to linkedin.com, one search per kind: `<company> engineering manager`, `<company> backend engineer`, `<company> technical recruiter`. Add the team, product or country from the posting to narrow it.
   - For developer companies, the public members of their GitHub organization.
4. Check each person before showing them:
   - Use only profile links (`linkedin.com/in/...`) that appeared in a result or on a page. Never build one from a name.
   - When the company's page names the right person but no profile turns up, search once for their name and the company. If that fails too, show them with a LinkedIn people search link (below) and say it is a search, not their profile.
   - The result must say they work there now. Drop anyone with a sign of having left: "former", "ex-", a newer job, a post about their last day.
   - Make sure it is the right company when the name is common.
   - ✓ means a second source agrees, such as the company's own page or a post from the last year. ? means only one search result says so.
   - Do not open LinkedIn pages with a script or sign in to LinkedIn. Search results are enough, and the user sees the full profile when they click.
5. Show at most 3 people, best first:

   | | Who | Role | Why them |
   |---|---|---|---|
   | ✓ | [Ada Okafor](https://www.linkedin.com/in/example) | Engineering Manager, Payments | Runs the team this role is in (company team page) |

   Then say in one line who to contact first and why. Add the company's LinkedIn People page when its address was seen in a result (`linkedin.com/company/<name>/people/`): signed in, the user can see there whether they share a connection with anyone.
6. Give a ready connection note for the first person, written and linted as Step 4 describes (`--channel note`). They are a stranger, so the note does not ask for a referral. Say that once they accept, you will write the message that does. If there is an open role, remind the user to apply first.
7. Once the user picks someone, write the name, channel and profile link to the target's Contact column.

If nobody can be confirmed, say so and give a LinkedIn people search the user can open: `https://www.linkedin.com/search/results/people/?keywords=<company>%20<title>`. Never fill the gap with a guess.

Contact one person per company at a time. The others in the table are alternatives, not a mailing list.
