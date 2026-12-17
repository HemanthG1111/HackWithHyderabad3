from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import date, timedelta
from typing import Any

from backend.data.seed import PR_FIXTURES, SEED_MEMORIES
from backend.eval import _is_true_positive
from backend.memory.hindsight_adapter import HindsightMemory
from backend.memory.local import LocalMemory
from backend.memory.registry import MemoryRegistry
from backend.review.pipeline import review_diff

logger = logging.getLogger("pr_guard.replay")

REPLAY_MEMORY_IDS = {
    "inc-2025-01-checkout-timeout",
    "rule-timeout-30s",
    "inc-2025-02-retry-storm",
    "rule-no-raw-exceptions",
    "inc-2025-03-exception-leak",
    "inc-2025-04-customer-n-plus-one",
    "inc-2025-05-duplicate-payout",
    "rule-idempotent-post",
    "inc-2025-05-secrets-in-logs",
    "rule-redact-secrets",
    "rule-bounded-retries",
    "rule-timeout-10s",
    "incident-2025-10-ts-retry",
}
PR_DATES = [
    "2025-01-20", "2025-02-22", "2025-03-20", "2025-05-04", "2025-04-10",
    "2025-05-30", "2025-06-03", "2025-09-17", "2025-10-12", "2025-11-03",
    "2025-11-08", "2025-11-12",
]


def _timeline() -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for memory in SEED_MEMORIES:
        if memory["id"] in REPLAY_MEMORY_IDS:
            events.append({"kind": "memory", "date": memory["date"], "memory": memory})
    for fixture, event_date in zip(PR_FIXTURES, PR_DATES):
        events.append({"kind": "pr", "date": event_date, "pr": fixture})
    events.sort(key=lambda event: (event["date"], 0 if event["kind"] == "memory" else 1))
    if len(events) != 25:
        raise RuntimeError(f"Replay timeline expected 25 events, got {len(events)}.")
    start = date(2025, 11, 1)
    for index, event in enumerate(events):
        event["source_date"] = event["date"]
        replay_date = start + timedelta(days=index * 29 // (len(events) - 1))
        event["date"] = replay_date.isoformat()
    return events


async def stream_replay() -> AsyncIterator[str]:
    events = _timeline()
    bank_id = f"pr-guard-replay-{uuid.uuid4().hex[:8]}"
    from backend.config import settings

    memory: HindsightMemory | LocalMemory
    if settings.memory_backend == "local":
        memory = LocalMemory()
        bank_id = "local-stub-replay"
    else:
        memory = HindsightMemory(bank_id=bank_id)

    chart: list[dict[str, Any]] = []
    reviewed = 0
    caught_with_context = 0
    false_positives = 0
    yield _sse({"type": "start", "bank_id": bank_id, "total": len(events), "memory_backend": settings.memory_backend})
    try:
        if isinstance(memory, HindsightMemory):
            await asyncio.to_thread(memory.ensure_bank, "PR Guard isolated replay")
        for index, event in enumerate(events, start=1):
            if event["kind"] == "memory":
                item = {
                    **event["memory"],
                    "metadata": {
                        **event["memory"]["metadata"],
                        "date": event["date"],
                        "replay": "true",
                    },
                }
                result = await asyncio.to_thread(
                    memory.retain,
                    item["content"],
                    context=item["context"],
                    occurred_at=item["date"],
                    metadata=item["metadata"],
                    tags=item["tags"],
                    document_id=f"replay-{item['id']}",
                )
                supersedes = item["metadata"].get("supersedes")
                if supersedes:
                    old_record, _ = await asyncio.to_thread(
                        memory.recall,
                        "timeout rule 30 second maximum current 10 second rule ENG-221 ENG-401",
                    )
                    by_seed = {
                        record.metadata.get("pr_guard_id"): record.id
                        for record in old_record
                    }
                    if supersedes in by_seed and item["id"] in by_seed:
                        MemoryRegistry().supersede(by_seed[supersedes], by_seed[item["id"]])
                yield _sse(
                    {
                        "type": "progress",
                        "index": index,
                        "total": len(events),
                        "phase": "memory",
                        "date": event["date"],
                        "title": f"Learned {item['metadata']['type'].replace('_', ' ')}: {item['metadata']['ticket_id']}",
                        "end_to_end_ms": result["end_to_end_ms"],
                    }
                )
                continue

            fixture = event["pr"]
            on_result, off_result = await asyncio.gather(
                asyncio.to_thread(
                    review_diff,
                    fixture["diff"],
                    repo="acme/payments-api",
                    use_memory=True,
                    use_llm=False,
                    memory_override=memory,
                ),
                asyncio.to_thread(
                    review_diff,
                    fixture["diff"],
                    repo="acme/payments-api",
                    use_memory=False,
                    use_llm=False,
                ),
            )
            expected = fixture["known_issue"] if fixture["expected"] else None
            detected_on = _is_true_positive(expected, on_result.findings)
            off_caught = _is_true_positive(expected, off_result.findings)
            on_cited_incident = any(
                citation.type == "incident"
                for finding in on_result.findings
                for citation in finding.citations
            )
            on_caught = detected_on and on_cited_incident
            if on_caught:
                caught_with_context += 1
            if not expected and on_result.findings:
                false_positives += 1
            reviewed += 1
            point = {
                "reviewed": reviewed,
                "on_caught": on_caught,
                "off_caught": off_caught,
                "on_cited_incident": on_cited_incident,
                "on_false_positives": false_positives,
                "caught_with_context": caught_with_context,
            }
            chart.append(point)
            yield _sse(
                {
                    "type": "progress",
                    "index": index,
                    "total": len(events),
                    "phase": "review",
                    "date": event["date"],
                    "title": fixture["title"],
                    "verdict_on": on_result.verdict,
                    "verdict_off": off_result.verdict,
                    "finding_count": len(on_result.findings),
                    "chart": point,
                }
            )
        yield _sse(
            {
                "type": "complete",
                "bank_id": bank_id,
                "chart": chart,
                "memory_backend": settings.memory_backend,
                "note": (
                    "The replay bank is isolated and retained for inspection in Hindsight Cloud."
                    if settings.memory_backend != "local"
                    else "The replay used the process-local synthetic memory stub."
                ),
            }
        )
    except Exception as exc:
        logger.exception("30-day replay failed in bank %s", bank_id)
        yield _sse({"type": "error", "bank_id": bank_id, "message": str(exc)})


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=True)}\n\n"
