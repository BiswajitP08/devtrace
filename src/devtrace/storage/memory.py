"""Local SQLite episodic bug & fix memory (~/.devtrace/memory.db)."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def default_memory_db_path() -> Path:
    """Return the user-level episodic memory SQLite path."""
    return Path.home() / ".devtrace" / "memory.db"


def compute_error_signature(error_text: str) -> str:
    """Normalize volatile paths/line numbers and hash the core error pattern."""
    cleaned = re.sub(r"(/[^:\s]+)+", "<PATH>", error_text.strip())
    cleaned = re.sub(r"\bline\s+\d+\b", "line <N>", cleaned)
    lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
    key_line = lines[-1] if lines else cleaned
    return hashlib.sha256(key_line.encode("utf-8")).hexdigest()[:16]


class EpisodicMemoryStore:
    """Privacy-safe local SQLite store for verified environment bug fixes."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or default_memory_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS bug_fixes (
                    signature TEXT PRIMARY KEY,
                    error_summary TEXT NOT NULL,
                    fixed_packages TEXT NOT NULL,
                    verify_command TEXT,
                    hit_count INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def record_fix(
        self,
        error_text: str,
        fixed_packages: list[str],
        verify_command: str | None = None,
    ) -> str:
        """Store or increment a verified fix record."""
        sig = compute_error_signature(error_text)
        lines = [ln.strip() for ln in error_text.strip().splitlines() if ln.strip()]
        summary = (lines[-1] if lines else "Environment dependency fix")[:240]
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        pkg_json = json.dumps(sorted(set(fixed_packages)))

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO bug_fixes (
                    signature, error_summary, fixed_packages, verify_command, hit_count, updated_at
                )
                VALUES (?, ?, ?, ?, 1, ?)
                ON CONFLICT(signature) DO UPDATE SET
                    fixed_packages = excluded.fixed_packages,
                    verify_command = excluded.verify_command,
                    hit_count = bug_fixes.hit_count + 1,
                    updated_at = excluded.updated_at
                """,
                (sig, summary, pkg_json, verify_command, now),
            )
        return sig

    def recall(self, error_text: str) -> dict | None:
        """Look up a previously verified fix matching the given error text."""
        if not error_text.strip():
            return None
        sig = compute_error_signature(error_text)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM bug_fixes WHERE signature = ?",
                (sig,),
            ).fetchone()
        if not row:
            return None
        return {
            "signature": row["signature"],
            "error_summary": row["error_summary"],
            "fixed_packages": json.loads(row["fixed_packages"]),
            "verify_command": row["verify_command"],
            "hit_count": row["hit_count"],
            "updated_at": row["updated_at"],
        }

    def list_recent(self, limit: int = 10) -> list[dict]:
        """Return most recently solved environment bugs."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM bug_fixes ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "signature": r["signature"],
                "error_summary": r["error_summary"],
                "fixed_packages": json.loads(r["fixed_packages"]),
                "verify_command": r["verify_command"],
                "hit_count": r["hit_count"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]
