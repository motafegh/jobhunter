"""Private saved catalog criteria and explicitly reviewed result snapshots."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ReviewedPosting:
    job_id: str
    title: str
    version_id: int | None


@dataclass(frozen=True, slots=True)
class SavedSearchSummary:
    id: int
    name: str
    reviewed_at: str | None


@dataclass(frozen=True, slots=True)
class SavedCatalogSearch:
    id: int
    name: str
    filters: dict[str, str]
    revision: int
    reviewed_at: str | None
    reviewed: tuple[ReviewedPosting, ...]

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> SavedCatalogSearch:
        return cls(
            row["id"], row["name"], json.loads(row["filters_json"]), row["revision"],
            row["reviewed_at"],
            tuple(ReviewedPosting(*item) for item in json.loads(row["reviewed_json"])),
        )


class SavedCatalogSearchStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    @contextmanager
    def _open(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self._path)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS job_user_saved_catalog_searches (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    filters_json TEXT NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 0,
                    reviewed_at TEXT,
                    reviewed_json TEXT NOT NULL DEFAULT '[]'
                )
                """
            )
            yield conn

    def save(self, name: str, filters: dict[str, str]) -> int:
        with self._open() as conn:
            row = conn.execute(
                "INSERT INTO job_user_saved_catalog_searches(name, filters_json) VALUES (?, ?)",
                (name, json.dumps(filters, ensure_ascii=False)),
            )
            return int(row.lastrowid)

    def list(self) -> tuple[SavedSearchSummary, ...]:
        with self._open() as conn:
            rows = conn.execute(
                "SELECT id, name, reviewed_at FROM job_user_saved_catalog_searches ORDER BY id DESC"
            ).fetchall()
            return tuple(SavedSearchSummary(*row) for row in rows)

    def get(self, search_id: int) -> SavedCatalogSearch | None:
        with self._open() as conn:
            row = conn.execute(
                "SELECT * FROM job_user_saved_catalog_searches WHERE id = ?", (search_id,)
            ).fetchone()
            return SavedCatalogSearch.from_row(row) if row is not None else None

    def mark_reviewed(
        self, search: SavedCatalogSearch, postings: tuple[ReviewedPosting, ...]
    ) -> bool:
        snapshot = [(item.job_id, item.title, item.version_id) for item in postings]
        with self._open() as conn:
            updated = conn.execute(
                """
                UPDATE job_user_saved_catalog_searches
                SET revision = revision + 1, reviewed_at = ?, reviewed_json = ?
                WHERE id = ? AND revision = ?
                """,
                (datetime.now(UTC).isoformat(), json.dumps(snapshot, ensure_ascii=False),
                 search.id, search.revision),
            )
            return updated.rowcount == 1
