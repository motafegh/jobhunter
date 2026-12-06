"""Local-only human workflow and deterministic acquisition priority for discovered jobs."""

from __future__ import annotations

import hmac
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from jobhunter.personal_evidence import PersonalEvidenceHistoryError, PersonalEvidenceStore
from jobhunter.storage import JobHunterStore

_TRIAGE_STATES = {
    "unreviewed",
    "interested",
    "review_later",
    "not_relevant",
    "reviewed",
}

_PACK_WEIGHTS = {
    "ai-security": 8,
    "defensive-security": 6,
    "ai-ml": 5,
    "llm-applications": 5,
    "python-data": 4,
    "network-platform": 3,
}
_TITLE_SIGNALS = {
    "security": 4,
    "امنیت": 4,
    "artificial intelligence": 4,
    "هوش مصنوعی": 4,
    "machine learning": 4,
    "یادگیری ماشین": 4,
    "python": 3,
    "پایتون": 3,
    "soc": 3,
    "detection": 3,
    "llm": 3,
    "rag": 2,
    "linux": 2,
    "لینوکس": 2,
}


@dataclass(frozen=True, slots=True)
class JobWorkflowState:
    source_job_id: str
    triage_state: str
    note: str | None
    updated_at: str | None
    set_aside: bool = False


# Job identity maps to the retained row ID and its raw and semantic fingerprints.
ComparisonSources = dict[str, tuple[int, str, str]]
_MAX_COMPARISON_NOTE = 2000


@dataclass(frozen=True, slots=True)
class SavedComparisonNote:
    text: str
    revision: int
    context: tuple[tuple[str, int, str], ...]
    revisions: tuple[int, ...]

    @property
    def latest(self) -> bool:
        return self.revision == self.revisions[0]

    @property
    def current(self) -> bool:
        return all(state == "Current" for _, _, state in self.context)


@dataclass(frozen=True, slots=True)
class SavedComparisonEntry:
    jobs: tuple[tuple[str, str], ...]
    revision: int
    updated_at: str


def comparison_note_token(
    key: bytes, sources: ComparisonSources, revision: int, *, new_revision: bool = False
) -> str:
    payload = json.dumps((sources, revision, new_revision), sort_keys=True).encode()
    return hmac.digest(key, payload, "sha256").hex()


@dataclass(frozen=True, slots=True)
class EmployerDeadline:
    job_id: str
    title: str
    date: str | None
    source_version_id: int | None
    context: str | None
    revision: int


@dataclass(frozen=True, slots=True)
class PostingActivityEntry:
    id: int
    activity_date: str
    text: str
    recorded_at: str
    corrects_id: int | None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> PostingActivityEntry:
        return cls(
            row["id"], row["activity_date"], row["activity_text"],
            row["recorded_at"], row["corrects_id"],
        )


@dataclass(frozen=True, slots=True)
class SavedPostingActivity:
    source_job_id: str
    title: str
    entry: PostingActivityEntry


@dataclass(frozen=True, slots=True)
class PostingActivityLog:
    title: str
    histories: tuple[tuple[PostingActivityEntry, ...], ...]


def employer_deadline_token(
    key: bytes, job_id: str, revision: int, source: tuple[int, str, str]
) -> str:
    payload = json.dumps((job_id, revision, source)).encode()
    return hmac.digest(key, payload, "sha256").hex()


def comparison_selection_key(job_ids: tuple[str, ...]) -> str:
    if not 2 <= len(job_ids) <= 3 or len(set(job_ids)) != len(job_ids) or not all(job_ids):
        raise ValueError("Select two or three distinct saved jobs.")
    return json.dumps(sorted(job_ids))


@dataclass(frozen=True, slots=True)
class ReviewTask:
    id: int
    text: str
    done: bool
    created_at: str
    updated_at: str
    created_source_version_id: int | None
    current_source_version_id: int | None
    revision: int
    reviewed_source_version_id: int | None = None
    evidence_claim_id: str | None = None
    evidence_revision: int | None = None
    due_date: str | None = None

    @property
    def evidence_link(self) -> tuple[str, int] | None:
        if self.evidence_claim_id is None or self.evidence_revision is None:
            return None
        return (self.evidence_claim_id, self.evidence_revision)

    @property
    def source_changed(self) -> bool:
        baseline = self.reviewed_source_version_id or self.created_source_version_id
        return baseline != self.current_source_version_id


@dataclass(frozen=True, slots=True)
class ReviewTaskEvidenceChange:
    job_id: str
    task_id: int
    task_revision: int
    task_text: str | None
    claim_id: str
    pinned_revision: int
    current_revision: int
    change: str


@dataclass(frozen=True, slots=True)
class EvidenceLinkReview:
    pinned_revision: int
    current_revision: int
    selected_revision: int | None


@dataclass(frozen=True, slots=True)
class ReviewTaskCopyPreview:
    source: sqlite3.Row
    destination: sqlite3.Row
    tasks: tuple[sqlite3.Row, ...]
    remaining: int
    token: str


@dataclass(frozen=True, slots=True)
class RetainedPostingSource:
    version_id: int
    fetched_at: str
    parse_status: str
    parser_version: str
    fields: dict[str, Any] | None

    @classmethod
    def from_row(cls, row: sqlite3.Row, prefix: str) -> RetainedPostingSource | None:
        version = row[f"{prefix}_id"]
        if version is None:
            return None
        try:
            fields = json.loads(row[f"{prefix}_fields"])
        except (ValueError, TypeError):
            fields = None
        return cls(
            version,
            row[f"{prefix}_fetched_at"],
            row[f"{prefix}_parse_status"],
            row[f"{prefix}_parser_version"],
            fields if isinstance(fields, dict) else None,
        )


@dataclass(frozen=True, slots=True)
class ReviewTaskSourceContext:
    task_revision: int
    created_version_id: int | None
    previous: RetainedPostingSource | None
    latest: RetainedPostingSource | None


@dataclass(frozen=True, slots=True)
class SavedPreparationDueDate:
    source_job_id: str
    title: str
    task_id: int
    task_text: str
    due_date: str


@dataclass(frozen=True, slots=True)
class ReviewTaskSummary:
    """Private counts and stored context only; no task text or readiness judgment."""

    open_count: int
    done_count: int
    changed_context_count: int
    current_source_version_id: int | None
    overdue_count: int = 0
    due_today_count: int = 0
    upcoming_count: int = 0

    def due_count(self, bucket: str) -> int:
        return {
            "overdue": self.overdue_count,
            "today": self.due_today_count,
            "upcoming": self.upcoming_count,
        }[bucket]


def task_review_date() -> date:
    """Use the host's local calendar day for private date-only tasks."""
    return date.today()


def _optional_calendar_date(value: str) -> str | None:
    if not value:
        return None
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise ValueError("Enter a valid calendar date in YYYY-MM-DD format.")


REVIEW_TASK_SUMMARY_BATCH_SIZE = 500
_MAX_REVIEW_TASKS = 100


class ReviewTaskConflict(ValueError):
    """The submitted form refers to an earlier version of this private task."""


@dataclass(frozen=True, slots=True)
class JobPriority:
    source_job_id: str
    score: int
    distinct_searches: int
    distinct_packs: int
    signals: tuple[str, ...]


class JobWorkflowStore:
    """Persist human workflow without mutating authoritative employer/source records."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path

    def _connect(self) -> sqlite3.Connection:
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self._database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def initialize(self) -> None:
        JobHunterStore(self._database_path).initialize()
        with closing(self._connect()) as connection, connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS job_user_workflow (
                    job_posting_id INTEGER PRIMARY KEY,
                    triage_state TEXT NOT NULL DEFAULT 'unreviewed' CHECK (
                        triage_state IN (
                            'unreviewed', 'interested', 'review_later',
                            'not_relevant', 'reviewed'
                        )
                    ),
                    note TEXT,
                    checklist_copy_revision INTEGER NOT NULL DEFAULT 0,
                    set_aside INTEGER NOT NULL DEFAULT 0 CHECK (set_aside IN (0, 1)),
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(job_posting_id) REFERENCES job_postings(id)
                );
                CREATE INDEX IF NOT EXISTS idx_job_user_workflow_state
                ON job_user_workflow(triage_state, updated_at DESC);

                CREATE TABLE IF NOT EXISTS job_user_review_tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_posting_id INTEGER NOT NULL REFERENCES job_postings(id),
                    task_text TEXT NOT NULL CHECK(length(trim(task_text)) BETWEEN 1 AND 500),
                    done INTEGER NOT NULL DEFAULT 0 CHECK(done IN (0, 1)),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    created_source_version_id INTEGER REFERENCES job_detail_versions(id),
                    reviewed_source_version_id INTEGER REFERENCES job_detail_versions(id),
                    evidence_claim_id TEXT,
                    evidence_revision INTEGER,
                    due_date TEXT,
                    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision >= 1)
                );
                CREATE INDEX IF NOT EXISTS idx_job_user_review_tasks_posting
                ON job_user_review_tasks(job_posting_id, id);

                CREATE TABLE IF NOT EXISTS job_user_posting_activity (
                    id INTEGER PRIMARY KEY,
                    job_posting_id INTEGER NOT NULL REFERENCES job_postings(id),
                    activity_date TEXT NOT NULL,
                    activity_text TEXT NOT NULL
                        CHECK(length(trim(activity_text)) BETWEEN 1 AND 500),
                    recorded_at TEXT NOT NULL,
                    corrects_id INTEGER UNIQUE REFERENCES job_user_posting_activity(id)
                );

                CREATE INDEX IF NOT EXISTS idx_job_user_posting_activity_posting
                ON job_user_posting_activity(job_posting_id, id);

                CREATE TABLE IF NOT EXISTS job_user_employer_deadlines (
                    job_posting_id INTEGER PRIMARY KEY REFERENCES job_postings(id),
                    deadline_date TEXT,
                    source_version_id INTEGER,
                    content_sha256 TEXT,
                    semantic_sha256 TEXT,
                    revision INTEGER NOT NULL CHECK(revision >= 1)
                );

                CREATE TABLE IF NOT EXISTS job_user_comparison_notes (
                    selection_key TEXT PRIMARY KEY,
                    source_revisions_json TEXT NOT NULL,
                    note_text TEXT NOT NULL CHECK(length(trim(note_text)) BETWEEN 1 AND 2000),
                    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision >= 1),
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS job_user_comparison_note_history (
                    selection_key TEXT NOT NULL REFERENCES job_user_comparison_notes(selection_key),
                    revision INTEGER NOT NULL CHECK(revision >= 1),
                    source_revisions_json TEXT NOT NULL,
                    note_text TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(selection_key, revision)
                );
                """
            )

            for table, field, declaration in (
                (
                    "job_user_review_tasks", "reviewed_source_version_id",
                    "INTEGER REFERENCES job_detail_versions(id)",
                ),
                ("job_user_workflow", "checklist_copy_revision", "INTEGER NOT NULL DEFAULT 0"),
                ("job_user_review_tasks", "evidence_claim_id", "TEXT"),
                ("job_user_review_tasks", "evidence_revision", "INTEGER"),
                ("job_user_review_tasks", "due_date", "TEXT"),
                (
                    "job_user_workflow", "set_aside",
                    "INTEGER NOT NULL DEFAULT 0 CHECK (set_aside IN (0, 1))",
                ),
            ):
                if self._has_column(connection, table, field):
                    continue
                if not connection.in_transaction:
                    connection.execute("BEGIN IMMEDIATE")
                if not self._has_column(connection, table, field):
                    connection.execute(f"ALTER TABLE {table} ADD COLUMN {field} {declaration}")

    @staticmethod
    def _has_column(connection: sqlite3.Connection, table: str, field: str) -> bool:
        return any(
            row["name"] == field for row in connection.execute(f"PRAGMA table_info({table})")
        )

    def _active_shortlist_predicate(self, connection: sqlite3.Connection) -> str:
        # Legacy profiles have no set-aside postings and can be read without migration.
        if self._has_column(connection, "job_user_workflow", "set_aside"):
            return "workflow.set_aside = 0"
        return "1 = 1"

    def set_state(
        self,
        source_job_ids: tuple[str, ...],
        *,
        triage_state: str,
        note: str | None = None,
        updated_at: datetime | None = None,
    ) -> int:
        if triage_state not in _TRIAGE_STATES:
            raise ValueError(f"Unsupported triage state: {triage_state}")
        unique_ids = tuple(
            dict.fromkeys(job_id.strip() for job_id in source_job_ids if job_id.strip())
        )
        if not unique_ids:
            raise ValueError("At least one job is required")
        if len(unique_ids) > 100:
            raise ValueError("At most 100 jobs may be updated at once")
        self.initialize()
        timestamp = (updated_at or datetime.now(UTC)).isoformat()
        changed = 0
        with self._connect() as connection:
            for source_job_id in unique_ids:
                row = connection.execute(
                    """
                    SELECT id
                    FROM job_postings
                    WHERE source = 'jobinja' AND source_job_id = ?
                    """,
                    (source_job_id,),
                ).fetchone()
                if row is None:
                    continue
                connection.execute(
                    """
                    INSERT INTO job_user_workflow(
                        job_posting_id, triage_state, note, updated_at
                    ) VALUES (?, ?, ?, ?)
                    ON CONFLICT(job_posting_id) DO UPDATE SET
                        triage_state = excluded.triage_state,
                        note = COALESCE(excluded.note, job_user_workflow.note),
                        set_aside = CASE WHEN excluded.triage_state = 'review_later'
                            THEN job_user_workflow.set_aside ELSE 0 END,
                        updated_at = excluded.updated_at
                    """,
                    (int(row["id"]), triage_state, note, timestamp),
                )
                changed += 1
        return changed

    def set_shortlisted(self, source_job_id: str, *, shortlisted: bool) -> bool:
        """Set the existing review-later triage mark, without touching source evidence.

        A save explicitly selects review_later; removal resets only that state.
        Other triage states and notes survive a stale removal request. Repeating
        either action does not rewrite the workflow row or its timestamp.
        """
        self.initialize()
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT p.id, COALESCE(w.triage_state, 'unreviewed') AS triage_state
                FROM job_postings AS p
                LEFT JOIN job_user_workflow AS w ON w.job_posting_id = p.id
                WHERE p.source = 'jobinja' AND p.source_job_id = ?
                """,
                (source_job_id,),
            ).fetchone()
            if row is None:
                raise LookupError(f"Unknown Jobinja job {source_job_id!r}")
            marked = row["triage_state"] == "review_later"
            if marked == shortlisted:
                return False
            connection.execute(
                """
                INSERT INTO job_user_workflow(job_posting_id, triage_state, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(job_posting_id) DO UPDATE SET
                    triage_state = excluded.triage_state,
                    set_aside = 0,
                    updated_at = excluded.updated_at
                """,
                (
                    int(row["id"]),
                    "review_later" if shortlisted else "unreviewed",
                    datetime.now(UTC).isoformat(),
                ),
            )
            return True

    def set_shortlist_aside(self, source_job_id: str, *, set_aside: bool) -> None:
        """Change private planning membership for a saved posting."""
        self.initialize()
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            posting = self._review_posting(connection, source_job_id)
            workflow = connection.execute(
                "SELECT triage_state FROM job_user_workflow WHERE job_posting_id = ?",
                (posting["id"],),
            ).fetchone()
            if workflow is None or workflow["triage_state"] != "review_later":
                raise ReviewTaskConflict("Save this posting before changing its planning status.")
            connection.execute(
                """
                UPDATE job_user_workflow SET set_aside = ?
                WHERE job_posting_id = ? AND set_aside <> ?
                """,
                (set_aside, posting["id"], set_aside),
            )

    def get_state(self, source_job_id: str) -> JobWorkflowState:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT p.source_job_id, w.triage_state, w.note, w.updated_at, w.set_aside
                FROM job_postings AS p
                LEFT JOIN job_user_workflow AS w ON w.job_posting_id = p.id
                WHERE p.source = 'jobinja' AND p.source_job_id = ?
                """,
                (source_job_id,),
            ).fetchone()
        if row is None:
            raise LookupError(f"Unknown Jobinja job {source_job_id!r}")
        return JobWorkflowState(
            source_job_id=str(row["source_job_id"]),
            triage_state=str(row["triage_state"] or "unreviewed"),
            note=str(row["note"]) if row["note"] is not None else None,
            updated_at=(str(row["updated_at"]) if row["updated_at"] is not None else None),
            set_aside=bool(row["set_aside"]),
        )

    @staticmethod
    def _review_posting(connection: sqlite3.Connection, source_job_id: str) -> sqlite3.Row:
        posting = connection.execute(
            """
            SELECT p.id, (SELECT MAX(v.id) FROM job_detail_versions AS v
                          WHERE v.job_posting_id = p.id) AS current_source_version_id
            FROM job_postings AS p
            WHERE p.source = 'jobinja' AND p.source_job_id = ?
            """,
            (source_job_id,),
        ).fetchone()
        if posting is None:
            raise LookupError("Job not found in the local catalog")
        return posting

    @staticmethod
    def _task_text(text: str) -> str:
        value = text.strip()
        if not 1 <= len(value) <= 500 or "\x00" in value:
            raise ValueError("Enter a task or question of 1–500 characters.")
        return value

    def list_review_tasks(self, source_job_id: str) -> tuple[ReviewTask, ...]:
        """Private user-authored reminders, in creation order, never source claims."""
        self.initialize()
        with closing(self._connect()) as connection, connection:
            posting = self._review_posting(connection, source_job_id)
            rows = connection.execute(
                "SELECT * FROM job_user_review_tasks WHERE job_posting_id = ? ORDER BY id",
                (posting["id"],),
            ).fetchall()
            return tuple(
                ReviewTask(
                    id=row["id"],
                    text=row["task_text"],
                    done=bool(row["done"]),
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    created_source_version_id=row["created_source_version_id"],
                    current_source_version_id=posting["current_source_version_id"],
                    revision=row["revision"],
                    reviewed_source_version_id=row["reviewed_source_version_id"],
                    evidence_claim_id=row["evidence_claim_id"],
                    evidence_revision=row["evidence_revision"],
                    due_date=row["due_date"],
                )
                for row in rows
            )

    def review_task_evidence_changes(
        self, *, include_task_text: bool = True
    ) -> tuple[ReviewTaskEvidenceChange, ...]:
        """Project affected task links from one read-only snapshot."""
        if not self._database_path.is_file():
            return ()
        uri = self._database_path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN")
            if not self._has_column(connection, "job_user_review_tasks", "evidence_revision"):
                return ()
            task_text = "t.task_text" if include_task_text else "NULL AS task_text"
            rows = connection.execute(
                f"""
                SELECT p.source_job_id, t.id, t.revision, {task_text},
                       t.evidence_claim_id, t.evidence_revision
                FROM job_user_review_tasks AS t
                JOIN job_postings AS p ON p.id = t.job_posting_id
                WHERE p.source = 'jobinja'
                  AND t.evidence_claim_id IS NOT NULL AND t.evidence_revision IS NOT NULL
                ORDER BY p.source_job_id, t.id
                """
            ).fetchall()
            contexts = PersonalEvidenceStore.read_linked_contexts(
                connection,
                {(row["evidence_claim_id"], row["evidence_revision"]) for row in rows},
            )
            changed = []
            for row in rows:
                link = (row["evidence_claim_id"], row["evidence_revision"])
                context = contexts.get(link)
                if context is not None and (change := context.change) is not None:
                    changed.append(ReviewTaskEvidenceChange(
                        row["source_job_id"], row["id"], row["revision"], row["task_text"],
                        *link, context.current_revision, change,
                    ))
            return tuple(changed)

    @staticmethod
    def _reviewed_evidence_link(
        connection: sqlite3.Connection, row: sqlite3.Row, review: EvidenceLinkReview
    ) -> tuple[str, int] | None:
        claim_id = row["evidence_claim_id"]
        pinned = row["evidence_revision"]
        if claim_id is None or pinned != review.pinned_revision:
            raise ReviewTaskConflict("The task evidence link changed. Open the review again.")
        link = (claim_id, pinned)
        context = PersonalEvidenceStore.read_linked_contexts(connection, {link}).get(link)
        if context is None or context.current_revision != review.current_revision:
            raise ReviewTaskConflict("The evidence history changed. Open the review again.")
        if review.selected_revision is None:
            if context.change != "withdrawn":
                raise ReviewTaskConflict("This review can only unlink withdrawn evidence.")
            return None
        if context.change != "corrected" or review.selected_revision != context.current_revision:
            raise ReviewTaskConflict("Select the current corrected revision from a fresh review.")
        return (claim_id, review.selected_revision)

    def set_review_task_evidence(
        self,
        source_job_id: str,
        task_id: int,
        task_revision: int,
        evidence: tuple[str, int] | None,
        *,
        review: EvidenceLinkReview | None = None,
    ) -> None:
        """Pin the selected ledger revision locally, or remove that reference."""
        self.initialize()
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            posting = self._review_posting(connection, source_job_id)
            row = connection.execute(
                "SELECT revision, evidence_claim_id, evidence_revision FROM job_user_review_tasks "
                "WHERE id = ? AND job_posting_id = ?",
                (task_id, posting["id"]),
            ).fetchone()
            if row is None:
                raise LookupError("Review task not found for this posting.")
            if row["revision"] != task_revision:
                raise ReviewTaskConflict("Task changed since this page was opened. Reload it.")
            if review is not None:
                evidence = self._reviewed_evidence_link(connection, row, review)
            elif evidence is not None:
                if row["evidence_claim_id"] is not None:
                    raise ReviewTaskConflict("Unlink the existing evidence first.")
                claim_id, revision = evidence
                try:
                    latest = PersonalEvidenceStore.read_history(connection, claim_id)[-1][0]
                except (LookupError, PersonalEvidenceHistoryError) as exc:
                    raise ReviewTaskConflict(
                        "The selected evidence history is unavailable."
                    ) from exc
                if latest.revision != revision or latest.status == "withdrawn":
                    raise ReviewTaskConflict("The evidence changed or was withdrawn. Choose again.")
            elif row["evidence_claim_id"] is None:
                return
            connection.execute(
                """
                UPDATE job_user_review_tasks
                SET evidence_claim_id = ?, evidence_revision = ?,
                    updated_at = ?, revision = revision + 1
                WHERE id = ?
                """,
                (*(evidence or (None, None)), datetime.now(UTC).isoformat(), task_id),
            )

    def retained_posting_sources(
        self, source_job_id: str, previous_id: int, current_id: int | None
    ) -> tuple[RetainedPostingSource | None, RetainedPostingSource | None]:
        """Read two retained revisions attributed to the same posting in one SQLite read."""
        version_ids = (previous_id, current_id)
        uri = self._database_path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT v.id AS source_id, v.fields_json AS source_fields,
                       v.fetched_at AS source_fetched_at, v.parse_status AS source_parse_status,
                       v.parser_version AS source_parser_version
                FROM job_detail_versions AS v
                JOIN job_postings AS p ON p.id = v.job_posting_id
                WHERE p.source = 'jobinja' AND p.source_job_id = ?
                  AND v.id IN (?, COALESCE(?, (
                      SELECT MAX(other.id) FROM job_detail_versions AS other
                      WHERE other.job_posting_id = p.id
                  )))
                """,
                (source_job_id, *version_ids),
            )
            sources = {
                row["source_id"]: RetainedPostingSource.from_row(row, "source") for row in rows
            }
        latest_id = current_id if current_id is not None else max(sources, default=None)
        return sources.get(previous_id), sources.get(latest_id)

    def review_task_source_context(
        self, source_job_id: str, task_id: int
    ) -> ReviewTaskSourceContext:
        """Read the task's original source and the latest revision of the same saved job."""
        if not self._database_path.is_file():
            raise LookupError("Saved posting checklist task not found.")
        uri = self._database_path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            has_workflow = connection.execute(
                "SELECT COUNT(*) FROM sqlite_schema WHERE type = 'table' "
                "AND name IN ('job_user_review_tasks', 'job_user_workflow', "
                "'job_postings', 'job_detail_versions')"
            ).fetchone()[0] == 4
            if not has_workflow:
                raise LookupError("Saved posting checklist task not found.")
            return self._saved_task_source_context(connection, source_job_id, task_id)

    @staticmethod
    def _saved_task_source_context(
        connection: sqlite3.Connection, source_job_id: str, task_id: int
    ) -> ReviewTaskSourceContext:
        row = connection.execute(
            """
            SELECT t.revision, t.created_source_version_id,
                   old.id AS previous_id, old.fields_json AS previous_fields,
                   old.fetched_at AS previous_fetched_at,
                   old.parse_status AS previous_parse_status,
                   old.parser_version AS previous_parser_version,
                   latest.id AS latest_id, latest.fields_json AS latest_fields,
                   latest.fetched_at AS latest_fetched_at,
                   latest.parse_status AS latest_parse_status,
                   latest.parser_version AS latest_parser_version
            FROM job_postings AS p
            JOIN job_user_workflow AS w ON w.job_posting_id = p.id
            JOIN job_user_review_tasks AS t ON t.job_posting_id = p.id
            LEFT JOIN job_detail_versions AS old ON old.job_posting_id = p.id
                AND old.id = t.created_source_version_id
            LEFT JOIN job_detail_versions AS latest ON latest.id = (
                SELECT MAX(v.id) FROM job_detail_versions AS v WHERE v.job_posting_id = p.id
            )
            WHERE p.source = 'jobinja' AND p.source_job_id = ? AND t.id = ?
                AND w.triage_state = 'review_later'
            """,
            (source_job_id, task_id),
        ).fetchone()
        if row is None:
            raise LookupError("Saved posting checklist task not found.")
        return ReviewTaskSourceContext(
            row["revision"],
            row["created_source_version_id"],
            RetainedPostingSource.from_row(row, "previous"),
            RetainedPostingSource.from_row(row, "latest"),
        )

    def review_task_against_source(
        self, source_job_id: str, task_id: int, revision: int, source_version_id: int
    ) -> bool:
        """Acknowledge the displayed capture without changing the original context or done state."""
        self.initialize()
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            context = self._saved_task_source_context(connection, source_job_id, task_id)
            if context.latest is None or context.latest.version_id != source_version_id:
                raise ReviewTaskConflict(
                    "Source changed since this comparison was opened. Open it again to review "
                    "the latest retained revision."
                )
            if context.task_revision != revision:
                raise ReviewTaskConflict(
                    "Task changed since this comparison was opened. Open it again and retry."
                )
            if not context.latest.fields:
                raise ValueError("The latest retained source fields are unavailable.")
            result = connection.execute(
                """
                UPDATE job_user_review_tasks
                SET reviewed_source_version_id = ?, updated_at = ?, revision = revision + 1
                WHERE id = ? AND reviewed_source_version_id IS NOT ?
                """,
                (source_version_id, datetime.now(UTC).isoformat(), task_id, source_version_id),
            )
            return result.rowcount == 1

    @staticmethod
    def _saved_workflow_posting(connection: sqlite3.Connection, source_job_id: str) -> sqlite3.Row:
        posting = connection.execute(
            """
            SELECT p.id, p.source_job_id, p.title_observed, w.updated_at, w.checklist_copy_revision,
                   (SELECT MAX(v.id) FROM job_detail_versions AS v
                    WHERE v.job_posting_id = p.id) AS current_source_version_id
            FROM job_postings AS p
            JOIN job_user_workflow AS w ON w.job_posting_id = p.id
            WHERE p.source = 'jobinja' AND p.source_job_id = ? AND w.triage_state = 'review_later'
            """,
            (source_job_id,),
        ).fetchone()
        if posting is None:
            raise LookupError("Saved posting not found.")
        return posting

    @staticmethod
    def _comparison_source_row(
        connection: sqlite3.Connection, job_id: str, version_id: int | None = None
    ) -> sqlite3.Row | None:
        return connection.execute(
            """
            SELECT v.id, v.content_sha256, v.semantic_sha256, v.parse_status, w.triage_state
            FROM job_postings AS p
            JOIN job_detail_versions AS v ON v.job_posting_id = p.id
            LEFT JOIN job_user_workflow AS w ON w.job_posting_id = p.id
            WHERE p.source = 'jobinja' AND p.source_job_id = ? AND (? IS NULL OR v.id = ?)
            ORDER BY v.id DESC LIMIT 1
            """,
            (job_id, version_id, version_id),
        ).fetchone()

    @staticmethod
    def _comparison_source_identity(row: sqlite3.Row) -> tuple[int, str, str]:
        return (row["id"], row["content_sha256"], row["semantic_sha256"])

    def posting_activity(self, source_job_id: str) -> PostingActivityLog:
        """Read only the selected saved posting's user-entered activity."""
        self.initialize()
        with closing(self._connect()) as connection:
            connection.execute("BEGIN")
            posting = self._saved_workflow_posting(connection, source_job_id)
            rows = connection.execute(
                """
                SELECT id, activity_date, activity_text, recorded_at, corrects_id
                FROM job_user_posting_activity WHERE job_posting_id = ? ORDER BY id
                """,
                (posting["id"],),
            ).fetchall()

        roots: dict[int, int] = {}
        histories: dict[int, list[PostingActivityEntry]] = {}
        for row in rows:
            entry = PostingActivityEntry.from_row(row)
            root = entry.id if entry.corrects_id is None else roots[entry.corrects_id]
            roots[entry.id] = root
            histories.setdefault(root, []).append(entry)
        ordered = sorted(
            histories.values(), key=lambda history: (history[-1].activity_date, history[-1].id),
            reverse=True,
        )
        return PostingActivityLog(
            posting["title_observed"] or source_job_id, tuple(tuple(item) for item in ordered)
        )

    def saved_posting_activity(
        self, start_date: str, end_date: str
    ) -> tuple[SavedPostingActivity, ...]:
        """Read the latest entry in each active saved posting's correction chains."""
        start = _optional_calendar_date(start_date)
        end = _optional_calendar_date(end_date)
        if start is not None and end is not None and start > end:
            raise ValueError("The start date must be on or before the end date.")
        if not self._database_path.is_file():
            return ()
        uri = self._database_path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN")
            if not self._has_column(connection, "job_user_posting_activity", "activity_date"):
                return ()
            active = self._active_shortlist_predicate(connection)
            rows = connection.execute(
                f"""
                SELECT p.source_job_id, p.title_observed, entry.id, entry.activity_date,
                       entry.activity_text, entry.recorded_at, entry.corrects_id
                FROM job_user_posting_activity AS entry
                JOIN job_postings AS p ON p.id = entry.job_posting_id
                JOIN job_user_workflow AS workflow ON workflow.job_posting_id = p.id
                WHERE p.source = 'jobinja' AND workflow.triage_state = 'review_later'
                  AND {active}
                  AND NOT EXISTS (
                      SELECT 1 FROM job_user_posting_activity AS newer
                      WHERE newer.corrects_id = entry.id
                  )
                  AND (? IS NULL OR entry.activity_date >= ?)
                  AND (? IS NULL OR entry.activity_date <= ?)
                ORDER BY entry.activity_date DESC, entry.id DESC
                """,
                (start, start, end, end),
            ).fetchall()
        return tuple(
            SavedPostingActivity(
                row["source_job_id"], row["title_observed"] or row["source_job_id"],
                PostingActivityEntry.from_row(row),
            )
            for row in rows
        )

    def record_posting_activity(
        self, source_job_id: str, activity_date: str, text: str, *, corrects_id: int | None = None
    ) -> int:
        """Append a user entry, optionally superseding one current entry for the same posting."""
        day = _optional_calendar_date(activity_date)
        if day is None:
            raise ValueError("Choose a date for the activity entry.")
        text = text.strip()
        if not 1 <= len(text) <= 500 or "\x00" in text:
            raise ValueError("Enter an activity update of 1–500 characters.")
        self.initialize()
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            posting = self._saved_workflow_posting(connection, source_job_id)
            if corrects_id is not None:
                if not 1 <= corrects_id <= 2**63 - 1:
                    raise LookupError("Activity entry not found for this posting.")
                previous = connection.execute(
                    """
                    SELECT EXISTS(
                        SELECT 1 FROM job_user_posting_activity AS newer
                        WHERE newer.corrects_id = entry.id
                    ) AS superseded
                    FROM job_user_posting_activity AS entry
                    WHERE entry.job_posting_id = ? AND entry.id = ?
                    """,
                    (posting["id"], corrects_id),
                ).fetchone()
                if previous is None:
                    raise LookupError("Activity entry not found for this posting.")
                if previous["superseded"]:
                    raise ReviewTaskConflict(
                        "This entry was already corrected. Reload the history."
                    )
            result = connection.execute(
                """
                INSERT INTO job_user_posting_activity(
                    job_posting_id, activity_date, activity_text, recorded_at, corrects_id
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (posting["id"], day, text, datetime.now(UTC).isoformat(), corrects_id),
            )
            return int(result.lastrowid)

    def _employer_deadlines(
        self, source_job_id: str | None = None, *, set_aside: bool = False
    ) -> tuple[EmployerDeadline, ...]:
        if not self._database_path.is_file():
            return ()
        uri = self._database_path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN")
            if not self._has_column(connection, "job_user_employer_deadlines", "deadline_date"):
                return ()
            active = self._active_shortlist_predicate(connection)
            membership = f"NOT ({active})" if set_aside else active
            rows = connection.execute(
                f"""
                SELECT p.source_job_id, p.title_observed, d.*
                FROM job_user_employer_deadlines AS d
                JOIN job_postings AS p ON p.id = d.job_posting_id
                JOIN job_user_workflow AS workflow ON workflow.job_posting_id = p.id
                WHERE p.source = 'jobinja' AND workflow.triage_state = 'review_later'
                  AND (({membership} AND ? IS NULL AND d.deadline_date IS NOT NULL)
                       OR p.source_job_id = ?)
                ORDER BY d.deadline_date, p.source_job_id
                """,
                (source_job_id, source_job_id),
            ).fetchall()
            deadlines = []
            for row in rows:
                job_id = row["source_job_id"]
                pinned = (row["source_version_id"], row["content_sha256"], row["semantic_sha256"])
                context = None
                if row["deadline_date"] is not None:
                    recorded = self._comparison_source_row(connection, job_id, pinned[0])
                    latest = self._comparison_source_row(connection, job_id)
                    if recorded is None or self._comparison_source_identity(recorded) != pinned:
                        context = "Missing source"
                    elif latest is None or self._comparison_source_identity(latest) != pinned:
                        context = "Changed source"
                    else:
                        context = "Current source"
                deadlines.append(EmployerDeadline(
                    job_id, row["title_observed"] or job_id, row["deadline_date"],
                    row["source_version_id"], context, row["revision"],
                ))
            return tuple(deadlines)

    def list_employer_deadlines(self) -> tuple[EmployerDeadline, ...]:
        return self._employer_deadlines()

    def list_set_aside_employer_deadlines(self) -> tuple[EmployerDeadline, ...]:
        return self._employer_deadlines(set_aside=True)

    def get_employer_deadline(self, source_job_id: str) -> EmployerDeadline | None:
        return next(iter(self._employer_deadlines(source_job_id)), None)

    def set_employer_deadline(
        self,
        source_job_id: str,
        deadline_date: str | None,
        *,
        revision: int,
        token: str,
        key: bytes,
    ) -> None:
        """Store an explicit date against the displayed revision, or clear the entry."""
        due = None if deadline_date is None else _optional_calendar_date(deadline_date)
        if deadline_date is not None and due is None:
            raise ValueError("Enter the employer-stated deadline.")
        self.initialize()
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            posting = self._saved_workflow_posting(connection, source_job_id)
            existing = connection.execute(
                "SELECT revision FROM job_user_employer_deadlines WHERE job_posting_id = ?",
                (posting["id"],),
            ).fetchone()
            expected_revision = existing["revision"] if existing is not None else 0
            if revision != expected_revision:
                raise ReviewTaskConflict("The recorded deadline changed. Open the posting again.")
            source = (None, None, None)
            if due is not None:
                latest = self._comparison_source_row(connection, source_job_id)
                if latest is None or latest["parse_status"] != "parsed":
                    raise ReviewTaskConflict("The current parsed source revision is unavailable.")
                source = self._comparison_source_identity(latest)
                expected = employer_deadline_token(key, source_job_id, revision, source)
                if not hmac.compare_digest(token.encode(), expected.encode()):
                    raise ReviewTaskConflict("The displayed source changed. Review it again.")
            elif existing is None:
                return
            connection.execute(
                """
                INSERT INTO job_user_employer_deadlines(
                    job_posting_id, deadline_date, source_version_id, content_sha256,
                    semantic_sha256, revision
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_posting_id) DO UPDATE SET
                    deadline_date = excluded.deadline_date,
                    source_version_id = excluded.source_version_id,
                    content_sha256 = excluded.content_sha256,
                    semantic_sha256 = excluded.semantic_sha256,
                    revision = excluded.revision
                """,
                (posting["id"], due, *source, revision + 1),
            )

    def list_comparison_notes(self) -> tuple[SavedComparisonEntry, ...]:
        """Read saved selections and display labels without opening note bodies."""
        if not self._database_path.is_file():
            return ()
        uri = self._database_path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN")
            if not self._has_column(connection, "job_user_comparison_notes", "selection_key"):
                return ()
            entries = []
            for row in connection.execute(
                "SELECT selection_key, revision, updated_at FROM job_user_comparison_notes "
                "ORDER BY updated_at DESC, selection_key"
            ):
                jobs = []
                for job_id in json.loads(row["selection_key"]):
                    posting = connection.execute(
                        "SELECT title_observed FROM job_postings "
                        "WHERE source = 'jobinja' AND source_job_id = ?",
                        (job_id,),
                    ).fetchone()
                    title = posting["title_observed"] if posting else None
                    jobs.append((job_id, title or job_id))
                entries.append(
                    SavedComparisonEntry(tuple(jobs), row["revision"], row["updated_at"])
                )
            return tuple(entries)

    def get_comparison_note(
        self, job_ids: tuple[str, ...], revision: int | None = None
    ) -> SavedComparisonNote | None:
        selection = comparison_selection_key(job_ids)
        if not self._database_path.is_file():
            return None
        uri = self._database_path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN")
            if not self._has_column(connection, "job_user_comparison_notes", "selection_key"):
                return None
            note = connection.execute(
                "SELECT * FROM job_user_comparison_notes WHERE selection_key = ?", (selection,)
            ).fetchone()
            if note is None:
                return None
            revisions = (note["revision"],)
            if self._has_column(connection, "job_user_comparison_note_history", "revision"):
                revisions += tuple(
                    row["revision"] for row in connection.execute(
                        "SELECT revision FROM job_user_comparison_note_history "
                        "WHERE selection_key = ? ORDER BY revision DESC",
                        (selection,),
                    )
                )
                if revision is not None and revision in revisions[1:]:
                    note = connection.execute(
                        "SELECT * FROM job_user_comparison_note_history "
                        "WHERE selection_key = ? AND revision = ?",
                        (selection, revision),
                    ).fetchone()
            if revision is not None and revision not in revisions:
                raise LookupError("Saved comparison note revision not found.")
            context = []
            for job_id, pinned in json.loads(note["source_revisions_json"]).items():
                recorded = self._comparison_source_row(connection, job_id, pinned[0])
                latest = self._comparison_source_row(connection, job_id)
                if recorded is None or self._comparison_source_identity(recorded) != tuple(pinned):
                    state = "Missing"
                elif latest is None or self._comparison_source_identity(latest) != tuple(pinned):
                    state = "Changed"
                else:
                    state = "Current"
                context.append((job_id, pinned[0], state))
            return SavedComparisonNote(
                note["note_text"], note["revision"], tuple(context), revisions
            )

    def save_comparison_note(
        self, job_ids: tuple[str, ...], text: str, *,
        token: str, key: bytes, new_revision: bool = False,
    ) -> None:
        selection = comparison_selection_key(job_ids)
        text = text.strip()
        if not 1 <= len(text) <= _MAX_COMPARISON_NOTE or "\x00" in text:
            raise ValueError(f"Enter a note of 1–{_MAX_COMPARISON_NOTE} characters.")
        self.initialize()
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            sources = {}
            for job_id in sorted(job_ids):
                row = self._comparison_source_row(connection, job_id)
                if row is None or row["parse_status"] != "parsed":
                    raise ReviewTaskConflict("A selected job has no current parsed source.")
                if row["triage_state"] != "review_later":
                    raise ReviewTaskConflict("A selected job is no longer saved.")
                sources[job_id] = self._comparison_source_identity(row)
            note = connection.execute(
                "SELECT * FROM job_user_comparison_notes WHERE selection_key = ?", (selection,)
            ).fetchone()
            revision = note["revision"] if note else 0
            expected = comparison_note_token(key, sources, revision, new_revision=new_revision)
            if not hmac.compare_digest(token.encode(), expected.encode()):
                raise ReviewTaskConflict("The comparison or note changed. Reopen it before saving.")
            pinned = json.dumps(sources, sort_keys=True)
            now = datetime.now(UTC).isoformat()
            if note is None:
                if new_revision:
                    raise ReviewTaskConflict("No saved note exists for this comparison.")
                connection.execute(
                    """
                    INSERT INTO job_user_comparison_notes(
                        selection_key, source_revisions_json, note_text, updated_at
                    ) VALUES (?, ?, ?, ?)
                    """,
                    (selection, pinned, text, now),
                )
            elif not new_revision and note["source_revisions_json"] != pinned:
                raise ReviewTaskConflict("The saved note belongs to earlier source revisions.")
            elif new_revision or note["note_text"] != text:
                connection.execute(
                    """
                    INSERT INTO job_user_comparison_note_history(
                        selection_key, revision, source_revisions_json, note_text, updated_at
                    )
                    SELECT selection_key, revision, source_revisions_json, note_text, updated_at
                    FROM job_user_comparison_notes WHERE selection_key = ?
                    """,
                    (selection,),
                )
                connection.execute(
                    "UPDATE job_user_comparison_notes "
                    "SET source_revisions_json = ?, note_text = ?, updated_at = ?, "
                    "revision = revision + 1 WHERE selection_key = ?",
                    (pinned, text, now, selection),
                )

    def checklist_copy_sources(
        self, destination_id: str
    ) -> tuple[sqlite3.Row, tuple[sqlite3.Row, ...]]:
        self.initialize()
        with closing(self._connect()) as connection:
            connection.execute("BEGIN")
            destination = self._saved_workflow_posting(connection, destination_id)
            sources = connection.execute(
                """
                SELECT p.source_job_id, p.title_observed
                FROM job_postings AS p
                JOIN job_user_workflow AS w ON w.job_posting_id = p.id
                WHERE p.source = 'jobinja' AND p.id != ? AND w.triage_state = 'review_later'
                ORDER BY p.title_observed, p.source_job_id
                """,
                (destination["id"],),
            ).fetchall()
        return destination, tuple(sources)

    @classmethod
    def _checklist_copy_preview(
        cls, connection: sqlite3.Connection, destination_id: str, source_id: str, key: bytes
    ) -> ReviewTaskCopyPreview:
        if source_id == destination_id:
            raise ValueError("Choose a different saved job to copy from.")
        source = cls._saved_workflow_posting(connection, source_id)
        destination = cls._saved_workflow_posting(connection, destination_id)
        tasks = connection.execute(
            "SELECT id, revision, task_text FROM job_user_review_tasks "
            "WHERE job_posting_id = ? ORDER BY id",
            (source["id"],),
        ).fetchall()
        existing = connection.execute(
            "SELECT id, revision FROM job_user_review_tasks WHERE job_posting_id = ? ORDER BY id",
            (destination["id"],),
        ).fetchall()
        snapshot = (
            tuple(source),
            tuple(destination),
            [tuple(task) for task in tasks],
            [tuple(task) for task in existing],
        )
        token = hmac.digest(key, json.dumps(snapshot).encode(), "sha256").hex()
        return ReviewTaskCopyPreview(
            source, destination, tuple(tasks), _MAX_REVIEW_TASKS - len(existing), token
        )

    def preview_checklist_copy(
        self, destination_id: str, source_id: str, *, key: bytes
    ) -> ReviewTaskCopyPreview:
        self.initialize()
        with closing(self._connect()) as connection:
            connection.execute("BEGIN")
            return self._checklist_copy_preview(connection, destination_id, source_id, key)

    def copy_checklist_tasks(
        self,
        destination_id: str,
        source_id: str,
        task_ids: list[int],
        *,
        token: str,
        key: bytes,
    ) -> None:
        selected = set(task_ids)
        if not task_ids or len(task_ids) > _MAX_REVIEW_TASKS or len(selected) != len(task_ids):
            raise ValueError("Choose one or more distinct checklist items.")
        self.initialize()
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            preview = self._checklist_copy_preview(connection, destination_id, source_id, key)
            if not hmac.compare_digest(token.encode(), preview.token.encode()):
                raise ReviewTaskConflict("Preview changed or was already used. Open a new preview.")
            chosen = [task for task in preview.tasks if task["id"] in selected]
            if len(chosen) != len(selected):
                raise ValueError("Choose only items from the selected saved job.")
            if len(chosen) > preview.remaining:
                raise ValueError("The destination would exceed the 100-item checklist limit.")
            now = datetime.now(UTC).isoformat()
            destination = preview.destination
            connection.executemany(
                """
                INSERT INTO job_user_review_tasks(
                    job_posting_id, task_text, created_at, updated_at, created_source_version_id
                ) VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        destination["id"], self._task_text(task["task_text"]), now, now,
                        destination["current_source_version_id"],
                    )
                    for task in chosen
                ],
            )
            connection.execute(
                "UPDATE job_user_workflow "
                "SET checklist_copy_revision = checklist_copy_revision + 1 "
                "WHERE job_posting_id = ?",
                (destination["id"],),
            )

    def saved_preparation_due_dates(
        self, start: date, end: date
    ) -> tuple[SavedPreparationDueDate, ...]:
        """Read dated open tasks on active saved postings in an inclusive range."""
        if not self._database_path.is_file():
            return ()
        uri = self._database_path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN")
            if not self._has_column(connection, "job_user_review_tasks", "due_date"):
                return ()
            active = self._active_shortlist_predicate(connection)
            rows = connection.execute(
                f"""
                SELECT p.source_job_id, p.title_observed, t.id, t.task_text, t.due_date
                FROM job_user_review_tasks AS t
                JOIN job_postings AS p ON p.id = t.job_posting_id
                JOIN job_user_workflow AS workflow ON workflow.job_posting_id = p.id
                WHERE p.source = 'jobinja' AND workflow.triage_state = 'review_later'
                  AND {active}
                  AND t.done = 0 AND t.due_date BETWEEN ? AND ?
                ORDER BY t.due_date, p.source_job_id, t.id
                """,
                (start.isoformat(), end.isoformat()),
            ).fetchall()
        return tuple(
            SavedPreparationDueDate(
                row["source_job_id"], row["title_observed"] or row["source_job_id"],
                row["id"], row["task_text"], row["due_date"],
            )
            for row in rows
        )

    def review_task_summaries(
        self, source_job_ids: tuple[str, ...], *, today: date | None = None
    ) -> dict[str, ReviewTaskSummary]:
        """Aggregate one bounded batch; absent IDs are unknown, not zero tasks."""
        ids = tuple(dict.fromkeys(source_job_ids))
        if not ids:
            return {}
        if len(ids) > REVIEW_TASK_SUMMARY_BATCH_SIZE:
            raise ValueError("Too many postings for one review task summary batch")
        self.initialize()
        day = (today or task_review_date()).isoformat()
        placeholders = ",".join("?" for _ in ids)
        with closing(self._connect()) as connection:
            rows = connection.execute(
                f"""
                SELECT p.source_job_id, v.id AS current_source_version_id,
                       COUNT(CASE WHEN t.done = 0 THEN 1 END) AS open_count,
                       COUNT(CASE WHEN t.done = 1 THEN 1 END) AS done_count,
                       COUNT(CASE WHEN t.id IS NOT NULL AND
                            COALESCE(t.reviewed_source_version_id, t.created_source_version_id)
                                IS NOT v.id THEN 1 END)
                           AS changed_context_count,
                       COUNT(CASE WHEN t.done = 0 AND t.due_date < ? THEN 1 END) AS overdue_count,
                       COUNT(CASE WHEN t.done = 0 AND t.due_date = ? THEN 1 END) AS due_today_count,
                       COUNT(CASE WHEN t.done = 0 AND t.due_date > ? THEN 1 END) AS upcoming_count
                FROM job_postings AS p
                LEFT JOIN job_detail_versions AS v ON v.id = (
                    SELECT MAX(v2.id) FROM job_detail_versions AS v2
                    WHERE v2.job_posting_id = p.id
                )
                LEFT JOIN job_user_review_tasks AS t ON t.job_posting_id = p.id
                WHERE p.source = 'jobinja' AND p.source_job_id IN ({placeholders})
                GROUP BY p.id, p.source_job_id, v.id
                """,
                (day, day, day, *ids),
            ).fetchall()
        return {
            row["source_job_id"]: ReviewTaskSummary(
                open_count=row["open_count"],
                done_count=row["done_count"],
                changed_context_count=row["changed_context_count"],
                current_source_version_id=row["current_source_version_id"],
                overdue_count=row["overdue_count"],
                due_today_count=row["due_today_count"],
                upcoming_count=row["upcoming_count"],
            )
            for row in rows
        }

    def add_review_task(self, source_job_id: str, text: str, *, due_date: str = "") -> int:
        value = self._task_text(text)
        due = _optional_calendar_date(due_date)
        self.initialize()
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            posting = self._review_posting(connection, source_job_id)
            count = connection.execute(
                "SELECT COUNT(*) FROM job_user_review_tasks WHERE job_posting_id = ?",
                (posting["id"],),
            ).fetchone()[0]
            if count >= _MAX_REVIEW_TASKS:
                raise ValueError("At most 100 review tasks may be kept per posting.")
            now = datetime.now(UTC).isoformat()
            cursor = connection.execute(
                """
                INSERT INTO job_user_review_tasks(
                    job_posting_id, task_text, created_at, updated_at, created_source_version_id,
                    due_date
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (posting["id"], value, now, now, posting["current_source_version_id"], due),
            )
            return int(cursor.lastrowid)

    def update_review_task(
        self,
        source_job_id: str,
        task_id: int,
        revision: int,
        *,
        action: str,
        text: str = "",
        confirm_remove: bool = False,
        due_date: str = "",
    ) -> bool:
        """Scope mutations to posting and task revision; never rebind source context."""
        if action not in {"edit", "done", "reopen", "remove", "due_date"}:
            raise ValueError("Unsupported review task action.")
        if task_id < 1 or revision < 1:
            raise ValueError("Invalid task identity or revision.")
        if action == "remove" and not confirm_remove:
            raise ValueError("Confirm removal of this task first.")
        value = self._task_text(text) if action == "edit" else None
        due = _optional_calendar_date(due_date) if action == "due_date" else None
        self.initialize()
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            posting = self._review_posting(connection, source_job_id)
            row = connection.execute(
                "SELECT * FROM job_user_review_tasks WHERE id = ? AND job_posting_id = ?",
                (task_id, posting["id"]),
            ).fetchone()
            if row is None:
                raise LookupError("Review task not found for this posting.")
            if row["revision"] != revision:
                raise ReviewTaskConflict(
                    "Task changed since this page was opened. Reload and retry."
                )
            if action == "remove":
                connection.execute(
                    "DELETE FROM job_user_review_tasks WHERE id = ? AND job_posting_id = ?",
                    (task_id, posting["id"]),
                )
                return True
            new_text = value if action == "edit" else row["task_text"]
            new_done = int(action == "done") if action in {"done", "reopen"} else row["done"]
            new_due = due if action == "due_date" else row["due_date"]
            if (new_text, new_done, new_due) == (row["task_text"], row["done"], row["due_date"]):
                return False
            connection.execute(
                """
                UPDATE job_user_review_tasks
                SET task_text = ?, done = ?, due_date = ?, updated_at = ?, revision = revision + 1
                WHERE id = ? AND job_posting_id = ?
                """,
                (
                    new_text, new_done, new_due, datetime.now(UTC).isoformat(),
                    task_id, posting["id"],
                ),
            )
            return True

    def prioritized_missing_job_ids(self, *, limit: int) -> tuple[JobPriority, ...]:
        """Rank missing-detail postings from existing discovery evidence only."""

        if not 1 <= limit <= 50:
            raise ValueError("limit must be between 1 and 50")
        self.initialize()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    p.id,
                    p.source_job_id,
                    COALESCE(p.title_observed, '') AS title_observed,
                    COALESCE(w.triage_state, 'unreviewed') AS triage_state,
                    COUNT(DISTINCT d.search_name) AS distinct_searches,
                    GROUP_CONCAT(DISTINCT d.search_name) AS search_names
                FROM job_postings AS p
                LEFT JOIN job_user_workflow AS w ON w.job_posting_id = p.id
                LEFT JOIN job_discoveries AS d ON d.job_posting_id = p.id
                WHERE p.source = 'jobinja'
                  AND COALESCE(w.triage_state, 'unreviewed') != 'not_relevant'
                  AND NOT EXISTS (
                      SELECT 1 FROM job_detail_versions AS v
                      WHERE v.job_posting_id = p.id
                  )
                GROUP BY p.id
                """
            ).fetchall()

        priorities: list[JobPriority] = []
        for row in rows:
            raw_names = str(row["search_names"] or "")
            search_names = tuple(name for name in raw_names.split(",") if name)
            packs: set[str] = set()
            signals: list[str] = []
            score = min(int(row["distinct_searches"] or 0), 10)
            for name in search_names:
                if not name.startswith("pack:"):
                    continue
                prefix = name.split(" :: ", 1)[0]
                pack = prefix.removeprefix("pack:")
                packs.add(pack)
            for pack in sorted(packs):
                weight = _PACK_WEIGHTS.get(pack, 1)
                score += weight
                signals.append(f"{pack} +{weight}")
            title = str(row["title_observed"] or "").casefold()
            for needle, weight in _TITLE_SIGNALS.items():
                if needle.casefold() in title:
                    score += weight
                    signals.append(f"title:{needle} +{weight}")
            priorities.append(
                JobPriority(
                    source_job_id=str(row["source_job_id"]),
                    score=score,
                    distinct_searches=int(row["distinct_searches"] or 0),
                    distinct_packs=len(packs),
                    signals=tuple(signals),
                )
            )
        priorities.sort(
            key=lambda item: (
                -item.score,
                -item.distinct_packs,
                item.source_job_id,
            )
        )
        return tuple(priorities[:limit])
