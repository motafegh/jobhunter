"""Fabricated offline encryption and fail-closed recovery controls."""

import os
import sqlite3
import subprocess
import sys
import warnings
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from jobhunter import personal_evidence_crypto as crypto
from jobhunter import personal_evidence_recovery as recovery
from jobhunter.personal_evidence import EvidenceDescription, PersonalEvidenceStore

# Deliberately public synthetic credentials, never user secrets.
PASSPHRASE = "fabricated-only-test-passphrase"


@pytest.fixture
def fabricated(tmp_path):
    source = tmp_path / "source.sqlite3"
    store = PersonalEvidenceStore(source)
    description = EvidenceDescription(
        "Fabricated practice",
        "تمرین ساختگی",
        "practice",
        "",
        "",
        "Synthetic only",
        "AI assistance noted",
    )
    key = store.create(description)
    store.change(key, 1, action="review", confirmed=True)
    store.change(key, 2, action="correct", description=replace(description, evidence="اصلاح"))
    store.change(key, 3, action="withdraw", confirmed=True)
    with closing(sqlite3.connect(source)) as conn, conn:
        conn.execute("CREATE TABLE unrelated (value TEXT)")
        conn.execute("INSERT INTO unrelated VALUES ('fabricated unrelated marker')")
    return source, key


def test_bilingual_roundtrip_encrypted_cli(fabricated, tmp_path, monkeypatch, capsys):
    source, key = fabricated
    before = source.read_bytes()
    history = PersonalEvidenceStore(source).history(key)
    sealed = tmp_path / "ledger.sqlite3.enc"
    fresh = tmp_path / "restored"
    fresh.mkdir()
    password_calls = []
    real_connect = sqlite3.connect
    real_mkstemp = recovery.tempfile.mkstemp
    stages = []

    def only_memory_or_source(database, *args, **kwargs):
        assert str(database) == ":memory:" or str(database).startswith(source.as_uri())
        return real_connect(database, *args, **kwargs)

    def stage(*args, **kwargs):
        assert kwargs["suffix"] == ".sqlite3.enc"
        result = real_mkstemp(*args, **kwargs)
        stages.append(Path(result[1]))
        return result

    def prompt(message):
        password_calls.append(message)
        return PASSPHRASE

    monkeypatch.setattr(recovery.getpass, "getpass", prompt)
    # During backup and preview no disk-backed plaintext database can be created.
    with monkeypatch.context() as guard:
        guard.setattr(recovery.sqlite3, "connect", only_memory_or_source)
        guard.setattr(recovery.tempfile, "mkstemp", stage)
        assert (
            recovery.main(
                [str(source), "--closed-snapshot", "--encrypted", "--backup-to", str(sealed)]
            )
            == 0
        )
        assert recovery.main([str(sealed), "--closed-snapshot", "--encrypted"]) == 0
    encrypted_bytes = sealed.read_bytes()
    assert not encrypted_bytes.startswith(b"SQLite format 3")
    assert not any(
        marker in encrypted_bytes
        for marker in (
            b"Fabricated practice",
            "تمرین ساختگی".encode(),
            PASSPHRASE.encode(),
            b"fabricated unrelated marker",
        )
    )
    assert len(stages) == 1 and not stages[0].exists()
    assert (
        recovery.main(
            [str(sealed), "--closed-snapshot", "--encrypted", "--restore-into", str(fresh)]
        )
        == 0
    )
    restored = fresh / "jobhunter.sqlite3"
    assert PersonalEvidenceStore(restored).history(key) == history
    with closing(sqlite3.connect(restored)) as conn:
        assert conn.execute("SELECT name FROM sqlite_schema WHERE type='table'").fetchall() == [
            ("personal_evidence_revisions",)
        ]
    assert password_calls == [
        "Backup passphrase: ",
        "Confirm passphrase: ",
        "Backup passphrase: ",
        "Backup passphrase: ",
    ]
    output = capsys.readouterr()
    assert "records=1, revisions=4, withdrawn=1" in output.out
    assert "Encrypted private ledger backup created" in output.out
    assert "The restored SQLite file is plaintext." in output.out
    assert PASSPHRASE not in output.out + output.err
    assert source.read_bytes() == before and sealed.read_bytes() == encrypted_bytes
    assert set(tmp_path.iterdir()) == {source, sealed, fresh}
    assert list(fresh.iterdir()) == [restored]


@pytest.fixture
def sealed_backup(fabricated, tmp_path):
    source, _ = fabricated
    sealed = tmp_path / "ledger.sqlite3.enc"
    recovery.backup_encrypted_ledger(source, sealed, closed_snapshot=True, password=PASSPHRASE)
    return sealed


@pytest.mark.parametrize("damage", ["wrong_password", "ciphertext", "salt", "version", "truncated"])
def test_authentication_refusal_before_publishing(sealed_backup, tmp_path, monkeypatch, damage):
    archive = sealed_backup
    altered = bytearray(archive.read_bytes())
    password = PASSPHRASE
    if damage == "wrong_password":
        password = "fabricated-wrong-passphrase"
    elif damage == "ciphertext":
        altered[-1] ^= 1
    elif damage == "salt":
        altered[len(crypto._MAGIC)] ^= 1
    elif damage == "version":
        altered[len(crypto._MAGIC) - 1] ^= 1
    else:
        del altered[-16:]
    if damage != "wrong_password":
        archive.write_bytes(altered)
    before = archive.read_bytes()
    empty = tmp_path / "empty"
    empty.mkdir()

    def forbidden(*args, **kwargs):
        pytest.fail("Unauthenticated input reached SQLite or the publisher")

    monkeypatch.setattr(recovery.sqlite3, "connect", forbidden)
    monkeypatch.setattr(recovery, "_publish_file", forbidden)
    with pytest.raises(recovery.SnapshotRefused, match="authentication|Unsupported"):
        recovery.restore_encrypted_ledger(archive, empty, closed_snapshot=True, password=password)
    assert list(empty.iterdir()) == [] and archive.read_bytes() == before


def test_authenticated_invalid_payload_still_refused(tmp_path):
    archive = tmp_path / "invalid.sqlite3.enc"
    # A valid AEAD tag must not substitute for validation of the ledger itself.
    archive.write_bytes(crypto.encrypt(b"not a SQLite database", PASSPHRASE))
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(recovery.SnapshotRefused):
        recovery.restore_encrypted_ledger(archive, empty, closed_snapshot=True, password=PASSPHRASE)
    assert list(empty.iterdir()) == []


def test_legacy_mode_and_destination_refusals(fabricated, sealed_backup, tmp_path):
    source, _ = fabricated
    legacy = tmp_path / "legacy.sqlite3"
    recovery.backup_ledger(source, legacy, closed_snapshot=True)
    before = sealed_backup.read_bytes()
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    with pytest.raises(recovery.SnapshotRefused):
        recovery.restore_ledger(sealed_backup, fresh, closed_snapshot=True)
    with pytest.raises(recovery.SnapshotRefused, match="Unsupported"):
        recovery.restore_encrypted_ledger(legacy, fresh, closed_snapshot=True, password=PASSPHRASE)
    assert list(fresh.iterdir()) == []
    assert recovery.restore_ledger(legacy, fresh, closed_snapshot=True).revisions == 4
    restored = fresh / "jobhunter.sqlite3"
    original = restored.read_bytes()
    with pytest.raises(recovery.SnapshotRefused, match="empty"):
        recovery.restore_encrypted_ledger(
            sealed_backup, fresh, closed_snapshot=True, password=PASSPHRASE
        )
    with pytest.raises(recovery.SnapshotRefused, match="overwrite"):
        recovery.backup_encrypted_ledger(
            source, sealed_backup, closed_snapshot=True, password=PASSPHRASE
        )
    assert restored.read_bytes() == original and sealed_backup.read_bytes() == before


def test_randomized_envelopes_and_prompt_refusal(
    fabricated, sealed_backup, tmp_path, monkeypatch, capsys
):
    source, _ = fabricated
    second = tmp_path / "second.sqlite3.enc"
    recovery.backup_encrypted_ledger(source, second, closed_snapshot=True, password=PASSPHRASE)
    assert second.read_bytes() != sealed_backup.read_bytes()
    output = tmp_path / "never.sqlite3.enc"

    def no_tty(_prompt):
        warnings.warn("echo unavailable", recovery.getpass.GetPassWarning, stacklevel=1)
        pytest.fail("Echoed input must not be attempted")

    monkeypatch.setattr(recovery.getpass, "getpass", no_tty)
    args = [str(source), "--closed-snapshot", "--encrypted", "--backup-to", str(output)]
    assert recovery.main(args) == 2
    prompts = iter((PASSPHRASE, "fabricated mismatch"))
    monkeypatch.setattr(recovery.getpass, "getpass", lambda _: next(prompts))
    assert recovery.main(args) == 2
    assert not output.exists()
    assert PASSPHRASE not in capsys.readouterr().out


def test_missing_crypto_never_falls_back(fabricated, tmp_path, monkeypatch):
    source, _ = fabricated
    monkeypatch.setitem(sys.modules, "jobhunter.personal_evidence_crypto", None)
    monkeypatch.delattr(sys.modules["jobhunter"], "personal_evidence_crypto", raising=False)
    target = tmp_path / "refused.sqlite3.enc"
    with pytest.raises(recovery.SnapshotRefused, match="installation extra"):
        recovery.backup_encrypted_ledger(source, target, closed_snapshot=True, password=PASSPHRASE)
    assert not target.exists()
    # No cryptography import is required on the legacy path.
    assert (
        recovery.backup_ledger(source, tmp_path / "legacy.sqlite3", closed_snapshot=True).revisions
        == 4
    )


@pytest.mark.skipif(os.name != "posix", reason="POSIX interactive terminal demonstration")
def test_installed_non_echoing_terminal(fabricated, tmp_path):
    import errno
    import pty
    import select
    import time

    source, _ = fabricated
    archive = tmp_path / "interactive.sqlite3.enc"
    master, slave = pty.openpty()
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "jobhunter.personal_evidence_recovery",
            str(source),
            "--closed-snapshot",
            "--encrypted",
            "--backup-to",
            str(archive),
        ],
        stdin=slave,
        stdout=slave,
        stderr=slave,
        cwd=tmp_path,
        start_new_session=True,
    )
    os.close(slave)
    received = bytearray()
    sent = 0
    deadline = time.monotonic() + 30
    try:
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    chunk = os.read(master, 4096)
                except OSError as exc:
                    if exc.errno != errno.EIO:
                        raise
                    break
                if not chunk:
                    break
                received.extend(chunk)
                for prompt in (b"Backup passphrase: ", b"Confirm passphrase: ")[sent:]:
                    if prompt not in received:
                        break
                    os.write(master, PASSPHRASE.encode() + b"\n")
                    sent += 1
            elif process.poll() is not None:
                break
        assert process.wait(timeout=5) == 0, received.decode(errors="replace")
        assert sent == 2 and PASSPHRASE.encode() not in received
        assert archive.is_file()
    finally:
        os.close(master)
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
