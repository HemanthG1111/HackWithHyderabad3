from fastapi.testclient import TestClient

from backend.api import routes
from backend.app import app
from backend.memory.registry import MemoryRegistry


class FakeMemory:
    def __init__(self) -> None:
        self.retained: list[dict[str, object]] = []

    def retain(self, content: str, **kwargs: object) -> dict[str, object]:
        self.retained.append({"content": content, **kwargs})
        return {"bank_id": "test-bank", "items_count": 1, "async": False}


def test_feedback_and_retirement_retain_author_provenance(monkeypatch, tmp_path) -> None:
    memory = FakeMemory()
    registry = MemoryRegistry(tmp_path / "registry.sqlite3")
    monkeypatch.setattr(routes, "memory_service", lambda _repo: memory)
    monkeypatch.setattr(routes, "registry", registry)

    with TestClient(app) as client:
        feedback = client.post(
            "/api/feedback",
            json={
                "memory_ids": ["rule-1"],
                "finding_id": "finding-1",
                "issue": "An outbound request is missing a timeout.",
                "repo": "team/service",
                "author": "Asha Menon",
                "accepted": True,
            },
        )
        retirement = client.post(
            "/api/retirement",
            json={
                "memory_id": "rule-1",
                "reason": "Repeated reviewer dismissals.",
                "repo": "team/service",
                "author": "Asha Menon",
            },
        )

    assert feedback.status_code == 200
    assert feedback.json()["memories"][0]["confidence"] > 0.5
    assert retirement.status_code == 200
    assert retirement.json()["requires_human_approval"] is True
    assert len(memory.retained) == 2
    assert memory.retained[0]["metadata"]["author"] == "Asha Menon"
    assert memory.retained[1]["metadata"]["author"] == "Asha Menon"
    assert memory.retained[1]["metadata"]["proposal_by"] == "PR Guard"
