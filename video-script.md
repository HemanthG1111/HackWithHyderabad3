# PR Guard 3-Minute Demo Script

## Intro — 0:00 to 0:30

Hi, I'm [YOUR NAME]. This is PR Guard, a pull-request review agent that uses Hindsight persistent memory to remember a team's incidents, engineering rules, and rejected review feedback.

The problem is that ordinary code review is repeated without context. The same timeout, pagination, or error-handling mistake can appear in different pull requests, even after the team has already learned about it.

## Memory OFF — 0:30 to 1:00

Open `http://localhost:5173`. Choose the carrier timeout preset. Turn Team Memory OFF and review it.

Point out that the deterministic detector still finds the missing timeout. Explain that this mode does not recall team memory, so the result is surface-level and does not cite a prior incident.

## Retain and recall — 1:00 to 2:00

Turn Memory ON and review the same diff again. The agent recalls team incidents and rules for the timeout issue.

Expand the Team Memory provenance card. Read the incident or rule text, author, date, confidence, and memory ID. Explain the unusual guardrail: the server checks that the recalled memory contains evidence relevant to this detector; a random incident in the recalled set cannot justify BLOCKED.

Click Apply patch and show the unified-diff preview. Do not apply it to a checkout.

## Learning loop — 2:00 to 2:35

In the memory rail, show how a rule can be taught with an author and module. Demonstrate reflection and the source memories it used.

Accept or dismiss the finding and explain that the outcome is retained in Hindsight while confidence and dismiss counts remain in local SQLite.

## Evidence and takeaway — 2:35 to 3:00

Click Run eval and show the memory ON and OFF rows. Make clear that these are results for twelve synthetic fixtures, not a production benchmark.

The key takeaway is that PR Guard treats retrieval as context, not proof. It checks evidence relevance, controls the verdict, and creates a visible learning loop for the next pull request.
