"""SQLite persistence for chat logs, feedback and the brand review queue."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from .models import Candidate

_SCHEMA = """
CREATE TABLE IF NOT EXISTS candidates (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, website TEXT,
    city TEXT, country_code TEXT, category TEXT, contact TEXT,
    submitted_by TEXT, status TEXT, reviewer_notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_candidates_status ON candidates (status, created_at);
CREATE TABLE IF NOT EXISTS chat_logs (
    id TEXT PRIMARY KEY, session_id TEXT, language TEXT,
    messages TEXT, tools_called TEXT, model_used TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_chat_logs_created ON chat_logs (created_at);
CREATE TABLE IF NOT EXISTS brand_profiles (
    brand_id TEXT PRIMARY KEY, brand_name TEXT NOT NULL,
    profile_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft',
    source_url TEXT, reviewer_notes TEXT DEFAULT '',
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS recommendation_feedback (
    session_id TEXT, message_id TEXT, rating INTEGER,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (session_id, message_id)
);
"""

CANDIDATE_STATUSES = {"new", "approved", "rejected"}
PROFILE_STATUSES = {"draft", "approved", "rejected"}


class LocalDB:
    """SQLite store for single-container deployments.

    WAL mode and a busy timeout let several Streamlit sessions write
    concurrently without "database is locked" errors.
    """

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10)
        try:
            with conn:  # commits on success, rolls back on error
                yield conn
        finally:
            conn.close()

    def add_candidate(self, candidate: Candidate) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO candidates (id, name, website, city, country_code, category, contact,"
                " submitted_by, status, reviewer_notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (candidate.id, candidate.name, candidate.website, candidate.city,
                 candidate.country_code, candidate.category, candidate.contact,
                 candidate.submitted_by, candidate.status, candidate.reviewer_notes),
            )

    def list_candidates(self, status: str | None = None) -> list[Candidate]:
        query = (
            "SELECT id, name, website, city, country_code, category, contact,"
            " submitted_by, status, reviewer_notes FROM candidates"
        )
        args: tuple[str, ...] = ()
        if status:
            query += " WHERE status=?"
            args = (status,)
        query += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, args).fetchall()
        return [Candidate(*row) for row in rows]

    def update_candidate(self, candidate_id: str, status: str, notes: str = "") -> None:
        if status not in CANDIDATE_STATUSES:
            raise ValueError(f"Unknown candidate status: {status!r}")
        with self._connect() as conn:
            conn.execute(
                "UPDATE candidates SET status=?, reviewer_notes=? WHERE id=?",
                (status, notes, candidate_id),
            )

    def log_chat(self, session_id: str, language: str, messages: list[dict], tools: list[str], model: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO chat_logs (id, session_id, language, messages, tools_called, model_used)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (str(uuid4()), session_id, language,
                 json.dumps(messages, ensure_ascii=False), json.dumps(tools), model),
            )

    def record_feedback(self, session_id: str, message_id: str, rating: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO recommendation_feedback (session_id, message_id, rating)"
                " VALUES (?, ?, ?)",
                (session_id, message_id, int(rating)),
            )

    # -- brand profiles ----------------------------------------------------

    def save_profile(self, brand_id: str, brand_name: str, profile: dict, status: str = "draft",
                     source_url: str = "", reviewer_notes: str | None = None) -> None:
        if status not in PROFILE_STATUSES:
            raise ValueError(f"Unknown profile status: {status!r}")
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO brand_profiles (brand_id, brand_name, profile_json, status, source_url)"
                " VALUES (?, ?, ?, ?, ?)"
                " ON CONFLICT(brand_id) DO UPDATE SET brand_name=excluded.brand_name,"
                " profile_json=excluded.profile_json, status=excluded.status,"
                " source_url=COALESCE(NULLIF(excluded.source_url, ''), brand_profiles.source_url),"
                " updated_at=CURRENT_TIMESTAMP",
                (brand_id, brand_name, json.dumps(profile, ensure_ascii=False), status, source_url),
            )
            if reviewer_notes is not None:
                conn.execute("UPDATE brand_profiles SET reviewer_notes=? WHERE brand_id=?", (reviewer_notes, brand_id))

    def list_profiles(self, status: str | None = None) -> dict[str, dict]:
        """Profiles keyed by brand id: {status, brand_name, profile, source_url, reviewer_notes}."""
        query = "SELECT brand_id, brand_name, profile_json, status, source_url, reviewer_notes FROM brand_profiles"
        args: tuple[str, ...] = ()
        if status:
            query += " WHERE status=?"
            args = (status,)
        with self._connect() as conn:
            rows = conn.execute(query + " ORDER BY brand_name", args).fetchall()
        profiles = {}
        for brand_id, brand_name, profile_json, row_status, source_url, notes in rows:
            try:
                profile = json.loads(profile_json)
            except json.JSONDecodeError:
                continue
            profiles[brand_id] = {"brand_name": brand_name, "profile": profile, "status": row_status,
                                  "source_url": source_url or "", "reviewer_notes": notes or ""}
        return profiles

    def purge_chat_logs(self, older_than_days: int) -> int:
        """Delete chat logs past the retention window (GDPR storage limitation)."""
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM chat_logs WHERE created_at < datetime('now', ?)",
                (f"-{int(older_than_days)} days",),
            )
        return cursor.rowcount
