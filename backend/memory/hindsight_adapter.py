from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import threading
from time import perf_counter
from typing import Any

from hindsight_client import Hindsight

from backend.config import settings

_ensured_banks: set[str] = set()
_bank_lock = threading.Lock()


@dataclass(frozen=True)
class MemoryRecord:
    id: str
    text: str
    type: str
    context: str | None
    metadata: dict[str, str]
    tags: list[str]
    occurred_at: str | None
    mentioned_at: str | None


def _record(result: Any) -> MemoryRecord:
    return MemoryRecord(
        id=result.id,
        text=result.text,
        type=result.type or "world",
        context=result.context,
        metadata=dict(result.metadata or {}),
        tags=list(result.tags or []),
        occurred_at=result.occurred_start,
        mentioned_at=result.mentioned_at,
    )


class HindsightMemory:
    """Thin adapter over the verified official Hindsight Python client."""

    def __init__(self, bank_id: str | None = None) -> None:
        if not settings.hindsight_base_url or not settings.hindsight_api_key:
            raise RuntimeError(
                "Hindsight is selected but HINDSIGHT_BASE_URL or HINDSIGHT_API_KEY is missing."
            )
        self.bank_id = bank_id or settings.hindsight_bank_id

    def _client(self) -> Hindsight:
        return Hindsight(
            base_url=settings.hindsight_base_url,
            api_key=settings.hindsight_api_key,
            timeout=60.0,
            user_agent="pr-guard/1.0",
        )

    def ensure_bank(self, name: str) -> None:
        if self.bank_id == settings.hindsight_bank_id:
            return
        with _bank_lock:
            if self.bank_id in _ensured_banks:
                return
            with self._client() as client:
                client.create_bank(
                    bank_id=self.bank_id,
                    reflect_mission=(
                        f"Remember incidents, approved rules, review feedback, and outcomes "
                        f"for repository {name}. Cite specific team memory when answering."
                    ),
                )
            _ensured_banks.add(self.bank_id)

    def retain(
        self,
        content: str,
        *,
        context: str,
        occurred_at: datetime | str,
        metadata: dict[str, str],
        tags: list[str],
        document_id: str | None = None,
    ) -> dict[str, Any]:
        started = perf_counter()
        with self._client() as client:
            response = client.retain(
                bank_id=self.bank_id,
                content=content,
                context=context,
                timestamp=occurred_at,
                document_id=document_id,
                metadata=metadata,
                tags=tags,
                retain_async=False,
            )
        elapsed_ms = round((perf_counter() - started) * 1000, 1)
        if not response.success:
            raise RuntimeError("Hindsight retain returned success=false.")
        return {
            "bank_id": response.bank_id,
            "items_count": response.items_count,
            "async": response.var_async,
            "end_to_end_ms": elapsed_ms,
        }

    def recall(self, query: str, *, max_tokens: int = 4096) -> tuple[list[MemoryRecord], float]:
        started = perf_counter()
        with self._client() as client:
            response = client.recall(
                bank_id=self.bank_id,
                query=query,
                max_tokens=max_tokens,
                budget="mid",
                include_entities=True,
            )
        elapsed_ms = round((perf_counter() - started) * 1000, 1)
        return [_record(item) for item in response.results], elapsed_ms

    def reflect(self, query: str) -> dict[str, Any]:
        with self._client() as client:
            response = client.reflect(
                bank_id=self.bank_id,
                query=query,
                budget="mid",
                include_facts=True,
            )
        based_on = getattr(response.based_on, "memories", None) or []
        sources = []
        for item in based_on:
            metadata = getattr(item, "metadata", None) or {}
            sources.append(
                {
                    "id": item.id,
                    "type": metadata.get("type") or item.type or "memory",
                    "text": item.text,
                    "author": metadata.get("author", "Unknown"),
                    "date": metadata.get("date") or item.mentioned_at or "Undated",
                }
            )
        return {
            "text": response.text,
            "memory_ids": [item.id for item in based_on],
            "sources": sources,
        }


def smoke_test() -> dict[str, Any]:
    memory = HindsightMemory()
    retain_result = memory.retain(
        "Synthetic PR Guard adapter smoke test. Team rule: outbound HTTP calls must set an explicit timeout. "
        "Author: PR Guard integration test. Ticket: PG-SMOKE. Module: smoke.",
        context="adapter smoke test",
        occurred_at=datetime.now().astimezone().isoformat(),
        metadata={
            "type": "rule",
            "author": "PR Guard integration test",
            "date": datetime.now().date().isoformat(),
            "repo": "pr-guard",
            "module": "smoke",
            "severity": "medium",
        },
        tags=["repo:pr-guard", "type:rule", "module:smoke", "synthetic:true"],
        document_id="pr-guard-adapter-smoke",
    )
    recalled, recall_ms = memory.recall("What is the required timeout rule for outbound HTTP calls?")
    if not recalled:
        raise RuntimeError("Hindsight smoke recall returned no memories after a successful retain.")
    reflected = memory.reflect("Summarize the outbound HTTP timeout guidance.")
    return {
        "retain_processing": retain_result,
        "recall_latency_ms": recall_ms,
        "recalled_ids": [item.id for item in recalled],
        "reflect_text": reflected["text"],
        "reflect_memory_ids": reflected["memory_ids"],
    }
