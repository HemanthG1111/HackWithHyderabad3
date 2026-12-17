from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[2] / ".data" / "registry.sqlite3"


class MemoryRegistry:
    """Local operational state; the source memories themselves remain in Hindsight."""

    def __init__(self, path: Path = DB_PATH) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS feedback (
                    memory_id TEXT PRIMARY KEY,
                    accepted INTEGER NOT NULL DEFAULT 0,
                    dismissed INTEGER NOT NULL DEFAULT 0
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS supersession (
                    old_id TEXT PRIMARY KEY,
                    new_id TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def confidence(self, memory_id: str) -> float:
        with self._connect() as db:
            row = db.execute(
                "SELECT accepted, dismissed FROM feedback WHERE memory_id = ?",
                (memory_id,),
            ).fetchone()
        accepted, dismissed = row or (0, 0)
        return round((accepted + 1) / (accepted + dismissed + 2), 2)

    def feedback(self, memory_id: str, accepted: bool) -> dict[str, float | int | bool]:
        column = "accepted" if accepted else "dismissed"
        with self._connect() as db:
            db.execute("INSERT OR IGNORE INTO feedback(memory_id) VALUES (?)", (memory_id,))
            db.execute(
                f"UPDATE feedback SET {column} = {column} + 1 WHERE memory_id = ?",
                (memory_id,),
            )
            accepted_count, dismissed_count = db.execute(
                "SELECT accepted, dismissed FROM feedback WHERE memory_id = ?",
                (memory_id,),
            ).fetchone()
        score = round((accepted_count + 1) / (accepted_count + dismissed_count + 2), 2)
        return {
            "confidence": score,
            "accepted": accepted_count,
            "dismissed": dismissed_count,
            "suggest_retirement": dismissed_count >= 3 and dismissed_count > accepted_count,
        }

    def supersede(self, old_id: str, new_id: str) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO supersession(old_id, new_id) VALUES (?, ?)",
                (old_id, new_id),
            )

    def superseded_by(self, memory_id: str) -> str | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT new_id FROM supersession WHERE old_id = ?",
                (memory_id,),
            ).fetchone()
        return row[0] if row else None

    def is_superseded(self, memory_id: str) -> bool:
        return self.superseded_by(memory_id) is not None

    def reset_feedback(self) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM feedback")
