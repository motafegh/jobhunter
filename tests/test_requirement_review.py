import re
import sqlite3
from dataclasses import replace
from html import unescape

import pytest
from test_source_brief_cli import _original_job
from test_web_job_requirements import _client, _fingerprint

from jobhunter.config import Settings
from jobhunter.job_workflow import JobWorkflowStore
from jobhunter.personal_evidence import EvidenceDescription, PersonalEvidenceStore
from jobhunter.requirement_review import RequirementEvidenceStore
from jobhunter.source_brief_cli import source_brief
from jobhunter.web import app as web


@pytest.mark.parametrize("language,body", [
    ("en", "<h2>Must Have</h2><ul><li>Python or Go experience.</li><li>SQL.</li></ul>"),
    ("fa", "<h2>شرایط احراز</h2><ul><li>تجربه Python یا Go</li><li>آشنایی با SQL</li></ul>"),
])
def test_requirement_manual_link_history(tmp_path, language, body):
    db, raw = _original_job(tmp_path, body=body, language=language)
    settings = Settings(
        data_dir=tmp_path, evidence_dir=tmp_path, database_path=db, translation_enabled=False,
    )
    job = "demo123"
    workflow = JobWorkflowStore(db)
    workflow.set_shortlisted(job, shortlisted=True)
    evidence = PersonalEvidenceStore(db)
    description = EvidenceDescription(
        "Fabricated Python · تمرین پایتون", "Sample exercise", "practice",
        "", "", "Not production experience", "AI assisted",
    )
    claim = evidence.create(description)
    store = RequirementEvidenceStore(db)
    brief = source_brief(db, job, all_evidence=True)
    version = brief["source_version_id"]
    items = [
        item for group in brief["groups"] if group["category"].startswith("qualification_")
        for item in group["visible"]
    ]
    assert len(items) >= 2
    anchor = items[0]["source_anchor_id"]
    second_anchor = items[1]["source_anchor_id"]
    application = web.create_app(settings)
    history_url = f"/jobs/{job}/requirement-evidence"
    original_raw = raw.read_bytes()
    with _client(application) as client:
        preview = client.get(f"/jobs/{job}/requirements?source_version={version}")
        link = unescape(re.search(
            r'href="([^"]+/requirement-evidence\?source_version=\d+&amp;anchor=[0-9a-f]{64})"',
            preview.text,
        )[1])
        assert anchor in link
        with sqlite3.connect(db) as dbconn:
            dbconn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        before = _fingerprint(db)
        page = client.get(link)
        assert page.status_code == 200 and "Fabricated Python" in page.text
        assert "not a qualification assessment" in page.text
        assert "no-store" in page.headers["cache-control"]
        assert before == _fingerprint(db)
        data = {
            "csrf_token": application.state.csrf_token, "action": "link",
            "source_version": version, "anchor": anchor, "selected": f"{claim}:1", "last_id": 0,
        }
        assert client.post(history_url, data={**data, "csrf_token": "bad"}).status_code == 403
        assert client.post(history_url, data={**data, "anchor": "f" * 64}).status_code == 422
        assert client.post(history_url, data={**data, "source_version": 999}).status_code == 409
        assert client.post(history_url, data=data, follow_redirects=False).status_code == 303
        assert client.post(history_url, data=data, follow_redirects=False).status_code == 409
        assert client.get(link).status_code == 200
        assert "A personal evidence revision is linked" in client.get(link).text
        assert client.post(history_url, data={**data, "anchor": second_anchor},
                           follow_redirects=False).status_code == 303
        assert len(store.links(job)) == 2
        evidence.change(claim, 1, action="review", confirmed=True)
        evidence.change(claim, 2, action="correct",
                        description=replace(description, evidence="Corrected exercise"))
        assert all(row["evidence_state"] == "corrected" for row in store.links(job))
        evidence.change(claim, 3, action="withdraw", confirmed=True)
        assert all(row["evidence_state"] == "withdrawn" for row in store.links(job))
        assert "withdrawn" in client.get(history_url).text
        pinned = store.links(job)[0]
        unlink = {"csrf_token": application.state.csrf_token,
                  "action": "unlink", "link_id": pinned["id"]}
        assert client.post(history_url, data=unlink, follow_redirects=False).status_code == 303
        assert client.post(history_url, data=unlink, follow_redirects=False).status_code == 409
        assert store.links(job)[0]["unlinked_at"]
        assert client.post(history_url, data={**data, "anchor": second_anchor,
                           "last_id": pinned["id"], "selected": f"{claim}:4"}).status_code == 409
        raw.write_bytes(original_raw + b"tampered")
        failed = client.get(link)
        assert "retained source is unavailable" in failed.text
        assert "Historical links remain" in failed.text
        assert client.post(history_url, data=data).status_code == 409
        raw.write_bytes(original_raw)
        assert not application.state.operations.recent()
    with _client(web.create_app(settings)) as client:
        assert "Unlinked (historical)" in client.get(history_url).text
    with _client(application, local=False) as client:
        assert client.get(history_url).status_code == 403
    with _client(web.create_app(settings, source_change_enabled=False)) as client:
        assert client.get(history_url).status_code == 404
    assert raw.read_bytes() == original_raw
    assert len(evidence.history(claim)) == 4
    assert workflow.list_review_tasks(job) == ()



def test_source_change_and_public_export(tmp_path):
    import hashlib
    import json
    from datetime import UTC, datetime

    from jobhunter.jobinja_details import _strip_html
    from jobhunter.public_corpus import export_public_corpus
    from jobhunter.storage import JobHunterStore
    from jobhunter.web.launcher import build_runtime_app

    db, raw = _original_job(tmp_path)
    job = "demo123"
    settings = Settings(
        data_dir=tmp_path, evidence_dir=tmp_path, database_path=db, translation_enabled=False,
    )
    app = build_runtime_app(settings)
    service = RequirementEvidenceStore(db)
    workflow = JobWorkflowStore(db)
    ledger = PersonalEvidenceStore(db)
    claim = ledger.create(EvidenceDescription(
        "PRIVATE fabricated marker 987", "Original fictional exercise", "practice",
        "", "", "Not production evidence", "AI assisted",
    ))
    brief = source_brief(db, job, all_evidence=True)
    version = brief["source_version_id"]
    item = next(g["visible"][0] for g in brief["groups"] if g["category"] == "work_duty")
    anchor = item["source_anchor_id"]
    route = f"/jobs/{job}/requirement-evidence"
    selected_url = f"{route}?source_version={version}&anchor={anchor}"
    data = {"csrf_token": app.state.csrf_token, "action": "link", "source_version": version,
            "anchor": anchor, "selected": f"{claim}:1", "last_id": 0}
    out = tmp_path / "public"
    export_public_corpus(db, output_dir=out)
    before = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    with _client(app) as client:
        assert client.get(selected_url).status_code == 404
        assert client.post(route, data=data).status_code == 404
        workflow.set_shortlisted(job, shortlisted=True)
        assert client.post(route, data=data, follow_redirects=False).status_code == 303
        assert client.post("/personal-evidence/history", data={
            "csrf_token": app.state.csrf_token, "claim_id": claim, "linked_revision": 1,
        }).status_code == 200
        export_public_corpus(db, output_dir=out)
        after = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
        assert before == after
        assert all(b"PRIVATE fabricated marker" not in value for value in after.values())
        with sqlite3.connect(db) as conn:
            posting_id, old_fields = conn.execute(
                "SELECT job_posting_id, fields_json FROM job_detail_versions WHERE id=?",
                (version,),
            ).fetchone()
        body = "<h2>Responsibilities</h2><ul><li>Maintain Rust services.</li></ul>"
        changed_raw = tmp_path / "source-changed.html"
        changed_raw.write_text(
            '<html><script type="application/ld+json">'
            + json.dumps({"@type": "JobPosting", "description": body})
            + "</script></html>"
        )
        fields = json.loads(old_fields)
        fields["description"] = _strip_html(body)
        JobHunterStore(db).record_job_detail(
            job_posting_id=posting_id, fetched_at=datetime(2026, 12, 18, tzinfo=UTC),
            requested_url="https://example.test/fictional", final_url="https://example.test/fictional",
            status_code=200, content_sha256=hashlib.sha256(changed_raw.read_bytes()).hexdigest(),
            semantic_sha256="b" * 64, evidence_path=changed_raw,
            metadata_path=tmp_path / "metadata-changed.json", parser_version="jobinja-detail-v2",
            parse_status="parsed", fields=fields,
        )
        assert client.post(route, data=data).status_code == 409
        historical = client.get(selected_url)
        assert "Source changed" in historical.text
        assert "Recorded original passage" in historical.text
        assert "Maintain Rust services" not in historical.text
        assert service.links(job)[0]["source_state"] == "different_revision"
        assert raw.is_file()
        assert len(ledger.history(claim)) == 1
        assert not app.state.operations.recent()
