# PR Guard handoff

## Project state

PR Guard is a FastAPI service and React/Vite dashboard for Hindsight-backed code review. It includes repository-specific Hindsight banks, deterministic issue detectors, Groq structured review with deterministic fallback, reviewer feedback, confidence tracking, rule supersession, history import, reflection, replay, and evaluation.

The differentiator is an evidence gate: a memory must be recalled, current, and relevant to the specific detector before it can support a finding. An unrelated incident cannot justify `BLOCKED`. The verdict is server-derived and only becomes `BLOCKED` with a relevant incident citation.

The seed history and twelve PR fixtures are synthetic. Do not describe the fixture evaluation as production performance.

## Latest verification

- `python -m pytest -q`: **21 tests passed**, including API route aliases and seed endpoint behavior for the selected repository.
- `npm run build`: **passed** (TypeScript check and Vite production build).
- `python -m backend.eval`: ON — 100.0% precision, 100.0% recurring-issue recall, 88.9% cited-incident recall, 100.0% citation grounding; OFF — 100.0% precision, 100.0% recurring-issue recall. Twelve synthetic fixtures.
- Earlier live review against Hindsight and Groq returned `analysis_mode=groq`, one timeout finding, three relevant citations, and a grounded `BLOCKED` result. The evidence gate removed one recalled but irrelevant memory.
- The dashboard now has the `APPROVED` / `WARN` / `BLOCKED` verdict contract, invokes the requested API aliases, can seed synthetic demo history into the currently selected repository's Hindsight bank, and offers a direct review action after history import.
- Live Hindsight seeding was verified for the repository bank `pr-guard-demo-demo-acme-payments-467187051c`: 30 memories retained with synchronous processing and timeout supersession linked.
- Live Groq review was verified for that isolated bank: an outbound timeout finding returned `analysis_mode=groq`, `verdict=BLOCKED`, and a relevant incident citation. The 60-second UI click path should be rehearsed before recording.

## Submission files

- `README.md`: setup, architecture, Hindsight integration, evaluation, limitations, and submission checklist.
- `DEMO.md`: three-minute walkthrough and 60-second click path.
- `article.md`: 800–1,500-word article draft; review claims and personalize voice before publishing.
- `linkedin-post.txt`: post draft; add the published article URL as the first comment.
- `video-script.md`: team video script; record 2–5 minutes and publish publicly on YouTube.
- `TEAM_ROOM.md`: local durable room, decision log, and task board for continuing coordination in the repository.

## Human-owned requirements still open

1. The project owner confirmed using Band AI Desktop. Team members can add their names, roles, and current focus to `TEAM_ROOM.md` as they join the work.
2. Each team member must publish their own article and social post; the team must publish one public video.
3. Use the same authorized Hindsight Cloud and Groq credentials during the recorded demo; live function-calling has now been verified once, but provider availability can vary.
4. Rehearse the demo with a seeded Hindsight bank, then commit and push only after reviewing the changes and confirming no local data or credentials are staged.

The configured Git remote is `https://github.com/HemanthG1111/HackWithHyderabad3.git`. Never include `.env` contents or API keys in logs, screenshots, commits, or published material.
