"""Fabricated-only installed CLI recovery, refusal and publication controls."""

import sqlite3
import subprocess
import sys
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from jobhunter.personal_evidence import EvidenceDescription, PersonalEvidenceStore
from jobhunter.personal_evidence_recovery import (
    SnapshotRefused,
    backup_ledger,
    restore_ledger,
)
from jobhunter.storage import JobHunterStore


def _cli(source: Path, *args: str | Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "jobhunter.personal_evidence_recovery",
            str(source),
            *map(str, args),
        ],
        cwd=source.parent,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def _change_db(path: Path, sql: str) -> None:
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(sql)


@pytest.fixture
def source(tmp_path):
    db = tmp_path / "source.sqlite3"
    store = PersonalEvidenceStore(db)
    description = EvidenceDescription(
        "Fabricated Python exercise",
        "تمرین ساختگی با پایتون",
        "practice",
        "fictional reference",
        "2026-12-01",
        "Synthetic only",
        "AI assistance noted",
    )
    key = store.create(description)
    store.change(key, 1, action="review", confirmed=True)
    store.change(key, 2, action="correct", description=replace(description, evidence="اصلاح"))
    store.change(key, 3, action="withdraw", confirmed=True)
    active = store.create(replace(description, claim="Second fabricated record"))
    store.change(active, 1, action="review", confirmed=True)
    # Private backup must not include unrelated data or schema.
    _change_db(db, "CREATE TABLE unrelated (value TEXT)")
    _change_db(db, "INSERT INTO unrelated VALUES ('fabricated unrelated marker')")
    return db, key, active


def test_installed_bilingual_round_trip(source, tmp_path):
    db, key, active = source
    original = db.read_bytes()
    expected = {k: PersonalEvidenceStore(db).history(k) for k in (key, active)}
    archive = tmp_path / "backup.sqlite3"
    profile = tmp_path / "new-profile"
    profile.mkdir()
    for args in ((db, "--closed-snapshot", "--backup-to", archive), (archive, "--closed-snapshot")):
        result = _cli(*args)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "records=2, revisions=6, withdrawn=1" in result.stdout
        assert "Fabricated Python exercise" not in result.stdout
    archive_bytes = archive.read_bytes()
    assert b"fabricated unrelated marker" not in archive_bytes
    result = _cli(archive, "--closed-snapshot", "--restore-into", profile)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "records=2, revisions=6, withdrawn=1" in result.stdout
    restored = profile / "jobhunter.sqlite3"
    assert list(profile.iterdir()) == [restored]
    with closing(sqlite3.connect(restored)) as conn:
        assert conn.execute("SELECT name FROM sqlite_schema WHERE type='table'").fetchall() == [
            ("personal_evidence_revisions",)
        ]
    reopened = PersonalEvidenceStore(restored)
    assert {k: reopened.history(k) for k in expected} == expected
    assert [event for _, event in reopened.history(key)] == [
        "recorded",
        "reviewed",
        "corrected",
        "withdrawn",
    ]
    # Normal fresh store initialization must preserve the private history, not import jobs.
    JobHunterStore(restored).initialize()
    assert {k: reopened.history(k) for k in expected} == expected
    assert db.read_bytes() == original and archive.read_bytes() == archive_bytes
    assert set(tmp_path.iterdir()) == {db, archive, profile}


@pytest.mark.parametrize("damage", ["bytes", "lineage", "checksum", "version", "extra_table"])
def test_corrupt_backup_refused_before_destination_write(source, tmp_path, damage):
    db, _, _ = source
    archive = tmp_path / "backup.sqlite3"
    profile = tmp_path / "empty"
    profile.mkdir()
    original = db.read_bytes()
    backup_ledger(db, archive, closed_snapshot=True)
    if damage == "bytes":
        archive.write_bytes(b"not a sqlite database")
    elif damage == "lineage":
        _change_db(archive, "DELETE FROM personal_evidence_revisions WHERE revision=1")
    elif damage == "checksum":
        # A syntactically valid change to all revisions still breaks the checksum.
        _change_db(archive, "UPDATE personal_evidence_revisions SET reference='changed'")
    elif damage == "version":
        _change_db(archive, "UPDATE personal_evidence_backup_manifest SET version=2")
    else:
        _change_db(archive, "CREATE TABLE unrelated (value TEXT)")
    damaged = archive.read_bytes()
    result = _cli(archive, "--closed-snapshot", "--restore-into", profile)
    assert result.returncode == 2 and "REFUSED:" in result.stdout
    assert list(profile.iterdir()) == []
    assert archive.read_bytes() == damaged and db.read_bytes() == original


def test_nonempty_and_unsafe_paths_refused(source, tmp_path):
    db, _, _ = source
    archive = tmp_path / "backup.sqlite3"
    original = db.read_bytes()
    with pytest.raises(SnapshotRefused):
        backup_ledger(db, archive, closed_snapshot=False)
    assert not archive.exists()
    with pytest.raises(SnapshotRefused, match="overwrite"):
        backup_ledger(db, db, closed_snapshot=True)
    backup_ledger(db, archive, closed_snapshot=True)
    archive_bytes = archive.read_bytes()
    with pytest.raises(SnapshotRefused, match="overwrite"):
        backup_ledger(db, archive, closed_snapshot=True)
    profile = tmp_path / "profile"
    profile.mkdir()
    sentinel = profile / "existing.txt"
    sentinel.write_bytes(b"do not touch")
    assert _cli(archive, "--closed-snapshot", "--restore-into", profile).returncode == 2
    assert list(profile.iterdir()) == [sentinel] and sentinel.read_bytes() == b"do not touch"
    sentinel.unlink()
    with pytest.raises(SnapshotRefused, match="supported private ledger backup"):
        restore_ledger(db, profile, closed_snapshot=True)
    with pytest.raises(SnapshotRefused, match="confirm"):
        restore_ledger(archive, profile, closed_snapshot=False)
    assert list(profile.iterdir()) == []
    restore_ledger(archive, profile, closed_snapshot=True)
    restored = profile / "jobhunter.sqlite3"
    restored_bytes = restored.read_bytes()
    with pytest.raises(SnapshotRefused, match="empty"):
        restore_ledger(archive, profile, closed_snapshot=True)
    assert restored.read_bytes() == restored_bytes
    assert archive.read_bytes() == archive_bytes and db.read_bytes() == original


def test_exclusive_publication_refuses_late_file(source, tmp_path, monkeypatch):
    db, _, _ = source
    archive = tmp_path / "backup.sqlite3"
    original = db.read_bytes()
    backup_ledger(db, archive, closed_snapshot=True)
    profile = tmp_path / "profile"
    profile.mkdir()
    arc = archive.read_bytes()

    def collision(_temporary, output):
        output.write_bytes(b"another writer")
        raise FileExistsError

    monkeypatch.setattr("jobhunter.personal_evidence_recovery.os.link", collision)
    with pytest.raises(SnapshotRefused, match="no overwrite"):
        restore_ledger(archive, profile, closed_snapshot=True)
    assert [p.name for p in profile.iterdir()] == ["jobhunter.sqlite3"]
    assert (profile / "jobhunter.sqlite3").read_bytes() == b"another writer"
    assert db.read_bytes() == original and archive.read_bytes() == arc


def test_closed_source_and_profile_boundary(source, tmp_path):
    db, _, _ = source
    archive = tmp_path / "backup.sqlite3"
    original = db.read_bytes()
    sidecar = db.with_name(db.name + "-wal")
    sidecar.touch()
    with pytest.raises(SnapshotRefused, match="sidecars"):
        backup_ledger(db, archive, closed_snapshot=True)
    assert not archive.exists()
    sidecar.unlink()
    backup_ledger(db, archive, closed_snapshot=True)
    assert archive.stat().st_mode & 0o077 == 0 or sys.platform == "win32"
    profile = tmp_path / "profile"
    profile.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(profile, target_is_directory=True)
    with pytest.raises(SnapshotRefused, match="non-symlink"):
        restore_ledger(archive, alias, closed_snapshot=True)
    missing = tmp_path / "missing"
    with pytest.raises(SnapshotRefused, match="existing"):
        restore_ledger(archive, missing, closed_snapshot=True)
    assert not missing.exists() and list(profile.iterdir()) == []
    damaged = tmp_path / "damaged.sqlite3"
    damaged.write_bytes(b"not sqlite")
    absent = tmp_path / "absent.sqlite3"
    with pytest.raises(SnapshotRefused):
        backup_ledger(damaged, absent, closed_snapshot=True)
    assert not absent.exists() and damaged.read_bytes() == b"not sqlite"
    assert db.read_bytes() == original
