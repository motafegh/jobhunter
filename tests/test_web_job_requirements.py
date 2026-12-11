"""Opt-in browser source brief uses retained evidence and does no processing."""

from __future__ import annotations

import hashlib
import re
import sqlite3

from fastapi.testclient import TestClient
from test_source_brief_cli import _original_job

from jobhunter import source_brief_cli
from jobhunter.config import Settings
from jobhunter.web import app as web


def _client(app, *, local=True):
    return TestClient(
        app, base_url="http://127.0.0.1",
        client=("127.0.0.1" if local else "198.51.100.10", 50000),
    )


def _fingerprint(db):
    with sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True) as conn:
        return hashlib.sha256("\n".join(conn.iterdump()).encode()).hexdigest()


def test_preview_is_opt_in_revision_bound_and_read_only(tmp_path, monkeypatch):
    db, raw = _original_job(
        tmp_path,
        body=(
            "<h2>Responsibilities</h2><ul><li>Maintain services.</li></ul>"
            "<h2>Must Have</h2><ul><li>At least 4 years of engineering experience.</li></ul>"
            "<h2>Nice to Have</h2><ul><li>Familiarity with Docker.</li></ul>"
            "<h2>Technical skills</h2><ul><li>Familiarity with &lt;script&gt;.</li></ul>"
            "<h2>Education</h2><p>A degree is not required.</p>"
        ),
        board={"education": "Bachelor's degree", "minimum_experience": "1–3 years"},
    )
    settings = Settings(
        data_dir=tmp_path, evidence_dir=tmp_path, database_path=db, translation_enabled=False,
    )
    app = web.create_app(settings)
    real_brief = source_brief_cli.source_brief

    def forbidden(*args, **kwargs):
        raise AssertionError("Unexpected processing in read-only preview")

    monkeypatch.setattr(source_brief_cli, "source_brief", forbidden)
    with _client(app) as client:
        detail = client.get("/jobs/demo123")
        assert detail.status_code == 200
        link = re.search(
            r'href="([^"]+/requirements\?source_version=\d+)">Review job requirements',
            detail.text,
        )[1]
        assert "Required qualifications ·" not in detail.text
        monkeypatch.setattr(source_brief_cli, "source_brief", real_brief)
        for owner in ("_translation_service", "_analysis_service", "_jobinja_client"):
            monkeypatch.setattr(web, owner, forbidden)
        monkeypatch.setattr(web.JobHunterStore, "initialize", forbidden)
        with sqlite3.connect(db) as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        before = _fingerprint(db), db.read_bytes(), raw.read_bytes()
        response = client.get(link)
        assert response.status_code == 200
        assert "no-store" in response.headers["cache-control"]
        assert "1–3 years" in response.text and "At least 4 years" in response.text
        assert response.text.index('id="board-fields"') < response.text.index(
            'id="employer-wording"'
        )
        assert "Education needs a source check" in response.text
        assert "Familiarity with &lt;script&gt;." in response.text
        assert "Familiarity with <script>." not in response.text
        assert "Retained HTML verified" in response.text
        assert "Required qualifications · 1" in response.text
        assert "Preferred qualifications · 1" in response.text
        assert before == (_fingerprint(db), db.read_bytes(), raw.read_bytes())
        assert not app.state.operations.recent()
        stale = client.get("/jobs/demo123/requirements?source_version=999")
        assert "stale source revision" in stale.text
        assert "At least 4 years" not in stale.text
        assert "No currently parsed source" in client.get(
            "/jobs/no-such-job/requirements?source_version=0"
        ).text
        raw.write_bytes(before[2] + b"tampered")
        tampered = client.get(link)
        assert "does not match its stored hash" in tampered.text
        assert "At least 4 years" not in tampered.text
        raw.unlink()
        missing = client.get(link)
        assert "missing or unreadable" in missing.text
        assert "Required qualifications ·" not in missing.text
        assert before[:2] == (_fingerprint(db), db.read_bytes())
        assert client.post(link).status_code == 405
    with _client(app, local=False) as client:
        assert client.get(link).status_code == 403
    network = web.create_app(settings, source_change_enabled=False)
    with _client(network) as client:
        assert client.get(link).status_code == 404
