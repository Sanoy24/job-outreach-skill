# How application screening works

[← Back to the README](../README.md)

What happens between "Submit" and a person reading your application, as far as the companies that make these systems say, and what the skill does about it. Checked in January 2027. Every company sets up its own system, so nobody outside can tell you which of these a given employer uses.

**In short:** the question you answered "no" to, the age of the posting and the lack of a person who knows you usually matter more than the wording of your CV. There is no hidden score to beat.

## What can reject you without a person

**Answers to form questions.** This is the automatic rejection that is documented. In Ashby, a company can set [rules on form answers](https://docs.ashbyhq.com/auto-reject-applications), such as a "no" to work permission, checked once, when you submit. Greenhouse has similar rules for custom questions. An application through a link the company sent you (an "application request link") is not checked against them in Ashby.

**Limits on applications.** An Ashby customer can [limit](https://docs.ashbyhq.com/application-limits) how many times one person applies, or block a new application after a rejection.

What the skill does:
- `form_fields.py` lists the questions that could be used this way, before you write anything.
- When a truthful answer may rule you out, or the posting doesn't say where they hire, it suggests asking the recruiter or manager first. It never suggests a false answer.
- It picks one role per company at a time.

## What AI does with your CV

| System | What its maker says |
|---|---|
| Ashby | [Marks each criterion](https://docs.ashbyhq.com/ai-assisted-application-review) a recruiter wrote as meets, does not meet or undecided, with reasons. Recruiters can sort by the share that is met |
| Greenhouse | [Sorts applicants](https://support.greenhouse.io/hc/en-us/articles/41131886674075-Talent-Matching-FAQ) into groups from strong to limited match, from the CV alone: skills, titles, years, dates, past employers. It does not reject by itself |
| Workable | [Compares the CV with the requirements](https://resources.workable.com/backstage-at-workable/screening-assistant) by meaning, not only by exact words |

None of these rejects you by itself, but with hundreds of applicants, the bottom of a sorted list may never be opened.

What the skill does: it checks that each must-have is shown in a bullet, not only listed under Skills, and has a [separate reviewer](cv-and-cover-letters.md#the-judge) mark your CV criterion by criterion, as these tools do.

## What looks like a fake applicant

Companies now get many made-up applications, so some systems look for them.

- **Connection and contact details.** Ashby checks [device, IP address, email and phone](https://docs.ashbyhq.com/candidate-fraud-detection-overview-and-admin-settings); a flag is for a person to review. Greenhouse counts [an address from a data center](https://support.greenhouse.io/hc/en-us/articles/44681941657243), as many VPNs have, as a high risk, and a device time zone that doesn't match your stated location as a weak sign.
- **The CV itself.** Ashby's [advice to recruiters](https://www.ashbyhq.com/blog/recruiting/candidate-fraud) names timelines that don't add up, vague work history and copied wording.

What the skill does: it flags two jobs over the same months and a name on the form that isn't on your CV, and asks you to turn off a VPN before a form is filled in. Use one full name on your CV, the form and LinkedIn.

## What you write

Ashby's recruiters describe adding [a criterion of their own](https://www.ashbyhq.com/blog/recruiting/candidate-fraud): how similar an answer is to AI-generated answers to the same question. So the risk is an answer like everyone else's: the same opening, the same points, the same order.

What the skill does: it asks for your rough words first, in any language, and builds the answer on them. Then it compares the draft with what any AI would say from the posting and an ordinary CV, and rewrites it if they match. It doesn't try to hide that AI helped. If a form says not to use AI, you see that line and decide.

## Recorded and AI interviews

- **HireVue** says its scoring ["relies only on what is said by the candidate"](https://www.hirevue.com/wp-content/uploads/2025/10/HV_2025_AI-Explainability-Statement.pdf), from a transcript, and uses no video analysis. Its models copy how trained people rate answers. The hiring company decides what happens with the result, and low results may not be viewed.
- **Ashby's AI Interviewer** gives the recruiter a recording and transcript, and [shows](https://docs.ashbyhq.com/candidate-experience-with-ai-interviewer) when you leave the tab or wait more than 60 seconds before starting an answer. A person decides.

So say the skill out loud, then what you did and what came of it. The interview workflow practises this with you.

## What the numbers say

- In Ashby's data, [40% of referred applicants](https://www.ashbyhq.com/talent-trends-report/reports/referrals) got an interview, far more than people who applied on their own.
- One company got [7,500 applicants for three roles](https://www.ashbyhq.com/blog/recruiting/candidate-fraud) in two to three days, which is why newer postings come first here. "Late after 14 days" is a rule of thumb, not a measured cutoff.
- In a simulation, AI models [preferred CVs written by the same model](https://arxiv.org/abs/2509.00462). You can't see which model an employer uses, so there is nothing to act on.
- When many employers use the same screening tool, the same people can be [turned down everywhere](https://digitaleconomy.stanford.edu/publication/algorithmic-monocultures-in-hiring/). In one study of 3 million applicants, this happened to 4% of those with 10 applications. A row of rejections doesn't have to be about you, and a person who reads your work is a way around it.

Most of this comes from the vendors themselves, who describe their own products. Treat it as what they say, not as proof.
