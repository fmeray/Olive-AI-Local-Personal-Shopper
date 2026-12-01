import json
import sqlite3
import time
from pathlib import Path
from uuid import uuid4

from .models import Candidate


class LocalDB:
    """Small SQLite fallback for development and single-container deployments."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS candidates (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, website TEXT,
                    city TEXT, country_code TEXT, category TEXT, contact TEXT,
                    submitted_by TEXT, status TEXT, reviewer_notes TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS chat_logs (
                    id TEXT PRIMARY KEY, session_id TEXT, language TEXT,
                    messages TEXT, tools_called TEXT, model_used TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS recommendation_feedback (
                    session_id TEXT, message_id TEXT, rating INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (session_id, message_id)
                );
                CREATE TABLE IF NOT EXISTS brand_snapshots (
                    website TEXT PRIMARY KEY,
                    snapshot_json TEXT NOT NULL,
                    fetched_at REAL NOT NULL
                );
                """
            )

    def _connect(self):
        return sqlite3.connect(self.path)

    def add_candidate(self, candidate: Candidate) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO candidates VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                (candidate.id, candidate.name, candidate.website, candidate.city,
                 candidate.country_code, candidate.category, candidate.contact,
                 candidate.submitted_by, candidate.status, candidate.reviewer_notes),
            )

    def list_candidates(self, status: str | None = None) -> list[Candidate]:
        query = "SELECT id,name,website,city,country_code,category,contact,submitted_by,status,reviewer_notes FROM candidates"
        args: tuple[str, ...] = ()
        if status:
            query += " WHERE status=?"
            args = (status,)
        query += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, args).fetchall()
        return [Candidate(*row) for row in rows]

    def update_candidate(self, candidate_id: str, status: str, notes: str = "") -> None:
        with self._connect() as conn:
            conn.execute("UPDATE candidates SET status=?, reviewer_notes=? WHERE id=?", (status, notes, candidate_id))

    def log_chat(self, session_id: str, language: str, messages: list[dict], tools: list[str], model: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO chat_logs VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                (str(uuid4()), session_id, language, json.dumps(messages), json.dumps(tools), model),
            )

    def record_feedback(self, session_id: str, message_id: str, rating: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO recommendation_feedback (session_id, message_id, rating) VALUES (?, ?, ?)",
                (session_id, message_id, int(rating)),
            )

    def get_brand_snapshot(self, website: str, max_age_seconds: int) -> dict:
        """Return a non-expired persisted Firecrawl snapshot, if available."""
        cutoff = time.time() - max_age_seconds
        with self._connect() as conn:
            row = conn.execute(
                "SELECT snapshot_json FROM brand_snapshots "
                "WHERE website=? AND fetched_at>=?",
                (website, cutoff),
            ).fetchone()
        if not row:
            return {}
        try:
            payload = json.loads(row[0])
        except (TypeError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def save_brand_snapshot(self, website: str, snapshot: dict) -> None:
        """Persist the latest Firecrawl/OG metadata for a brand website."""
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO brand_snapshots (website, snapshot_json, fetched_at) "
                "VALUES (?, ?, ?)",
                (website, json.dumps(snapshot, ensure_ascii=False), time.time()),
            )
