"""Private manual requirement-to-ledger links; never personal fit claims."""
from __future__ import annotations

import hashlib
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jobhunter.personal_evidence import PersonalEvidenceHistoryError, PersonalEvidenceStore
from jobhunter.source_brief_cli import source_brief

_GROUPS = {"work_duty", "qualification_required", "qualification_preferred", "qualification_other"}
_TABLE = "job_user_requirement_evidence"
_MAX_LINKS = 1000


class RequirementReviewConflict(ValueError):
    """Selected source, form or evidence is no longer current."""


def select_passage(path: Path, job: str, version: int, anchor: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{64}", anchor) or version < 1:
        raise ValueError("Invalid original passage identity.")
    try:
        brief = source_brief(path, job, all_evidence=True, expected_source_version=version)
    except (ValueError, sqlite3.Error) as exc:
        raise RequirementReviewConflict(
            "The retained source is unavailable or changed. Reopen the job requirements."
        ) from exc
    selected = [
        {**item, "group": group["category"]}
        for group in brief["groups"] if group["category"] in _GROUPS
        for item in group["visible"] if item["source_anchor_id"] == anchor
    ]
    if len(selected) != 1:
        raise ValueError("Choose an exact duty or qualification from the source brief.")
    item = selected[0]
    if len(item["original_text"]) > 16000:
        raise ValueError("This passage exceeds the supported review size.")
    return {**item, "version": version, "html_sha": brief["original_source_html_sha256"]}


class RequirementEvidenceStore:
    """Append link records; unlink without erasing their original context."""

    def __init__(self, path: Path):
        self.path = path

    def _connect(self, *, write: bool = False) -> sqlite3.Connection:
        mode = "rw" if write else "ro"
        conn = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode={mode}", uri=True)
        conn.row_factory = sqlite3.Row
        if write:
            conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @staticmethod
    def _saved(conn: sqlite3.Connection, job: str) -> sqlite3.Row:
        if not conn.execute(
            "SELECT 1 FROM sqlite_schema WHERE name='job_user_workflow' AND type='table'"
        ).fetchone():
            raise LookupError("Save the posting to your shortlist first.")
        row = conn.execute(
            "SELECT p.id, (SELECT MAX(v.id) FROM job_detail_versions v "
            "WHERE v.job_posting_id=p.id) AS current_version "
            "FROM job_postings p JOIN job_user_workflow w ON w.job_posting_id=p.id "
            "WHERE p.source='jobinja' AND p.source_job_id=? AND w.triage_state='review_later'",
            (job,),
        ).fetchone()
        if row is None:
            raise LookupError("Save the posting to your shortlist first.")
        return row

    def is_saved(self, job: str) -> bool:
        try:
            with closing(self._connect()) as conn:
                self._saved(conn, job)
            return True
        except (LookupError, sqlite3.Error):
            return False

    @staticmethod
    def _exists(conn: sqlite3.Connection) -> bool:
        return bool(conn.execute(
            "SELECT 1 FROM sqlite_schema WHERE name=? AND type='table'", (_TABLE,)
        ).fetchone())

    @staticmethod
    def _initialize(conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS job_user_requirement_evidence (
                id INTEGER PRIMARY KEY,
                job_posting_id INTEGER NOT NULL REFERENCES job_postings(id),
                source_version_id INTEGER NOT NULL REFERENCES job_detail_versions(id),
                anchor_id TEXT NOT NULL CHECK(length(anchor_id)=64),
                passage TEXT NOT NULL CHECK(length(passage) BETWEEN 1 AND 16000),
                text_sha256 TEXT NOT NULL CHECK(length(text_sha256)=64),
                html_sha256 TEXT NOT NULL CHECK(length(html_sha256)=64),
                claim_id TEXT NOT NULL,
                evidence_revision INTEGER NOT NULL CHECK(evidence_revision BETWEEN 1 AND 100),
                linked_at TEXT NOT NULL,
                unlinked_at TEXT
            )
            """
        )
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_requirement_evidence_active "
            "ON job_user_requirement_evidence(job_posting_id, source_version_id, anchor_id) "
            "WHERE unlinked_at IS NULL"
        )

    def links(self, job: str) -> tuple[dict[str, Any], ...]:
        """Read link history without initializing stores or substituting a later revision."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN")
            posting = self._saved(conn, job)
            if not self._exists(conn):
                return ()
            rows = conn.execute(
                "SELECT * FROM job_user_requirement_evidence WHERE job_posting_id=? "
                "ORDER BY id DESC LIMIT ?", (posting["id"], _MAX_LINKS),
            ).fetchall()
            histories = {}
            links = []
            for row in rows:
                link = dict(row)
                claim = link["claim_id"]
                if claim not in histories:
                    try:
                        histories[claim] = PersonalEvidenceStore.read_history(conn, claim)
                    except (LookupError, PersonalEvidenceHistoryError):
                        histories[claim] = ()
                history = histories[claim]
                pinned = next(
                    (record for record, _ in history
                     if record.revision == link["evidence_revision"]),
                    None,
                )
                events = {event for record, event in history
                          if record.revision > link["evidence_revision"]}
                link["pinned"] = pinned
                link["evidence_state"] = (
                    "unavailable" if pinned is None else "withdrawn" if "withdrawn" in events
                    else "corrected" if "corrected" in events else "pinned"
                )
                link["source_state"] = (
                    "different_revision" if posting["current_version"] != link["source_version_id"]
                    else "same_retained_revision"
                )
                if hashlib.sha256(link["passage"].encode()).hexdigest() != link["text_sha256"]:
                    link["passage"] = None
                links.append(link)
            return tuple(links)

    def link(self, job: str, version: int, anchor: str, selected: str, last_id: int) -> None:
        match = re.fullmatch(r"([0-9a-f]{32}):([1-9][0-9]{0,2})", selected)
        if match is None:
            raise ValueError("Select an active personal evidence revision.")
        claim, revision = match[1], int(match[2])
        with closing(self._connect(write=True)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            posting = self._saved(conn, job)
            if posting["current_version"] != version:
                raise RequirementReviewConflict("Source changed; reopen the preview.")
            item = select_passage(self.path, job, version, anchor)
            try:
                latest = PersonalEvidenceStore.read_history(conn, claim)[-1][0]
            except (LookupError, PersonalEvidenceHistoryError) as exc:
                raise RequirementReviewConflict("Evidence history unavailable.") from exc
            if latest.revision != revision or latest.status == "withdrawn":
                raise RequirementReviewConflict("Evidence changed or was withdrawn; choose again.")
            self._initialize(conn)
            row = conn.execute(
                "SELECT id, unlinked_at FROM job_user_requirement_evidence "
                "WHERE job_posting_id=? AND source_version_id=? AND anchor_id=? "
                "ORDER BY id DESC LIMIT 1", (posting["id"], version, anchor),
            ).fetchone()
            if (row["id"] if row else 0) != last_id or (row and row["unlinked_at"] is None):
                raise RequirementReviewConflict("Link changed; reopen the review.")
            count = conn.execute(
                "SELECT COUNT(*) FROM job_user_requirement_evidence WHERE job_posting_id=?",
                (posting["id"],),
            ).fetchone()[0]
            if count >= _MAX_LINKS:
                raise ValueError("Requirement link history limit reached.")
            conn.execute(
                "INSERT INTO job_user_requirement_evidence "
                "(job_posting_id,source_version_id,anchor_id,passage,text_sha256,html_sha256,"
                "claim_id,evidence_revision,linked_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (posting["id"], version, anchor, item["original_text"],
                 item["original_text_sha256"], item["html_sha"], claim, revision,
                 datetime.now(UTC).isoformat()),
            )

    def unlink(self, job: str, link_id: int) -> None:
        with closing(self._connect(write=True)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            posting = self._saved(conn, job)
            if not self._exists(conn):
                raise LookupError("Link not found.")
            changed = conn.execute(
                "UPDATE job_user_requirement_evidence SET unlinked_at=? "
                "WHERE id=? AND job_posting_id=? AND unlinked_at IS NULL",
                (datetime.now(UTC).isoformat(), link_id, posting["id"]),
            ).rowcount
            if changed != 1:
                raise RequirementReviewConflict("Link missing or already unlinked; reopen history.")
