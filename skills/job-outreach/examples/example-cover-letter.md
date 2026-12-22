# Sam Rivera

Nairobi, Kenya (UTC+3) · sam.rivera@example.com · +254 700 000 000
linkedin.com/in/example · github.com/example

Hello Ada,

Your post says Ferncroft is moving checkout for all its marketplaces onto one platform. That is the work I want to do next. One checkout that several storefronts trust with their money is a hard problem, and the hard parts are the ones I have spent the last two years on.

At Paylane I built our checkout service in Python and PostgreSQL. It handles 40,000 orders a month at 99.9% uptime. Most of that came from unglamorous decisions: idempotency keys on every payment call, retries that cannot charge a customer twice, and a job queue in place of cron for invoicing. The queue alone cut failed invoices from 300 to under 20 a month.

A shared platform needs the same guarantees, multiplied by the number of storefronts that depend on it. I would start by learning how each marketplace handles refunds and partial captures today, because that is usually where a shared checkout breaks first.

I would like to hear which marketplace moves over first, and what has gone wrong in checkout so far.

Sam Rivera
