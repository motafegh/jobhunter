"""Private manual evidence descriptions; never an assessed capability or market input."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

EVIDENCE_TYPES = ("self_report", "project", "work", "practice", "assessment", "other")
MAX_CLAIMS = 100
MAX_REVISIONS = 100

_CURRENT_REVISIONS = """
    FROM personal_evidence_revisions AS r
    JOIN (SELECT claim_id, MAX(revision) AS revision
          FROM personal_evidence_revisions GROUP BY claim_id) AS latest
    USING (claim_id, revision)
"""


class PersonalEvidenceConflict(ValueError):
    """The form no longer addresses the current private revision."""


@dataclass(frozen=True, slots=True)
class EvidenceDescription:
    claim: str
    evidence: str
    evidence_type: str
    reference: str
    evidence_date: str
    limitations: str
    assistance: str

    def validated(self) -> EvidenceDescription:
        def clean(value: str, limit: int, required: bool = True) -> str:
            value = value.strip()
            if "\x00" in value or len(value) > limit or (required and not value):
                raise ValueError("Check required text and field length limits.")
            return value

        if self.evidence_type not in EVIDENCE_TYPES:
            raise ValueError("Choose a supported evidence type.")
        observed_date = clean(self.evidence_date, 10, False)
        if observed_date:
            try:
                if date.fromisoformat(observed_date).isoformat() != observed_date:
                    raise ValueError
            except ValueError as exc:
                raise ValueError(
                    "Use a valid YYYY-MM-DD evidence date or leave it unknown."
                ) from exc
        return EvidenceDescription(
            clean(self.claim, 300),
            clean(self.evidence, 1500),
            self.evidence_type,
            clean(self.reference, 300, False),
            observed_date,
            clean(self.limitations, 500),
            clean(self.assistance, 500),
        )


@dataclass(frozen=True, slots=True)
class PersonalEvidenceRevision:
    claim_id: str
    revision: int
    status: str
    description: EvidenceDescription
    recorded_at: str


@dataclass(frozen=True, slots=True)
class LinkedRevisionContext:
    current_revision: int
    later_events: frozenset[str]

    @property
    def change(self) -> str | None:
        if "withdrawn" in self.later_events:
            return "withdrawn"
        if "corrected" in self.later_events:
            return "corrected"
        return None


class PersonalEvidenceHistoryError(ValueError):
    """Stored descriptions do not establish a supported revision lineage."""


def validate_history(
    records: tuple[PersonalEvidenceRevision, ...],
) -> tuple[str, ...]:
    """Recognize only transitions emitted by the manual ledger writer."""
    if not records or len(records) > MAX_REVISIONS:
        raise PersonalEvidenceHistoryError("Invalid history length.")
    claim_id = records[0].claim_id
    if (
        not isinstance(claim_id, str)
        or len(claim_id) != 32
        or any(c not in "0123456789abcdef" for c in claim_id)
    ):
        raise PersonalEvidenceHistoryError("Invalid record identity.")
    events = []
    previous = None
    for number, record in enumerate(records, 1):
        try:
            if (
                record.claim_id != claim_id
                or type(record.revision) is not int
                or record.revision != number
                or record.description.validated() != record.description
                or datetime.fromisoformat(record.recorded_at).utcoffset() != UTC.utcoffset(None)
            ):
                raise ValueError
        except (ValueError, TypeError, AttributeError) as exc:
            raise PersonalEvidenceHistoryError("Invalid revision identity or description.") from exc
        if number == MAX_REVISIONS and record.status != "withdrawn":
            raise PersonalEvidenceHistoryError("Final revision is reserved for withdrawal.")
        if previous is None and record.status == "self_reported":
            event = "recorded"
        elif previous is not None and previous.status != "withdrawn":
            same = previous.description == record.description
            if record.status == "self_reported" and not same:
                event = "corrected"
            elif record.status == "user_reviewed" and previous.status == "self_reported" and same:
                event = "reviewed"
            elif record.status == "withdrawn" and same:
                event = "withdrawn"
            else:
                raise PersonalEvidenceHistoryError("Unsupported revision transition.")
        else:
            raise PersonalEvidenceHistoryError("Unsupported revision transition.")
        events.append(event)
        previous = record
    return tuple(events)


class PersonalEvidenceStore:
    """Append-only manual descriptions and local review events in the configured SQLite DB."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path

    def _connect(self) -> sqlite3.Connection:
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._database_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _connect_readonly(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._database_path.resolve().as_uri() + "?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _has_ledger(conn: sqlite3.Connection) -> bool:
        return conn.execute(
            "SELECT 1 FROM sqlite_schema WHERE name = 'personal_evidence_revisions'"
            " AND type = 'table'"
        ).fetchone() is not None

    def _initialize(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS personal_evidence_revisions (
                claim_id TEXT NOT NULL,
                revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 100),
                status TEXT NOT NULL CHECK(status IN ('self_reported','user_reviewed','withdrawn')),
                claim TEXT NOT NULL,
                evidence TEXT NOT NULL,
                evidence_type TEXT NOT NULL,
                reference TEXT NOT NULL,
                evidence_date TEXT NOT NULL,
                limitations TEXT NOT NULL,
                assistance TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                PRIMARY KEY(claim_id, revision)
            )
            """
        )

    @staticmethod
    def _decode(row: sqlite3.Row) -> PersonalEvidenceRevision:
        return PersonalEvidenceRevision(
            claim_id=row["claim_id"],
            revision=row["revision"],
            status=row["status"],
            description=EvidenceDescription(
                row["claim"],
                row["evidence"],
                row["evidence_type"],
                row["reference"],
                row["evidence_date"],
                row["limitations"],
                row["assistance"],
            ),
            recorded_at=row["recorded_at"],
        )

    def list_current(self) -> tuple[PersonalEvidenceRevision, ...]:
        """Only the current revision, including withdrawn; older revisions stay historical."""
        if not self._database_path.is_file():
            return ()
        with closing(self._connect_readonly()) as conn:
            if not self._has_ledger(conn):
                return ()
            rows = conn.execute(
                f"""
                SELECT r.*
                {_CURRENT_REVISIONS}
                ORDER BY r.recorded_at DESC, r.claim_id
                LIMIT ?
                """,
                (MAX_CLAIMS,),
            ).fetchall()
            return tuple(self._decode(row) for row in rows)

    def current_state_counts(self) -> dict[str, int]:
        """Read aggregate counts of current revisions without loading descriptions."""
        if not self._database_path.is_file():
            return {}
        with closing(self._connect_readonly()) as conn:
            if not self._has_ledger(conn):
                return {}
            return dict(
                conn.execute(f"SELECT r.status, COUNT(*) {_CURRENT_REVISIONS} GROUP BY r.status")
            )

    def history(self, claim_id: str) -> tuple[tuple[PersonalEvidenceRevision, str], ...]:
        """Read one existing history without initializing or modifying the database."""
        if not self._database_path.is_file():
            raise LookupError("Personal evidence record not found.")
        with closing(self._connect_readonly()) as conn:
            conn.execute("PRAGMA query_only=ON")
            return self.read_history(conn, claim_id)

    @classmethod
    def read_history(
        cls, conn: sqlite3.Connection, claim_id: str
    ) -> tuple[tuple[PersonalEvidenceRevision, str], ...]:
        """Validate one ledger history within an existing read or write transaction."""
        try:
            if not cls._has_ledger(conn):
                raise LookupError("Personal evidence record not found.")
            rows = conn.execute(
                "SELECT * FROM personal_evidence_revisions WHERE claim_id = ?"
                " ORDER BY revision LIMIT ?",
                (claim_id, MAX_REVISIONS + 1),
            ).fetchall()
            if not rows:
                raise LookupError("Personal evidence record not found.")
            records = tuple(cls._decode(row) for row in rows)
            return tuple(zip(records, validate_history(records), strict=True))
        except (sqlite3.DatabaseError, IndexError, TypeError) as exc:
            raise PersonalEvidenceHistoryError("History could not be read safely.") from exc

    def linked_revision_states(
        self, links: set[tuple[str, int]]
    ) -> dict[tuple[str, int], frozenset[str]]:
        """Report events since each pinned revision. Missing entries have unavailable history."""
        if not links or not self._database_path.is_file():
            return {}
        with closing(self._connect_readonly()) as conn:
            conn.execute("BEGIN")
            return {
                link: context.later_events
                for link, context in self.read_linked_contexts(conn, links).items()
            }

    @classmethod
    def read_linked_contexts(
        cls, conn: sqlite3.Connection, links: set[tuple[str, int]]
    ) -> dict[tuple[str, int], LinkedRevisionContext]:
        states = {}
        for claim_id in {claim_id for claim_id, _ in links}:
            try:
                history = cls.read_history(conn, claim_id)
            except (LookupError, PersonalEvidenceHistoryError):
                continue
            events = tuple(event for _, event in history)
            latest_revision = history[-1][0].revision
            for record, _ in history:
                link = (claim_id, record.revision)
                if link in links:
                    states[link] = LinkedRevisionContext(
                        latest_revision, frozenset(events[record.revision:])
                    )
        return states

    @staticmethod
    def _append(
        conn: sqlite3.Connection,
        claim_id: str,
        revision: int,
        status: str,
        description: EvidenceDescription,
    ) -> None:
        conn.execute(
            """
            INSERT INTO personal_evidence_revisions (
                claim_id, revision, status, claim, evidence, evidence_type,
                reference, evidence_date, limitations, assistance, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                claim_id,
                revision,
                status,
                description.claim,
                description.evidence,
                description.evidence_type,
                description.reference,
                description.evidence_date,
                description.limitations,
                description.assistance,
                datetime.now(UTC).isoformat(),
            ),
        )

    def create(self, description: EvidenceDescription) -> str:
        description = description.validated()
        with closing(self._connect()) as conn, conn:
            self._initialize(conn)
            conn.execute("BEGIN IMMEDIATE")
            count = conn.execute(
                "SELECT COUNT(DISTINCT claim_id) FROM personal_evidence_revisions"
            ).fetchone()[0]
            if count >= MAX_CLAIMS:
                raise ValueError("The bounded manual ledger holds at most 100 records.")
            claim_id = uuid4().hex
            self._append(conn, claim_id, 1, "self_reported", description)
            return claim_id

    def change(
        self,
        claim_id: str,
        revision: int,
        *,
        action: str,
        description: EvidenceDescription | None = None,
        confirmed: bool = False,
    ) -> bool:
        if action not in {"correct", "review", "withdraw"}:
            raise ValueError("Unsupported personal evidence action.")
        if action in {"review", "withdraw"} and not confirmed:
            raise ValueError("Explicit confirmation is required.")
        if action == "correct":
            if description is None:
                raise ValueError("Correction requires the complete description.")
            description = description.validated()
        elif description is not None:
            raise ValueError("Review and withdrawal do not edit the description.")
        with closing(self._connect()) as conn, conn:
            self._initialize(conn)
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                """
                SELECT * FROM personal_evidence_revisions WHERE claim_id = ?
                ORDER BY revision DESC LIMIT 1
                """,
                (claim_id,),
            ).fetchone()
            if row is None:
                raise LookupError("Personal evidence record not found.")
            current = self._decode(row)
            if revision != current.revision:
                raise PersonalEvidenceConflict(
                    "Record changed. Reload before reviewing or editing."
                )
            if current.status == "withdrawn":
                if action == "withdraw":
                    return False
                raise PersonalEvidenceConflict("Withdrawn records cannot be reviewed or corrected.")
            if action == "correct":
                if description == current.description:
                    return False
                status = "self_reported"
            else:
                status = "user_reviewed" if action == "review" else "withdrawn"
                description = current.description
                if current.status == status:
                    return False
            # Reserve the final revision for withdrawal.
            limit = MAX_REVISIONS if action == "withdraw" else MAX_REVISIONS - 1
            if current.revision >= limit:
                raise ValueError("Revision limit reached; withdrawal remains available.")
            assert description is not None
            self._append(conn, claim_id, revision + 1, status, description)
            return True
