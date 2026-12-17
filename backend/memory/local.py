from __future__ import annotations

import hashlib
import re
import threading
import uuid
from datetime import datetime

from backend.memory.hindsight_adapter import MemoryRecord

_lock = threading.Lock()
_records: list[MemoryRecord] = []


def _ensure_seeded() -> None:
    if _records:
        return
    from backend.data.seed import SEED_MEMORIES

    with _lock:
        if not _records:
            for item in SEED_MEMORIES:
                _records.append(
                    MemoryRecord(
                        id=item["id"],
                        text=item["content"],
                        type=item["metadata"]["type"],
                        context=item["context"],
                        metadata=item["metadata"],
                        tags=item["tags"],
                        occurred_at=item["date"],
                        mentioned_at=item["date"],
                    )
                )


class LocalMemory:
    """Clearly labeled, process-local fixture backend. It is not Hindsight."""

    label = "LOCAL STUB — synthetic fixture memory; not Hindsight and not persistent."

    def recall(self, query: str, *, max_tokens: int = 4096) -> tuple[list[MemoryRecord], None]:
        _ensure_seeded()
        terms = {word.lower() for word in re.findall(r"[a-zA-Z0-9_-]{3,}", query)}
        ranked: list[tuple[int, MemoryRecord]] = []
        for record in _records:
            haystack = f"{record.text} {' '.join(record.tags)}".lower()
            score = sum(term in haystack for term in terms)
            if score:
                ranked.append((score, record))
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        return [record for _, record in ranked[:8]], None

    def retain(
        self,
        content: str,
        *,
        context: str,
        occurred_at: datetime | str,
        metadata: dict[str, str],
        tags: list[str],
        document_id: str | None = None,
    ) -> dict[str, object]:
        _ensure_seeded()
        record_id = metadata.get("pr_guard_id", str(uuid.uuid4()))
        record = MemoryRecord(
            id=record_id,
            text=content,
            type=metadata.get("type", "rule"),
            context=context,
            metadata=metadata,
            tags=tags,
            occurred_at=str(occurred_at),
            mentioned_at=datetime.now().astimezone().isoformat(),
        )
        with _lock:
            _records.append(record)
        return {"bank_id": "local-stub", "items_count": 1, "async": False, "end_to_end_ms": None}

    def reflect(self, query: str) -> dict[str, object]:
        records, _ = self.recall(query)
        if not records:
            return {"text": "No matching fixture memories were found.", "memory_ids": []}
        bullets = "\n".join(f"- {record.text}" for record in records[:5])
        return {
            "text": f"Local stub synthesis (not Hindsight):\n\n{bullets}",
            "memory_ids": [record.id for record in records[:5]],
            "sources": [
                {
                    "id": record.id,
                    "type": record.metadata.get("type", record.type),
                    "text": record.text,
                    "author": record.metadata.get("author", "Unknown"),
                    "date": record.metadata.get("date") or "Undated",
                }
                for record in records[:5]
            ],
        }


def memory_service(repo: str = "acme/payments-api") -> HindsightMemory | LocalMemory:
    from backend.config import settings
    from backend.memory.hindsight_adapter import HindsightMemory

    if settings.memory_backend == "local":
        return LocalMemory()
    if settings.memory_backend != "hindsight":
        raise RuntimeError(f"Unknown MEMORY_BACKEND={settings.memory_backend!r}; use hindsight or local.")
    normalized_repo = repo.strip().lower()
    if normalized_repo == "acme/payments-api":
        return HindsightMemory()
    slug = re.sub(r"[^a-z0-9-]+", "-", normalized_repo).strip("-") or "repository"
    suffix = hashlib.sha256(normalized_repo.encode("utf-8")).hexdigest()[:10]
    bank_id = f"{settings.hindsight_bank_id}-{slug[:48]}-{suffix}"
    memory = HindsightMemory(bank_id=bank_id)
    memory.ensure_bank(repo.strip() or normalized_repo)
    return memory
