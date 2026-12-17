from backend.memory.registry import MemoryRegistry


def test_confidence_responds_to_acceptance_and_dismissal(tmp_path) -> None:
    registry = MemoryRegistry(tmp_path / "registry.sqlite3")
    assert registry.confidence("memory-1") == 0.5
    accepted = registry.feedback("memory-1", accepted=True)
    assert accepted["confidence"] > 0.5
    dismissed = registry.feedback("memory-1", accepted=False)
    assert dismissed["confidence"] == 0.5
    assert dismissed["suggest_retirement"] is False


def test_repeated_dismissals_suggest_retirement_and_reset_keeps_supersession(tmp_path) -> None:
    registry = MemoryRegistry(tmp_path / "registry.sqlite3")
    for _ in range(3):
        result = registry.feedback("stale-rule", accepted=False)
    assert result["suggest_retirement"] is True
    registry.supersede("old-rule", "new-rule")
    registry.reset_feedback()
    assert registry.confidence("stale-rule") == 0.5
    assert registry.superseded_by("old-rule") == "new-rule"
