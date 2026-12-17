from types import SimpleNamespace
from backend.memory.hindsight_adapter import HindsightMemory


class FakeClient:
    last_retain: dict[str, object] | None = None
    last_bank: dict[str, object] | None = None

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None

    def retain(self, **kwargs):
        FakeClient.last_retain = kwargs
        return SimpleNamespace(success=True, bank_id=kwargs["bank_id"], items_count=1, var_async=False)

    def recall(self, **_kwargs):
        result = SimpleNamespace(
            id="memory-1",
            text="A rule with metadata.",
            type="world",
            context="team rule",
            metadata={"type": "rule", "author": "Asha"},
            tags=["type:rule"],
            occurred_start="2025-01-01",
            mentioned_at="2025-01-02",
        )
        return SimpleNamespace(results=[result])

    def create_bank(self, **kwargs):
        FakeClient.last_bank = kwargs
        return SimpleNamespace(id=kwargs["bank_id"])


def test_hindsight_adapter_uses_verified_cloud_call_shapes(monkeypatch) -> None:
    monkeypatch.setattr(
        "backend.memory.hindsight_adapter.settings",
        SimpleNamespace(
            hindsight_base_url="https://example.invalid",
            hindsight_api_key="test-token",
            hindsight_bank_id="default",
        ),
    )
    monkeypatch.setattr("backend.memory.hindsight_adapter.Hindsight", FakeClient)
    memory = HindsightMemory("repo-bank")
    memory.ensure_bank("team/service")
    retained = memory.retain(
        "rule content",
        context="team rule",
        occurred_at="2025-01-01",
        metadata={"type": "rule"},
        tags=["type:rule"],
    )
    records, latency = memory.recall("specific rule query")
    assert retained["async"] is False
    assert FakeClient.last_retain["bank_id"] == "repo-bank"
    assert FakeClient.last_retain["retain_async"] is False
    assert FakeClient.last_retain["metadata"] == {"type": "rule"}
    assert records[0].id == "memory-1"
    assert records[0].metadata["author"] == "Asha"
    assert latency >= 0
    assert FakeClient.last_bank["bank_id"] == "repo-bank"
    assert "team/service" in FakeClient.last_bank["reflect_mission"]
