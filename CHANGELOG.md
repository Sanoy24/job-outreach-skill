# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- `/job-outreach:profiles`: checks that your LinkedIn, GitHub and portfolio match your CV and name the kinds of work you want, gives you text to paste, and finds the monthly Hacker News thread for people looking for work. It never logs in or posts.
- `profile_check.py`, the check behind it, and `hn_hiring.py --wanted`.
- Reply rates say whether your number of interviews means anything yet: too early to judge, lower than usual, or in the usual range. Rejections are counted apart from other replies.
- CV check: with `--lead`, a warning when a personal project leads although your paid work shows as much of the posting. Also when Projects come before Experience, or a stronger bullet stands lower down.

### Changed
- An email straight to a founder can get a second follow-up, 7 days after the first. Everything else still gets one.
- Messages, letters and CVs lead with paid work when it shows the same thing as a personal project.

## [3.11.0] - 2027-01-02

### Added
- `job_feeds.py`: every search now also reads public job feeds (Arbeitnow, Himalayas, Jobicy), so it finds jobs at companies you don't watch, without a link from you. Jobs that suit your level, location and skills come first, and it says what it left out.
- `posted_date.py` reads the date the company itself posted a job. Searches use it to decide what is late, since a feed can show an old job as new.
- Profile: "Languages spoken", so postings in other languages are left out.

## [3.10.0] - 2027-01-02

### Added
- [How application screening works](https://github.com/Sanoy24/job-outreach-skill/blob/main/docs/how-screening-works.md): what Ashby, Greenhouse, Workable and HireVue say they check, with sources.
- Ask before applying: when it is unclear whether a company can hire you, or a truthful form answer may rule you out, the next step is a short question to the recruiter or manager, with a date to stop waiting.
- `form_fields.py` lists the questions a company can set to reject on, and the ones that need a written answer.
- Your words first: before a letter or a long answer, you are asked up to three short questions. You can skip them.
- CV check: warnings for a must-have skill that is only listed, for two jobs over the same months and, with `--answers`, for a name on the form that is not on the CV.
- Reply rates by how soon after posting you applied, and by whether the job was confirmed open to you.
- Interview prep covers recorded and AI interviews.

### Changed
- Shortlist: a job posted over 14 days ago is marked late, and a Ready job with nobody looked up asks for a person first.
- Searches start with the last week's postings.
- Before a form is filled in, you are asked to turn off a VPN.

## [3.9.1] - 2027-01-02

### Changed
- `/job-outreach:founder-email` finds the companies itself: up to three small startups with a fresh posting open to you. You no longer need to name one.

## [3.9.0] - 2027-01-02

### Added
- `/job-outreach:founder-email`: for a fresh posting at a small startup, an email to the founder next to the normal application. It rests on one true thing found in their product, with saved evidence and a published address. You confirm the claims and send it.
- The weekly review compares reply rates for founder emails and form-only applications, and says when there are too few to judge.

### Fixed
- "Already in your tracker" no longer matches two companies that share only a note in brackets, such as "(Remote)", or jobs that share only a title in their link, and it leaves out logged scam messages. It no longer stops you from applying to a job you saved yourself or answering a recruiter, and for a closed job it shows why it was closed, from the notes too.
- A session opened inside the tracker's folder finds the tracker there.
- `eligibility.py` still gives its verdict when `targets.csv` cannot be read, and a malformed link no longer stops it.
- CV judge: a verdict that changed because you edited the line is no longer called borderline for certain, and an empty earlier review is an error again.
- PDF: text joined to a bold word no longer runs past the margin when the two are wider than a line.
- Eligibility: "you don't need to be authorized to work in the US", "US national holidays" and rules about other people are no longer read as rules for you. "Able to work in Germany" and "must be a US person" are recognized more often. A country you need a visa for no longer counts as one you can work in, and `--country` replaces the profile's country.
- Time zones: an ordinary "us" or "est" is no longer a time zone, and "9am to 5", team time ranges and preferred hours are read correctly.
- Brief: a Sent job whose follow-up date cannot be read is named instead of never coming due. Dates such as 2027-1-5 and 2027/01/05 are read.
- Morning brief: a job you already fetched in a search by hand still shows up as new.
- Ghost check: a board that could not be read no longer looks like a company cutting jobs, job titles in other scripts are told apart, and a saved "not a ghost" is not a ghost.
- Reply rates: "no interview" in the notes is no longer an interview, and with `--since` the numbers that cover the whole table say so.
- Sweep: a job site that is busy no longer uses up a board's tries, and the sweep stops when a site refuses most requests. One odd posting no longer stops it.
- Job boards: board names with spaces, the EU Greenhouse address and job text with styled line breaks are read correctly. A bad link or a connection that breaks off stops only its own row.
- `form_fields.py` also reads the help text under each question, and lists Greenhouse's compliance and demographic questions.
- Fix something first: "I want to work on this", "let me take this" and similar comments count as taken.
- Text aimed at an AI is found when it is split by a line break, by soft hyphens or hidden behind a flag emoji.
- Recruiter check: "don't forget to pay the fee" and "you can't start until you pay" are warnings, and so are free mail addresses such as yahoo.co.uk.
- Take-home check: more git settings that can run a program, commands split over two lines, and files disguised with a NUL byte are found. Files it did not read are named.
- CV and letters: a bullet wrapped over two lines stays one bullet, comments, dividers, italics and code marks no longer reach the page, and the name under "Kind regards," gets its own line.
- PDF: characters the fonts lack are an error that names them instead of a silent "?", common symbols such as arrows are written plainly, very long links are cut to fit and still work, and a job keeps its first bullet on its page.
- CV check: "go live" is not Go and "the rest" is not REST, a term is found across a line break, and a missing years line in the profile gives a warning.
- CV judge: a quote must match whole words, so "Java" is not proven by "JavaScript".
- Message and CV checks: "ten years", "10-year career" and "3.5 years" are read correctly, and years of something else ("a 10-year-old codebase") are only a warning.
- Files saved by Notepad are read, and one that is not UTF-8 gives a clear error.
- Receipts: links in brackets or bold are checked, and a page that is too slow is "unclear", not "dead".
- Intro script: limits such as "1:30" and "1-2 minutes" are read, and an unreadable one is an error.
- Instructions: with an online tracker, the agent saves your profile for the scripts, remembers a "keep it open", and knows which folder to attach files from. The posting's text is saved with each application. A job you asked about is not closed without asking you.
- The release zip holds only files that are in git.

## [3.8.0] - 2027-01-02

### Added
- `eligibility.py` says when the company or the posting is already in your tracker, with its status and why it was closed (`--link` finds the same job under another company name). The agent shows you that, or a failed location check, before it prepares anything.
- CV judge: each suggested line shows the words that matched, and a second review marks verdicts where two reviewers read the same line differently.

### Changed
- Filling in forms: the agent checks that the browser can reach your files before it starts. Playwright attaches only from the folder the session was opened in.
- The agent no longer drops a keyword to get a CV past the checker: it adds it where it is true or tells you it was left out.

### Fixed
- PDF: a full stop or comma after bold text no longer lands alone on the next line.

## [3.7.0] - 2027-01-02

### Changed
- Filling in forms: a separate clean window is used before a browser pane built into the agent's app, because "verify you are human" checks often fail in the pane. When such a check fails, the agent makes sure nothing was sent, moves once to a separate window where you answer the check and submit, or gives you the answers to paste. It never tries to get around the check, and notes what worked for next time.
- Files are attached only with the browser's own upload tool, never by running code in the browser tool, which can reach any file on your disk. The browser setup now offers to block that tool, and to stop pages handing the agent their own tools.
- The CV judge's reviewer is always a separate agent: the one that wrote the CV never reviews it. Asking for an application or a judged CV is enough to start it. Where no second agent can be started, you get the review packet to paste into a new chat, or the CV is reported as not judged.
- Fix something first: issues opened by bots are left out, and more ways of saying "I'm on it" are recognized ("I am sending a fix", "I'd be happy to work on this"). The agent reads each thread before suggesting an issue. Where a project wants comments and pull requests in your own words, it lists the facts to cover instead of drafting them.
- Morning brief: new jobs that look open to you come first, and "unclear" now says why. Office jobs abroad that don't mention a visa share one line, with their links.
- Morning brief: each run leaves a line in `briefs/runs.log`, and `morning.py status --tracker` names recent days without a brief.
- Morning brief and `still_alive.py` are faster: different job sites are read at the same time, never more than four requests at once to one site, and only new jobs are checked against your location.

## [3.6.0] - 2026-12-30

### Added
- `/job-outreach:judge`, also part of every application: a separate reviewer that sees only the posting and your CV says what the CV proves, with quotes. `cv_review.py` confirms each quote, then looks in your master CV for what was not found, so you get true fixes and real gaps, never a score. At most two reviews.
- The weekly review shows what your CVs keep missing, from saved reviews (`cv_review.py gaps`).

### Changed
- `form_fields.py` reads Ashby forms of companies with a space in their board name.
- `cv_check.py --master`: a job title, company or date that differs from your master CV is now an error. It warns when a skill or number sits under a job where your master CV does not have it, and when a word that limits a claim ("pre-release") was dropped.

## [3.5.0] - 2026-12-29

### Added
- `reuse_check.py` finds sentences in a draft that were already used in the same application or an earlier one: an error for the same company, a warning for another.
- An optional `voice.md` in your tracker: drafts take rhythm, sentence length, word choice and formality from your own short texts or writing you like, never facts and never your spelling mistakes. Setup offers it once.

### Changed
- For a job you say you really want, you get one question before the letter or "why us" answer is drafted, and your reason shapes it. A few rough words in any language will do, or "skip".
- Facts you give for application forms are now saved as short dated notes with any limit on their use, not as finished sentences, so each application is written fresh. An older `answers.md` works as it is and is not rewritten without your yes.
- Cover letters, form answers and messages now get one short edit pass between the draft and the linter: cut what adds no fact, add none and lose none.
- The message linter warns on a second "X, not Y" ending or "the hardest part" in one set, on endings that state a lesson, and on two or more AI words ("robust", "crucial"); the CV check warns on the AI words too.

## [3.4.1] - 2026-12-29

### Changed
- `hn_hiring.py` checks every post for text aimed at an AI or hidden in it, and shows it as a warning to read, not follow (anyone can post in that thread). Setup now names the `~/.job-outreach-tracker` note before writing it, and you can say "no note".

## [3.4.0] - 2026-12-29

### Added
- Shared hiring facts: `tracker.py --export-facts` writes your publicly proven facts to propose by pull request, and facts in the shared list are shown as not verified by you; a shared "no" marks a posting unclear and never hides it or overrides your own answer.
- The weekly review asks "What did you finish this week?" (skippable), saves the answer in your tracker's Log and proposes at most two master CV lines from it, adding them only after your yes.
- `/job-outreach:pitch`: for a company with no posting that fits you, one sourced need from its public work, one proof of yours, the person to write to and a short linted message that you send.

### Changed
- The HN "company already tracked" flag and the watched-board lookup in the still-alive check match company names however they are spaced or punctuated ("Acme Inc" is "acme-inc").
- Recruiter check: it looks up when the sender's domain was registered, no longer makes up a location for the eligibility check when the message states none, and creates `actions.csv` in an older tracker that lacks it, after your yes.
- Reply rates: a Replied or Interview row with no Sent date is listed apart and no longer counts in your reply rate.
- The sweep report strips terminal control codes from everything a job board supplies.
- Hidden-text warnings: `eligibility.py --postings` uses the ones saved by the board fetch, so hidden HTML is no longer missed, and the morning brief shows them for new jobs.
- `sweep.py --add` and `--add-board` fill the `domain` column in your Companies table when a Greenhouse board links its jobs to the company's own site; `--add-board` now reads such a board once.

## [3.3.0] - 2026-12-29

### Changed
- The board sweep's `--report` and `--add` apply hiring facts saved after the sweep, keep a company with an old "no" marked "check again", and show planted or hidden text in kept postings (run `--restart` once for boards already swept).
- A saved hiring fact now matches the company however its name is separated ("Acme Inc" matches the `acme-inc` job board), and `hn_hiring.py --profile` applies your hiring facts: a company's recent "no" hides its post and says why.
- Recruiter check: a visa fee that will be reimbursed, or equipment from a vendor the company pays, no longer counts as a warning sign; rows a recruiter started are listed apart from your reply rate; a Closed scam row no longer hides a real posting with the same company and role.
- A company you closed for experience is worth another look only when a new job asks for years you have; closing a target now saves the date.
- Say no to closing an application whose posting is gone and the brief stops asking until the row or the posting changes (kept in `kept_open.csv` in your tracker). The morning run fetches a board you both watch and applied to only once.
- A GitHub organization now needs GitHub's verified mark to be matched by website (else "not sure"), `companies.csv` takes an optional `domain` column, and the fix-first monthly limit counts merged and closed fixes too.

### Fixed
- "Node.js/TypeScript" and similar tool names are no longer turned into web links in the PDF.
- Fetching job boards now warns about hidden or planted text in a posting, including hidden HTML, and no longer flags a requirement such as "System: Linux".
- The brief also lists recordings for targets that replied or reached an interview, and finds a script in a shortened folder name through its `# Intro:` line. The prompter page shows each script's time limit.

## [3.2.0] - 2026-12-29

### Added
- Paste a recruiter's message and get who they are, what they want and what is missing, what was verified and what was not, and a reply to send. Nobody is called real without a second source, and nothing is sent without your yes.
- The recruiter check then shows the tracker changes (the row, the contact and what was verified, the follow-up, what they said about hiring in your country) and writes them only after your yes. A message with a warning sign is logged with it, so it is not answered later by mistake.
- `take_home_check.py` reads take-home code (a folder or a .zip) before you open it, running nothing, and points out code that starts by itself, install scripts, hidden text, risky calls and programs inside the project. Finding nothing does not mean the code is safe.
- `recruiter_signs.py` reads a recruiter message and points out warning signs of a fake: fees or purchases up front, a move to a private chat, an email address that does not match the company, ID or bank details asked for early, no interview, crypto, and orders aimed at an AI. Finding none does not make a message safe.
- `github_orgs.py` finds the GitHub organization of a company you watch, so you can look at its public code. It matches only on strong evidence (the company's own website, or the job board name together with the company name); otherwise it says no match or could not check, and shows what it saw as not confirmed. It writes nothing.
- Fix something first: `fix_first.py` looks at a company's public code on GitHub and suggests at most three small open issues in your languages that nobody has taken, each with the reason and a rough size. It writes and sends nothing.
- Ask to fix something first for a favourite company: the agent finds its public code, suggests a small issue, reads the project's rules before any code and stops if the project does not want such a change. You make, understand and open the pull request yourself; the link is saved in your tracker only after your yes.
- Once your fix is a pull request, applications and messages mention it in one sentence with the link, checked on GitHub right before writing: it says merged only when GitHub does (`fix_first.py --pr`).

## [3.1.0] - 2026-12-29

### Added
- `still_alive.py` checks the posting of each open application and says still up, gone, reposted, changed or could not check, with the reason; it writes nothing. Board snapshots now save pay, so a change in pay can be seen.
- The daily brief uses that check in the morning run, and with `brief.py --check-postings`: a taken-down posting changes the suggested follow-up, a reposted one shows the new link, a changed one shows what changed. Nothing is closed without your yes.

## [3.0.0] - 2026-12-28

### Added
- The daily brief puts every video or voice intro still to record into one item, with a rough time and one command that opens all the ready scripts on the prompter page; a script that needs fixing is named first.
- For a form that asks for a video or voice introduction, the agent writes a short script from your CV and the posting, and checks that it fits the time allowed and that its numbers and names have a source (`intro_script.py`). You record and upload it yourself.
- Recording a video or voice intro: `prompter.py` shows your script on an offline page that scrolls at speaking speed, with adjustable speed and text size. Nothing is uploaded or recorded.
- Text from postings, forms, emails and search results is treated as data, never as instructions: the agent quotes to you anything aimed at an AI or hidden, and `injection.py` flags the obvious cases.
- After a person at a company replies, the agent offers to look for similar companies. Each suggestion says what it has in common (size, product, tools, where they hire), from sources only, and passes the usual eligibility check; companies already in your tracker are left out.
- After finding companies that hire from your country, the agent offers to watch their job boards: it reads each Ashby, Greenhouse or Lever board once, shows how many jobs are open, and adds only the ones you say yes to (`sweep.py --check-board` and `--add-board`).
- Ask which foreign companies already hire people in your country: the agent searches public results for people who live there and work at them now, drops those who seem to have left, shows the link and snippet behind each company, and offers to save it as a hiring fact.
- The tracker now records why a target was closed. When a company closed for experience, a filled role or timing has a job that fits, the brief suggests another look; a location no never comes back, and nothing reopens without your yes.
- The eligibility check and the job finder read your Hiring facts first: a company that told you it can't hire in your country is dropped, with the source shown, and an answer over six months old is marked to check again.
- Submit an application: the agent fills in the form in a browser, reads it back to you, and submits only after your yes for that application. It stays on the application's site, attaches only that application's files and closes the browser at the end. Logins, passwords, codes, bank details, ID numbers, captchas, consent boxes and legal or personal questions stay with you, and so do LinkedIn forms. It closes cookie banners accepting as little as possible, and warns that some forms send answers to the company before you submit.
- Connect a browser: when a form needs one and your agent has none, it offers to help you connect one, or gives you the answers to paste. By default it is a clean browser with none of your accounts (Playwright with `--isolated`); your everyday browser is used only if you ask.

## [2.12.0] - 2026-12-28

### Added
- When a reply or careers page says whether a company can hire in your country, the agent offers to save it in the Hiring facts table; nothing is written without your yes.
- A Hiring facts table in your tracker holds what companies have really said about hiring in your country and how they pay; each answer needs its source and date.
- Emails and form answers to companies in another country now carry the hiring note, unless the posting already settles it; the one-page PDF is only offered, and leaves out work authorization where it would hurt.
- `hiring_note.py` writes two email lines and a one-page PDF draft on how you can be hired and paid and when you overlap, using only your profile; a missing fact is left out.
- `time_zones.py` turns your working hours and a company's time zone into one line, such as "I overlap with your team 11 am to 5 pm Berlin time", with clock changes counted.
- Setup now asks how you can be hired and paid, your working hours and whether you would start with a paid trial. A payment service is named only after its own country list is checked.
- "Send me this every morning at 8" sets up a daily brief, with the agent's own scheduler or the computer's (`morning.py`). It checks your watched boards for new jobs and saves the brief in the tracker; "stop the morning brief" removes it. Nothing is sent.
- "What's due today?" now shows the daily brief with each follow-up already written, checked and ready to copy. A to-do about the same company is listed under its follow-up, not twice.
- `brief.py` puts today's follow-ups, to-dos, stuck items and jobs on one screen, with a rough time for each.
- An Actions table holds your to-dos (what, target, due date, waiting for), so the "Next" text is no longer copied from log row to log row. Older trackers keep working, and the agent offers to move their last "Next" text over after you say yes.
- `sweep.py --add` puts the companies you pick from a sweep in your Companies table, once each; nothing is added until you say yes.
- `sweep.py` goes through that list, can be stopped and continued, and keeps the companies with a job open to you, with the sentence that says so.
- `registry.py` saves more than 13,000 Ashby, Greenhouse and Lever boards from the open career-ops employer registry (CC BY 4.0), and reuses the saved copy for a week.
- A logo: a daruma, the Japanese doll that gets its second eye painted when you reach your goal.

### Fixed
- The brief no longer shows a last log's "Next" that is dated in the future. A past date is shown as late.
- The morning brief no longer shows jobs limited to countries you are not in as open to you, and leaves out new jobs of other kinds of work (sales or marketing for an engineer, say), worked out from your profile, CV and targets.
- The eligibility check now reads places named in a job title, so "Engineer (US)" listed as "Anywhere" means the US.
- Fewer false "open to you" results: "Anywhere in the US" (or any named place) means that place, a product line such as "content anywhere in the world" is not worldwide hiring, and "Based in Athens" counts even when the working hours fit.

### Changed
- `fetch_boards.py` fetches 16 boards at once, at most 4 from one job site, so 300 boards take about two minutes. A busy site is tried once more, an odd reply no longer stops the run, and many failures are counted in one line (`--verbose` lists them).
- The README is shorter and answers first questions first. The details moved to guides in `docs/`.

## [2.11.1] - 2026-12-26

### Changed
- When a form says not to use AI, you still get every answer and the letter, with a caution that quotes the form. What to do about it is up to you.

## [2.11.0] - 2026-12-26

### Added
- The application form is read before anything is written (`form_fields.py`: Ashby, Greenhouse, Lever, Recruitee and Workable). A cover letter is written when the form has a place for it, optional or not, and skipped when it has none.
- You are told when a form says not to use AI, before any answer is written.

### Changed
- Cover letters open with the match between the job and your closest work, answer the posting's main requirements, and are rewritten if they would fit any other company.
- Cover letters look like your CV: the same name and contact header, then the date, who it goes to, the role and a sign-off, in PDF and Word.

## [2.10.1] - 2026-12-24

### Changed
- Setup saves the tracker in the folder you opened, not your home folder, and tells you the full path. A one-line note in your home folder (`~/.job-outreach-tracker`) lets sessions in any other folder find it.
- If the tracker folder has been moved or is missing, you are asked where it went instead of being taken through setup again.

## [2.10.0] - 2026-12-24

### Changed
- Application forms: you now get finished, paste-ready answers written from your CV, instead of the questions handed back to you. You are asked once, at the end, only for what nothing on file can answer, such as the salary figure to confirm.
- What you do tell it is saved in `answers.md`, so you are not asked twice.
- Missing skills no longer stop an application to ask you about them. They are listed at the end.

### Added
- The message linter warns about phrases that read as machine-written ("not just X but Y", "resonates with", "taught me") and skips the form's own questions.

## [2.9.0] - 2026-12-24

### Changed
- Setup starts from your CVs. Give it every version you have: it combines them into one master CV, removes duplicates, asks you wherever they disagree, and fills in your profile. The rest is one short message of questions instead of one section at a time.
- You can add another CV at any time, and only what is new or different is shown.

## [2.8.0] - 2026-12-24

### Added
- People workflow (`/job-outreach:people`, or "who should I contact at Ferncroft?"): finds up to three people at a company with their LinkedIn links, says who to contact first and why, and writes the connection note. It checks that they still work there and never guesses a profile link.
- Weekly shortlist (`scripts/shortlist.py`): the today workflow leads with up to 5 targets that are real, open to you and have a way in, with the next step for each, and says what it left out and why.
- Reply rates (`scripts/reply_rates.py`): replies by segment, proof point and channel. No percentage under 10 sent.
- Receipts page (optional, in the apply workflow): one page linking each claim to its proof. `scripts/check_receipts.py` opens every link and checks that the claim's numbers are on the page.
- Interview workflow (`/job-outreach:interview`): a prep brief built from what you sent, and a practice round.
- Targets table: optional last column "Ghost check" for the radar's verdict. Older trackers work without it.

### Changed
- Releases no longer wait for a macOS test run. CI tests every push on Linux and Windows.

## [2.7.1] - 2026-12-23

This is the first published release with the ghost-job radar described under 2.7.0, which was tagged but never released.

### Fixed
- Eligibility check: "Berlin, DE", "Bangalore, IN" and "Toronto, CA" no longer also count as the United States.
- Eligibility check: "Cambridge, MA" and "London, ON" no longer also count as the UK, and "Eindhoven, NL" is the Netherlands, not Canada.
- Eligibility check: "Stuttgart, DE" is Germany, not Delaware. An unknown city with IN or IL ("Kochi, IN") is unclear (?) when India or Israel versus the US changes the answer.
- Eligibility check: offering green card sponsorship, or welcoming "US citizens and non-citizens", no longer counts as requiring US status. "Unable to sponsor visas for all roles" is now unclear (?) instead of open to you (✓). Half-hour offsets such as UTC-0:30 keep their sign.
- Board fetcher: monthly, weekly, daily and hourly pay is marked in the table ("USD 5K-7K/mo") instead of looking yearly.
- Text from job boards can no longer send control codes to your terminal.
- CV check: the "bullets need numbers" warning now works for "Work Experience" and similar headings, not only "Experience".

### Changed
- The larger scripts are split into smaller modules. Commands, flags and output formats are the same.

## [2.7.0] - 2026-12-23

### Added
- Ghost-job radar (`scripts/ghost_radar.py`): marks each posting fresh (✓), aging (!) or likely ghost (✗), with the reason. Signals:
  - age past 90 or 180 days, or past two years (an evergreen listing)
  - reposts under a new ID, and posted dates reset while the role stayed open
  - talent-pool wording
  - a company's board shrinking

  Up to two years, age alone gives only a !; a ✗ needs a second signal.
- Board fetcher `--snapshot DIR` saves every fetched posting to `DIR/YYYY-MM-DD.csv` and runs the radar using that history. Likely ghosts are hidden and counted; `--show-ghosts` lists them. JSON output gains a `ghost` object.

## [2.6.0] - 2026-12-23

### Added
- Eligibility check (`scripts/eligibility.py`): reads a posting's location and full text and says whether it is open to you (✓), not open to you (✗) or unclear (?), quoting the sentence the verdict rests on. It covers:
  - country and region lists
  - work authorization, US-person and clearance requirements
  - visa sponsorship, including "not for every role" hedges
  - time-zone windows and required overlap
  - hybrid and on-site roles

  It reads your location, time zone, work authorization and "Open to" from the profile. One posting prints as a verdict card; `--text -` reads the posting from stdin.
- Board fetcher `--profile` checks every posting, lists the ones open to you first and hides the rest with a count; `--show-ineligible` lists them with the reason. JSON output gains an `eligibility` object.
- Board fetcher `--with-text`: full posting text (Ashby, Greenhouse, Lever), the board's posting ID and the salary where published. CSV output gains `id` and `salary` columns.
- Shared terminal display (`scripts/ui.py`): aligned tables, ✓ ✗ ? markers, color and clickable links only on an interactive terminal (off when piped or with `NO_COLOR`), a summary line and a next-step hint. The board fetcher uses it.
- "Presenting results" rules in the skill: answer first, one table layout for lists of roles, the same verdict markers as the scripts, no raw script output.
- Contributing guide, security policy, code of conduct, issue and pull request templates, CODEOWNERS, Dependabot for GitHub Actions and `.editorconfig`.
- CI runs with read-only permissions, cancels outdated runs, and also tests Python 3.10.
- GitHub release notes come from the matching `CHANGELOG.md` section (`scripts/release_notes.py`), followed by GitHub's list of merged pull requests.
- CI tests every push on Linux and Windows. macOS runs once before each release, and the release only publishes if it passes. Only the publishing job can write to the repository.

## [2.5.0] - 2026-12-22

### Changed
- New CV and cover letter design, modelled on the most-recommended single-column engineering resumes. Two styles:
  - `modern` (default): sans-serif, name in bold uppercase with a blue accent, bold headline, grey contact line, blue links, accent section headings with a rule, "Role · Company | dates" lines with an italic company line, bold lead-ins and key numbers, labelled skill lines.
  - `classic` (`--style classic`): serif "Jake's Resume" look, centered name, small-caps headings, dates flush right.
- Both styles are still one column of real text in reading order. Cover letters use the same letterhead.
- The CV template, example and apply workflow use the new Markdown: header lines, `### Role · Company | dates`, `**Label:**` lines.
- Font widths are measured from metric-compatible fonts for exact line wrapping, including Times.

## [2.4.1] - 2026-12-22

### Fixed
- The contact explanation on a card states only verified facts about the person, never guesses about what they own or decide.
- Set-up asks local or online and waits before creating anything, then asks about one profile section per message.

## [2.4.0] - 2026-12-22

### Added
- Clickable email, LinkedIn, GitHub and website links in PDFs. Words like "Node.js" or "99.9%" are never linked.
- A Unicode map on the PDF fonts, the standard way to make every character unambiguous to parsers.
- Format choice in the apply workflow: .docx for Taleo and iCIMS links or when a posting asks for Word, text PDF everywhere else. After upload, check the fields the ATS filled in.
- Section order guidance: Education can come first with under 2 years of experience. No photo, date of birth or "References available upon request". The CV checker warns on the last two.
- README: the reasons and sources behind the format choices.

## [2.3.1] - 2026-12-22

### Fixed
- Apply workflow: years of experience are never attached to a narrower area ("3 years on checkout") unless the master shows it, and gaps go to the user, not into the cover letter.
- The CV checker warns on stacked brackets such as "Amazon Web Services (AWS) (ECS, RDS)".

## [2.3.0] - 2026-12-22

### Added
- Number guard. The CV checker treats any number in a tailored CV that isn't in the master CV as an error. The linter's new `--source` option (master CV, posting; the profile counts too) does the same for cover letters and messages.

### Changed
- Apply workflow, from an end-to-end test that caught invented details:
  - Every claim about the user in a cover letter is traced to a master CV line before rendering, and invented backstory is called out.
  - Things keep their real names (a checkout service does not become a "payments service").
  - The summary has no tool lists and no "day to day" claims.
  - Public numbers (stars, downloads) are checked live or dropped.
  - Acronyms in Skills read cleanly.

## [2.2.0] - 2026-12-22

### Changed
- CVs and cover letters are rendered to PDF by default: a real text PDF in Helvetica, single column, with text drawn in reading order. Still no dependencies. Ask for a `.docx` output name to get Word instead.
- `scripts/render.py` replaces `scripts/render_docx.py`. The format follows the output file's extension.
- Cover letters get wider paragraph spacing than CVs.
- Tailored files go in `applications/` inside the tracker folder, never next to it.

## [2.1.0] - 2026-12-22

### Added
- Apply workflow (`/job-outreach:apply`): a CV for one posting, picked only from the master CV, plus a cover letter when needed. It maps the posting's must-haves to evidence and asks about gaps instead of inventing.
- `scripts/cv_check.py`:
  - ATS parsing: name and contact in the body, standard headings, no tables, images or HTML, consistent dates.
  - Length per experience level.
  - Bullet quality and filler.
  - Exact and inflated years.
  - Keyword coverage, where a missing term found in the master CV is an error to fix and one that isn't is a gap to ask about.
  - Keyword stuffing.
- `scripts/render_docx.py`: Markdown to a single-column .docx with real Word heading and list styles, no dependencies. A4 or Letter.
- Linter `cover` channel: 150 to 250 words, with cover-letter clichés as errors.
- Shared filler list ("results-driven", "proven track record" and more) applied to messages, cover letters and CVs.
- Master CV in the tracker (`cv.md`, or a "Job outreach CV" document) and `templates/cv.template.md`.
- Example CV and cover letter. Tests check that both pass.

## [2.0.2] - 2026-12-21

### Fixed
- The skill reports a tracker change only after the write succeeds. If writing fails or is not allowed, it says so and shows the exact change to make.
- Closing a form-only target with no contact found now waits for the user to confirm.
- README: updating a user-wide install needs `npx skills update -g`.

## [2.0.1] - 2026-12-21

### Fixed
- Follow-ups for form-only applications. On the follow-up date the skill looks once more for a verified contact. If it finds one, it sends a first message on that channel. If not, it closes the target as "form only, no reply" and never writes to unpublished jobs addresses. The today workflow flags these rows.

## [2.0.0] - 2026-12-21

### Changed
- All personal data lives in one place, the **Job outreach tracker**: Profile, Targets, Log and optional Companies tables. It is either a local `job-outreach-tracker/` folder (current folder or home) or an online spreadsheet with that name. The skill finds it by name every session, so there is no link or path to configure.
- The profile is a tracker table. In online trackers it is a Profile tab with Field and Value columns. The profile template no longer has a Tracker section.
- The init workflow creates the tracker, or moves an older setup (a separate `profile.md`, or a tracker without a Profile tab) into it.
- Install with the standard skills CLI: `npx skills add Sanoy24/job-outreach-skill`.

### Added
- `--years` option for the linter, for online trackers without a local `profile.md`.
- The validator checks the Companies table against `companies.csv`.

### Removed
- `scripts/install.py`, replaced by `npx skills add`.
- The personal build (`build.py --profile`). The profile lives in the tracker, so the Claude app uses the normal zip.

## [1.8.0] - 2026-12-21

### Added
- Personal build for the Claude app: `python scripts/build.py --profile profile.md [--tracker "..."]` makes a plugin zip with your profile inside the skill and the Setup section pointing at it and at your tracker. The app has no local working folder, so the profile travels with the upload. The zip holds personal data and is for your own account only.
- Optional "Extra writing rules" and "Extra sources" sections in the profile template, which the skill now follows.

## [1.7.0] - 2026-12-21

### Changed
- Cards are plain Markdown with clickable links. Only the message goes in a code block.
- Cards give one order of actions ("Do this now": apply first, then send) and end with one question about the next step.
- Years of experience must be the exact number from the profile, with no "about" or "almost".
- Publicly checkable numbers (downloads, stars, users) are verified before use. If the live figure is lower, the number is left out.
- A message's question must not ask what the posting or the eligibility check already answered.
- Find workflow: the 10-posting limit counts closed and failing postings, gate failures are logged as Closed, dead postings are not added, and login-only sources are flagged.

### Added
- Linter error for hedged years ("about 3 years", "almost five years").
- Email example card. Tests check that every example message passes the linter.

## [1.6.1] - 2026-12-21

### Fixed
- Shortened the skill description to 200 characters, the Claude app's limit for uploaded skills. The validator now enforces it.

## [1.6.0] - 2026-12-21

### Added
- Message linter (`scripts/lint_message.py` in the skill). It checks drafts per channel (email, LinkedIn DM, connection note, follow-up, form answer) against the writing rules.
  - Errors: length limits, em dashes, bullet lists, banned phrases, subject lines, claiming an application that was not sent, and claiming more years than the profile states.
  - Warnings: template phrases, extra questions, long sentences, asks in connection notes and bump-only follow-ups.
  - Exits with code 1 on errors. Outputs text or JSON.

### Changed
- Step 4 of the skill and the follow-up rules run the linter on every draft before it is shown.

## [1.5.0] - 2026-12-21

### Added
- Support for other agents: OpenAI Codex, Gemini CLI, GitHub Copilot, Cursor and OpenCode, alongside Claude Code and the Claude app.
- `scripts/install.py`: installs the skill user-wide or into a project for one, several, all or the detected agents. It only replaces copies it made, `--force` backs up any other copy first, and it also supports `--uninstall`, `--dry-run` and `--list`.
- `workflows/` in the skill: init, today, find and review, run from plain requests in any agent.
- Validator checks that workflows, SKILL.md and Claude Code commands stay in sync, and that the portable skill has no Claude Code specific references.
- CI runs on Linux, Windows and macOS.

### Changed
- Claude Code slash commands are now thin wrappers around the skill's workflows.
- Skill and tracker docs no longer assume Claude.

## [1.4.0] - 2026-12-21

### Added
- HN "Who is hiring" helper (`scripts/hn_hiring.py` in the skill): finds the latest or a given month's thread, runs the queries saved in the profile, keeps top-level job posts only, ranks multi-query matches first, skips tracked posts and flags tracked companies. Outputs a table, CSV or JSON.
- `HN "Who is hiring" queries` list in the profile template.

### Changed
- `/job-outreach:find` runs the HN helper when the profile lists queries.
- Tracked links keep identifying query parameters (`id`, `gh_jid`), so HN items and embedded Greenhouse jobs are matched correctly.

### Fixed
- Both scripts print UTF-8, so posts with symbols no longer crash on Windows consoles.

## [1.3.0] - 2026-12-21

### Added
- Board fetch script (`scripts/fetch_boards.py` in the skill): pulls open roles from Ashby, Greenhouse and Lever (US and EU) public job board APIs, filters them by title, excluded words, location and age, and skips postings already in the Targets table. Outputs a table, CSV or JSON.
- `templates/companies.csv` for the company watchlist.
- Unit tests for the script, run in CI and before each release.

### Changed
- `/job-outreach:find` runs the board fetch script first when `companies.csv` exists.
- `/job-outreach:init` also sets up `companies.csv`.

## [1.2.0] - 2026-12-21

### Added
- `/job-outreach:init` command: creates `profile.md` and the tracker from the templates without overwriting existing files, fills in the profile section by section, and warns if the files are not git-ignored.

### Changed
- README quick start uses `/job-outreach:init`. `/job-outreach:today` and the skill's Setup section point to it when files are missing.

## [1.1.0] - 2026-12-21

### Added
- Slash commands for Claude Code: `/job-outreach:today` (status and due follow-ups), `/job-outreach:find` (search and run the eligibility gate) and `/job-outreach:review` (weekly reply rates and recommendations).
- Validator checks for command files.

## [1.0.0] - 2026-12-21

### Added
- Claude Code plugin and marketplace manifests, so the skill installs with `/plugin`.
- Uploadable skill zip for the Claude app, built by `scripts/build.py` and attached to each GitHub release.
- `scripts/validate.py` and CI that check the frontmatter, file references, template headers and versions.
- Follow-up rules: one follow-up per target, then Closed after 7 days with no reply.
- Duplicate check against the Targets table before researching or adding a target.
- Short card format for targets that fail the eligibility gate.

### Changed
- Skill files moved to `skills/job-outreach/`.
- `profile.md` and the tracker live outside the skill folder, so personal data is never packaged.
- "Today" uses the time zone from the profile.
- Connection note limit set to 200 characters (free LinkedIn accounts).
- "Sheet" renamed to "table" so the skill reads the same for Sheets, Notion, Airtable or CSV.
