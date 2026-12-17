from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from backend.config import settings
from backend.data.seed import PR_FIXTURES, SEED_MEMORIES
from backend.eval import evaluate
from backend.memory.local import LocalMemory, memory_service
from backend.memory.registry import MemoryRegistry
from backend.memory import scheduler
from backend.memory.seed_cloud import seed_cloud
from backend.models import (
    FeedbackRequest,
    ImportRequest,
    ReflectRequest,
    RetirementRequest,
    ReviewRequest,
    TeachRuleRequest,
)
from backend.replay import stream_replay
from backend.review.pipeline import _citation, review_diff

logger = logging.getLogger("pr_guard.api")
router = APIRouter(prefix="/api")
registry = MemoryRegistry()


@router.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "product": "PR Guard",
        "memory_backend": settings.memory_backend,
        "memory_label": (
            LocalMemory.label
            if settings.memory_backend == "local"
            else "Hindsight Cloud — per-repository memory bank"
        ),
        "groq_configured": bool(settings.groq_api_key),
        "bank_id": settings.hindsight_bank_id if settings.memory_backend == "hindsight" else "local-stub",
    }


@router.get("/presets")
def presets() -> list[dict[str, Any]]:
    return [
        {
            "id": fixture["id"],
            "title": fixture["title"],
            "author": fixture["author"],
            "diff": fixture["diff"],
            "expected_issue": fixture["known_issue"],
        }
        for fixture in PR_FIXTURES
    ]


@router.post("/review-pr")
@router.post("/review")
def review(request: ReviewRequest) -> dict[str, Any]:
    try:
        result = review_diff(
            request.diff,
            repo=request.repo,
            use_memory=request.use_memory,
        )
    except Exception as exc:
        logger.exception("Review failed for repo=%s", request.repo)
        raise HTTPException(status_code=502, detail=f"Review failed: {exc}") from exc
    return result.model_dump()


@router.get("/memories")
@router.get("/memory")
def recall_memories(
    query: str,
    repo: str = "acme/payments-api",
    max_tokens: int = 3000,
) -> dict[str, Any]:
    if not query.strip():
        raise HTTPException(status_code=422, detail="A non-empty memory query is required.")
    try:
        records, elapsed = memory_service(repo).recall(query, max_tokens=max_tokens)
        return {
            "records": [_citation(record, registry).model_dump() for record in records],
            "latency_ms": elapsed,
            "backend": settings.memory_backend,
            "label": LocalMemory.label if settings.memory_backend == "local" else None,
        }
    except Exception as exc:
        logger.exception("Memory recall failed")
        raise HTTPException(status_code=502, detail=f"Memory recall failed: {exc}") from exc


@router.post("/feedback")
def feedback(request: FeedbackRequest) -> dict[str, Any]:
    feedback_id = str(uuid.uuid4())
    verb = "accepted" if request.accepted else "dismissed"
    content = (
        f"Review outcome: {verb} finding {request.finding_id}. "
        f"Issue: {request.issue}. Related memory IDs: {', '.join(request.memory_ids) or 'none'}."
    )
    try:
        memory = memory_service(request.repo)
        memory.retain(
            content,
            context="PR Guard review outcome",
            occurred_at=date.today().isoformat(),
            metadata={
                "pr_guard_id": feedback_id,
                "type": "outcome",
                "author": request.author,
                "date": date.today().isoformat(),
                "repo": request.repo,
                "module": "review",
                "severity": "medium",
                "feedback": verb,
                "related_memory_ids": ",".join(request.memory_ids),
                "synthetic": "false",
            },
            tags=[f"repo:{request.repo}", "type:outcome", f"feedback:{verb}"],
            document_id=f"feedback-{feedback_id}",
        )
    except Exception as exc:
        logger.exception("Could not retain reviewer feedback")
        raise HTTPException(status_code=502, detail=f"Feedback could not be retained: {exc}") from exc
    results = [
        {"memory_id": memory_id, **registry.feedback(memory_id, request.accepted)}
        for memory_id in request.memory_ids
    ]
    return {
        "memories": results,
        "message": (
            "Consider retiring this rule; repeated dismissals outweigh accepted findings."
            if any(result["suggest_retirement"] for result in results)
            else "Feedback retained in Hindsight; confidence updated in the local registry."
        ),
    }


@router.post("/retirement")
def propose_retirement(request: RetirementRequest) -> dict[str, Any]:
    try:
        outcome_id = str(uuid.uuid4())
        memory_service(request.repo).retain(
            f"Retirement proposal for rule {request.memory_id}: {request.reason}. "
            "This is a proposal only and does not retire the rule.",
            context="Human review required for rule retirement",
            occurred_at=date.today().isoformat(),
            metadata={
                "pr_guard_id": outcome_id,
                "type": "outcome",
                "author": request.author,
                "date": date.today().isoformat(),
                "repo": request.repo,
                "module": "general",
                "severity": "medium",
                "proposal_by": "PR Guard",
                "proposal": "retire_rule",
                "related_memory_id": request.memory_id,
                "synthetic": "false",
            },
            tags=["type:outcome", "proposal:retire-rule"],
            document_id=f"retire-proposal-{outcome_id}",
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Could not retain rule retirement proposal")
        raise HTTPException(status_code=502, detail=f"Retirement proposal failed: {exc}") from exc
    return {"status": "proposed", "requires_human_approval": True}


@router.post("/teach-memory")
@router.post("/teach")
def teach_rule(request: TeachRuleRequest) -> dict[str, Any]:
    record_id = str(uuid.uuid4())
    occurred = date.today().isoformat()
    metadata = {
        "pr_guard_id": record_id,
        "type": "rule",
        "author": request.author,
        "date": occurred,
        "repo": request.repo,
        "module": request.module,
        "severity": request.severity,
        "synthetic": "false",
    }
    content = f"Team rule: {request.text}\nTaught by: {request.author} on {occurred}."
    try:
        memory = memory_service(request.repo)
        retain_result = memory.retain(
            content,
            context=f"Approved team rule for {request.module}",
            occurred_at=occurred,
            metadata=metadata,
            tags=[
                f"repo:{request.repo}",
                "type:rule",
                f"module:{request.module}",
                f"severity:{request.severity}",
            ],
            document_id=f"taught-rule-{record_id}",
        )
        matches, _ = memory.recall(f"team rule {request.text}", max_tokens=1200)
    except Exception as exc:
        logger.exception("Rule retain failed for repo=%s", request.repo)
        raise HTTPException(status_code=502, detail=f"Rule retain failed: {exc}") from exc

    match = next(
        (item for item in matches if item.metadata.get("pr_guard_id") == record_id),
        None,
    )
    if match is None:
        raise HTTPException(
            status_code=502,
            detail=(
                "The rule was retained, but its Hindsight memory ID was not returned by recall; "
                "supersession was not applied. Retry the memory search before linking rules."
            ),
        )
    if request.supersedes_memory_id:
        registry.supersede(request.supersedes_memory_id, match.id)
    return {
        "record": _citation(match, registry).model_dump(),
        "superseded_memory_id": request.supersedes_memory_id,
        "retain": retain_result,
    }


@router.post("/seed-demo")
async def seed_demo(repo: str = "acme/payments-api") -> dict[str, Any]:
    if not repo.strip() or len(repo) > 160:
        raise HTTPException(status_code=422, detail="Repository must be between 1 and 160 characters.")
    if settings.memory_backend != "hindsight":
        raise HTTPException(
            status_code=409,
            detail="Demo seed requires MEMORY_BACKEND=hindsight and configured Hindsight Cloud credentials.",
        )
    try:
        result = await asyncio.to_thread(seed_cloud, repo.strip())
    except Exception as exc:
        logger.exception("Could not seed the Hindsight demo bank")
        raise HTTPException(status_code=502, detail=f"Demo seed failed: {exc}") from exc
    return {
        "status": "seeded",
        "message": f"Seeded {result['items_count']} synthetic memories into Hindsight bank {result['bank_id']}.",
        **result,
    }


@router.post("/reflect")
def reflect(request: ReflectRequest) -> dict[str, Any]:
    try:
        return memory_service(request.repo).reflect(request.query)
    except Exception as exc:
        logger.exception("Hindsight reflect failed")
        raise HTTPException(status_code=502, detail=f"Reflect failed: {exc}") from exc


@router.get("/reflect/latest")
def latest_reflect() -> dict[str, Any] | None:
    return scheduler.latest_scheduled_reflect


@router.post("/import/stream")
async def import_history(request: ImportRequest) -> StreamingResponse:
    return StreamingResponse(
        _import_records(
            request.text,
            request.author,
            request.repo,
            request.source_type,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/import/upload")
async def import_upload(
    file: UploadFile = File(...),
    author: str = Form("Imported team history"),
    repo: str = Form("acme/payments-api"),
    source_type: str = Form("incident"),
) -> StreamingResponse:
    if source_type not in {"incident", "rule", "review_feedback", "outcome"}:
        raise HTTPException(status_code=422, detail="Unsupported history type.")
    raw = await file.read()
    if len(raw) > 100_000:
        raise HTTPException(status_code=413, detail="Upload is limited to 100 KB.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=415, detail="Upload must be UTF-8 text or Markdown.") from exc
    return StreamingResponse(
        _import_records(text, author, repo, source_type),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _import_records(
    text: str,
    author: str,
    repo: str,
    source_type: str,
):
    entries = [part.strip() for part in re.split(r"\n(?:-{3,}|={3,})\n", text) if part.strip()]
    total = len(entries)
    if total > 50:
        yield _sse({"type": "error", "message": "Import is limited to 50 entries per request."})
        return
    yield _sse({"type": "start", "total": total, "backend": settings.memory_backend})
    try:
        memory = memory_service(repo)
    except Exception as exc:
        logger.exception("Could not initialize memory for history import")
        yield _sse({"type": "error", "message": str(exc)})
        return
    for index, content in enumerate(entries, start=1):
        memory_id = str(uuid.uuid4())
        ticket = re.search(r"\b[A-Z]{2,8}-\d+\b", content)
        metadata = {
            "pr_guard_id": memory_id,
            "type": source_type,
            "author": author,
            "date": date.today().isoformat(),
            "repo": repo,
            "module": "imported",
            "severity": "medium",
            "ticket_id": ticket.group(0) if ticket else "imported",
            "synthetic": "false",
            "source": "history-import",
        }
        try:
            result = await asyncio.to_thread(
                memory.retain,
                content,
                context=f"Imported {source_type.replace('_', ' ')}",
                occurred_at=date.today().isoformat(),
                metadata=metadata,
                tags=[f"repo:{repo}", f"type:{source_type}", "source:import"],
                document_id=f"import-{memory_id}",
            )
        except Exception as exc:
            logger.exception("History import failed at item %s/%s", index, total)
            yield _sse({"type": "error", "index": index, "total": total, "message": str(exc)})
            return
        yield _sse(
            {
                "type": "progress",
                "index": index,
                "total": total,
                "phase": "processing",
                "end_to_end_ms": result["end_to_end_ms"],
                "message": "Retain processing completed.",
            }
        )
    yield _sse({"type": "complete", "total": total})


@router.post("/replay")
async def replay() -> StreamingResponse:
    return StreamingResponse(
        stream_replay(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/eval")
def run_evaluation() -> dict[str, Any]:
    try:
        memory = memory_service()
        on = evaluate(True, memory=memory)
        off = evaluate(False)
        logger.info("Evaluation complete: memory_on=%s memory_off=%s", on, off)
        return {"memory_on": on, "memory_off": off, "fixture_count": len(PR_FIXTURES)}
    except Exception as exc:
        logger.exception("Evaluation failed")
        raise HTTPException(status_code=502, detail=f"Evaluation failed: {exc}") from exc


@router.post("/reset")
def reset_demo() -> dict[str, Any]:
    registry.reset_feedback()
    return {
        "status": "reset",
        "message": (
            "Local feedback and supersession state reset. Hindsight memories are intentionally retained."
        ),
    }


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=True)}\n\n"
