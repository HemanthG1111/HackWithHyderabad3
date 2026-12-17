from backend.data.seed import PR_FIXTURES
from backend.eval import score_batch
from backend.replay import _timeline


class Finding:
    def __init__(
        self,
        detector_id: str,
        cited_memory_ids: list[str] | None = None,
        citations: list[object] | None = None,
    ) -> None:
        self.detector_id = detector_id
        self.cited_memory_ids = cited_memory_ids or []
        self.citations = citations or []


class Citation:
    def __init__(self, memory_id: str, kind: str) -> None:
        self.id = memory_id
        self.type = kind


def test_replay_contains_25_chronological_events_over_30_days() -> None:
    events = _timeline()
    assert len(events) == 25
    assert sum(event["kind"] == "memory" for event in events) == 13
    assert sum(event["kind"] == "pr" for event in events) == 12
    assert [event["date"] for event in events] == sorted(event["date"] for event in events)
    dates = [event["date"] for event in events]
    assert dates[0] == "2025-11-01"
    assert dates[-1] == "2025-11-30"


def test_eval_score_uses_known_issues_and_checks_citation_grounding() -> None:
    cases = [
        (
            "timeout",
            [Finding("timeout", ["memory-1"], [Citation("memory-1", "incident")])],
            {"memory-1"},
        ),
        (None, [], set()),
        ("retry", [], set()),
    ]
    result = score_batch(cases)
    assert result["true_positives"] == 1
    assert result["false_positives"] == 0
    assert result["false_negatives"] == 1
    assert result["citation_grounding_rate"] == 1.0
    assert result["cited_recall"] == 0.5
    assert result["grounding_valid"] is True


def test_scripted_eval_contains_known_risk_and_safe_changes() -> None:
    assert any(fixture["expected"] for fixture in PR_FIXTURES)
    assert any(not fixture["expected"] for fixture in PR_FIXTURES)
