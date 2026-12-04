"""Read-only validation of an explicitly selected, closed SQLite snapshot.

No backup creation, restore, merge, or profile mutation. Not a generic SQLite importer.
"""

from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from jobhunter.personal_evidence import (
    MAX_CLAIMS,
    MAX_REVISIONS,
    PersonalEvidenceHistoryError,
    PersonalEvidenceStore,
    validate_history,
)

_COLUMNS = (
    "claim_id",
    "revision",
    "status",
    "claim",
    "evidence",
    "evidence_type",
    "reference",
    "evidence_date",
    "limitations",
    "assistance",
    "recorded_at",
)
MAX_SNAPSHOT_BYTES = 512 * 1024 * 1024


class SnapshotRefused(ValueError):
    """The selected file is not qualified for read-only inspection."""


@dataclass(frozen=True, slots=True)
class SnapshotValidation:
    records: int
    revisions: int
    withdrawn: int


def validate_snapshot(path: Path, *, closed_snapshot: bool) -> SnapshotValidation:
    """Check only a closed, self-contained scratch copy; never open a live WAL database."""
    if not closed_snapshot:
        raise SnapshotRefused("Explicitly confirm a closed, separate snapshot.")
    try:
        if path.is_symlink() or not path.is_file():
            raise SnapshotRefused("Select an existing regular snapshot file, not a symlink.")
        path = path.resolve(strict=True)
        if path.stat().st_size > MAX_SNAPSHOT_BYTES:
            raise SnapshotRefused("Snapshot exceeds the 512 MiB inspection bound.")
        if any(
            Path(str(path) + suffix).exists() or Path(str(path) + suffix).is_symlink()
            for suffix in ("-wal", "-shm", "-journal")
        ):
            raise SnapshotRefused("SQLite sidecars present; use a closed self-contained copy.")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("PRAGMA trusted_schema=OFF")
            if [r[0] for r in conn.execute("PRAGMA integrity_check(1)")] != ["ok"]:
                raise SnapshotRefused("SQLite integrity check failed.")
            if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise SnapshotRefused("SQLite foreign key check failed.")
            table = conn.execute(
                "SELECT type FROM sqlite_schema WHERE name = 'personal_evidence_revisions'"
            ).fetchone()
            if table is None or table["type"] != "table":
                raise SnapshotRefused("No supported personal evidence table in this snapshot.")
            columns = conn.execute("PRAGMA table_info(personal_evidence_revisions)").fetchall()
            if (
                tuple(r["name"] for r in columns) != _COLUMNS
                or tuple(r["pk"] for r in columns) != (1, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0)
                or any(not r["notnull"] for r in columns)
            ):
                raise SnapshotRefused("Unsupported personal evidence table shape.")
            rows = conn.execute(
                "SELECT * FROM personal_evidence_revisions ORDER BY claim_id, revision LIMIT ?",
                (MAX_CLAIMS * MAX_REVISIONS + 1,),
            ).fetchall()
            if len(rows) > MAX_CLAIMS * MAX_REVISIONS:
                raise SnapshotRefused("Ledger exceeds the revision inspection bound.")
            count = withdrawn = 0
            for _, group in groupby(rows, key=lambda row: row["claim_id"]):
                records = tuple(PersonalEvidenceStore._decode(row) for row in group)
                validate_history(records)
                count += 1
                withdrawn += records[-1].status == "withdrawn"
                if count > MAX_CLAIMS:
                    raise SnapshotRefused("Ledger exceeds the record inspection bound.")
            return SnapshotValidation(count, len(rows), withdrawn)
    except PersonalEvidenceHistoryError as exc:
        raise SnapshotRefused("Personal evidence lineage validation failed.") from exc
    except (sqlite3.DatabaseError, OSError, TypeError, IndexError) as exc:
        raise SnapshotRefused("Snapshot cannot be inspected safely.") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Explicit closed, separate SQLite snapshot")
    parser.add_argument(
        "--closed-snapshot",
        action="store_true",
        help="Confirm this copy is closed, quiescent and not a live profile",
    )
    args = parser.parse_args(argv)
    try:
        result = validate_snapshot(args.snapshot, closed_snapshot=args.closed_snapshot)
    except SnapshotRefused as exc:
        print(f"REFUSED: {exc}")
        return 2
    print(
        f"PASS: SQLite integrity and personal lineage; records={result.records}, "
        f"revisions={result.revisions}, withdrawn={result.withdrawn}."
    )
    print("Read-only inspection only. No restore, completeness or independent verification.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
