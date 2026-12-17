# I Made a Code Review Agent Cite Its Hindsight Memory

Most pull-request reviewers can recognize a suspicious line of code. The difficult part is deciding whether that line violates a rule that already exists somewhere in the team. A timeout may be missing in a fresh diff, while the explanation lives in an incident report from last quarter. The reviewer may also have seen the correct pattern rejected in an earlier pull request.

I wanted the reviewer to remember those facts before approving or blocking a change. That became PR Guard, a FastAPI and React application that combines deterministic diff checks with Hindsight persistent memory and structured Groq reviews.

## What the system does

The dashboard accepts a repository name, a unified diff, and a team-memory toggle. It starts with twelve realistic pull-request presets and a synthetic team history. When memory is enabled, the backend does not send the entire diff into Hindsight. It first detects patterns such as missing HTTP timeouts, unbounded retries, raw exception exposure, unpaginated database queries, secret logging, and likely N+1 lookups.

For each detected issue, it builds short recall questions. One asks for incidents and post-mortems; another asks for current rules or prior review feedback. Hindsight searches a repository-specific bank and returns memory records with IDs, metadata, authors, dates, and source text. The review model receives those records and the changed code, but it is required to submit a structured result with grounded memory IDs.

The backend validates the model response again. Unsupported citations are removed, superseded guidance is excluded, and recalled memories must also contain evidence relevant to the specific detector. Only a finding backed by a relevant incident may produce a `BLOCKED` verdict. Findings without qualifying incident evidence receive `WARN`; no findings receive `APPROVED`. This is not a cosmetic confidence badge; a server-side policy determines whether the proof is sufficient.

```python
incident_backed = any(
    citation.type == "incident"
    for finding in findings
    for citation in finding.citations
)
verdict = "BLOCKED" if incident_backed else "WARN" if findings else "APPROVED"
```

The architecture separates fast, explainable detections from probabilistic language-model judgment:

```text
unified diff
  -> parser
  -> deterministic detectors
  -> targeted Hindsight recall
  -> Groq structured review
  -> citation grounding
  -> verdict and patch preview
```

That split matters. The language model can be unavailable, but the agent should still recognize a missing timeout or an unbounded loop. In the project, Groq failures fall back to the deterministic findings. A Hindsight outage also degrades to deterministic review rather than turning one memory-system failure into a complete API failure.

## The learning loop

The dashboard includes three ways to change what the agent knows. A team rule can be taught with an author, repository, module, and severity. Existing history can be imported as text or uploaded as a file. Reviewer accept and dismiss actions are retained in Hindsight while small operational counters and Beta-style confidence values live in SQLite.

The SQLite state makes repeated reviewer feedback visible quickly and proposes rule retirement after repeated dismissals. It does not retire a rule automatically. A supersession operation also records that one rule replaced another, allowing recall to exclude the old guidance.

The reflect operation takes the larger history into account and produces a team-level pattern with source memory IDs. During the demo, it can synthesize guidance from incidents and rules and place that synthesis into the teach form for review before retention.

## Why memory is visible

A persistent memory demo is easy to fake. PR Guard tries to make the evidence visible at the moment it affects the verdict:

- The finding shows the exact memory IDs supplied to the model.
- The provenance card shows memory type, author, date, confidence, and text.
- Unsupported, superseded, or detector-irrelevant citations are removed by the server.
- Memory OFF reruns the detector and review pass without recall.
- The evaluation endpoint compares memory ON and memory OFF against synthetic fixtures.

The result is a concrete before-and-after interaction. A timeout change is generic without memory. With team history, it can point to a checkout incident, the exact timeout rule, and a corrected line of code.

The relevance check is the part I would keep even if the language model changed. A memory's presence in a recall result only proves that the retrieval system returned it. It does not prove that the incident explains the code under review. For a missing-timeout finding, the server checks for timeout-related evidence such as a timeout, deadline, or abort signal before accepting the citation. An unrelated incident may remain visible in the memory panel, but it cannot support the finding or raise its verdict to `BLOCKED`.

## What I measured

The repository includes a twelve-fixture evaluation harness. It contains nine labeled issues and three safe changes. A rerun produced 100.0% precision and 100.0% recurring-issue recall in both ON and OFF modes, with an 88.9% cited-incident recall and 100.0% citation grounding in ON mode. The same run found no citations in OFF mode.

These are deliberately small fixture measurements, not production estimates. They prove that the detector and grounding pipeline behave as intended for the curated examples. They do not establish that every real team rule will be recalled correctly or that the system has production recall coverage.

## Lessons

Three design decisions are worth carrying into a real deployment.

First, keep memory retrieval narrow. A targeted issue summary is more useful than attaching an entire diff to semantic recall. It reduces irrelevant context and makes the requested evidence easier to verify.

Second, validate model output outside the model. A LLM can propose a convincing but unsupported citation. The server must compare IDs against recalled records and supersession state before assigning a verdict.

Third, make fallback observable. A service should not pretend that a fallback result came from live memory. PR Guard labels deterministic, no-memory, and Groq modes separately, and reports recall latency when available.

PR Guard is not trying to replace senior engineers. It is trying to keep past engineering decisions in the loop when new code is changing. Hindsight supplies the durable semantic memory; the detectors and server policy decide what evidence is strong enough to act on.

## Project links

- [Hindsight GitHub](https://github.com/vectorize-io/hindsight)
- [Hindsight documentation](https://hindsight.vectorize.io/)
- [Vectorize agent memory](https://vectorize.io/what-is-agent-memory)
