from backend.memory.hindsight_adapter import MemoryRecord
from backend.memory.registry import MemoryRegistry
from backend.models import Citation, LLMFinding, ReviewFinding
from backend.review.pipeline import _to_finding, _verdict
from backend.detectors.parser import DiffFile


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
    assert _verdict([ungrounded]) == "REVIEW"
    assert _verdict([rule_only]) == "REVIEW"
    assert _verdict([grounded]) == "BLOCKED"
