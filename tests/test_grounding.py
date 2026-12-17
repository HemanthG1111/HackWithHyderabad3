from backend.memory.hindsight_adapter import MemoryRecord
from backend.memory.registry import MemoryRegistry
from backend.models import Citation, LLMFinding, ReviewFinding
from backend.review.pipeline import _to_finding, _verdict
from backend.detectors.parser import DiffFile
from backend.detectors.rules import DetectedIssue


def _record(record_id: str, kind: str) -> MemoryRecord:
    return MemoryRecord(
        id=record_id,
        text=f"Synthetic {kind} says set a timeout.",
        type="world",
        context="test",
        metadata={"type": kind, "author": "Asha", "date": "2025-01-17"},
        tags=[f"type:{kind}"],
        occurred_at="2025-01-17",
        mentioned_at="2025-01-18",
    )


def test_unsupported_citations_are_removed_and_flagged(tmp_path) -> None:
    record = _record("grounded-id", "incident")
    file = DiffFile(path="app/client.py", additions=[(14, "requests.get(url)")], is_code=True)
    model_finding = LLMFinding(
        file=file.path,
        line=14,
        issue="Missing timeout",
        severity="high",
        reasoning="The call can hang.",
        cited_memory_ids=["hallucinated-id", record.id],
    )
    finding = _to_finding(
        file,
        None,
        model_finding,
        {record.id: record},
        {record.id: record},
        MemoryRegistry(tmp_path / "registry.sqlite3"),
    )
    assert finding is not None
    assert finding.cited_memory_ids == [record.id]
    assert finding.citations[0].author == "Asha"
    assert "Unsupported memory citation" in (finding.grounding_note or "")


def test_unrelated_recalled_incident_cannot_support_or_block_finding(tmp_path) -> None:
    unrelated = MemoryRecord(
        id="incident-unrelated",
        text="A database pagination incident affected the reporting service.",
        type="world",
        context="incident",
        metadata={"type": "incident", "author": "Asha"},
        tags=["type:incident"],
        occurred_at="2025-01-17",
        mentioned_at="2025-01-18",
    )
    file = DiffFile(path="app/client.py", additions=[(14, "requests.get(url)")], is_code=True)
    issue = DetectedIssue(
        "http-timeout",
        file.path,
        14,
        "Outbound HTTP request has no explicit timeout.",
        "high",
        "A stalled upstream can pin workers.",
        "Add timeout=10.",
    )
    model_finding = LLMFinding(
        file=file.path,
        line=14,
        issue=issue.issue,
        severity="high",
        reasoning="A recalled incident requires evidence about an HTTP timeout.",
        cited_memory_ids=[unrelated.id],
    )

    finding = _to_finding(
        file,
        issue,
        model_finding,
        {unrelated.id: unrelated},
        {unrelated.id: unrelated},
        MemoryRegistry(tmp_path / "registry.sqlite3"),
    )

    assert finding is not None
    assert finding.cited_memory_ids == []
    assert finding.citations == []
    assert "does not support this finding" in (finding.grounding_note or "")
    assert _verdict([finding]) == "WARN"


def test_relevant_recalled_incident_can_support_finding(tmp_path) -> None:
    incident = _record("incident-timeout", "incident")
    file = DiffFile(path="app/client.py", additions=[(14, "requests.get(url)")], is_code=True)
    issue = DetectedIssue(
        "http-timeout",
        file.path,
        14,
        "Outbound HTTP request has no explicit timeout.",
        "high",
        "A stalled upstream can pin workers.",
        "Add timeout=10.",
    )
    model_finding = LLMFinding(
        file=file.path,
        line=14,
        issue=issue.issue,
        severity="high",
        reasoning="A prior timeout incident matches this request.",
        cited_memory_ids=[incident.id],
    )

    finding = _to_finding(
        file,
        issue,
        model_finding,
        {incident.id: incident},
        {incident.id: incident},
        MemoryRegistry(tmp_path / "registry.sqlite3"),
    )

    assert finding is not None
    assert finding.cited_memory_ids == [incident.id]
    assert _verdict([finding]) == "BLOCKED"


def test_relevant_incident_is_added_when_model_cites_only_a_rule(tmp_path) -> None:
    incident = _record("incident-timeout", "incident")
    rule = _record("rule-timeout", "rule")
    file = DiffFile(path="app/client.py", additions=[(14, "requests.get(url)")], is_code=True)
    issue = DetectedIssue(
        "http-timeout",
        file.path,
        14,
        "Outbound HTTP request has no explicit timeout.",
        "high",
        "A stalled upstream can pin workers.",
        "Add timeout=10.",
    )
    model_finding = LLMFinding(
        file=file.path,
        line=14,
        issue=issue.issue,
        severity="high",
        reasoning="The team rule requires an explicit timeout.",
        cited_memory_ids=[rule.id],
    )

    finding = _to_finding(
        file,
        issue,
        model_finding,
        {incident.id: incident, rule.id: rule},
        {incident.id: incident, rule.id: rule},
        MemoryRegistry(tmp_path / "registry.sqlite3"),
    )

    assert finding is not None
    assert finding.cited_memory_ids == [rule.id, incident.id]
    assert finding.citations[0].type == "rule"
    assert finding.citations[1].type == "incident"
    assert _verdict([finding]) == "BLOCKED"


def test_blocked_verdict_requires_a_grounded_incident_citation() -> None:
    ungrounded = ReviewFinding(
        id="one",
        file="app/client.py",
        line=14,
        issue="Issue",
        severity="high",
        reasoning="Reason",
    )
    grounded = ungrounded.model_copy(
        update={
            "citations": [
                Citation(
                    id="inc-1",
                    type="incident",
                    text="Incident post-mortem",
                    author="Asha",
                    date="2025-01-17",
                    confidence=0.5,
                )
            ],
            "cited_memory_ids": ["inc-1"],
        }
    )
    rule_only = ungrounded.model_copy(
        update={
            "citations": [
                Citation(
                    id="rule-1",
                    type="rule",
                    text="Current rule",
                    author="Asha",
                    date="2025-01-17",
                    confidence=0.5,
                )
            ],
            "cited_memory_ids": ["rule-1"],
        }
    )
    assert _verdict([ungrounded]) == "WARN"
    assert _verdict([rule_only]) == "WARN"
    assert _verdict([grounded]) == "BLOCKED"
