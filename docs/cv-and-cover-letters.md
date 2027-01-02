# CVs, cover letters and receipts

[← Back to the README](../README.md)

## How a CV is made

The apply workflow writes a CV for one posting from your **master CV** (every true bullet, kept in your tracker), then checks it before you see it:

- **Facts only from the master.** It chooses and orders your bullets and uses the posting's words where the fact is the same ("Postgres" to "PostgreSQL"). It never adds a skill, number or title. When the posting asks for something you don't have, it's left out and listed for you at the end.
- **ATS parsing.** One column, standard headings, contact details in the body, no tables, images or icons. Rendered to a real text PDF (selectable text in reading order, never an image), or to .docx with real Word styles when a form asks for Word.
- **Keywords.** The posting's must-have terms are checked against the CV. A missing term that is in your master CV is an error (add it). One that isn't is a gap, and it's listed for you.
- **A cover letter only when the form has a place for it.** The form is read first, optional fields included, on Ashby, Greenhouse, Lever, Recruitee and Workable. Other sites are opened in the browser, or you are asked. The letter opens with the match, answers the posting's main requirements in 150 to 250 words, and has the same header as your CV. If the form says not to use AI, you still get your answers, with a caution that quotes the form.
- **No filler.** "Results-driven", "proven track record", "I am confident that", hedged years and the like are errors, in the CV and the cover letter.
- **No invented numbers.** Every number in the CV must be in your master CV. Every number in a cover letter or message must be in your master CV, profile or the posting (`--source`). Anything else is an error. The cover letter's other claims are each traced to a master CV line before it is rendered.

- **Nothing grows while tailoring.** Titles, companies and dates must match your master CV exactly. A skill or number under the wrong job, or a dropped "pre-release", is flagged.
- **Nothing that raises a doubt.** A must-have skill that is only listed, two jobs over the same months, and a name on the form that isn't on the CV are flagged. They can look like a made-up CV, even when all of it is true.
- **Answers start from your words.** Before writing a letter or a long answer, it asks up to three short questions. Rough notes in any language are enough, and you can skip them. [Why](how-screening-works.md#what-you-write)
- **Judged cold.** A separate reviewer reads the finished CV before you do. See below.

No tool can promise an ATS "pass", since every company configures its own. These checks cover what decides it in practice.

## The judge

The agent that writes your CV knows what you have done, so it sees proof in lines that don't show it. The judge doesn't. It is a separate agent that gets the posting, a short list of criteria and the CV, and nothing else.

1. **Criteria** come from the posting alone, each tied to a sentence in it.
2. **The reviewer** skims the CV, then marks each criterion as met, unclear or missing, with the line that proves it.
3. **`cv_review.py`** checks that every quote is really on the CV, then looks in your master CV for what was not found.
4. **Only true fixes go in.** What your master CV doesn't back stays out, and you are told.
5. **One more review at most**, by a new reviewer. A fix that hid something is undone.

```text
$ python skills/job-outreach/scripts/cv_review.py check --cv cv.md --posting posting.txt \
    --criteria review/criteria.json --review review/review-1.json --master job-outreach-tracker/cv.md
Must-haves  1 of 3 shown
✓ Builds backend services in Python (c1, shown)
✗ Has run services on Kubernetes (c2, not found)
    gap: no master CV line has Kubernetes
! Has run services on a cloud platform (c3, only listed)
    named, but no line shows it in use
    add?    Containerized 6 services with Docker and moved them to AWS ECS and RDS.

Reads as: Backend engineer, about 3 years, payments
Main doubt: nothing shows Kubernetes
Must-haves not shown: 2. With a master CV line to read: 1. With none: 1.
```

`cv_review.py gaps <tracker>/applications` counts what your reviews keep finding missing: either something true that your master CV lacks, or the most useful thing to learn next.

<details>
<summary>Why it works this way</summary>

- **Criteria and quotes, not a score.** Ashby's AI review marks each criterion a recruiter wrote as [meets, does not meet or undecided](https://docs.ashbyhq.com/ai-assisted-application-review), with its reasoning. Greenhouse sorts applicants by a [few weighted skills](https://support.greenhouse.io/hc/en-us/articles/41396009937307-Talent-Matching) and says it never rejects on its own. In both, the employer sets the criteria, so a match score from any outside tool is a guess.
- **The reviewer never sees the master CV.** Models [struggle to correct their own reasoning](https://arxiv.org/abs/2310.01798) without outside feedback, and [prefer CVs written by the same model](https://arxiv.org/abs/2509.00462). So the reviewer starts fresh and is asked for evidence, not for an opinion of the writing.
- **Fixes come only from the master CV.** In one simulation, AI rewriting raised the match with the posting by 24 to 48%. With the unsupported sentences corrected, [less than 1% was left](https://arxiv.org/abs/2612.05930). In a test of AI hiring tools, CV improvement included, instructions alone still left [a made-up claim in half of the outputs](https://arxiv.org/abs/2608.26171), which is why scripts check too.
- **Two reviews, then stop.** In that first simulation, most of the change came from the first rewrite, while CVs for the same job kept growing more alike.
- **People disagree.** Two recruiters shown the same CV [agreed on whether to interview 64% of the time](https://interviewing.io/blog/are-recruiters-better-than-a-coin-flip-at-judging-resumes) (76 recruiters, by an interview practice company). A clean review is not a promise.

</details>

<details>
<summary>Why these format choices</summary>

- **Layout matters more than file type.** Multi-column layouts, tables and text boxes scramble the reading order in both PDF and Word. Headers and footers are often not read at all, so contact details go in the body ([Jobscan](https://www.jobscan.co/blog/20-ats-friendly-resume-templates/), [Santa Clara University career center](https://www.scu.edu/careercenter/toolkit/job-scan-common-ats-resume-formatting-mistakes/)).
- **Text PDF by default, .docx for Taleo and iCIMS.** Greenhouse, Lever, Ashby and Workday parse text-based PDFs well. Taleo and older iCIMS setups handle plain Word files more reliably. The workflow picks the format from the application link ([HRLens](https://www.hrlens.io/articles/pdf-or-word-resume-for-ats), [ATSGrade](https://www.atsgrade.com/blog/resume-file-format-pdf-vs-docx-ats-2026)). The failure case is an image-only PDF, which yields no text, so the renderer only writes real text.
- **Standard headings, one date format, standard fonts at 10 to 12 pt.** The PDF uses Helvetica, with a Unicode map on each font so every parser reads characters such as ·, ’ and é exactly. Contact links are clickable.
- **Length.** For entry-level candidates, shorter CVs win more interviews in [Jobscan's data](https://www.jobscan.co/blog/page-length-is-not-what-recruiters-say-they-prefer/). Recruiters reading finalists spend longer on two pages ([ResumeGo study](https://www.fastcompany.com/90271521/are-one-page-or-two-page-resumes-better)). Hence one page under 5 years of experience and at most two otherwise.
- **Cover letters: short, specific, matching.** In [ResumeGo's field experiment](https://www.resumego.net/research/cover-letters/) (7,287 applications, 2019 to 2020), a letter tailored to the job got 53% more callbacks than no letter, and a generic one far less. In its survey, 84% of recruiters spend under a minute on a letter, and poor writing and generic text hurt far more than formatting. ResumeGo sells resume services, and the study predates AI-written letters. The same header as the CV, a full date and a named recipient follow university career centers ([Boston University](https://careers.bu.edu/resources/cover-letters/), [Boston College](https://bc.edu/bc-web/offices/studentaffairs/sites/careers/prepare/cover-letter.html)).
- **Checked with a real parser.** Generated PDFs were extracted with [pypdf](https://pypi.org/project/pypdf/): all text in reading order, every character exact, all links found.

</details>

```bash
python skills/job-outreach/scripts/cv_check.py cv.md --keywords "Python, PostgreSQL, AWS" --master job-outreach-tracker/cv.md --years 3 --lead "Checkout service"
python skills/job-outreach/scripts/lint_message.py --channel cover --years 3 cover-letter.md
python skills/job-outreach/scripts/render.py cv.md -o Sam-Rivera-CV-Ferncroft.pdf     # or .docx, --style classic
python skills/job-outreach/scripts/render.py cover-letter.md --cv cv.md -o Sam-Rivera-Cover-Letter-Ferncroft.pdf
python skills/job-outreach/scripts/form_fields.py https://jobs.ashbyhq.com/<company>/<job>   # what the form asks for
```

`--lead` names the proof you lead with. If it is a personal project and your paid work shows as much of the posting, the check names the job to lead with instead.

See [`example-cv.md`](../skills/job-outreach/examples/example-cv.md) and [`example-cover-letter.md`](../skills/job-outreach/examples/example-cover-letter.md).

## Receipts page: proof for every claim

For the one or two jobs you want most, the apply workflow can make a one-page PDF with each claim next to a link that proves it, plus one real thing you noticed in their product. `check_receipts.py` checks the page before you send it:

```text
$ python skills/job-outreach/scripts/check_receipts.py receipts.md
✓ Checkout service: handles about 40,000 orders a month
  opens, numbers found  https://example.com/paylane-case-study
! Invoice importer: cut import time by 35%
  opens, but 35% is not on the page  https://example.com/importer
✗ Webhook tester: open source, used by 3 teams
  does not open (HTTP 404)  https://example.com/webhook-tester

✓ 1 proven  ! 1 to check by eye  ✗ 1 to fix
```

It opens each link signed out, as the reader would, so it also catches pages behind a login. It exits with code 1 if anything needs fixing.
