from dataclasses import replace
from pathlib import Path

import pytest

from jobhunter.personal_evidence import (
    EvidenceDescription,
    PersonalEvidenceConflict,
    PersonalEvidenceStore,
)


def test_manual_evidence_versions_and_review_invalidation(tmp_path: Path):
    path = tmp_path / "state.sqlite3"
    store = PersonalEvidenceStore(path)
    assert store.list_current() == ()
    assert not path.exists()
    description = EvidenceDescription(
        "I ran a bounded Python exercise",
        "تمرین پایتون با داده ساختگی",
        "practice",
        "Local synthetic exercise",
        "2026-08-16",
        "Not production experience",
        "AI assisted; my contribution was checking output",
    )
    key = store.create(description)
    (first,) = store.list_current()
    assert first.status == "self_reported" and first.description == description
    with pytest.raises(ValueError):
        store.change(key, 1, action="review")
    assert store.change(key, 1, action="review", confirmed=True)
    reopened = PersonalEvidenceStore(path)
    (reviewed,) = reopened.list_current()
    assert reviewed.revision == 2 and reviewed.status == "user_reviewed"
    assert reviewed.description == first.description
    assert not reopened.change(key, 2, action="correct", description=description)
    assert not reopened.change(key, 2, action="review", confirmed=True)
    corrected = replace(description, limitations="Only observed one synthetic example")
    assert reopened.change(key, 2, action="correct", description=corrected)
    (latest,) = reopened.list_current()
    assert latest.revision == 3 and latest.status == "self_reported"
    assert latest.description == corrected
    with pytest.raises(PersonalEvidenceConflict):
        reopened.change(key, 2, action="review", confirmed=True)
    with pytest.raises(ValueError):
        reopened.change(key, 3, action="withdraw")
    assert reopened.change(key, 3, action="withdraw", confirmed=True)
    (withdrawn,) = reopened.list_current()
    assert withdrawn.status == "withdrawn" and withdrawn.revision == 4
    with pytest.raises(PersonalEvidenceConflict):
        reopened.change(key, 4, action="review", confirmed=True)
    with pytest.raises(PersonalEvidenceConflict):
        reopened.change(key, 4, action="correct", description=description)
    assert not reopened.change(key, 4, action="withdraw", confirmed=True)
    with pytest.raises(LookupError):
        reopened.change("missing", 1, action="review", confirmed=True)


@pytest.mark.parametrize(
    "changes",
    [
        {"claim": " "},
        {"claim": "x" * 301},
        {"evidence": " "},
        {"evidence_type": "independently_verified"},
        {"evidence_date": "2026-02-31"},
        {"limitations": ""},
        {"assistance": "\x00"},
        {"reference": "x" * 301},
    ],
)
def test_manual_evidence_rejects_invalid_descriptions(tmp_path, changes):
    store = PersonalEvidenceStore(tmp_path / "state.sqlite3")
    description = EvidenceDescription(
        "Bounded claim",
        "Manual description",
        "self_report",
        "",
        "",
        "Unknown",
        "Unknown",
    )
    with pytest.raises(ValueError):
        store.create(replace(description, **changes))
    assert store.list_current() == ()


def test_snapshot_validation_and_read_only_history(tmp_path):
    import sqlite3
    from contextlib import closing

    from jobhunter.personal_evidence_recovery import SnapshotRefused, validate_snapshot

    source = tmp_path / "source.sqlite3"
    store = PersonalEvidenceStore(source)
    description = EvidenceDescription(
        "Bounded practice",
        "تمرین ساختگی",
        "practice",
        "",
        "",
        "Not production evidence",
        "AI assistance unknown",
    )
    key = store.create(description)
    store.change(key, 1, action="review", confirmed=True)
    store.change(key, 2, action="correct", description=replace(description, evidence="اصلاح"))
    store.change(key, 3, action="withdraw", confirmed=True)
    original = source.read_bytes()
    history = store.history(key)
    assert [r.revision for r, _ in history] == [1, 2, 3, 4]
    assert [event for _, event in history] == ["recorded", "reviewed", "corrected", "withdrawn"]
    assert source.read_bytes() == original
    with pytest.raises(LookupError):
        store.history("missing")
    missing = tmp_path / "missing.sqlite3"
    with pytest.raises(LookupError):
        PersonalEvidenceStore(missing).history(key)
    assert not missing.exists()
    snapshot = tmp_path / "snapshot.sqlite3"
    with (
        closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src,
        closing(sqlite3.connect(snapshot)) as dst,
    ):
        src.backup(dst)
    baseline = snapshot.read_bytes()
    with pytest.raises(SnapshotRefused, match="confirm"):
        validate_snapshot(snapshot, closed_snapshot=False)
    result = validate_snapshot(snapshot, closed_snapshot=True)
    assert (result.records, result.revisions, result.withdrawn) == (1, 4, 1)
    assert snapshot.read_bytes() == baseline and source.read_bytes() == original
    assert {p.name for p in tmp_path.iterdir()} == {"snapshot.sqlite3", "source.sqlite3"}
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = tmp_path / (snapshot.name + suffix)
        sidecar.touch()
        with pytest.raises(SnapshotRefused, match="sidecars"):
            validate_snapshot(snapshot, closed_snapshot=True)
        sidecar.unlink()
    alias = tmp_path / "alias.sqlite3"
    alias.symlink_to(snapshot)
    with pytest.raises(SnapshotRefused, match="symlink"):
        validate_snapshot(alias, closed_snapshot=True)
    assert snapshot.read_bytes() == baseline
    # Intentionally corrupt copies, never the source; these are negative controls only.
    for index, sql in enumerate(
        (
            "DELETE FROM personal_evidence_revisions WHERE revision = 2",
            "UPDATE personal_evidence_revisions SET evidence = 'changed' WHERE revision = 2",
            "UPDATE personal_evidence_revisions SET status = 'user_reviewed' WHERE revision = 1",
            "UPDATE personal_evidence_revisions SET status = 'self_reported' WHERE revision = 4",
        )
    ):
        bad = tmp_path / f"bad-{index}.sqlite3"
        bad.write_bytes(baseline)
        with closing(sqlite3.connect(bad)) as conn, conn:
            conn.execute(sql)
        bad_bytes = bad.read_bytes()
        with pytest.raises(SnapshotRefused, match="lineage"):
            validate_snapshot(bad, closed_snapshot=True)
        assert bad.read_bytes() == bad_bytes
    corrupt = tmp_path / "corrupt.sqlite3"
    corrupt.write_bytes(b"not sqlite")
    with pytest.raises(SnapshotRefused, match="safely"):
        validate_snapshot(corrupt, closed_snapshot=True)
    assert corrupt.read_bytes() == b"not sqlite"
    with pytest.raises(SnapshotRefused):
        validate_snapshot(missing, closed_snapshot=True)
    assert not missing.exists()
    assert source.read_bytes() == original and snapshot.read_bytes() == baseline
