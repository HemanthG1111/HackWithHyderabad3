from types import SimpleNamespace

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


def test_seed_demo_requires_hindsight_and_returns_seed_status(monkeypatch) -> None:
    with TestClient(app) as client:
        monkeypatch.setattr(routes, "settings", SimpleNamespace(memory_backend="local"))
        unavailable = client.post("/api/seed-demo")
        assert unavailable.status_code == 409

        monkeypatch.setattr(routes, "settings", SimpleNamespace(memory_backend="hindsight"))
        monkeypatch.setattr(
            routes,
            "seed_cloud",
            lambda repo: {
                "bank_id": "demo-bank",
                "repo": repo,
                "seed_items": 30,
                "items_count": 30,
                "async": False,
                "end_to_end_ms": 42.0,
                "supersession_linked": True,
            },
        )
        seeded = client.post("/api/seed-demo?repo=team%2Fcheckout")

    assert seeded.status_code == 200
    assert seeded.json()["status"] == "seeded"
    assert seeded.json()["items_count"] == 30
    assert seeded.json()["repo"] == "team/checkout"


def test_brief_review_and_teach_route_aliases_are_registered() -> None:
    paths = {route.path for route in app.routes}
    assert "/api/review-pr" in paths
    assert "/api/teach-memory" in paths
    assert "/api/memories" in paths
    assert "/api/seed-demo" in paths
    assert "/api/review" in paths
    assert "/api/teach" in paths
    assert "/api/memory" in paths
