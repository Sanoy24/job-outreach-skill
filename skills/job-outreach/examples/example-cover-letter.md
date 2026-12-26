Ada Okafor, CTO, Ferncroft

**Platform Engineer**

Dear Ada Okafor,

Ferncroft is moving checkout for all its marketplaces onto one platform. At Paylane I built the checkout service our online shops run on, in Python and PostgreSQL. It handles 40,000 orders a month at 99.9% uptime.

A shared checkout has to stay correct when a payment call fails halfway. I added idempotency keys and retries to every payment provider call, so a retry cannot charge a customer twice. I also moved invoicing from cron to a job queue, which cut failed invoices from 300 to under 20 a month. With several marketplaces on one platform, each of those failures would reach more shops at once.

I work from Nairobi (UTC+3), inside your EMEA hours.

I would start by learning how each marketplace handles refunds today, and I would like to hear which one moves over first. Thank you for reading.

Sincerely,

Sam Rivera
