from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any

from backend.memory.local import memory_service

logger = logging.getLogger("pr_guard.reflect")
latest_scheduled_reflect: dict[str, Any] | None = None


async def run_scheduled_reflect() -> None:
    global latest_scheduled_reflect
    while True:
        await asyncio.sleep(24 * 60 * 60)
        try:
            result = await asyncio.to_thread(
                memory_service().reflect,
                "Synthesize recurring incident causes and current prevention guidance for this repository.",
            )
            latest_scheduled_reflect = {
                **result,
                "created_at": datetime.now().astimezone().isoformat(),
            }
            logger.info("Scheduled Hindsight reflect completed.")
        except Exception:
            logger.exception("Scheduled Hindsight reflect failed.")
