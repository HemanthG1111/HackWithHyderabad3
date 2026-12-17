from types import SimpleNamespace

from backend.memory import hindsight_adapter
from backend.memory import local


class FakeHindsightMemory:
    def __init__(self, bank_id: str | None = None) -> None:
        self.bank_id = bank_id or "base"
        self.ensured: str | None = None

    def ensure_bank(self, name: str) -> None:
        self.ensured = name


def test_hindsight_bank_is_stable_and_scoped_per_repository(monkeypatch) -> None:
    monkeypatch.setattr(
        "backend.config.settings",
        SimpleNamespace(memory_backend="hindsight", hindsight_bank_id="pr-guard"),
    )
    monkeypatch.setattr(hindsight_adapter, "HindsightMemory", FakeHindsightMemory)

    default = local.memory_service("acme/payments-api")
    first = local.memory_service("team/service")
    same = local.memory_service("team/service")
    other = local.memory_service("another/service")

    assert default.bank_id == "base"
    assert first.bank_id == same.bank_id
    assert first.bank_id != other.bank_id
    assert first.ensured == "team/service"
