# Workflow: profiles (be found)

Run when the user wants recruiters to find them, asks to check or improve their LinkedIn, GitHub or portfolio, or wants to post themselves as looking for work. Offer it once when a tracker has 20 or more sent applications and no interview.

Why: an application waits in a pile, and recruiters who search come to the user. In [Gem's hiring data](https://www.gem.com/resource/tech-hiring-guide), engineers a recruiter wrote to first were hired about 8 times as often per person as those who applied. They were also picked by hand, so never promise that from a better profile.

The user's accounts are theirs: never log in, create an account, or change or post anything for them. Give finished text to paste.

## 1. Read what is public now

- **LinkedIn**: never open or scrape it. Ask the user to open their own profile, select all, copy and paste it here, and save that as `linkedin.txt` in a temporary folder. A PDF from "Save to PDF" works too, when you can read its text.
- **Portfolio**: open it and save its text as `portfolio.txt`.
- **GitHub**: the script reads it by user name from the Profile's Links.

```
python scripts/profile_check.py --master <tracker>/cv.md --profile <tracker>/profile.md --linkedin linkedin.txt --page portfolio.txt --github <user>
```

Leave out what does not exist. It reports a name, job or date that differs from the CV, kinds of work no page names, missing skills, numbers the CV does not have, and empty fields. It cannot see GitHub pins, pictures or the LinkedIn settings: ask about those once. Without Python, compare the same things by hand.

Each finding is a question, not an order. A difference can be right: an old job left off on purpose, or a number that is newer on the page. A CV may be tailored, so compare with the master CV only.

## 2. One line that covers every target

A CV changes with each job. A public profile cannot: everyone sees the same one. So it has to be true for all the roles in the Profile's Targets, and never argue against any CV the user sends. Do not narrow the user to one kind of role.

Write it from the master CV: what they do, in the words recruiters search for, then the strongest paid proof. For example: "Backend and full-stack engineer: payments and AI tools. Python, TypeScript, PostgreSQL."

Then give only the texts that need a change, each in its own code block with its limit:

| Where | Limit | What goes in |
|---|---|---|
| LinkedIn headline | 220 characters | the line above, main skills, "open to remote or relocation" if true |
| LinkedIn About, first 2 lines | about 200 characters | the strongest paid result with its number; the rest is hidden behind "see more" |
| LinkedIn skills | the user picks the top ones | skills the CV shows in use, most wanted by their targets first |
| LinkedIn jobs | - | the same titles, companies and dates as the CV |
| GitHub bio | 160 characters | the same line, shorter, and the city with its UTC offset |
| GitHub pins | 6 | the repos that prove the targets, each with a description |
| Portfolio, first screen | - | the same line, contact, and what they are open to |

Facts only from the Profile and the CV ("Facts allowed in messages" in SKILL.md). Lint each with `--channel form --profile <tracker>/profile.md --source <tracker>/cv.md`. Save them as `profile-texts.md` in the tracker and give its full path.

Mention once: on LinkedIn, "Open to work" can be shown to recruiters only or to everyone, and the city and job titles set there decide who finds them. If the user is employed, the recruiters-only setting is still no guarantee that their employer does not see it.

## 3. Places where companies search

Name the two or three that fit the Targets, with what to fill in, and let the user decide. Check on the site that it takes people in the user's country before recommending it, and say when it does not say.

- **Work at a Startup** (Y Combinator) and **Wellfound**: startups read profiles and write first.
- **Himalayas**: remote companies, with a public profile by country.
- **Talent networks** (Andela, Turing, Toptal and others): read the current entry rules first. Several ask for more years than they seem to, or do not count freelance work. Skip one the user does not meet, and say which rule.

## 4. The monthly Hacker News thread

"Ask HN: Who wants to be hired?" opens once a month. Some people are hired through it, but hundreds post, so it is 15 minutes a month and not a plan.

```
python scripts/hn_hiring.py --wanted
```

It gives this month's link, or says the thread is not up yet. Fill in the thread's own format with facts from the Profile:

```text
Location: Nairobi, Kenya (UTC+3)
Remote: Yes
Willing to relocate: Yes, with visa sponsorship
Technologies: Python, TypeScript, PostgreSQL, Django
Résumé/CV: https://example.com/ada-cv.pdf
Email: ada@example.com
```

Under it go two or three sentences. Hacker News [asks people not to post text written or edited by AI](https://news.ycombinator.com/newsguidelines.html), and readers there notice. So give three facts worth using (the strongest paid work with its number, one project, what they look for) and let the user write the sentences. Say the rule once. If they still want a draft, write it.

- The email and CV link become public for good. Suggest an address they can drop later, and a CV without phone number and street.
- Post once a month, never the same text in other threads.
- **Fake offers follow.** People who posted there have been sent [coding tests with malware](https://news.ycombinator.com/item?id=50516303). Every message that mentions the post goes through `workflows/recruiter.md`, and every test through its take-home check before it is opened.

## 5. Record it

After a yes, add one Log row with what was changed, and two Actions: "Post in the Hacker News thread", Due = the first working day of next month, and "Check my public profiles again", Due = in 3 months. When someone writes first because of a profile, follow `workflows/recruiter.md`: it marks the row "they wrote first", so the weekly review can show whether this works.
