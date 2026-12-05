"""Offline personal ledger inspection, backup and restore into a fresh profile.

Only explicitly selected, closed SQLite sources. Not a generic SQLite importer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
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
_SIDECARS = ("-wal", "-shm", "-journal")
_BACKUP_MANIFEST = "personal_evidence_backup_manifest"
_PROFILE_DATABASE = "jobhunter.sqlite3"
_Row = tuple[object, ...]


class SnapshotRefused(ValueError):
    """The selected operation cannot safely proceed."""


@dataclass(frozen=True, slots=True)
class SnapshotValidation:
    records: int
    revisions: int
    withdrawn: int


def validate_snapshot(path: Path, *, closed_snapshot: bool) -> SnapshotValidation:
    """Check only a closed, self-contained copy; never open a live WAL database."""
    result, _ = _read_snapshot(path, closed_snapshot=closed_snapshot)
    return result


def _digest(rows: tuple[_Row, ...]) -> str:
    payload = json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def _read_snapshot(
    path: Path, *, closed_snapshot: bool, require_backup: bool = False
) -> tuple[SnapshotValidation, tuple[_Row, ...]]:
    """Read and validate the exact rows used by recovery in one read-only connection."""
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
            for suffix in _SIDECARS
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
            payload = tuple(tuple(row) for row in rows)
            if (
                require_backup
                or conn.execute(
                    "SELECT 1 FROM sqlite_schema WHERE name = ?", (_BACKUP_MANIFEST,)
                ).fetchone()
            ):
                # Never restore arbitrary full-profile snapshots or copy their schema.
                objects = set(
                    tuple(row)
                    for row in conn.execute(
                        "SELECT type, name FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'"
                    )
                )
                if objects != {
                    ("table", "personal_evidence_revisions"),
                    ("table", _BACKUP_MANIFEST),
                }:
                    raise SnapshotRefused("Select a supported private ledger backup.")
                manifest = conn.execute(
                    f"SELECT version, digest FROM {_BACKUP_MANIFEST} LIMIT 2"
                ).fetchall()
                if [tuple(row) for row in manifest] != [(1, _digest(payload))]:
                    raise SnapshotRefused("Backup version or content checksum mismatch.")
            return SnapshotValidation(count, len(rows), withdrawn), payload
    except PersonalEvidenceHistoryError as exc:
        raise SnapshotRefused("Personal evidence lineage validation failed.") from exc
    except (sqlite3.DatabaseError, OSError, TypeError, IndexError, UnicodeError) as exc:
        raise SnapshotRefused("Snapshot cannot be inspected safely.") from exc


def _ensure_unused(path: Path) -> None:
    if any(os.path.lexists(str(path) + suffix) for suffix in ("", *_SIDECARS)):
        raise SnapshotRefused("Output or SQLite sidecar already exists; no overwrite.")


def _publish_ledger(
    output: Path, rows: tuple[_Row, ...], *, backup: bool, empty_profile: bool
) -> None:
    """Build privately, then publish with an exclusive hard link (never replace)."""
    temporary = None
    try:
        _ensure_unused(output)
        fd, name = tempfile.mkstemp(
            prefix=".personal-evidence-", suffix=".sqlite3", dir=output.parent
        )
        temporary = Path(name)
        os.close(fd)
        with closing(sqlite3.connect(temporary)) as conn, conn:
            PersonalEvidenceStore(temporary)._initialize(conn)
            conn.executemany(
                "INSERT INTO personal_evidence_revisions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
            if backup:
                conn.execute(
                    f"CREATE TABLE {_BACKUP_MANIFEST} ("
                    "version INTEGER PRIMARY KEY, digest TEXT NOT NULL)"
                )
                conn.execute(f"INSERT INTO {_BACKUP_MANIFEST} VALUES (?, ?)", (1, _digest(rows)))
        # Verify staged bytes before making the file visible at its final path.
        _, check = _read_snapshot(temporary, closed_snapshot=True, require_backup=backup)
        if check != rows:
            raise SnapshotRefused("Staged ledger differs from the validated source.")
        if empty_profile and set(output.parent.iterdir()) != {temporary}:
            raise SnapshotRefused("Destination profile is no longer empty.")
        _ensure_unused(output)
        os.link(temporary, output)  # Atomic no-clobber publication on supported filesystems.
    except (OSError, sqlite3.DatabaseError) as exc:
        raise SnapshotRefused("Cannot safely create the new ledger file; no overwrite.") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def backup_ledger(source: Path, output: Path, *, closed_snapshot: bool) -> SnapshotValidation:
    """Extract only validated ledger rows from a closed source into a new backup."""
    result, rows = _read_snapshot(source, closed_snapshot=closed_snapshot)
    if output.suffix != ".sqlite3" or not output.parent.is_dir():
        raise SnapshotRefused("Choose a new .sqlite3 file in an existing private directory.")
    _publish_ledger(output, rows, backup=True, empty_profile=False)
    return result


def restore_ledger(backup: Path, profile: Path, *, closed_snapshot: bool) -> SnapshotValidation:
    """Validate the backup before writing anything into an explicitly empty directory."""
    result, rows = _read_snapshot(backup, closed_snapshot=closed_snapshot, require_backup=True)
    try:
        if profile.is_symlink() or not profile.is_dir() or any(profile.iterdir()):
            raise SnapshotRefused("Choose an existing, empty, non-symlink profile directory.")
        profile = profile.resolve(strict=True)
        _publish_ledger(profile / _PROFILE_DATABASE, rows, backup=False, empty_profile=True)
    except OSError as exc:
        raise SnapshotRefused("Destination profile cannot be inspected safely.") from exc
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Explicit closed SQLite source")
    parser.add_argument(
        "--closed-snapshot",
        action="store_true",
        help="Confirm the source is closed, quiescent and not a live profile",
    )
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--backup-to", type=Path, help="New private .sqlite3 backup file")
    operation.add_argument(
        "--restore-into", type=Path, help="Existing empty private profile directory"
    )
    args = parser.parse_args(argv)
    try:
        if args.backup_to is not None:
            result = backup_ledger(
                args.snapshot, args.backup_to, closed_snapshot=args.closed_snapshot
            )
        elif args.restore_into is not None:
            result = restore_ledger(
                args.snapshot, args.restore_into, closed_snapshot=args.closed_snapshot
            )
        else:
            result = validate_snapshot(args.snapshot, closed_snapshot=args.closed_snapshot)
    except SnapshotRefused as exc:
        print(f"REFUSED: {exc}")
        return 2
    print(
        f"PASS: SQLite integrity and personal lineage; records={result.records}, "
        f"revisions={result.revisions}, withdrawn={result.withdrawn}."
    )
    if args.backup_to is not None:
        print("Private ledger backup created. Contains withdrawn history; not encrypted.")
    elif args.restore_into is not None:
        print("Private ledger restored to new jobhunter.sqlite3. No other profile data restored.")
    else:
        print("Read-only inspection only. No restore, completeness or independent verification.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
