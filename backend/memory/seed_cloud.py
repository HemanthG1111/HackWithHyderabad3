from __future__ import annotations

import json
import logging
from time import perf_counter
from typing import Any

from backend.data.seed import SEED_MEMORIES
from backend.memory.hindsight_adapter import HindsightMemory
from backend.memory.local import memory_service
from backend.memory.registry import MemoryRegistry

logger = logging.getLogger("pr_guard.seed")


def seed_cloud(repo: str = "acme/payments-api") -> dict[str, Any]:
    memory = memory_service(repo)
    if not isinstance(memory, HindsightMemory):
        raise RuntimeError("Demo seed is only available with Hindsight Cloud.")
    target_bank = memory.bank_id
    items = [
        {
            "content": item["content"],
            "context": item["context"],
            "timestamp": item["date"],
            "document_id": f"seed-{item['id']}",
            "metadata": {**item["metadata"], "repo": repo},
            "tags": [tag if not tag.startswith("repo:") else f"repo:{repo}" for tag in item["tags"]],
        }
        for item in SEED_MEMORIES
    ]
    started = perf_counter()
    with memory._client() as client:
        retained = client.retain_batch(
            bank_id=target_bank,
            items=items,
            retain_async=False,
        )
        if not retained.success:
            raise RuntimeError(f"Hindsight did not complete seed retain for bank {target_bank}.")

        recalled = client.recall(
            bank_id=target_bank,
            query="timeout policy 30 second maximum current 10 second rule ENG-221 ENG-401",
            max_tokens=5000,
            budget="high",
        )

    by_seed_id = {
        result.metadata.get("pr_guard_id"): result.id
        for result in recalled.results
        if result.metadata and result.metadata.get("pr_guard_id")
    }
    if "rule-timeout-30s" in by_seed_id and "rule-timeout-10s" in by_seed_id:
        MemoryRegistry().supersede(by_seed_id["rule-timeout-30s"], by_seed_id["rule-timeout-10s"])
    elif any(item["id"] == "rule-timeout-30s" for item in SEED_MEMORIES):
        logger.warning(
            "Seed was retained, but recall did not return both timeout rules; supersession will be applied when both are recalled."
        )
    return {
        "bank_id": target_bank,
        "seed_items": len(items),
        "items_count": retained.items_count,
        "async": retained.var_async,
        "end_to_end_ms": round((perf_counter() - started) * 1000, 1),
        "supersession_linked": "rule-timeout-30s" in by_seed_id and "rule-timeout-10s" in by_seed_id,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    print(json.dumps(seed_cloud(), indent=2))
