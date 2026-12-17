# PR Guard

PR Guard reviews pull-request diffs against deterministic code checks and a team's Hindsight memory. Findings show the incident, rule, or review feedback that supports them, along with its author, date, and confidence. Verdicts are `APPROVED`, `WARN`, or `BLOCKED`; `BLOCKED` is assigned only when at least one finding has a grounded incident citation.

The seed history and pull requests in this repository are synthetic. They are clearly marked in their memory metadata and are intended only for the demo.

## Architecture

```mermaid
flowchart LR
    Browser["React + Vite dashboard"]
    API["FastAPI API"]
    Parser["Diff parser + deterministic detectors"]
    LLM["Groq tool-calling review"]
    Hindsight["Hindsight Cloud\none bank per repository"]
    Registry["SQLite operational registry\nconfidence + supersession"]
    Browser --> API
    API --> Parser
    Parser -->|targeted issue summaries| Hindsight
    Parser --> LLM
    Hindsight -->|grounded memories| LLM
    LLM --> API
    API --> Registry
    API --> Browser
```

The backend detects high-signal patterns first, recalls against short issue summaries rather than the raw diff, and gives the review model only the recalled memory IDs. The server validates each citation against the recalled set, removes unsupported or superseded memories, and checks whether the memory contains evidence relevant to that detector before deriving the verdict. A recalled but unrelated incident cannot turn a finding into `BLOCKED`. The `Memory OFF` switch skips recall; it does not skip the detector or review pass.

## Hindsight: verified integration

The adapter was checked against the official [Hindsight documentation](https://hindsight.vectorize.io/) and the [Python SDK source](https://github.com/vectorize-io/hindsight). The project pins `hindsight-client==1.3.2`, the SDK version used for verification.

The verified client construction and calls are:

```python
with Hindsight(
    base_url=settings.hindsight_base_url,
    api_key=settings.hindsight_api_key,
    timeout=60.0,
    user_agent="pr-guard/1.0",
) as client:
    retained = client.retain(
        bank_id=bank_id,
        content=content,
        context=context,
        timestamp=occurred_at,
        document_id=document_id,
        metadata=metadata,
        tags=tags,
        retain_async=False,
    )
    recalled = client.recall(
        bank_id=bank_id,
        query=targeted_issue_summary,
        max_tokens=1200,
        budget="mid",
        include_entities=True,
    )
    reflected = client.reflect(
        bank_id=bank_id,
        query=reflection_question,
        budget="mid",
        include_facts=True,
    )
```

For non-default repositories, the SDK's verified `client.create_bank(bank_id=..., reflect_mission=...)` call initializes a separate bank. The configured `HINDSIGHT_BANK_ID` is retained for the demo repository `acme/payments-api`; other repository names map to stable, sanitized bank IDs. Retain uses `timestamp`, `metadata`, `tags`, `document_id`, and synchronous `retain_async=False`, so the API can report end-to-end processing time. In the generated response model, the async flag is named `var_async`. Recall results are in `response.results`; each result exposes `id`, `text`, `type`, `context`, `metadata`, `tags`, `occurred_start`, and `mentioned_at`. Reflect exposes `response.text` and optional `response.based_on.memories`, which the adapter returns as cited sources.

An adapter smoke run against Hindsight Cloud measured **2,000.5 ms** for synchronous retain completion and **693.9 ms** for recall. These are measurements from that single smoke run, not service-level latency guarantees. The seed operation also uses synchronous retain so the UI does not claim that a memory is ready before processing completes.

### What lives where

| State | Location | Reason |
|---|---|---|
| Incidents, rules, review feedback, outcomes, and imported history | Hindsight Cloud, one bank per repository | These are the team's durable semantic memory and are retrieved or synthesized by Hindsight. |
| Reviewer accept/dismiss counts and derived confidence | Local SQLite at `.data/registry.sqlite3` | This is small, frequently updated operational state; keeping it local avoids treating mutable scores as source-of-truth memories. |
| Rule supersession links | Local SQLite | Supersession is an explicit, deterministic relationship used to exclude old guidance and show which rule replaced it. |

Accept/dismiss events are retained in Hindsight as well as counted locally. Confidence uses a Beta-style prior and is shown with every provenance card. Repeated dismissals of a rule surface a human-reviewed retirement proposal; no rule is retired automatically. Reset clears feedback counts but intentionally keeps Hindsight history and supersession links.

## Start the app

### Docker Compose

1. Copy `.env.example` to `.env`.
2. Set `HINDSIGHT_BASE_URL`, `HINDSIGHT_API_KEY`, and `GROQ_API_KEY` in `.env`. Keep the actual `.env` local; it is ignored by Git.
3. Run:

   ```powershell
   docker compose up --build
   ```

4. Open `http://localhost:5173`.

The API is available at `http://localhost:8000/docs`. Use **Seed demo memories** in the dashboard to retain the synthetic team history in the selected repository's Hindsight bank. The equivalent endpoint is `POST /api/seed-demo?repo=acme/payments-api`. To seed the configured default bank from the command line:

```powershell
docker compose exec api python -m backend.memory.seed_cloud
```

The app's default bank ID is `pr-guard-demo`. Re-running the seed is safe because each synthetic entry has a stable document ID. The dashboard also provides `/api/review-pr`, `/api/teach-memory`, and `/api/memories`; the original `/api/review`, `/api/teach`, and `/api/memory` paths remain available.

### Local development

Use the Python 3.11+ environment, install `requirements.txt`, and run `python -m backend.memory.seed_cloud` after configuring `.env`. In separate terminals:

```powershell
uvicorn backend.app:app --reload --port 8000
```

```powershell
Set-Location frontend
npm ci
npm run dev
```

The Vite dev server proxies API calls to port 8000. If credentials are unavailable, set `MEMORY_BACKEND=local` in `.env`; the UI clearly labels this as a process-local synthetic stub. It is not Hindsight and should not be used for a Hindsight demo.

## Review pipeline

1. Parse unified diffs per file and hunk, retaining new-file line numbers. Non-code files are excluded, empty diffs return safely, and large diffs are chunked per file for the LLM.
2. Run deterministic checks for missing HTTP timeouts, unbounded retries, unpaginated queries, raw exception exposure, missing idempotency keys, N+1 queries, and secrets in logs.
3. Generate two targeted recall queries per candidate: incident/post-mortem context and current rules/feedback. The raw diff is not sent to recall.
4. Send changed-code chunks, detector candidates, and recalled memories to Groq using a strict `submit_review` function schema. Pydantic validates the parsed JSON. The primary model gets one retry, then the fallback model gets one attempt; if all fail, deterministic findings are returned with a visible fallback status.
5. Ground citations server-side against recalled result IDs and detector-specific evidence terms; remove unsupported, irrelevant, and superseded memories. Generate a one-line unified diff preview, and derive `BLOCKED` only from a relevant incident citation.

This evidence gate is a deliberate guardrail: semantic retrieval alone is not proof. For a detector-backed finding such as a missing HTTP timeout, a candidate incident must mention a timeout, deadline, or abort signal before it can support the finding. Unrelated recalled memories can still appear in the memory rail, but they cannot justify a block.

The configured models are `openai/gpt-oss-120b` and `qwen/qwen3-32b`. A live timeout review completed with `analysis_mode=groq`, returned one finding with three relevant citations, and removed one recalled memory that did not support the finding. The final `BLOCKED` verdict was grounded in a relevant incident citation. Provider availability can still vary; deterministic fallback remains covered by tests.

## Seed data and replay

The seed contains thirty synthetic memories spanning January through November 2025, including incident tickets and logs, rules, review feedback, outcomes, a departed engineer, a stale rule, and a superseded timeout rule. Twelve synthetic Python and TypeScript PR fixtures are included.

The replay creates an isolated Hindsight bank and fast-forwards twenty-five scripted events across a simulated thirty-day timeline: thirteen memory events and twelve PRs. It streams progress to the dashboard and plots memory-on catches with incident context, memory-off catches, and false positives. A replay bank is kept in Hindsight Cloud for inspection. Each replay creates a new bank; delete old replay banks in the Hindsight console when no longer needed.

## Evaluation

Run the same deterministic fixture set with memory recall on and off:

```powershell
python -m backend.eval
```

The harness uses twelve synthetic PR fixtures: nine with a labeled known issue and three safe changes. Metrics below are from a real run of this harness; no Groq output is involved. `Cited incident recall` counts known issues detected with a grounded incident citation. Citation grounding measures cited IDs that were present in that case's recall results. `N/A` means the mode produced no citations to score.

| Memory | Precision | Recurring issue recall | Cited incident recall | Citation grounding |
|---|---:|---:|---:|---:|
| ON | 100.0% | 100.0% | 88.9% | 100.0% |
| OFF | 100.0% | 100.0% | 0.0% | N/A |

This small, curated fixture set shows the deterministic detectors finding the labeled patterns with or without recall; it does **not** establish a production precision/recall rate or a detector recall gain from memory. The cited-recall column makes the memory contribution explicit: some detected cases have no incident context in recall. Re-run the command after changing detectors or fixtures and use its output rather than carrying these values forward.

## Tests

```powershell
python -m pytest -q
Set-Location frontend
npm run build
```

The verified suite contains 21 tests covering diff detection/parsing, relevance-aware citation grounding, supersession and confidence, memory-off behavior, recall degradation, replay chronology, repository bank mapping, feedback provenance, API aliases and demo seeding, and a mocked Hindsight client.

## Submission readiness

- [Team room and task board](TEAM_ROOM.md) provides a shared project goal, participant directory, task board, requests, decisions, and activity history for the team.
- Repository: clean architecture, Docker Compose startup, API documentation, tests, demo script, and this README are included.
- Public submission content drafts are in [article.md](article.md), [linkedin-post.txt](linkedin-post.txt), and [video-script.md](video-script.md). They require human review and publication.
- The project team uses BAND AI Desktop for collaboration. Track participant focus and carry persistent project context in the team room.
- Publishing and team-member participation cannot be completed from source code alone: each member should publish the article and social post, while the team publishes one public 2–5 minute video.
- Do not present the fixture metrics as a production benchmark. The metrics describe twelve synthetic fixtures and must be rerun after detector or fixture changes.

## Limitations

- The synthetic corpus and small fixture set are not a substitute for team-specific history or a broad production benchmark.
- Groq live tool-calling was verified in one live review; provider availability can still vary, and deterministic fallback is covered by tests.
- Confidence and supersession are local to the API instance's SQLite file. Use a shared persistent volume and database strategy before deploying multiple API replicas.
- Replay banks are isolated but are not automatically deleted.
- The dashboard previews patches; it does not modify a checkout or open a pull request.
- GitHub Action/webhook integration is not included.
