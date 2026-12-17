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
