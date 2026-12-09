"""Opt-in original-source brief stays read-only and never manufactures acceptance."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from jobhunter import app_entrypoint, source_brief_cli
from jobhunter.jobinja_details import _strip_html
from jobhunter.source_brief_cli import format_source_brief, source_brief
from jobhunter.source_span_identity import OriginalSourceAnchor, verify_original_source_anchor
from jobhunter.sources import DiscoveredJobLink
from jobhunter.storage import JobHunterStore
from jobhunter.translation_store import TranslationSourceVersion


def _original_job(
    tmp_path: Path, *, body: str | None = None, board: dict | None = None, language: str = "en"
) -> tuple[Path, Path]:
    db = tmp_path / "trial.sqlite3"
    body = body or (
        "<p><strong>Responsibilities</strong></p>"
        "<ul><li>Build Python services.</li><li>Maintain production APIs.</li></ul>"
        "<p><strong>Must Have</strong></p>"
        "<ul><li>Python proficiency.</li><li>Experience with Linux.</li></ul>"
        "<p><strong>Nice to Have</strong></p><ul><li>Familiarity with Docker.</li></ul>"
    )
    raw = (
        '<html><script type="application/ld+json">'
        + json.dumps({"@type": "JobPosting", "description": body})
        + "</script></html>"
    ).encode()
    path = tmp_path / "source.html"
    path.write_bytes(raw)
    store = JobHunterStore(db)
    store.initialize()
    posting = store.upsert_job(
        job=DiscoveredJobLink(
            source_job_id="demo123",
            company_slug="example",
            canonical_url="https://jobinja.ir/companies/example/jobs/demo123/test",
            observed_text="Python Engineer",
        ),
        observed_at=datetime(2026, 11, 23, tzinfo=UTC),
    )
    store.record_job_detail(
        job_posting_id=posting.job_posting_id,
        fetched_at=datetime(2026, 11, 23, tzinfo=UTC),
        requested_url="https://jobinja.ir/companies/example/jobs/demo123/test",
        final_url="https://jobinja.ir/companies/example/jobs/demo123/test",
        status_code=200,
        content_sha256=hashlib.sha256(raw).hexdigest(),
        semantic_sha256="c" * 64,
        evidence_path=path,
        metadata_path=tmp_path / "metadata.json",
        parser_version="jobinja-detail-v2",
        parse_status="parsed",
        fields={
            "title": "Python Engineer",
            "company": "Example Incorporated",
            "minimum_experience": "Less than 3 years",
            "description": _strip_html(body),
            "language": language,
            **(board or {}),
        },
    )
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return db, path


def test_source_brief_original_drilldown_and_requiredness_are_exact(tmp_path):
    db, _ = _original_job(tmp_path)
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    compact = source_brief(db, "demo123", preview_per_group=1)
    full = source_brief(db, "demo123", all_evidence=True)
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before
    assert compact["candidate_only_not_accepted_employer_facts"] is True
    assert not compact["B5_independent_acceptance"]
    assert not compact["B6_production_promotion"]
    groups = {g["category"]: g for g in compact["groups"]}
    assert groups["work_duty"]["candidate_count"] == 2
    assert groups["qualification_required"]["candidate_count"] == 2
    assert groups["qualification_preferred"]["candidate_count"] == 1
    assert groups["qualification_required"]["requires_drilldown"] == 1
    assert full["groups"][1]["requires_drilldown"] == 0
    assert sum(len(g["visible"]) for g in full["groups"]) == full["extracted_source_item_count"]
    assert compact["source_metadata_verbatim"]["minimum_experience"] == "Less than 3 years"
    assert "accepted analysis" in format_source_brief(compact).lower()


def test_wrong_original_source_html_sha_fails_closed(tmp_path):
    db, path = _original_job(tmp_path)
    path.write_bytes(path.read_bytes() + b"tampered")
    with pytest.raises(ValueError, match="integrity mismatch"):
        source_brief(db, "demo123")


def test_source_brief_cli_never_triggers_automatic_corpus_export(tmp_path, monkeypatch, capsys):
    db, _ = _original_job(tmp_path)
    monkeypatch.setattr(
        source_brief_cli.Settings,
        "load",
        lambda path: SimpleNamespace(database_path=db),
    )

    def forbid_export(*args, **kwargs):
        raise AssertionError("Read-only source brief must not export corpus")

    monkeypatch.setattr(app_entrypoint, "_synchronize_public_corpus", forbid_export)
    status = app_entrypoint.main(
        [
            "--config",
            str(tmp_path / "isolated.toml"),
            "jobs",
            "source-brief",
            "demo123",
            "--json",
            "--max-per-section",
            "1",
        ]
    )
    assert status == 0
    displayed = json.loads(capsys.readouterr().out)
    assert displayed["source_job_id"] == "demo123"
    assert displayed["candidate_only_not_accepted_employer_facts"]
    assert displayed["groups"][1]["category"] == "qualification_required"


def test_missing_source_brief_refuses_implicit_fetch(tmp_path):
    db, _ = _original_job(tmp_path)
    with pytest.raises(ValueError, match="No currently parsed source"):
        source_brief(db, "unknown")


@pytest.mark.parametrize(
    "language, headings, location, hours, invitation, benefit, introduction, qualification",
    [
        (
            "fa",
            ("شرایط همکاری و محل فعالیت:", "مزایا", "معرفی شرکت", "مهارت‌های مورد نیاز:"),
            "موقعیت مکانی شرکت: شیراز",
            "ساعات کاری: ۸ تا ۱۶",
            "اگر به ساخت ابزارهای داده علاقه‌مند هستید و از پژوهش لذت می‌برید، "
            "خوشحال می‌شویم با شما همکاری کنیم.",
            "کمک‌هزینه آموزش",
            "ما ابزارهای پژوهشی برای آزمایشگاه‌ها می‌سازیم.",
            "آشنایی با Python",
        ),
        (
            "en",
            ("Working conditions", "Benefits", "About the company", "Must Have"),
            "Location: Bristol",
            "Working hours: 10–18",
            "If you enjoy working on measurement tools, we would love to hear from you.",
            "Training allowance",
            "We build sensors for water networks.",
            "Experience with Python.",
        ),
    ],
)
def test_source_brief_separates_conditions_benefits_and_company_context(
    tmp_path, language, headings, location, hours, invitation, benefit, introduction, qualification
):
    conditions, benefits, about, required = headings
    body = (
        f"<h2>{conditions}</h2><p>{location}</p><p>{hours}</p><p>{invitation}</p>"
        f"<h2>{benefits}</h2><ul><li>{benefit}</li></ul>"
        f"<h2>{about}</h2><p>{introduction}</p>"
        f"<h2>{required}</h2><ul><li>{qualification}</li></ul>"
    )
    db, _ = _original_job(tmp_path, body=body, language=language)
    result = source_brief(db, "demo123", all_evidence=True)
    items = {
        group["category"]: {item["original_text"]: item for item in group["visible"]}
        for group in result["groups"]
    }

    assert set(items["work_arrangement"]) == {location, hours}
    for text in (location, hours):
        assert items["work_arrangement"][text]["section_anchor"]["exact_text"] == conditions
    assert set(items["benefit"]) == {benefit}
    assert set(items["context"]) == {invitation, introduction}
    assert items["context"][introduction]["section_anchor"]["exact_text"] == about
    assert set(items["qualification_required"]) == {qualification}


def test_source_brief_keeps_schedule_evidence_in_conditional_recruiting_language(tmp_path):
    schedule = "If you can work evenings, we would love to hear from you."
    db, _ = _original_job(
        tmp_path, body=f"<h2>Working conditions</h2><p>{schedule}</p>"
    )
    result = source_brief(db, "demo123", all_evidence=True)
    conditions = next(
        group for group in result["groups"] if group["category"] == "work_arrangement"
    )
    assert [item["original_text"] for item in conditions["visible"]] == [schedule]


def test_source_brief_uses_explicit_eligibility_and_stops_at_expectations(tmp_path):
    general = "آشنایی با مفاهیم ذخیره‌سازی (مانند Redis یا Memcached)"
    eligibility = "تجربه عملی کار با سامانه‌های صف"
    preference = "آشنایی با NATS"
    leadership = "تجربه هدایت تیم یا آموزش اعضای آن"
    body = (
        f"<h2>مهارت‌های تخصصی</h2><ul><li>{general}</li></ul>"
        f"<p><strong>شرایط احراز</strong></p><ul><li>{eligibility}</li></ul>"
        f"<p><strong>مزیت محسوب می‌شود</strong></p><ul><li>{preference}</li></ul>"
        "<h2>ویژگی‌های مورد انتظار</h2><ul><li>وقت‌شناسی</li>"
        f"<li>{leadership}</li></ul>"
    )
    db, _ = _original_job(tmp_path, body=body, language="fa")
    result = source_brief(db, "demo123", all_evidence=True)
    items = {
        item["original_text"]: (group["category"], item)
        for group in result["groups"]
        for item in group["visible"]
    }

    assert items[general][0] == "qualification_other"
    assert items[general][1]["option_wording"] == "illustrative_examples"
    category, item = items[eligibility]
    assert category == "qualification_required"
    assert item["section_anchor"]["exact_text"] == "شرایط احراز"
    assert items[preference][0] == "qualification_preferred"
    assert "ویژگی‌های مورد انتظار" not in items
    category, item = items[leadership]
    assert category == "qualification_other"
    assert item["section_anchor"]["exact_text"] == "ویژگی‌های مورد انتظار"
    assert item["option_wording"] == "alternatives_in_original_wording"


def test_source_brief_preserves_direct_obligation_in_a_generic_skills_section(tmp_path):
    required = "A safety certificate is required."
    optional = "Familiarity with Bash is optional."
    db, _ = _original_job(
        tmp_path,
        body=f"<h2>Technical skills</h2><ul><li>{required}</li><li>{optional}</li></ul>",
    )
    result = source_brief(db, "demo123", all_evidence=True)
    items = {
        item["original_text"]: (group["category"], item["qualifier"])
        for group in result["groups"]
        for item in group["visible"]
    }
    assert items[required][0] == "qualification_required"
    assert items[optional] == ("qualification_other", "negative_explicit")


def test_source_brief_pins_bilingual_options_to_their_own_sections(tmp_path):
    body = (
        "<p><b>| شرح مسئولیت‌ها:</b></p><p>• ساخت ابزارهای تست با Python</p>"
        "<p><b>| مهارت‌های مورد نیاز:</b></p><p>• تجربه یا آشنایی با pytest</p>"
        "<p><b>| مهارت‌هایی که مزیت محسوب میشود:</b></p><p>• آشنایی با pytest</p>"
        "<p>• آشنایی با NATS یا سایر ابزارهای صف</p>"
        "<p>• تسلط بر روش‌های تست (مانند unit یا integration testing)</p>"
    )
    db, _ = _original_job(tmp_path, body=body, board={"education": "مهم نیست"}, language="fa")
    result = source_brief(db, "demo123", all_evidence=True)
    groups = {g["category"]: g["visible"] for g in result["groups"]}
    assert len(groups["work_duty"]) == 1
    required, = groups["qualification_required"]
    assert required["original_text"] == "• تجربه یا آشنایی با pytest"
    assert required["option_wording"] == "alternatives_in_original_wording"
    assert required["section_anchor"]["exact_text"] == "| مهارت‌های مورد نیاز:"
    familiar, broker, examples = groups["qualification_preferred"]
    assert familiar["original_text"] == "• آشنایی با pytest"
    assert familiar["section_anchor"]["exact_text"] == "| مهارت‌هایی که مزیت محسوب میشود:"
    assert broker["option_wording"] == "alternatives_in_original_wording"
    assert examples["option_wording"] == "illustrative_examples"
    education = result["board_eligibility_evidence"]["education"]
    assert education["value_state"] == "explicitly_unrestricted"
    compact = source_brief(db, "demo123", preview_per_group=1)
    assert "NATS یا سایر ابزارهای صف" in format_source_brief(compact)

    # Offsets and source identities survive mixed-script UTF-8. Invalid or
    # stale evidence cannot be reused as a citation for the current posting.
    src = TranslationSourceVersion(
        "demo123", result["source_version_id"], "c" * 64, "fa", {"description": _strip_html(body)}
    )
    anchor = OriginalSourceAnchor(**required["original_anchor"])
    verify_original_source_anchor(anchor, src)
    with pytest.raises(ValueError, match="in range"):
        verify_original_source_anchor(replace(anchor, char_end=10000), src)
    with pytest.raises(ValueError, match="stale"):
        verify_original_source_anchor(anchor, replace(src, job_detail_version_id=999))
    with pytest.raises(ValueError, match="revision changed"):
        source_brief(db, "demo123", expected_source_version=999)


def test_source_brief_keeps_education_waiver_board_value_and_prose_minimum_separate(tmp_path):
    db, _ = _original_job(
        tmp_path,
        body=(
            "<h2>Must Have</h2><ul><li>At least 4 years of engineering experience.</li></ul>"
            "<h2>Education</h2><p>A degree is not required.</p>"
        ),
        board={"education": "Bachelor's degree", "minimum_experience": "1–3 years"},
    )
    result = source_brief(db, "demo123", all_evidence=True)
    assert result["education_context_state"] == "different_board_and_prose"
    waiver, = result["prose_education_waivers"]
    assert waiver["original_text"] == "A degree is not required."
    assert waiver["obligation_candidate"] == "unresolved"
    assert result["board_eligibility_evidence"]["education"]["selector"] == "/education"
    assert result["board_eligibility_evidence"]["minimum_experience"]["value"] == "1–3 years"
    displayed = format_source_brief(result)
    assert "At least 4 years" in displayed
    assert "Assigned duties are unspecified" in displayed


def test_source_brief_holds_ambiguous_context_without_losing_other_evidence(tmp_path):
    db, path = _original_job(
        tmp_path,
        body=(
            "<h2>Responsibilities</h2><ul><li>Maintain the test harness.</li></ul>"
            "<h2>Must Have</h2><ul><li>Proficiency in Python.</li></ul>"
            "<h2>Other notes</h2><ul><li>Familiarity with TOML.</li></ul>"
        ),
    )
    result = source_brief(db, "demo123", all_evidence=True)
    all_items = [item for group in result["groups"] for item in group["visible"]]
    by_text = {v["original_text"]: v for v in all_items}
    assert by_text["Maintain the test harness."]["role_candidate"] == "work_duty"
    assert by_text["Proficiency in Python."]["obligation_candidate"] == "required"
    assert by_text["Familiarity with TOML."]["obligation_candidate"] == "unresolved"
    assert by_text["Familiarity with TOML."]["section_anchor"]["exact_text"] == "Other notes"
    assert result["board_eligibility_evidence"]["education"]["value_state"] == "unspecified"
    path.unlink()
    with pytest.raises(ValueError, match="HTML is unavailable"):
        source_brief(db, "demo123")
