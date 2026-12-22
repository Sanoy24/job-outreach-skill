# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue:

1. Open the repository's **Security** tab.
2. Choose **Report a vulnerability** to open a private advisory.

Include what you found, how to reproduce it and what it could affect. You will get a first reply within a week.

## Scope

This project is an Agent Skill: instructions plus a few standard-library Python scripts that run on your machine. Relevant reports include:

- A script that writes outside the files it is given, or runs untrusted input as code.
- The fetch scripts sending data anywhere other than the public job board APIs they query.
- Anything that could put a user's personal data (profile, tracker, CV) into the repository, a build or a log.

## Your data

The skill keeps personal data only in your own Job outreach tracker. Never attach a real profile, tracker or CV to an issue or pull request; use made-up data like the examples in `skills/job-outreach/examples/`.
