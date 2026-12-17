# PR Guard — Team Room

## Shared goal

Finish PR Guard as a reliable Hindsight-backed code review project, demonstrate how relevant team memory improves a review, and complete the public submission deliverables.

## Room overview

| Field | Details |
|---|---|
| Project | PR Guard — persistent team memory for pull-request review |
| Stack | FastAPI, React/Vite, Hindsight Cloud, Groq, SQLite operational registry |
| Working agreement | Keep the task board, decisions, requests, and activity current so people and coding agents share the same project context. |
| Demo principle | A recalled memory must be current and relevant to the specific finding. Only a relevant incident citation can justify `BLOCKED`. |
| Evaluation | Twelve synthetic fixtures; report results as fixture measurements. |

## Participants

| Name / handle | Role | Current focus |
|---|---|---|
| Project owner | Owner / demo lead | Coordinate remaining submission tasks |
| Team member — add name | Add role | Claim a task below |
| Team member — add name | Add role | Claim a task below |
| Coding agent — add session | Implementation support | Work on the assigned task and post a handoff |

The project owner has confirmed using BAND AI Desktop. Team members can add their name, role, and current focus when they join the project work.

## Task board

Assign one owner before starting a task. Update status as work moves through `Todo`, `In progress`, `Blocked`, and `Done`. Include a concise result or next action when changing status.

| Status | Task | Owner | Result / next action |
|---|---|---|---|
| Done | Add relevance-aware evidence validation for recalled memories | Project owner + coding agent | Tests cover related and unrelated incidents in `tests/test_grounding.py`. |
| Done | Verify tests, frontend build, fixture evaluation, and live review | Project owner + coding agent | 21 tests pass; frontend build passes; latest fixture run: 100% precision/recall, 88.9% cited-incident recall, and 100% citation grounding; earlier live Groq review removed an irrelevant citation and grounded its verdict. |
| Done | Align the dashboard and API with the hackathon brief | Project owner + coding agent | `WARN`, API aliases, selected-repository demo seeding, and retain-then-review are implemented; 21 tests and the frontend build pass. |
| Done | Prepare submission drafts | Project owner + coding agent | `article.md` (1,033 words), `linkedin-post.txt`, and `video-script.md` are ready for personal review. |
| In progress | Coordinate participant work in BAND AI and keep this board aligned | Project owner + team | Owner confirmed BAND AI use; add team names and assign remaining tasks. |
| Done | Seed/check the demo Hindsight bank and rehearse the 60-second flow | Project owner + coding agent | Live Hindsight seed completed for an isolated bank; live Groq timeout review returned `BLOCKED` with a relevant incident citation. Patch preview, feedback, and eval remain available for rehearsal. |
| Todo | Publish an 800–1,500 word article for each team member | Each participant — assign names | Edit and personalize `article.md`; record public URLs in the activity log. |
| Todo | Publish an individual social post per team member | Each participant — assign names | Personalize `linkedin-post.txt`, include the public repo URL, and add the article link as the first comment. |
| Todo | Record and publish one public 2–5 minute team video | Video lead — assign name | Use `video-script.md`; record the demo and add the public YouTube URL. |
| Deferred | Commit and push reviewed project changes | Project owner | Proceed when the owner requests GitHub work; check staged files and secrets first. |

## Requests and approvals

Post requests here when another participant or coding agent needs to take action. Use one entry per request and update it when answered.

| Status | From → To | Request / decision needed | Response |
|---|---|---|---|
| Open | Project owner → team | Add participant names, assign demo/video leads, and confirm who is preparing each individual article and social post. | Add updates below. |

## Decision log

| Date | Decision | Rationale |
|---|---|---|
| 2026-12-17 | A retrieved memory must be relevant to the detected issue before it can support a finding. | Prevent an unrelated incident from justifying a blocking verdict. |
| 2026-12-17 | Only a relevant incident citation can produce `BLOCKED`; findings without that evidence receive `WARN`. | Keep verdict criteria explainable and server-enforced. |
| 2026-12-17 | Fixture metrics are reported as synthetic-fixture results. | The evaluation uses twelve curated examples. |
| 2026-12-17 | GitHub publication is deferred until the project owner requests it. | Follow the owner’s publication timing. |

## Activity and handoffs

Add dated entries for completed work, important messages, decisions, and ownership changes. Keep entries concise and free of credentials or private incident data.

### 2026-12-17

- Project owner confirmed using BAND AI Desktop.
- Created the PR Guard team room with a shared goal, participant directory, task board, requests table, decision log, and activity history.
- Added the owner’s GitHub publication preference to the deferred task.
- Verified the project’s latest backend, frontend, evaluation, and live review results; see the handoff and README for details.
