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

No tool can promise an ATS "pass", since every company configures its own. These checks cover what decides it in practice.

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
python skills/job-outreach/scripts/cv_check.py cv.md --keywords "Python, PostgreSQL, AWS" --master job-outreach-tracker/cv.md --years 3
python skills/job-outreach/scripts/lint_message.py --channel cover --years 3 cover-letter.md
python skills/job-outreach/scripts/render.py cv.md -o Sam-Rivera-CV-Ferncroft.pdf     # or .docx, --style classic
python skills/job-outreach/scripts/render.py cover-letter.md --cv cv.md -o Sam-Rivera-Cover-Letter-Ferncroft.pdf
python skills/job-outreach/scripts/form_fields.py https://jobs.ashbyhq.com/<company>/<job>   # what the form asks for
```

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
