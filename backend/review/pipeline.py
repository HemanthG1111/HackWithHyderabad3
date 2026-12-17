from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import Iterable

from openai import OpenAI
from pydantic import ValidationError

from backend.config import settings
from backend.detectors.parser import DiffFile, changed_line_chunks, parse_unified_diff
from backend.detectors.rules import DetectedIssue, detect
from backend.memory.hindsight_adapter import MemoryRecord
from backend.memory.local import memory_service
from backend.memory.registry import MemoryRegistry
from backend.models import Citation, LLMFinding, LLMReview, ReviewFinding, ReviewResponse, Verdict

logger = logging.getLogger("pr_guard.review")


def _queries(issue: str, file_path: str) -> list[str]:
    module = file_path.rsplit("/", 1)[0] if "/" in file_path else file_path
    subject = re.sub(r"\s+", " ", issue).strip()
    specificity = ""
    if "timeout" in subject.lower():
        specificity = (
            " PAY-1842 PLAT-441 PR-5190 ENG-401 2-second connect timeout "
            "10-second read timeout stalled worker incident"
        )
    elif "payout" in subject.lower() or "idempotency" in subject.lower():
        specificity = " PAY-2208 idempotency key duplicate payout incident"
    elif "exception" in subject.lower():
        specificity = " SEC-1188 raw exception response sensitive detail incident"
    elif "pagination" in subject.lower() or "unpaginated" in subject.lower():
        specificity = " ORD-7341 unpaginated query pagination incident"
    return [
        f"Team incidents and post-mortems about {subject} in module {module}{specificity}",
        f"Current review rules, accepted feedback, and fixes for {subject} in {module}{specificity}",
    ]


def _memory_type(record: MemoryRecord) -> str:
    return record.metadata.get("type") or next(
        (tag.removeprefix("type:") for tag in record.tags if tag.startswith("type:")),
        record.type,
    )


def _citation(record: MemoryRecord, registry: MemoryRegistry) -> Citation:
    return Citation(
        id=record.id,
        type=_memory_type(record),
        text=record.text,
        author=record.metadata.get("author", "Unknown"),
        date=record.metadata.get("date") or record.occurred_at or "Undated",
        confidence=registry.confidence(record.id),
        tags=record.tags,
        status=record.metadata.get("rule_status"),
        superseded_by=registry.superseded_by(record.id),
    )


def _fallback_replacement(issue: DetectedIssue, original: str) -> str:
    if issue.rule_id == "http-timeout":
        if "fetch(" in original:
            return original
        return re.sub(r"\)\s*$", ", timeout=10)", original)
    if issue.rule_id == "raw-exception":
        return re.sub(r"detail\s*=\s*.*", 'detail="Internal server error")', original)
    if issue.rule_id == "unbounded-retry":
        if re.search(r"\bwhile\s*\(\s*true\s*\)", original, re.IGNORECASE):
            return re.sub(
                r"\bwhile\s*\(\s*true\s*\)",
                "for (let attempt = 0; attempt < 3; attempt += 1)",
                original,
                flags=re.IGNORECASE,
            )
        return re.sub(r"while\s+True\s*:", "for attempt in range(3):", original)
    if issue.rule_id == "secret-log":
        return re.sub(r"logger\.\w+\s*\(.*", 'logger.debug("OAuth callback processed")', original)
    if issue.rule_id == "query-all":
        return re.sub(r"\.all\s*\(\s*\)", ".limit(100).all()", original)
    return original


def _make_patch(path: str, line: int, old: str, new: str) -> str:
    if old == new:
        return ""
    return "\n".join(
        [
            f"--- a/{path}",
            f"+++ b/{path}",
            f"@@ -{line},1 +{line},1 @@",
            f"-{old}",
            f"+{new}",
        ]
    )


def _deterministic_candidates(files: list[DiffFile]) -> list[DetectedIssue]:
    results: list[DetectedIssue] = []
    for file in files:
        results.extend(detect(file))
    unique: dict[tuple[str, str, int], DetectedIssue] = {}
    for item in results:
        unique[(item.rule_id, item.file, item.line)] = item
    return list(unique.values())


def _tool_schema() -> dict[str, object]:
    return {
        "type": "function",
        "function": {
            "name": "submit_review",
            "description": "Submit a strictly structured code review. Cite only supplied memory IDs.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "verdict": {"type": "string", "enum": ["APPROVED", "WARN", "BLOCKED"]},
                    "findings": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "file": {"type": "string"},
                                "line": {"type": "integer", "minimum": 1},
                                "issue": {"type": "string"},
                                "cited_memory_ids": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                                "severity": {
                                    "type": "string",
                                    "enum": ["critical", "high", "medium", "low"],
                                },
                                "reasoning": {"type": "string"},
                                "patch": {"type": "string"},
                            },
                            "required": [
                                "file",
                                "line",
                                "issue",
                                "cited_memory_ids",
                                "severity",
                                "reasoning",
                                "patch",
                            ],
                        },
                    },
                },
                "required": ["verdict", "findings"],
            },
            "strict": True,
        },
    }


def _parse_tool_response(response: object) -> LLMReview:
    message = response.choices[0].message  # type: ignore[attr-defined]
    raw: str | None = None
    calls = getattr(message, "tool_calls", None)
    if calls:
        call = next(
            (
                item for item in calls
                if getattr(getattr(item, "function", None), "name", None) == "submit_review"
            ),
            None,
        )
        if call is not None:
            raw = call.function.arguments
    if raw is None:
        raw = message.content
    if not raw:
        raise ValueError("Groq returned neither a submit_review call nor JSON content.")
    decoded = json.loads(raw)
    return LLMReview.model_validate(decoded)


def _run_llm(
    files: list[DiffFile],
    candidates: list[DetectedIssue],
    memories: list[MemoryRecord],
) -> LLMReview | None:
    if not settings.groq_api_key:
        logger.warning("Groq API key is not configured; deterministic review will be used.")
        return None

    client = OpenAI(api_key=settings.groq_api_key, base_url="https://api.groq.com/openai/v1")
    candidate_text = [
        {
            "file": issue.file,
            "line": issue.line,
            "issue": issue.issue,
            "severity": issue.severity,
            "reasoning": issue.reasoning,
            "patch_hint": issue.patch,
        }
        for issue in candidates
    ]
    prioritized_memories = sorted(
        memories,
        key=lambda item: 0 if _memory_type(item) == "incident" else 1,
    )
    memory_text = [
        {
            "id": item.id,
            "type": _memory_type(item),
            "text": item.text,
            "author": item.metadata.get("author", "Unknown"),
            "date": item.metadata.get("date") or item.occurred_at,
        }
        for item in prioritized_memories[:24]
    ]
    tool = _tool_schema()
    all_findings: list[LLMFinding] = []
    claimed_blocked = False
    for file in files:
        for chunk in changed_line_chunks(file):
            chunk_lines = {line for line, _ in chunk}
            local_candidates = [
                candidate
                for candidate in candidate_text
                if candidate["file"] == file.path and candidate["line"] in chunk_lines
            ]
            changed = "\n".join(f"{line}: {text}" for line, text in chunk)
            prompt = (
                "Review this changed-code chunk for actionable reliability, security, and correctness issues. "
                "Only report problems visible in these added lines. Cite only supplied memory IDs; never invent IDs. "
                "When a supplied incident directly matches the detected issue, prioritize its incident citation. "
                "Return a small unified diff patch for each finding where practical. A BLOCKED verdict is justified "
                "only when a recalled incident directly matches the proposed change. Use the submit_review function.\n\n"
                f"File: {file.path}\nChanged code with new-file line numbers:\n{changed}\n\n"
                f"Deterministic candidates:\n{json.dumps(local_candidates, ensure_ascii=True)}\n\n"
                f"Recalled team memory:\n{json.dumps(memory_text, ensure_ascii=True)}"
            )
            chunk_review = _call_llm(client, prompt, tool)
            if chunk_review is None:
                return None
            claimed_blocked = claimed_blocked or chunk_review.verdict == "BLOCKED"
            all_findings.extend(chunk_review.findings)
    verdict = "BLOCKED" if claimed_blocked else "WARN" if all_findings else "APPROVED"
    return LLMReview(verdict=verdict, findings=all_findings)


def _call_llm(client: OpenAI, prompt: str, tool: dict[str, object]) -> LLMReview | None:
    for model, max_attempts in (
        (settings.groq_primary_model, 2),
        (settings.groq_fallback_model, 1),
    ):
        for attempt in range(max_attempts):
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {
                            "role": "system",
                            "content": "You are PR Guard. Be precise, evidence-based, and obey the review schema.",
                        },
                        {"role": "user", "content": prompt},
                    ],
                    tools=[tool],
                    tool_choice={"type": "function", "function": {"name": "submit_review"}},
                    temperature=0,
                    max_tokens=5000,
                )
                return _parse_tool_response(response)
            except (ValidationError, ValueError, json.JSONDecodeError) as exc:
                logger.warning(
                    "Groq review response validation failed for model %s on attempt %s: %s",
                    model,
                    attempt + 1,
                    exc,
                )
            except Exception:
                logger.exception(
                    "Groq review request failed for model %s on attempt %s",
                    model,
                    attempt + 1,
                )
    return None


def _nearest_changed_line(file: DiffFile, requested: int) -> int | None:
    if not file.additions:
        return None
    return min((line for line, _ in file.additions), key=lambda line: abs(line - requested))


def _issue_evidence_terms(issue: DetectedIssue | None, finding_text: str) -> set[str]:
    detector_terms = {
        "http-timeout": {"timeout", "deadline", "abort"},
        "raw-exception": {"exception", "error", "stacktrace", "disclosure"},
        "unbounded-retry": {"retry", "backoff", "attempt", "storm"},
        "secret-log": {"credential", "secret", "token", "password", "redact"},
        "query-all": {"pagination", "paginate", "unbounded", "limit", "rows"},
        "unbounded-select": {"pagination", "paginate", "unbounded", "limit", "rows"},
        "n-plus-one": {"n+1", "per-item", "database", "query"},
        "missing-idempotency": {"idempotency", "duplicate", "replay"},
    }
    if issue is not None and issue.rule_id in detector_terms:
        return detector_terms[issue.rule_id]
    return {
        token
        for token in re.findall(r"[a-z0-9]+", finding_text.lower())
        if len(token) >= 5
    }


def _memory_supports_issue(
    record: MemoryRecord,
    issue: DetectedIssue | None,
    finding_text: str,
) -> bool:
    evidence_terms = _issue_evidence_terms(issue, finding_text)
    memory_text = f"{record.text} {' '.join(record.tags)}".lower()
    memory_terms = set(re.findall(r"[a-z0-9]+", memory_text))
    return bool(evidence_terms & memory_terms)


def _to_finding(
    file: DiffFile,
    issue: DetectedIssue | None,
    llm_issue: object,
    recalled: dict[str, MemoryRecord],
    all_recalled: dict[str, MemoryRecord],
    registry: MemoryRegistry,
) -> ReviewFinding | None:
    target_file = getattr(llm_issue, "file", None) or (issue.file if issue else "")
    target = next((entry for entry in [file] if entry.path == target_file), None)
    if target is None:
        return None
    requested_line = getattr(llm_issue, "line", None) or (issue.line if issue else 1)
    line = _nearest_changed_line(target, requested_line)
    if line is None:
        return None

    line_text = next((text for changed_line, text in target.additions if changed_line == line), "")
    cited_ids: list[str] = []
    grounding_notes: list[str] = []
    citations: list[Citation] = []
    for memory_id in dict.fromkeys(getattr(llm_issue, "cited_memory_ids", []) or []):
        if memory_id not in all_recalled:
            grounding_notes.append(f"Unsupported memory citation {memory_id} was removed.")
            continue
        if memory_id not in recalled:
            grounding_notes.append(f"Superseded memory {memory_id} was not used as current guidance.")
            continue
        record = recalled[memory_id]
        finding_text = " ".join(
            (
                getattr(llm_issue, "issue", ""),
                getattr(llm_issue, "reasoning", ""),
            )
        )
        if not _memory_supports_issue(record, issue, finding_text):
            grounding_notes.append(
                f"Memory {memory_id} was recalled but does not support this finding and was removed."
            )
            continue
        cited_ids.append(memory_id)
        citations.append(_citation(record, registry))

    if issue is not None and recalled:
        ranked = [
            record
            for record in recalled.values()
            if _memory_type(record) in {"incident", "rule", "review_feedback"}
            and _memory_supports_issue(record, issue, issue.issue)
        ]
        incident_ranked = [record for record in ranked if _memory_type(record) == "incident"]
        if incident_ranked:
            relevant_incident = incident_ranked[0]
            if relevant_incident.id not in cited_ids:
                cited_ids.append(relevant_incident.id)
                citations.append(_citation(relevant_incident, registry))
        elif not cited_ids and ranked:
            cited_ids.append(ranked[0].id)
            citations.append(_citation(ranked[0], registry))

    raw_patch = getattr(llm_issue, "patch", "") or ""
    if raw_patch and ("--- " not in raw_patch or "+++ " not in raw_patch):
        grounding_notes.append("The suggested patch was normalized to a one-line unified diff preview.")
        raw_patch = ""
    if not raw_patch and issue is not None:
        raw_patch = _make_patch(
            issue.file,
            issue.line,
            line_text,
            _fallback_replacement(issue, line_text),
        )
    severity = getattr(llm_issue, "severity", None) or (issue.severity if issue else "medium")
    return ReviewFinding(
        id=str(uuid.uuid4()),
        file=target_file,
        line=line,
        detector_id=issue.rule_id if issue else None,
        issue=getattr(llm_issue, "issue", None) or (issue.issue if issue else "Review finding"),
        severity=severity,
        reasoning=getattr(llm_issue, "reasoning", None) or (issue.reasoning if issue else ""),
        patch=raw_patch,
        cited_memory_ids=cited_ids,
        citations=citations,
        grounding_note=" ".join(grounding_notes) or None,
    )


def _verdict(findings: Iterable[ReviewFinding]) -> Verdict:
    items = list(findings)
    incident_backed = any(
        citation.type == "incident"
        for finding in items
        for citation in finding.citations
    )
    if incident_backed:
        return "BLOCKED"
    if items:
        return "WARN"
    return "APPROVED"


def review_diff(
    diff: str,
    *,
    repo: str,
    use_memory: bool = True,
    use_llm: bool = True,
    memory_override: object | None = None,
) -> ReviewResponse:
    files = parse_unified_diff(diff)
    code_files = [file for file in files if file.is_code and file.additions]
    if not code_files:
        return ReviewResponse(
            verdict="APPROVED",
            findings=[],
            memories_recalled=[],
            analysis_mode="deterministic",
            message="No changed code lines to review.",
        )

    candidates = _deterministic_candidates(code_files)
    recalled_records: dict[str, MemoryRecord] = {}
    recall_latency_ms: float | None = None
    memory_error: str | None = None
    if use_memory:
        try:
            memory = memory_override or memory_service(repo)
        except Exception as exc:
            logger.warning("Hindsight memory could not initialize for repo %s: %s", repo, exc)
            memory_error = "Hindsight memory could not initialize; review continued with available deterministic checks."
            memory = None
        recall_timings: list[float] = []
        query_issues = candidates or [
            DetectedIssue(
                "general-review",
                code_files[0].path,
                code_files[0].additions[0][0],
                "Reliability, security, and correctness risks in changed code",
                "low",
                "Targeted team guidance for the modified module.",
                "",
            )
        ]
        if memory is not None:
            for issue in query_issues:
                for query in _queries(issue.issue, issue.file):
                    try:
                        results, elapsed = memory.recall(query, max_tokens=5000)
                    except Exception as exc:
                        logger.warning("Hindsight recall unavailable for query %r: %s", query, exc)
                        memory_error = "Hindsight recall unavailable; review continued with available deterministic checks."
                        continue
                    if elapsed is not None:
                        recall_timings.append(elapsed)
                    for record in results:
                        recalled_records.setdefault(record.id, record)
        if recall_timings:
            recall_latency_ms = round(sum(recall_timings), 1)

    registry = MemoryRegistry()
    active_memories = {
        memory_id: record
        for memory_id, record in recalled_records.items()
        if not registry.is_superseded(memory_id)
    }
    llm_review = (
        _run_llm(
            code_files,
            candidates,
            list(active_memories.values()) if use_memory else [],
        )
        if use_llm
        else None
    )
    if llm_review is None and use_memory:
        llm_issues = [
            LLMFinding(
                file=issue.file,
                line=issue.line,
                issue=issue.issue,
                severity=issue.severity,
                reasoning=issue.reasoning,
            )
            for issue in candidates
        ]
        analysis_mode = "deterministic"
    else:
        llm_issues = llm_review.findings if llm_review is not None else [
            LLMFinding(
                file=issue.file,
                line=issue.line,
                issue=issue.issue,
                severity=issue.severity,
                reasoning=issue.reasoning,
            )
            for issue in candidates
        ]
        analysis_mode = (
            "groq"
            if llm_review is not None
            else "deterministic" if use_memory else "no-memory"
        )

    if use_memory and llm_review is not None:
        try:
            memory = memory_override or memory_service(repo)
        except Exception as exc:
            logger.warning("Hindsight memory could not initialize for follow-up recall in repo %s: %s", repo, exc)
            memory_error = "Hindsight memory could not initialize; review continued with available deterministic checks."
            memory = None
        candidate_keys = {(item.file, item.line) for item in candidates}
        recall_timings = [recall_latency_ms] if recall_latency_ms is not None else []
        if memory is not None:
            for item in llm_review.findings:
                if (item.file, item.line) in candidate_keys:
                    continue
                for query in _queries(item.issue, item.file):
                    try:
                        results, elapsed = memory.recall(query, max_tokens=5000)
                    except Exception as exc:
                        logger.warning("Hindsight recall unavailable for follow-up query %r: %s", query, exc)
                        memory_error = "Hindsight recall unavailable; review continued with available deterministic checks."
                        continue
                    if elapsed is not None:
                        recall_timings.append(elapsed)
                    for record in results:
                        recalled_records.setdefault(record.id, record)
        if recall_timings:
            recall_latency_ms = round(sum(recall_timings), 1)

    active_memories = {
        memory_id: record
        for memory_id, record in recalled_records.items()
        if not registry.is_superseded(memory_id)
    }

    by_file = {file.path: file for file in code_files}
    candidate_map = {(item.file, item.line): item for item in candidates}
    findings: list[ReviewFinding] = []
    for item in llm_issues:
        target_file = getattr(item, "file", "")
        issue = candidate_map.get((target_file, getattr(item, "line", -1)))
        finding = _to_finding(
            by_file.get(target_file, code_files[0]),
            issue,
            item,
            active_memories,
            recalled_records,
            registry,
        )
        if finding is not None:
            findings.append(finding)

    final_verdict = _verdict(findings)
    if llm_review is not None and llm_review.verdict == "BLOCKED" and final_verdict != "BLOCKED":
        logger.warning("Discarded unsupported BLOCKED verdict without a grounded incident citation.")

    recalled_cards = [
        _citation(record, registry)
        for record in recalled_records.values()
    ]
    if memory_error:
        message = (
            f"{memory_error} Groq review also completed."
            if llm_review is not None
            else memory_error
        )
    elif analysis_mode == "deterministic" and use_llm:
        message = (
            "Groq review could not complete after the primary retry and fallback model; "
            "deterministic findings are shown. Check server logs for provider details."
        )
    elif analysis_mode == "no-memory":
        message = (
            "Memory is OFF for this comparison; the recall step alone was skipped."
            if use_memory is False
            else "LLM analysis is disabled for this replay event."
        )
    else:
        message = (
            "LLM analysis is disabled for this replay event."
            if not use_llm
            else "Memory is OFF for this comparison; the recall step alone was skipped."
            if not use_memory
            else "Review grounded against recalled team memory."
        )
    return ReviewResponse(
        verdict=final_verdict,
        findings=findings,
        memories_recalled=recalled_cards,
        recall_latency_ms=recall_latency_ms,
        analysis_mode=analysis_mode,
        message=message,
    )
