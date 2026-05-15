"""SQLite review history (aiosqlite)."""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from typing import Any

import aiosqlite

DB_PATH = os.getenv("REVIEWS_DB_PATH", "./reviews.db")


SCHEMA = """
CREATE TABLE IF NOT EXISTS reviews (
    id TEXT PRIMARY KEY,
    repo TEXT NOT NULL,
    pr_number INTEGER NOT NULL,
    pr_title TEXT,
    pr_url TEXT,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    duration_seconds REAL,
    security_count INTEGER DEFAULT 0,
    quality_count INTEGER DEFAULT 0,
    test_count INTEGER DEFAULT 0,
    context_count INTEGER DEFAULT 0,
    review_event TEXT,
    final_comment TEXT,
    error TEXT
);

CREATE TABLE IF NOT EXISTS findings (
    id TEXT PRIMARY KEY,
    review_id TEXT NOT NULL,
    agent TEXT NOT NULL,
    severity TEXT,
    type TEXT,
    file TEXT,
    line INTEGER,
    description TEXT,
    evidence TEXT,
    fix TEXT,
    raw_json TEXT,
    FOREIGN KEY(review_id) REFERENCES reviews(id)
);

CREATE INDEX IF NOT EXISTS idx_reviews_created ON reviews(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_findings_review ON findings(review_id);
"""


class Database:
    def __init__(self, path: str = DB_PATH) -> None:
        self.path = path

    async def init(self) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.executescript(SCHEMA)
            await db.commit()

    async def create_review(
        self,
        review_id: str,
        repo: str,
        pr_number: int,
        pr_title: str,
        pr_url: str,
    ) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """INSERT INTO reviews (id, repo, pr_number, pr_title, pr_url, status, created_at)
                   VALUES (?, ?, ?, ?, ?, 'running', ?)""",
                (review_id, repo, pr_number, pr_title, pr_url, datetime.utcnow().isoformat()),
            )
            await db.commit()

    async def complete_review(
        self,
        review_id: str,
        status: str,
        duration_seconds: float,
        security_count: int,
        quality_count: int,
        test_count: int,
        context_count: int,
        review_event: str,
        final_comment: str,
    ) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """UPDATE reviews SET
                       status=?, completed_at=?, duration_seconds=?,
                       security_count=?, quality_count=?, test_count=?, context_count=?,
                       review_event=?, final_comment=?
                   WHERE id=?""",
                (
                    status,
                    datetime.utcnow().isoformat(),
                    duration_seconds,
                    security_count,
                    quality_count,
                    test_count,
                    context_count,
                    review_event,
                    final_comment,
                    review_id,
                ),
            )
            await db.commit()

    async def fail_review(self, review_id: str, error: str) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE reviews SET status='failed', error=?, completed_at=? WHERE id=?",
                (error, datetime.utcnow().isoformat(), review_id),
            )
            await db.commit()

    async def add_finding(self, review_id: str, agent: str, finding: dict[str, Any]) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """INSERT INTO findings
                   (id, review_id, agent, severity, type, file, line, description, evidence, fix, raw_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(uuid.uuid4()),
                    review_id,
                    agent,
                    finding.get("severity") or finding.get("priority"),
                    finding.get("type"),
                    finding.get("file"),
                    int(finding["line"]) if str(finding.get("line", "")).isdigit() else None,
                    finding.get("description"),
                    finding.get("evidence"),
                    finding.get("fix") or finding.get("suggestion") or finding.get("recommendation"),
                    json.dumps(finding),
                ),
            )
            await db.commit()

    async def list_reviews(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """SELECT id, repo, pr_number, pr_title, pr_url, status, created_at, completed_at,
                          duration_seconds, security_count, quality_count, test_count, context_count,
                          review_event
                   FROM reviews ORDER BY created_at DESC LIMIT 200"""
            )
            rows = await cur.fetchall()
            return [dict(r) for r in rows]

    async def get_review(self, review_id: str) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM reviews WHERE id=?", (review_id,))
            row = await cur.fetchone()
            return dict(row) if row else None

    async def list_findings(self, review_id: str) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM findings WHERE review_id=? ORDER BY agent, severity",
                (review_id,),
            )
            rows = await cur.fetchall()
            out = []
            for r in rows:
                d = dict(r)
                if d.get("raw_json"):
                    try:
                        d["raw"] = json.loads(d["raw_json"])
                    except Exception:  # noqa: BLE001
                        d["raw"] = None
                out.append(d)
            return out
