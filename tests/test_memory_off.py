from backend.data.seed import PR_FIXTURES
from backend.models import LLMReview
from backend.review import pipeline


def test_memory_off_skips_recall_but_still_calls_review_llm(monkeypatch) -> None:
    def fail_if_called():
        raise AssertionError("Memory service should not be constructed with memory off.")

    observed: list[list[object]] = []

    def fake_llm(files, candidates, memories):
        observed.append(memories)
        return LLMReview(verdict="APPROVED", findings=[])

    monkeypatch.setattr(pipeline, "memory_service", fail_if_called)
    monkeypatch.setattr(pipeline, "_run_llm", fake_llm)
    result = pipeline.review_diff(
        PR_FIXTURES[0]["diff"],
        repo="acme/payments-api",
        use_memory=False,
        use_llm=True,
    )
    assert result.verdict == "APPROVED"
    assert result.analysis_mode == "groq"
    assert observed == [[]]


def test_hindsight_recall_failure_degrades_to_deterministic_review(monkeypatch) -> None:
    class FailingMemory:
        def recall(self, query: str, *, max_tokens: int = 4096):
            raise RuntimeError("Hindsight unavailable")

    monkeypatch.setattr(pipeline, "memory_service", lambda repo: FailingMemory())

    result = pipeline.review_diff(
        PR_FIXTURES[0]["diff"],
        repo="acme/payments-api",
        use_memory=True,
        use_llm=False,
    )

    assert result.verdict == "WARN"
    assert result.findings
    assert result.findings[0].detector_id == "http-timeout"
    assert result.memories_recalled == []
    assert "Hindsight recall unavailable" in result.message
