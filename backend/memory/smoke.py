from __future__ import annotations

import json
import logging

from backend.memory.hindsight_adapter import smoke_test

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


if __name__ == "__main__":
    print(json.dumps(smoke_test(), indent=2))
