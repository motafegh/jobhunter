from __future__ import annotations

import gc
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from jobhunter.analysis_current import (
    ENGLISH_ANALYSIS_SCHEMA_VERSION,
    ENGLISH_PROMPT_VERSION,
    ORIGINAL_ANALYSIS_SCHEMA_VERSION,
    ORIGINAL_PROMPT_VERSION,
)
from jobhunter.analysis_persistence_v23 import persisted_analysis_v23
from jobhunter.analysis_service import _persisted_analysis, _validate_evidence
from jobhunter.analysis_service_v14 import _persisted_analysis_v14
from jobhunter.analysis_service_v17 import (
    _validate_evidence_v17,
    validate_v17_candidate_structured,
)
from jobhunter.analysis_store import AnalysisStore
from jobhunter.capability_service import CAPABILITY_PROMPT_VERSION, CAPABILITY_SCHEMA_VERSION
from jobhunter.capability_store import CapabilityIntelligenceStore
from jobhunter.cli import _show_translation, _translation_status
from jobhunter.config import Settings
from jobhunter.evidence_refs import (
    build_requirement_coverage_plan,
    build_responsibility_coverage_plan,
)
from jobhunter.evidence_refs_v21 import build_responsibility_coverage_plan_v21
from jobhunter.evidence_refs_v28 import persisted_qualification_plan_v28
from jobhunter.inference.instructor_lm_studio import JobAnalysisResponse
from jobhunter.inference.instructor_lm_studio_v20 import JobAnalysisResponseV20
from jobhunter.inference.instructor_lm_studio_v21 import JobAnalysisResponseV21
from jobhunter.inference.instructor_lm_studio_v23 import JobAnalysisResponseV23
from jobhunter.inference.instructor_lm_studio_v27 import JobAnalysisResponseV27
from jobhunter.inference.instructor_lm_studio_v30 import JobAnalysisResponseV30
from jobhunter.job_workflow import JobWorkflowStore
from jobhunter.phase1_report import build_phase1_report_service
from jobhunter.public_corpus import export_public_corpus, verify_public_corpus
from jobhunter.sources import DiscoveredJobLink
from jobhunter.storage import JobHunterStore
from jobhunter.translation.integrity import require_translation_integrity
from jobhunter.translation.projection import (
    TRANSLATION_SCHEMA_VERSION,
    build_english_projection,
    source_fields_for_projection,
)
from jobhunter.translation_service import build_translation_service
from jobhunter.translation_store import TranslationStore
from jobhunter.web.app import create_app
from jobhunter.web.launcher import build_runtime_app
from jobhunter.web.queries import WebRepository

_CURRENT_PROVIDER = "lm-studio-translation-v2"
_FA_DESCRIPTION = "دانش پایتون الزامی است"
_EN_DESCRIPTION = "Knowledge of Python is required."
_COMPARISON_DESCRIPTION = _EN_DESCRIPTION + " SQL knowledge is preferred. Build Python services."
_SPARSE_EXPORT_ONLY = {"requirements": [{"concept": "Python", "strength": "required"}]}
_ENGLISH_RESPONSE_MODELS = {
    20: JobAnalysisResponseV20,
    21: JobAnalysisResponseV21,
    23: JobAnalysisResponseV23,
    28: JobAnalysisResponseV27,
    30: JobAnalysisResponseV30,
}


def _structured_requirement(fields, *, version: int):
    requirement = {
        "concept": "دانش پایتون"
        if fields["description"] == _FA_DESCRIPTION
        else "Python knowledge",
        "depth_signal": None,
        "requirement_type": "required",
        "concept_type": "knowledge",
        "evidence": fields["description"],
        "confidence": "high",
        "rationale": "",
    }
    if version >= 21:
        requirement["item_excerpt"] = fields["description"]
    requirements = [requirement]
    responsibilities = []
    if fields["description"] == _COMPARISON_DESCRIPTION:
        requirement["evidence"] = _EN_DESCRIPTION
        if version >= 21:
            requirement["item_excerpt"] = _EN_DESCRIPTION
        preferred = dict(
            requirement,
            concept="SQL knowledge",
            requirement_type="preferred",
            evidence="SQL knowledge is preferred.",
        )
        if version >= 21:
            preferred["item_excerpt"] = preferred["evidence"]
        requirements.append(preferred)
        responsibilities.append(
            {
                "statement": "Build Python services",
                "evidence": "Build Python services.",
                "confidence": "high",
            }
        )
    return {
        "role_purpose": [],
        "responsibilities": responsibilities,
        "requirements": requirements,
        "coverage_exclusions": [],
    }


def _validated_analysis(fields, *, version: int):
    """Pure producer validation/persistence seam, not a model or a semantic review."""
    original = version == 9
    plan = (
        build_requirement_coverage_plan(fields)
        if original
        else persisted_qualification_plan_v28(fields)
    )
    duties = (
        build_responsibility_coverage_plan(fields)
        if original
        else build_responsibility_coverage_plan_v21(fields)
    )
    # These simple sentence fixtures have no planned dense or partitioned spans.
    # The comparison variant still validates exact duty and preference evidence.
    assert not plan and not duties
    model = JobAnalysisResponse if original else _ENGLISH_RESPONSE_MODELS[version]
    payload = _structured_requirement(fields, version=version)
    context = {
        "analysis_fields": fields,
        "analysis_mode": "original" if original else "english",
        "requirement_coverage_plan": plan,
        "responsibility_coverage_plan": duties,
    }
    typed = model.model_validate(payload, context=context).model_dump(mode="json")
    if original:
        durable = _persisted_analysis(typed, fields)
        _validate_evidence(durable, fields)
    else:
        validate_v17_candidate_structured(typed, fields)
        durable = (
            _persisted_analysis_v14(typed, fields)
            if version <= 21
            else persisted_analysis_v23(
                typed, fields, **({"requirement_plan": plan} if version >= 28 else {})
            )
        )
        _validate_evidence_v17(durable, fields)
    return durable


def _settings(database_path: Path) -> Settings:
    return Settings(
        data_dir=database_path.parent,
        evidence_dir=database_path.parent / "evidence",
        database_path=database_path,
        translation_enabled=True,
        translation_provider="lm-studio",
        lm_studio_base_url="http://127.0.0.1:1/v1",
        translation_lm_studio_model="translation-model",
        analysis_lm_studio_model="analysis-model",
        capability_lm_studio_model="capability-model",
    )


def _seed_source(
    database_path: Path, *, native: bool = False, comparison: bool = False
) -> tuple[int, dict[str, object]]:
    job_id = "en02" if native else "fa01"
    title = "Python Knowledge Reviewer" if native else "مهندس پایتون"
    url = f"https://jobinja.ir/companies/example-company/jobs/{job_id}"
    store = JobHunterStore(database_path)
    store.initialize()
    now = datetime(2026, 8, 16, 18, 0, tzinfo=UTC)
    posting = store.upsert_job(
        job=DiscoveredJobLink(
            source_job_id=job_id,
            company_slug="example-company",
            canonical_url=url,
            observed_text=title,
        ),
        observed_at=now,
    )
    fields: dict[str, object] = {
        "language": "en" if native else "fa",
        "parser_version": "jobinja-detail-v2",
        "title": title,
        "description": _EN_DESCRIPTION if native else _FA_DESCRIPTION,
    }
    if comparison:
        assert native
        fields.update(
            description=_COMPARISON_DESCRIPTION, location="Berlin", employment_type="Full-time"
        )
    detail = store.record_job_detail(
        job_posting_id=posting.job_posting_id,
        fetched_at=now,
        requested_url=url,
        final_url=url,
        status_code=200,
        content_sha256="content-native" if native else "content-1",
        semantic_sha256="semantic-native" if native else "semantic-1",
        evidence_path=database_path.parent / f"evidence/{job_id}.html",
        metadata_path=database_path.parent / f"evidence/{job_id}.json",
        parser_version="jobinja-detail-v2",
        parse_status="parsed",
        fields=fields,
    )
    return detail.version_id, fields


def _seed_full_chain(
    database_path: Path,
    *,
    provider_name: str = _CURRENT_PROVIDER,
    projection_schema: str = TRANSLATION_SCHEMA_VERSION,
    english_version: int = 30,
    pending: bool = False,
    sparse: bool = False,
    native: bool = False,
    comparison: bool = False,
) -> None:
    """Seed through storage APIs; only the named negative controls bypass conformance."""
    job_id = "en02" if native else "fa01"
    detail_id, source_fields = _seed_source(database_path, native=native, comparison=comparison)
    now = datetime(2026, 8, 16, 18, 5, tzinfo=UTC)

    translation_store = TranslationStore(database_path)
    source = translation_store.latest_source_version(job_id)
    assert source is not None
    projection = build_english_projection(
        source_fields,
        translations={"مهندس پایتون": "Python Engineer", _FA_DESCRIPTION: _EN_DESCRIPTION},
    )
    require_translation_integrity(source_fields, projection)
    translation_id = translation_store.record_artifact(
        source=source,
        target_language="en",
        provider_name="source-identity" if native else provider_name,
        provider_model="native-english" if native else "translation-model",
        translation_schema_version=projection_schema,
        fields=projection.fields,
        english_document=projection.document,
        segment_provenance=projection.segment_provenance,
        translated_segment_count=projection.translated_segment_count,
        native_segment_count=projection.native_segment_count,
        translation_sha256=projection.projection_sha256,
        created_at=now,
    )

    analysis_store = AnalysisStore(database_path)
    english_prompt = f"job-analysis-english-v{english_version}"
    english_analysis = (
        _SPARSE_EXPORT_ONLY
        if sparse
        else _validated_analysis(projection.fields, version=english_version)
    )
    original_analysis = _validated_analysis(source_fields_for_projection(source_fields), version=9)
    english_analysis_id = analysis_store.record_artifact(
        job_detail_version_id=detail_id,
        translation_artifact_id=translation_id,
        model="analysis-model",
        prompt_version=english_prompt,
        schema_version=ENGLISH_ANALYSIS_SCHEMA_VERSION,
        analysis=english_analysis,
        request_body={"secret_protocol": "do-not-export"},
        raw_response={"raw": "do-not-export"},
        created_at=now,
        semantic_review_status="pending",
    )
    if not pending:
        # A fabricated acceptance disposition for storage testing, not human review.
        analysis_store.review_current(
            job_id,
            model="analysis-model",
            prompt_version=english_prompt,
            schema_version=ENGLISH_ANALYSIS_SCHEMA_VERSION,
            disposition="accepted",
            reviewed_at=now,
            note="private reviewer note must not export",
            translation_artifact_id=translation_id,
            require_translation_dependency=True,
        )
    analysis_store.record_artifact(
        job_detail_version_id=detail_id,
        translation_artifact_id=None,
        model="analysis-model",
        prompt_version=ORIGINAL_PROMPT_VERSION,
        schema_version=ORIGINAL_ANALYSIS_SCHEMA_VERSION,
        analysis=original_analysis,
        request_body={"secret_protocol": "do-not-export"},
        raw_response={"raw": "do-not-export"},
        created_at=now,
        # Seed historical accepted status; current original generation is pending.
        semantic_review_status="accepted",
    )

    # Opaque downstream storage sentinel; this test does not qualify Capability generation.
    CapabilityIntelligenceStore(database_path).record_artifact(
        job_detail_version_id=detail_id,
        translation_artifact_id=translation_id,
        analysis_artifact_id=english_analysis_id,
        model="capability-model",
        prompt_version=CAPABILITY_PROMPT_VERSION,
        schema_version=CAPABILITY_SCHEMA_VERSION,
        intelligence={"capability_profiles": [{"label": "Python Engineering"}]},
        request_body={"secret_protocol": "do-not-export"},
        raw_response={"raw": "do-not-export"},
        created_at=now,
    )


def test_public_corpus_exports_current_public_chain_without_private_protocol(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "jobhunter.sqlite3"
    output_dir = tmp_path / "corpus"
    _seed_full_chain(database_path)

    summary = export_public_corpus(
        database_path,
        output_dir=output_dir,
        analysis_model="analysis-model",
        capability_model="capability-model",
    )

    assert summary.jobs == 1
    assert summary.english_projections == 1
    assert summary.english_analyses == 1
    assert summary.original_analyses == 1
    assert summary.capabilities == 1

    job_dir = output_dir / "jobs" / "fa01"
    source = json.loads((job_dir / "source.json").read_text(encoding="utf-8"))
    projection = json.loads((job_dir / "english-projection.json").read_text(encoding="utf-8"))
    p16 = json.loads((job_dir / "p16-english.json").read_text(encoding="utf-8"))
    capability = json.loads((job_dir / "capability.json").read_text(encoding="utf-8"))
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))

    assert source["current_detail"]["fields"]["title"] == "مهندس پایتون"
    assert source["current_detail"]["fields"]["description"] == _FA_DESCRIPTION
    assert p16["analysis"]["responsibilities"] == []
    assert "evidence_path" not in source["current_detail"]
    assert "metadata_path" not in source["current_detail"]
    assert projection["fields"]["title"] == "Python Engineer"
    assert p16["translation_artifact_id"] == projection["artifact_id"]
    assert capability["analysis_artifact_id"] == p16["artifact_id"]
    assert "request_body" not in p16
    assert "raw_response" not in p16
    assert "semantic_review_note" not in p16
    assert "semantic_reviewed_at" not in p16
    assert "private reviewer note" not in json.dumps(p16)
    assert "request_body" not in capability
    assert "raw_response" not in capability
    assert manifest["counts"] == {
        "jobs": 1,
        "sources": 1,
        "english_projections": 1,
        "p16_english": 1,
        "p16_original": 1,
        "capabilities": 1,
    }
    assert manifest["jobs"][0]["artifact_ids"]["capability"] == capability["artifact_id"]

    verification = verify_public_corpus(
        database_path,
        output_dir=output_dir,
        analysis_model="analysis-model",
        capability_model="capability-model",
    )
    assert verification.ok
    assert verification.errors == ()


def _revise_source(database_path: Path) -> None:
    store = JobHunterStore(database_path)
    posting = store.get_job("fa01")
    assert posting is not None
    store.record_job_detail(
        job_posting_id=posting.id,
        fetched_at=datetime(2026, 8, 16, 19, 0, tzinfo=UTC),
        requested_url=posting.canonical_url,
        final_url=posting.canonical_url,
        status_code=200,
        content_sha256="content-2",
        semantic_sha256="semantic-2",
        evidence_path=database_path.parent / "evidence/fa01-v2.html",
        metadata_path=database_path.parent / "evidence/fa01-v2.json",
        parser_version="jobinja-detail-v2",
        parse_status="parsed",
        fields={
            "language": "fa",
            "parser_version": "jobinja-detail-v2",
            "title": "مهندس ارشد پایتون",
            "description": "نسخه جدید آگهی",
        },
    )


def test_public_corpus_removes_stale_downstream_files_after_source_change(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "jobhunter.sqlite3"
    output_dir = tmp_path / "corpus"
    _seed_full_chain(database_path)
    export_public_corpus(
        database_path,
        output_dir=output_dir,
        analysis_model="analysis-model",
        capability_model="capability-model",
    )

    _revise_source(database_path)

    export_public_corpus(
        database_path,
        output_dir=output_dir,
        analysis_model="analysis-model",
        capability_model="capability-model",
    )

    job_dir = output_dir / "jobs" / "fa01"
    assert (job_dir / "source.json").exists()
    assert not (job_dir / "english-projection.json").exists()
    assert not (job_dir / "p16-english.json").exists()
    assert not (job_dir / "p16-original.json").exists()
    assert not (job_dir / "capability.json").exists()

    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["jobs"][0]["stages"] == {
        "source": True,
        "english_projection": False,
        "p16_english": False,
        "p16_original": False,
        "capability": False,
    }


def test_public_corpus_excludes_pending_analysis_and_its_capability(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "jobhunter.sqlite3"
    output_dir = tmp_path / "corpus"
    _seed_full_chain(database_path, pending=True)

    summary = export_public_corpus(
        database_path,
        output_dir=output_dir,
        analysis_model="analysis-model",
        capability_model="capability-model",
    )

    job_dir = output_dir / "jobs" / "fa01"
    assert summary.english_analyses == 0
    assert summary.capabilities == 0
    assert not (job_dir / "p16-english.json").exists()
    assert not (job_dir / "capability.json").exists()


def test_public_corpus_excludes_historical_translation_contract_and_downstream(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "jobhunter.sqlite3"
    output_dir = tmp_path / "corpus"
    # Superseded identity control, not a replay of the historical translation writer.
    _seed_full_chain(
        database_path,
        provider_name="lm-studio-translation-v1",
        projection_schema="english-projection-v1",
    )

    summary = export_public_corpus(
        database_path,
        output_dir=output_dir,
        analysis_model="analysis-model",
        capability_model="capability-model",
    )

    job_dir = output_dir / "jobs" / "fa01"
    assert summary.english_projections == 0
    assert summary.english_analyses == 0
    assert summary.capabilities == 0
    assert not (job_dir / "english-projection.json").exists()
    assert not (job_dir / "p16-english.json").exists()
    assert not (job_dir / "capability.json").exists()


def test_public_corpus_verify_detects_tampering(tmp_path: Path) -> None:
    database_path = tmp_path / "jobhunter.sqlite3"
    output_dir = tmp_path / "corpus"
    _seed_full_chain(database_path)
    export_public_corpus(
        database_path,
        output_dir=output_dir,
        analysis_model="analysis-model",
        capability_model="capability-model",
    )

    source_path = output_dir / "jobs" / "fa01" / "source.json"
    source = json.loads(source_path.read_text(encoding="utf-8"))
    source["title_observed"] = "tampered"
    source_path.write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")

    verification = verify_public_corpus(
        database_path,
        output_dir=output_dir,
        analysis_model="analysis-model",
        capability_model="capability-model",
    )
    assert not verification.ok
    assert "fa01/source.json differs from SQLite state" in verification.errors


@pytest.mark.parametrize("version", [20, 21, 23, 28, 30])
def test_export_fixture_conforms_to_configured_current_readers(tmp_path: Path, version: int):
    database = tmp_path / "jobhunter.sqlite3"
    _seed_full_chain(database, english_version=version)
    settings = _settings(database)
    translation = build_translation_service(settings).current_artifact("fa01")
    assert translation is not None
    current = AnalysisStore(database).latest_current(
        "fa01",
        model="analysis-model",
        prompt_version=ENGLISH_PROMPT_VERSION,
        schema_version=ENGLISH_ANALYSIS_SCHEMA_VERSION,
        accepted_only=True,
        translation_artifact_id=translation.id,
        require_translation_dependency=True,
    )
    assert current is not None
    assert current.prompt_version == f"job-analysis-english-v{version}"
    assert current.analysis["responsibilities"] == []
    with TestClient(create_app(settings)) as client:
        response = client.get("/jobs/fa01")
        assert response.status_code == 200
        assert _EN_DESCRIPTION in response.text
        assert "English analysis accepted" in response.text
        assert "Work described · 0" in response.text


@pytest.mark.parametrize(
    ("provider", "schema", "legacy_badge"),
    [
        ("lm-studio", TRANSLATION_SCHEMA_VERSION, "English missing"),
        ("lm-studio-translation-v1", "english-projection-v1", "English v1 needs repair"),
    ],
)
def test_export_fixture_provider_currentness_is_not_storage_presence(
    tmp_path: Path, provider: str, schema: str, legacy_badge: str
):
    database = tmp_path / "jobhunter.sqlite3"
    _seed_full_chain(database, provider_name=provider, projection_schema=schema)
    settings = _settings(database)
    assert TranslationStore(database).latest_artifact("fa01") is not None
    assert build_translation_service(settings).current_artifact("fa01") is None
    with TestClient(create_app(settings)) as client:
        response = client.get("/jobs/fa01")
        assert response.status_code == 200
        assert legacy_badge in response.text
        assert "English analysis missing" in response.text


@pytest.mark.parametrize("version", [9, 20, 21, 23, 28, 30])
def test_producer_shape_requires_responsibilities(version: int):
    fields = {
        "title": "مهندس پایتون" if version == 9 else "Python Engineer",
        "description": _FA_DESCRIPTION if version == 9 else _EN_DESCRIPTION,
    }
    model = JobAnalysisResponse if version == 9 else _ENGLISH_RESPONSE_MODELS[version]
    payload = _structured_requirement(fields, version=version)
    del payload["responsibilities"]
    with pytest.raises(ValidationError) as err:
        model.model_validate(
            payload,
            context={
                "analysis_fields": fields,
                "analysis_mode": "original" if version == 9 else "english",
            },
        )
    assert any(
        e["loc"] == ("responsibilities",) and e["type"] == "missing" for e in err.value.errors()
    )
    durable = _validated_analysis(fields, version=version)
    del durable["responsibilities"]
    with pytest.raises(ValueError, match="root arrays are malformed"):
        (_validate_evidence if version == 9 else _validate_evidence_v17)(durable, fields)


def test_sparse_export_only_negative_control_is_not_producer_conformant(tmp_path: Path):
    database = tmp_path / "jobhunter.sqlite3"
    _seed_full_chain(database, sparse=True)
    with pytest.raises(ValidationError):
        JobAnalysisResponseV30.model_validate(
            _SPARSE_EXPORT_ONLY, context={"analysis_fields": {"description": _EN_DESCRIPTION}}
        )
    # The low-level store deliberately supports fixtures; its acceptance flag
    # alone is not proof of producer conformance. Do not require a reader crash.
    artifact = AnalysisStore(database).latest_current(
        "fa01",
        prompt_version=ENGLISH_PROMPT_VERSION,
        schema_version=ENGLISH_ANALYSIS_SCHEMA_VERSION,
        accepted_only=True,
    )
    assert artifact is not None
    assert "responsibilities" not in artifact.analysis


def test_read_surface_scopes_across_model_switch_restore_and_source_revision(
    tmp_path: Path, capsys
):
    database = tmp_path / "jobhunter.sqlite3"
    output = tmp_path / "corpus"
    _seed_full_chain(database)
    _seed_full_chain(database, native=True)
    selected = _settings(database)
    switched = selected.model_copy(
        update={"translation_lm_studio_model": "other-translation-model"}
    )
    store = TranslationStore(database)
    original_projection = store.latest_artifact("fa01")
    assert original_projection is not None

    def files():
        return {
            p.relative_to(output).as_posix(): p.read_bytes()
            for p in output.rglob("*")
            if p.is_file()
        }

    def project():
        return export_public_corpus(
            database,
            output_dir=output,
            analysis_model="analysis-model",
            capability_model="capability-model",
        )

    project()
    initial_bytes = files()
    baseline = build_phase1_report_service(selected).build()
    baseline_rows = {row.source_job_id: row for row in baseline.rows}
    assert set(baseline.current_chains) == {"fa01", "en02"}
    for settings, ready in ((selected, True), (switched, False), (selected, True)):
        repo = WebRepository(database, analysis_model="analysis-model")
        stats = repo.dashboard_stats()
        assert (stats.translated_jobs, stats.analyzed_jobs) == (2, 2)
        assert {r.source_job_id for r in repo.list_jobs(translation="available")} == {
            "fa01",
            "en02",
        }
        assert {r.source_job_id for r in repo.list_jobs(analysis="available")} == {
            "fa01",
            "en02",
        }
        assert not repo.list_jobs(translation="missing")
        assert not repo.list_jobs(analysis="missing")
        report = build_phase1_report_service(settings).build()
        rows = {row.source_job_id: row for row in report.rows}
        assert rows["en02"] == baseline_rows["en02"]
        assert report.translation_missing == (() if ready else ("fa01",))
        if ready:
            assert rows["fa01"] == baseline_rows["fa01"]
        else:
            assert rows["fa01"].translation_artifact_id is None
            assert rows["fa01"].analysis_artifact_id is None
            assert rows["fa01"].capability_artifact_id is None
        assert _translation_status(settings) == 0
        status = capsys.readouterr().out
        assert "Sampled source versions with a stored English artifact: 2" in status
        assert "not configured processing readiness" in status
        assert _show_translation(settings, "fa01") == 0
        assert "Stored latest-source projection" in capsys.readouterr().out
        with TestClient(create_app(settings)) as client:
            dashboard = client.get("/")
            assert dashboard.status_code == 200
            assert "Stored English v2" in dashboard.text
            assert "Stored accepted English" in dashboard.text
            assert "not a dependency-validated ladder" in dashboard.text
            catalog = client.get("/jobs?analysis=available")
            assert catalog.status_code == 200
            assert "Stored accepted English present" in catalog.text
            assert 'value="fa01"' in catalog.text and 'value="en02"' in catalog.text
            target = client.get("/jobs/fa01")
            control = client.get("/jobs/en02")
            assert target.status_code == control.status_code == 200
            assert ("English analysis accepted" in target.text) == ready
            assert "Original analysis ready" in target.text
            assert "English analysis accepted" in control.text
            assert ("A stored v2 projection exists" in target.text) == (not ready)
            assert client.get("/report").status_code == 200
        assert store.latest_artifact("fa01") == original_projection
        assert verify_public_corpus(
            database,
            output_dir=output,
            analysis_model="analysis-model",
            capability_model="capability-model",
        ).ok
        project()
        assert files() == initial_bytes

    _revise_source(database)
    report = build_phase1_report_service(selected).build()
    assert report.translation_missing == ("fa01",)
    assert report.current_chains == ("en02",)
    assert store.latest_artifact("fa01") is None
    assert store.artifact_by_id(original_projection.id) == original_projection
    repo = WebRepository(database, analysis_model="analysis-model")
    assert [r.source_job_id for r in repo.list_jobs(translation="missing")] == ["fa01"]
    assert [r.source_job_id for r in repo.list_jobs(analysis="missing")] == ["fa01"]
    assert not verify_public_corpus(
        database,
        output_dir=output,
        analysis_model="analysis-model",
        capability_model="capability-model",
    ).ok
    assert files() == initial_bytes
    project()
    assert {k for k in files() if k.startswith("jobs/fa01/")} == {"jobs/fa01/source.json"}
    assert all(files()[k] == v for k, v in initial_bytes.items() if k.startswith("jobs/en02/"))
    assert verify_public_corpus(
        database,
        output_dir=output,
        analysis_model="analysis-model",
        capability_model="capability-model",
    ).ok
    with TestClient(create_app(selected)) as client:
        detail = client.get("/jobs/fa01")
        assert detail.status_code == 200
        assert "نسخه جدید آگهی" in detail.text
        assert "A stored v2 projection exists" not in detail.text
        assert "English analysis missing for configured dependency" in detail.text
        assert "Original analysis missing" in detail.text


def test_translation_status_counts_same_bounded_source_sample(tmp_path: Path, monkeypatch, capsys):
    database = tmp_path / "jobhunter.sqlite3"
    _seed_source(database)
    _seed_full_chain(database, native=True)

    # Model the existing independent query caps with a one-row cap using real storage
    # queries: the first parsed source has no projection; the second has one.
    latest_sources = TranslationStore.latest_source_versions
    latest_artifacts = TranslationStore.list_latest_artifacts

    def sources(store, *, limit):
        assert limit == 5000
        return latest_sources(store, limit=1)

    def artifacts(store, *, target_language, limit):
        assert limit == 5000
        return latest_artifacts(store, target_language=target_language, limit=1)

    monkeypatch.setattr(TranslationStore, "latest_source_versions", sources)
    monkeypatch.setattr(TranslationStore, "list_latest_artifacts", artifacts)
    assert _translation_status(_settings(database)) == 0
    status = capsys.readouterr().out
    assert "Latest parsed source versions (up to 5000): 1" in status
    assert "Sampled source versions with a stored English artifact: 0" in status
    assert "Sampled source versions without a stored English artifact: 1" in status


def test_local_shortlist_uses_existing_triage_and_survives_revision(tmp_path: Path):
    database = tmp_path / "a" / "state.sqlite3"
    decoy = tmp_path / "b" / "state.sqlite3"
    _seed_full_chain(database)
    _seed_full_chain(database, native=True)
    _seed_full_chain(decoy)
    settings = _settings(database)
    workflow = JobWorkflowStore(database)
    workflow.set_state(("fa01",), triage_state="interested", note="private shortlist note")
    output = database.parent / "explicit-export"
    decoy_output = decoy.parent / "explicit-export"

    def project(db, dest):
        return export_public_corpus(
            db,
            output_dir=dest,
            analysis_model="analysis-model",
            capability_model="capability-model",
        )

    def files(parent):
        return {p.relative_to(parent): p.read_bytes() for p in parent.rglob("*") if p.is_file()}

    project(database, output)
    project(decoy, decoy_output)
    baseline = files(output)
    # Close unreachable fixture/export SQLite connections before byte sealing.
    gc.collect()
    decoy_baseline = files(decoy.parent)
    initial_report = build_phase1_report_service(settings).build()
    app = create_app(settings)

    def mark(client, app, job, action, view="detail", token=None):
        return client.post(
            f"/jobs/{job}/shortlist",
            data={
                "csrf_token": app.state.csrf_token if token is None else token,
                "shortlist_action": action,
                "return_view": view,
            },
            follow_redirects=False,
        )

    with TestClient(app) as client:
        empty = client.get("/jobs?triage=review_later")
        assert "No saved jobs match these filters" in empty.text
        assert 'aria-current="page">Shortlist' in empty.text
        catalog = client.get("/jobs")
        assert 'action="/jobs/fa01/shortlist"' in catalog.text
        assert 'form="jobs-bulk" name="source_job_ids"' in catalog.text
        assert mark(client, app, "fa01", "save", token="bad").status_code == 403
        assert mark(client, app, "unknown", "save").status_code == 404
        assert mark(client, app, "fa01", "send").status_code == 422
        assert mark(client, app, "fa01", "save", "//example.invalid").status_code == 422
        assert workflow.get_state("fa01").triage_state == "interested"
        saved = mark(client, app, "fa01", "save", "catalog")
        assert saved.status_code == 303 and saved.headers["location"] == "/jobs"
        marked = workflow.get_state("fa01")
        assert marked.triage_state == "review_later"
        assert marked.note == "private shortlist note"
        assert mark(client, app, "fa01", "save").status_code == 303
        assert workflow.get_state("fa01") == marked
        shortlist = client.get("/jobs?triage=review_later")
        assert 'value="fa01"' in shortlist.text and 'value="en02"' not in shortlist.text
        assert "Remove from shortlist" in client.get("/jobs/fa01").text
        assert app.state.operations.recent() == ()
    after_mark = build_phase1_report_service(settings).build()
    assert (
        tuple(
            replace(row, triage_state=old.triage_state)
            for row, old in zip(after_mark.rows, initial_report.rows, strict=True)
        )
        == initial_report.rows
    )
    assert verify_public_corpus(
        database,
        output_dir=output,
        analysis_model="analysis-model",
        capability_model="capability-model",
    ).ok
    project(database, output)
    assert files(output) == baseline
    assert all(b"private shortlist note" not in data for data in baseline.values())

    # Restart creates a new local app and token, but the posting-level mark is durable.
    restarted = create_app(settings)
    with TestClient(restarted) as client:
        assert 'value="fa01"' in client.get("/jobs?triage=review_later").text
        _revise_source(database)
        assert workflow.get_state("fa01") == marked
        detail = client.get("/jobs/fa01")
        assert "نسخه جدید آگهی" in detail.text and "Remove from shortlist" in detail.text
        assert "English analysis missing for configured dependency" in detail.text
        removed = mark(client, restarted, "fa01", "remove", "shortlist")
        assert removed.status_code == 303
        assert removed.headers["location"] == "/jobs?triage=review_later"
        reset = workflow.get_state("fa01")
        assert reset.triage_state == "unreviewed" and reset.note == marked.note
        assert mark(client, restarted, "fa01", "remove").status_code == 303
        assert workflow.get_state("fa01") == reset
        workflow.set_state(("fa01",), triage_state="interested")
        interested = workflow.get_state("fa01")
        assert mark(client, restarted, "fa01", "remove").status_code == 303
        assert workflow.get_state("fa01") == interested
        assert "No saved jobs match these filters" in client.get("/jobs?triage=review_later").text
        assert restarted.state.operations.recent() == ()
    project(database, output)
    assert set(p.name for p in (output / "jobs/fa01").iterdir()) == {"source.json"}
    assert all(
        files(output)[p] == v for p, v in baseline.items() if str(p).startswith("jobs/en02/")
    )
    gc.collect()
    assert files(decoy.parent) == decoy_baseline


def _seed_shortlist_comparison(database: Path) -> None:
    _seed_full_chain(database)
    _seed_full_chain(database, native=True, comparison=True)
    JobHunterStore(database).upsert_job(
        job=DiscoveredJobLink(
            source_job_id="new03",
            company_slug="example-company",
            canonical_url="https://jobinja.ir/companies/example-company/jobs/new03",
            observed_text="Discovery only",
        ),
        observed_at=datetime(2026, 8, 16, 18, 10, tzinfo=UTC),
    )
    JobWorkflowStore(database).set_state(
        ("fa01", "en02", "new03"),
        triage_state="review_later",
        note="private comparison note",
    )


def test_shortlist_comparison_is_transient_and_preserves_evidence(tmp_path: Path) -> None:
    import sqlite3
    from contextlib import closing

    db = tmp_path / "a" / "state.sqlite3"
    decoy = tmp_path / "b" / "state.sqlite3"
    _seed_shortlist_comparison(db)
    _seed_full_chain(decoy)
    settings = _settings(db)

    def project(path):
        dest = path.parent / "explicit-export"
        export_public_corpus(
            path,
            output_dir=dest,
            analysis_model="analysis-model",
            capability_model="capability-model",
        )
        return dest

    def files(parent):
        return {p.relative_to(parent): p.read_bytes() for p in parent.rglob("*") if p.is_file()}

    def rows():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            return {
                name: conn.execute(f'SELECT * FROM "{name}" ORDER BY id').fetchall()
                for name in (
                    "job_postings",
                    "job_detail_versions",
                    "job_translation_artifacts",
                    "job_analysis_artifacts",
                    "job_capability_intelligence_artifacts",
                )
            } | {
                "workflow": conn.execute(
                    "SELECT * FROM job_user_workflow ORDER BY job_posting_id"
                ).fetchall()
            }

    output = project(db)
    project(decoy)
    gc.collect()
    public = files(output)
    decoy_before = files(decoy.parent)
    app = build_runtime_app(settings)
    params = [("from_shortlist", "1"), ("job", "en02"), ("job", "fa01")]
    with TestClient(app) as client:
        shortlist = client.get("/jobs?triage=review_later")
        assert 'id="shortlist-compare" method="get" action="/compare"' in shortlist.text
        assert 'form="shortlist-compare" name="job" value="fa01"' in shortlist.text
        assert 'form="jobs-bulk" name="source_job_ids"' in shortlist.text
        assert "Clear selection" in shortlist.text
        before = rows()
        result = client.get("/compare", params=params)
        assert result.status_code == 200
        assert result.text.count('class="panel comparison-job"') == 2
        assert result.text.index(">Python Knowledge Reviewer</h2>") < result.text.index(
            ">Python Engineer</h2>"
        )
        for phrase in (
            "Original source · stored facts",
            "Accepted English analysis · separate interpretation",
            "Required criteria",
            "Preferred criteria",
            "Build Python services",
            "SQL knowledge is preferred.",
            "Berlin",
            "Full-time",
            "Not recorded",
            _FA_DESCRIPTION,
            "Back to shortlist · clear selection",
        ):
            assert phrase in result.text
        three = client.get("/compare", params=params + [("job", "new03")])
        assert three.status_code == 200
        assert three.text.count('class="panel comparison-job"') == 3
        assert "No current parsed source is available" in three.text
        for jobs, code in [
            ((), 422),
            (("fa01",), 422),
            (("fa01", "fa01"), 422),
            (("fa01", "en02", "new03", "extra"), 422),
            (("fa01", "absent"), 404),
        ]:
            invalid = client.get(
                "/compare", params=[("from_shortlist", "1")] + [("job", j) for j in jobs]
            )
            assert invalid.status_code == code
            assert 'role="alert"' in invalid.text
            assert "Choose again / clear selection" in invalid.text
            assert 'class="panel comparison-job"' not in invalid.text
        assert rows() == before
        # Reopening an old URL must not silently compare an unmarked local job.
        workflow = JobWorkflowStore(db)
        workflow.set_state(("new03",), triage_state="unreviewed")
        unmarked = rows()
        rejected = client.get("/compare", params=params + [("job", "new03")])
        assert rejected.status_code == 422
        assert "no longer in the local shortlist" in rejected.text
        assert rows() == unmarked
        workflow.set_state(("new03",), triage_state="review_later")
        before = rows()  # intentional fixture writes above are not comparison actions
        assert app.state.operations.recent() == ()
        assert files(output) == public
        _revise_source(db)
        revised_rows = rows()
        assert revised_rows["workflow"] == before["workflow"]
        revised = client.get("/compare", params=params)
        assert revised.status_code == 200
        assert "نسخه جدید آگهی" in revised.text
        assert "Claims from older versions are not admitted as current" in revised.text
        assert revised.text.count('class="comparison-fact"') == 3
        assert "No configured-current English projection is available" in revised.text
        assert rows() == revised_rows
        # The comparison must not automatically refresh the explicit export.
        assert files(output) == public
        assert app.state.operations.recent() == ()
    gc.collect()
    assert files(decoy.parent) == decoy_before
    assert all(b"private comparison note" not in v for v in public.values())


def test_offline_shortlist_comparison_does_not_discover_model(tmp_path: Path):
    db = tmp_path / "state.sqlite3"
    _seed_shortlist_comparison(db)
    settings = _settings(db).model_copy(update={"translation_lm_studio_model": None})
    assert settings.effective_translation_lm_studio_model() is None
    with TestClient(build_runtime_app(settings)) as client:
        response = client.get("/compare?from_shortlist=1&job=fa01&job=en02")
    assert response.status_code == 200
    assert response.text.count('class="comparison-fact"') == 3
    assert "No configured-current English projection is available" in response.text
    assert "Build Python services" in response.text
    assert _FA_DESCRIPTION in response.text


def test_private_review_checklist_lifecycle_and_isolation(tmp_path: Path):
    import sqlite3
    from contextlib import closing

    db = tmp_path / "a" / "state.sqlite3"
    decoy = tmp_path / "b" / "state.sqlite3"
    _seed_shortlist_comparison(db)
    _seed_full_chain(decoy)
    settings = _settings(db)
    workflow = JobWorkflowStore(db)
    other = JobWorkflowStore(decoy)
    other.add_review_task("fa01", "Separate runtime reminder")
    priority = workflow.prioritized_missing_job_ids(limit=5)

    def project(path):
        dest = path.parent / "explicit-export"
        export_public_corpus(
            path,
            output_dir=dest,
            analysis_model="analysis-model",
            capability_model="capability-model",
        )
        return dest

    def files(parent):
        return {p.relative_to(parent): p.read_bytes() for p in parent.rglob("*") if p.is_file()}

    def evidence():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()
            return {
                name: conn.execute(f'SELECT * FROM "{name}" ORDER BY id').fetchall()
                for name in (
                    "job_postings",
                    "job_detail_versions",
                    "job_translation_artifacts",
                    "job_analysis_artifacts",
                    "job_capability_intelligence_artifacts",
                )
            } | {
                "workflow": conn.execute(
                    "SELECT * FROM job_user_workflow ORDER BY job_posting_id"
                ).fetchall()
            }

    output = project(db)
    project(decoy)
    gc.collect()
    public = files(output)
    decoy_before = files(decoy.parent)
    app = build_runtime_app(settings)

    def post(client, application, job, *, task=None, token=None, **data):
        path = f"/jobs/{job}/review-tasks"
        if task is not None:
            path += f"/{task}"
        return client.post(
            path,
            data={"csrf_token": application.state.csrf_token if token is None else token, **data},
            follow_redirects=False,
        )

    with TestClient(app) as client:
        page = client.get("/jobs/fa01")
        assert "No review tasks yet" in page.text
        assert 'for="new-review-task"' in page.text and 'dir="auto"' in page.text
        before = evidence()
        assert post(client, app, "fa01", task_text=" ", token="invalid").status_code == 403
        assert post(client, app, "fa01", task_text=" ").status_code == 422
        assert post(client, app, "fa01", task_text="x" * 501).status_code == 422
        assert post(client, app, "absent", task_text="Missing posting").status_code == 404
        added = post(client, app, "fa01", task_text="بررسی نیازمندی <script>alert(1)</script>")
        assert added.status_code == 303
        assert added.headers["location"] == "/jobs/fa01#review-checklist"
        (task,) = workflow.list_review_tasks("fa01")
        assert task.created_source_version_id == 1 and not task.done
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in client.get("/jobs/fa01").text
        assert "<script>alert(1)</script>" not in client.get("/jobs/fa01").text
        assert (
            post(client, app, "en02", task=task.id, revision=1, task_action="done").status_code
            == 404
        )
        assert post(client, app, "en02", task_text="Private SQL question").status_code == 303
        assert "Private SQL question" not in client.get("/jobs/fa01").text
        assert "بررسی نیازمندی" not in client.get("/jobs/en02").text
        assert (
            post(
                client,
                app,
                "fa01",
                task=task.id,
                revision=1,
                task_action="edit",
                task_text="بررسی نسخه جدید",
            ).status_code
            == 303
        )
        assert (
            post(client, app, "fa01", task=task.id, revision=1, task_action="done").status_code
            == 409
        )
        (edited,) = workflow.list_review_tasks("fa01")
        assert edited.revision == 2 and edited.text == "بررسی نسخه جدید"
        assert (
            post(client, app, "fa01", task=task.id, revision=2, task_action="done").status_code
            == 303
        )
        (done,) = workflow.list_review_tasks("fa01")
        assert done.done and done.revision == 3
        assert (
            post(client, app, "fa01", task=task.id, revision=3, task_action="done").status_code
            == 303
        )
        assert workflow.list_review_tasks("fa01") == (done,)
        assert "Reopen task 1" in client.get("/jobs/fa01").text
        assert (
            post(client, app, "fa01", task=task.id, revision=3, task_action="remove").status_code
            == 422
        )
        assert workflow.list_review_tasks("fa01") == (done,)
        assert evidence() == before and app.state.operations.recent() == ()
        assert workflow.prioritized_missing_job_ids(limit=5) == priority
        assert verify_public_corpus(
            db,
            output_dir=output,
            analysis_model="analysis-model",
            capability_model="capability-model",
        ).ok
        assert files(output) == public

    restarted = build_runtime_app(settings)
    with TestClient(restarted) as client:
        assert "Reopen task 1" in client.get("/jobs/fa01").text
        assert workflow.list_review_tasks("fa01") == (done,)
        _revise_source(db)
        revised = evidence()
        page = client.get("/jobs/fa01")
        assert "Source changed since this task was created" in page.text
        assert "نسخه جدید آگهی" in page.text
        assert "English analysis missing for configured dependency" in page.text
        (contextual,) = workflow.list_review_tasks("fa01")
        assert contextual.source_changed and contextual.done
        assert contextual.created_source_version_id == task.created_source_version_id
        assert contextual.current_source_version_id != task.created_source_version_id
        assert (
            post(
                client, restarted, "fa01", task=task.id, revision=3, task_action="reopen"
            ).status_code
            == 303
        )
        (reopened,) = workflow.list_review_tasks("fa01")
        assert not reopened.done and reopened.source_changed
        assert (
            post(
                client,
                restarted,
                "fa01",
                task=task.id,
                revision=4,
                task_action="remove",
                confirm_remove="true",
            ).status_code
            == 303
        )
        assert "No review tasks yet" in client.get("/jobs/fa01").text
        assert len(workflow.list_review_tasks("en02")) == 1
        assert evidence() == revised and restarted.state.operations.recent() == ()
        assert files(output) == public
    gc.collect()
    assert files(decoy.parent) == decoy_before
    assert all(b"Private SQL question" not in data for data in public.values())


def _seed_preparation_overview(database: Path) -> None:
    _seed_shortlist_comparison(database)
    JobHunterStore(database).upsert_job(
        job=DiscoveredJobLink(
            source_job_id="other04",
            company_slug="example-company",
            canonical_url="https://jobinja.ir/companies/example-company/jobs/other04",
            observed_text="Unlisted discovery",
        ),
        observed_at=datetime(2026, 8, 16, 18, 15, tzinfo=UTC),
    )
    workflow = JobWorkflowStore(database)
    workflow.add_review_task("fa01", "بررسی نیازمندی خصوصی")
    done = workflow.add_review_task("fa01", "Private Persian posting reminder")
    workflow.update_review_task("fa01", done, 1, action="done")
    done = workflow.add_review_task("en02", "Private English question")
    workflow.update_review_task("en02", done, 1, action="done")
    workflow.add_review_task("other04", "Private unlisted reminder")


def test_private_preparation_overview_filters_and_preservation(tmp_path: Path, monkeypatch):
    import sqlite3
    from contextlib import closing

    db = tmp_path / "a" / "state.sqlite3"
    decoy = tmp_path / "b" / "state.sqlite3"
    _seed_preparation_overview(db)
    _seed_full_chain(decoy)
    JobWorkflowStore(decoy).add_review_task("fa01", "Separate runtime reminder")
    workflow = JobWorkflowStore(db)
    settings = _settings(db)

    def project(path):
        dest = path.parent / "explicit-export"
        export_public_corpus(
            path,
            output_dir=dest,
            analysis_model="analysis-model",
            capability_model="capability-model",
        )
        return dest

    def files(parent):
        return {p.relative_to(parent): p.read_bytes() for p in parent.rglob("*") if p.is_file()}

    def rows():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()
            return {
                name: conn.execute(f'SELECT * FROM "{name}" ORDER BY id').fetchall()
                for name in (
                    "job_postings",
                    "job_detail_versions",
                    "job_translation_artifacts",
                    "job_analysis_artifacts",
                    "job_capability_intelligence_artifacts",
                    "job_user_review_tasks",
                )
            } | {
                "workflow": conn.execute(
                    "SELECT * FROM job_user_workflow ORDER BY job_posting_id"
                ).fetchall()
            }

    output = project(db)
    project(decoy)
    gc.collect()
    public = files(output)
    decoy_before = files(decoy.parent)
    priority = workflow.prioritized_missing_job_ids(limit=5)
    app = build_runtime_app(settings)

    # Exercise multiple actual bounded aggregate calls without creating 501 fixtures.
    import jobhunter.web.queries as queries

    monkeypatch.setattr(queries, "REVIEW_TASK_SUMMARY_BATCH_SIZE", 2)
    original = JobWorkflowStore.review_task_summaries
    batches = []

    def counted(self, ids, **kwargs):
        batches.append(ids)
        return original(self, ids, **kwargs)

    monkeypatch.setattr(JobWorkflowStore, "review_task_summaries", counted)

    def visible(response):
        import re

        assert response.status_code == 200
        return re.findall(r'form="shortlist-compare" name="job" value="([^"]+)"', response.text)

    with TestClient(app) as client:
        before = rows()
        all_jobs = client.get("/jobs?triage=review_later")
        assert visible(all_jobs) == ["new03", "en02", "fa01"]
        assert batches == [("new03", "en02"), ("fa01",)]
        assert "1 open · 1 done" in all_jobs.text
        assert "0 open · 1 done" in all_jobs.text
        assert "0 open · 0 done" in all_jobs.text
        assert "No stored source context" in all_jobs.text
        assert "No tasks recorded" in all_jobs.text
        assert 'href="/jobs/fa01#review-checklist"' in all_jobs.text
        assert 'href="/jobs?triage=review_later">Reset filters' in all_jobs.text
        assert "Private English question" not in all_jobs.text
        assert "بررسی نیازمندی خصوصی" not in all_jobs.text
        assert "other04" not in all_jobs.text
        assert visible(client.get("/jobs?triage=review_later&preparation=open")) == ["fa01"]
        assert visible(client.get("/jobs?triage=review_later&preparation=changed")) == []
        assert (
            "No matching preparation tasks"
            in client.get("/jobs?triage=review_later&preparation=changed").text
        )
        assert visible(
            client.get("/jobs?triage=review_later&preparation=open&q=fa01&analysis=available")
        ) == ["fa01"]
        assert (
            visible(client.get("/jobs?triage=review_later&preparation=open&detail=missing")) == []
        )
        assert client.get("/jobs?triage=review_later&preparation=invalid").status_code == 422
        batches.clear()
        catalog = client.get("/jobs?preparation=open")
        assert catalog.status_code == 200 and "other04" in catalog.text
        assert 'class="preparation-cell"' not in catalog.text and not batches
        limited = app.state.web_repository.list_jobs(
            triage="review_later", preparation="open", limit=1
        )
        assert [row.source_job_id for row in limited] == ["fa01"]
        assert batches == [("new03", "en02"), ("fa01",)]
        assert rows() == before and app.state.operations.recent() == ()
        assert workflow.prioritized_missing_job_ids(limit=5) == priority
        assert verify_public_corpus(
            db,
            output_dir=output,
            analysis_model="analysis-model",
            capability_model="capability-model",
        ).ok
        assert files(output) == public
        _revise_source(db)
        revised_rows = rows()

    restarted = build_runtime_app(settings)
    with TestClient(restarted) as client:
        changed = client.get("/jobs?triage=review_later&preparation=changed")
        assert visible(changed) == ["fa01"]
        assert "1 open · 1 done" in changed.text
        assert "2 task(s) with changed source context" in changed.text
        assert visible(
            client.get("/jobs?triage=review_later&preparation=open_changed&analysis=missing")
        ) == ["fa01"]
        assert (
            visible(client.get("/jobs?triage=review_later&preparation=changed&analysis=available"))
            == []
        )
        detail = client.get("/jobs/fa01")
        assert "Source changed since this task was created" in detail.text
        assert "English analysis missing for configured dependency" in detail.text
        assert "نسخه جدید آگهی" in detail.text
        reset = client.get("/jobs?triage=review_later")
        assert visible(reset) == ["new03", "en02", "fa01"]
        compare = client.get("/compare?from_shortlist=1&job=en02&job=fa01")
        assert compare.status_code == 200
        assert compare.text.count('class="comparison-fact"') == 3
        assert "Claims from older versions are not admitted as current" in compare.text
        assert rows() == revised_rows and restarted.state.operations.recent() == ()
        assert files(output) == public
    assert revised_rows["workflow"] == before["workflow"]
    assert revised_rows["job_user_review_tasks"] == before["job_user_review_tasks"]
    assert workflow.prioritized_missing_job_ids(limit=5) == priority
    gc.collect()
    assert files(decoy.parent) == decoy_before
    assert all(b"Private English question" not in data for data in public.values())


def test_daily_review_links_counts_and_private_preservation(tmp_path: Path, monkeypatch):
    import re
    import sqlite3
    from contextlib import closing
    from html import unescape

    db = tmp_path / "a" / "state.sqlite3"
    decoy = tmp_path / "b" / "state.sqlite3"
    _seed_preparation_overview(db)
    _seed_full_chain(decoy)
    JobWorkflowStore(decoy).add_review_task("fa01", "Separate runtime reminder")
    settings = _settings(db)
    workflow = JobWorkflowStore(db)

    def project(path):
        dest = path.parent / "explicit-export"
        export_public_corpus(
            path,
            output_dir=dest,
            analysis_model="analysis-model",
            capability_model="capability-model",
        )
        return dest

    def files(parent):
        return {p.relative_to(parent): p.read_bytes() for p in parent.rglob("*") if p.is_file()}

    def rows():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()
            return {
                name: conn.execute(f'SELECT * FROM "{name}" ORDER BY id').fetchall()
                for name in (
                    "job_postings",
                    "job_detail_versions",
                    "job_translation_artifacts",
                    "job_analysis_artifacts",
                    "job_capability_intelligence_artifacts",
                    "job_user_review_tasks",
                    "job_discoveries",
                )
            } | {
                "workflow": conn.execute(
                    "SELECT * FROM job_user_workflow ORDER BY job_posting_id"
                ).fetchall()
            }

    output = project(db)
    project(decoy)
    gc.collect()
    public = files(output)
    decoy_before = files(decoy.parent)
    priority = workflow.prioritized_missing_job_ids(limit=5)
    app = build_runtime_app(settings)
    original = JobWorkflowStore.review_task_summaries
    batches = []

    def counted(self, ids, **kwargs):
        batches.append(ids)
        return original(self, ids, **kwargs)

    monkeypatch.setattr(JobWorkflowStore, "review_task_summaries", counted)

    def landing(client):
        response = client.get("/")
        assert response.status_code == 200
        panel = response.text.split('<section class="panel daily-review"', 1)[1].split(
            "</section>", 1
        )[0]
        cards = re.findall(r'<article class="daily-review-item">(.*?)</article>', panel, re.S)
        assert len(cards) == 4
        counts = [int(re.search(r'class="daily-review-count">(\d+)', c).group(1)) for c in cards]
        links = [unescape(re.search(r'href="([^"]+)"', c).group(1)) for c in cards]
        assert "Private English question" not in panel and "بررسی نیازمندی خصوصی" not in panel
        assert (
            "Categories can overlap" in panel
            and "Configured dependencies are not assessed" in panel
        )
        return counts, links, panel

    def visible(client, path):
        response = client.get(path)
        assert response.status_code == 200
        return re.findall(r'form="shortlist-compare" name="job" value="([^"]+)"', response.text)

    with TestClient(app) as client:
        before = rows()
        counts, links, panel = landing(client)
        assert counts == [3, 1, 0, 1]
        assert batches == [("new03", "en02", "fa01")]
        assert [visible(client, path) for path in links] == [
            ["new03", "en02", "fa01"],
            ["fa01"],
            [],
            ["new03"],
        ]
        assert "No known changed reminder context" in panel
        assert "No stored source context" in client.get(links[3]).text
        assert client.get("/jobs?triage=review_later&evidence=invalid").status_code == 422
        assert visible(client, links[3] + "&preparation=open") == []
        assert client.get("/jobs?evidence=missing").status_code == 200
        assert "other04" in client.get("/jobs?evidence=missing").text
        assert rows() == before and app.state.operations.recent() == ()
        assert files(output) == public
        assert verify_public_corpus(
            db,
            output_dir=output,
            analysis_model="analysis-model",
            capability_model="capability-model",
        ).ok
        _revise_source(db)
        revised_rows = rows()

    restarted = build_runtime_app(settings)
    with TestClient(restarted) as client:
        counts, links, panel = landing(client)
        assert counts == [3, 1, 1, 2]
        assert [visible(client, path) for path in links] == [
            ["new03", "en02", "fa01"],
            ["fa01"],
            ["fa01"],
            ["new03", "fa01"],
        ]
        combined = links[3] + "&preparation=open_changed"
        assert visible(client, combined) == ["fa01"]
        assert visible(client, links[3] + "&q=en02") == []
        assert [
            r.source_job_id
            for r in restarted.state.web_repository.list_jobs(
                triage="review_later", evidence="missing", preparation="open", limit=1
            )
        ] == ["fa01"]
        assert 'href="/jobs/fa01#review-checklist"' in client.get(links[2]).text
        detail = client.get("/jobs/fa01")
        assert "Source changed since this task was created" in detail.text
        assert "English analysis missing for configured dependency" in detail.text
        compare = client.get("/compare?from_shortlist=1&job=en02&job=fa01")
        assert compare.status_code == 200 and compare.text.count('class="comparison-fact"') == 3
        assert rows() == revised_rows and restarted.state.operations.recent() == ()
        assert files(output) == public

    # Stored inventory gaps are not a configured-admission count.
    changed_settings = settings.model_copy(update={"translation_lm_studio_model": "other-model"})
    with TestClient(build_runtime_app(changed_settings)) as client:
        assert landing(client)[0] == [3, 1, 1, 2]
        assert "Configured dependencies are not assessed" in landing(client)[2]

    # Empty and unknown summaries are not interpreted as readiness.
    with TestClient(build_runtime_app(_settings(tmp_path / "empty/state.sqlite3"))) as client:
        counts, _, panel = landing(client)
        assert counts == [0, 0, 0, 0] and "No postings on the active shortlist" in panel

    def incomplete(self, ids, **kwargs):
        result = original(self, ids, **kwargs)
        result.pop("fa01", None)
        return result

    monkeypatch.setattr(JobWorkflowStore, "review_task_summaries", incomplete)
    with TestClient(build_runtime_app(settings)) as client:
        counts, _, panel = landing(client)
        assert counts == [3, 0, 0, 2]
        assert "Task summaries unavailable for 1 saved posting(s)" in panel
    assert revised_rows["workflow"] == before["workflow"]
    assert revised_rows["job_user_review_tasks"] == before["job_user_review_tasks"]
    assert rows() == revised_rows
    assert workflow.prioritized_missing_job_ids(limit=5) == priority
    gc.collect()
    assert files(decoy.parent) == decoy_before
    assert files(output) == public


def test_private_personal_evidence_browser_and_market_isolation(tmp_path: Path):
    import sqlite3
    from contextlib import closing

    from jobhunter.personal_evidence import PersonalEvidenceStore

    db = tmp_path / "a" / "state.sqlite3"
    decoy = tmp_path / "b" / "state.sqlite3"
    _seed_preparation_overview(db)
    _seed_full_chain(decoy)
    settings = _settings(db)

    def project(path):
        dest = path.parent / "explicit-export"
        export_public_corpus(
            path,
            output_dir=dest,
            analysis_model="analysis-model",
            capability_model="capability-model",
        )
        return dest

    def files(parent):
        return {p.relative_to(parent): p.read_bytes() for p in parent.rglob("*") if p.is_file()}

    def rows():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()
            return {
                name: conn.execute(f'SELECT * FROM "{name}" ORDER BY id').fetchall()
                for name in (
                    "job_postings",
                    "job_detail_versions",
                    "job_translation_artifacts",
                    "job_analysis_artifacts",
                    "job_capability_intelligence_artifacts",
                    "job_user_review_tasks",
                    "job_discoveries",
                )
            } | {
                "workflow": conn.execute(
                    "SELECT * FROM job_user_workflow ORDER BY job_posting_id"
                ).fetchall()
            }

    output = project(db)
    project(decoy)
    gc.collect()
    public = files(output)
    decoy_before = files(decoy.parent)
    store = PersonalEvidenceStore(db)
    workflow = JobWorkflowStore(db)
    priority = workflow.prioritized_missing_job_ids(limit=5)
    app = build_runtime_app(settings)
    client_options = {"base_url": "http://127.0.0.1", "client": ("127.0.0.1", 50000)}
    fields = {
        "claim": "I checked a synthetic Python exercise",
        "evidence": "نشانه خصوصی آزمایشی <script>test</script>",
        "evidence_type": "practice",
        "reference": "https://example.invalid/private-reference",
        "evidence_date": "2026-08-16",
        "limitations": "No production evidence",
        "assistance": "AI assisted; I checked the synthetic result",
    }

    def post(client, application, route, **data):
        return client.post(
            "/personal-evidence/" + route,
            data={"csrf_token": application.state.csrf_token, **data},
            follow_redirects=False,
        )

    def panel(client):
        return (
            client.get("/")
            .text.split('<section class="panel daily-review"', 1)[1]
            .split("</section>", 1)[0]
        )

    with TestClient(app, **client_options) as client:
        before = rows()
        daily = panel(client)
        page = client.get("/personal-evidence")
        assert page.status_code == 200 and "No personal evidence recorded yet" in page.text
        assert 'for="new-assistance"' in page.text and 'dir="auto"' in page.text
        assert (
            client.get("/personal-evidence", headers={"host": "not-local.invalid"}).status_code
            == 403
        )
        assert post(client, app, "create", **fields | {"csrf_token": "bad"}).status_code == 403
        assert post(client, app, "create", **fields | {"limitations": ""}).status_code == 422
        created = post(client, app, "create", **fields)
        assert created.status_code == 303 and created.headers["location"] == "/personal-evidence"
        (first,) = store.list_current()
        identity = {"claim_id": first.claim_id, "revision": 1}
        page = client.get("/personal-evidence")
        assert "Self-reported" in page.text and "Not independently verified" in page.text
        assert "&lt;script&gt;test&lt;/script&gt;" in page.text
        assert '<a href="https://example.invalid/private-reference"' not in page.text
        assert post(client, app, "change", **identity, action="review").status_code == 422
        assert (
            post(client, app, "change", **identity, action="review", confirmed="true").status_code
            == 303
        )
        assert store.list_current()[0].status == "user_reviewed"
        assert panel(client) == daily
        assert rows() == before and app.state.operations.recent() == ()
        assert files(output) == public
        assert verify_public_corpus(
            db,
            output_dir=output,
            analysis_model="analysis-model",
            capability_model="capability-model",
        ).ok

    restarted = build_runtime_app(settings)
    with TestClient(restarted, **client_options) as client:
        assert "User-reviewed" in client.get("/personal-evidence").text
        corrected = fields | {"evidence": "توضیح اصلاح‌شده آزمایشی"}
        identity["revision"] = 2
        response = post(client, restarted, "change", **identity, action="correct", **corrected)
        assert response.status_code == 303
        (latest,) = store.list_current()
        assert latest.revision == 3 and latest.status == "self_reported"
        assert (
            post(
                client, restarted, "change", **identity, action="review", confirmed="true"
            ).status_code
            == 409
        )
        identity["revision"] = 3
        assert (
            post(
                client, restarted, "change", **identity, action="review", confirmed="true"
            ).status_code
            == 303
        )
        identity["revision"] = 4
        assert (
            post(
                client, restarted, "change", **identity, action="withdraw", confirmed="true"
            ).status_code
            == 303
        )
        assert "Withdrawn; not active" not in client.get("/personal-evidence").text
        withdrawn = post(client, restarted, "search", state="withdrawn")
        assert "Withdrawn; not active" in withdrawn.text
        assert store.list_current()[0].status == "withdrawn"
        assert panel(client) == daily
        assert rows() == before and restarted.state.operations.recent() == ()
        assert verify_public_corpus(
            db,
            output_dir=output,
            analysis_model="analysis-model",
            capability_model="capability-model",
        ).ok
        assert files(output) == public
        assert all(fields["claim"] not in client.get(url).text for url in ("/", "/jobs", "/report"))

    with TestClient(
        build_runtime_app(settings, personal_evidence_enabled=False), **client_options
    ) as client:
        assert client.get("/personal-evidence").status_code == 404
        assert 'href="/personal-evidence"' not in client.get("/").text
        assert post(client, client.app, "create", **fields).status_code == 404
    with TestClient(
        build_runtime_app(settings), base_url="http://127.0.0.1", client=("192.0.2.1", 50000)
    ) as client:
        assert client.get("/personal-evidence").status_code == 403
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        versions = conn.execute(
            "SELECT revision, status, evidence FROM personal_evidence_revisions ORDER BY revision"
        ).fetchall()
        assert [(r[0], r[1]) for r in versions] == [
            (1, "self_reported"),
            (2, "user_reviewed"),
            (3, "self_reported"),
            (4, "user_reviewed"),
            (5, "withdrawn"),
        ]
        assert versions[0][2] == versions[1][2] == fields["evidence"]
        assert versions[2][2] == versions[3][2] == versions[4][2] == corrected["evidence"]
    assert rows() == before
    assert workflow.prioritized_missing_job_ids(limit=5) == priority
    gc.collect()
    assert files(decoy.parent) == decoy_before
    assert files(output) == public


def test_private_revision_history_read_only(tmp_path: Path):
    import re
    import sqlite3
    from contextlib import closing
    from dataclasses import replace

    from jobhunter.personal_evidence import EvidenceDescription, PersonalEvidenceStore

    db = tmp_path / "a/state.sqlite3"
    decoy = tmp_path / "b/state.sqlite3"
    _seed_preparation_overview(db)
    _seed_full_chain(decoy)
    settings = _settings(db)
    store = PersonalEvidenceStore(db)
    description = EvidenceDescription(
        "Fabricated history marker",
        "تمرین ساختگی <script>test</script>",
        "practice",
        "",
        "",
        "Not production evidence",
        "Unknown",
    )
    key = store.create(description)
    store.change(key, 1, action="review", confirmed=True)
    store.change(
        key,
        2,
        action="correct",
        description=replace(description, claim="Fabricated revised claim", evidence="اصلاح"),
    )
    store.change(key, 3, action="withdraw", confirmed=True)
    out = db.parent / "explicit-export"
    export_public_corpus(
        db, output_dir=out, analysis_model="analysis-model", capability_model="capability-model"
    )
    gc.collect()

    def files(parent):
        return {p.relative_to(parent): p.read_bytes() for p in parent.rglob("*") if p.is_file()}

    public = files(out)
    decoy_before = files(decoy.parent)
    app = build_runtime_app(settings)
    opts = {"base_url": "http://127.0.0.1", "client": ("127.0.0.1", 50000)}

    def panel(client):
        return (
            client.get("/")
            .text.split('<section class="panel daily-review"', 1)[1]
            .split("</section>", 1)[0]
        )

    def rows():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            tables = conn.execute(
                "SELECT name FROM sqlite_schema WHERE type='table' ORDER BY name"
            ).fetchall()
            return {
                name: conn.execute('SELECT * FROM "' + name.replace('"', '""') + '"').fetchall()
                for (name,) in tables
            }

    with TestClient(app, **opts) as client:
        daily = panel(client)
        page = client.post(
            "/personal-evidence/search",
            data={"csrf_token": app.state.csrf_token, "state": "withdrawn"},
        )
        assert "View revision history" in page.text
        before = rows()
        form = {"csrf_token": app.state.csrf_token, "claim_id": key}
        response = client.post("/personal-evidence/history", data=form)
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        assert str(response.url).endswith("/personal-evidence/history") and key not in str(
            response.url
        )
        assert re.findall(r"<h3>Revision (\d+) · ([^<]+)", response.text) == [
            ("1", "Recorded"),
            ("2", "Reviewed"),
            ("3", "Corrected"),
            ("4", "Withdrawn"),
        ]
        assert "Historical revision — not current" in response.text
        assert "Withdrawal is not erasure" in response.text
        assert "&lt;script&gt;test&lt;/script&gt;" in response.text and "اصلاح" in response.text
        assert 'action="/personal-evidence/change"' not in response.text
        assert 'name="first_revision" required' in response.text
        assert 'name="second_revision" required' in response.text
        assert 'aria-label="Selected revision comparison"' not in response.text

        def compare(first, second, **overrides):
            values = {
                "compare_revisions": "true",
                "first_revision": first,
                "second_revision": second,
            }
            return client.post("/personal-evidence/history", data=form | values | overrides)

        correction = compare("3", "2")
        assert correction.status_code == 200 and correction.url == response.url
        assert correction.headers["cache-control"] == "no-store"
        table = correction.text.split('aria-label="Selected revision comparison"', 1)[1]
        table = table.split("</table>", 1)[0]
        assert table.index('scope="col">Revision 2') < table.index('scope="col">Revision 3')
        assert table.count('class="badge">Changed') == 3
        assert all(
            text in table
            for text in (
                "Fabricated history marker", "Fabricated revised claim",
                "User-reviewed", "Self-reported", "&lt;script&gt;test&lt;/script&gt;", "اصلاح",
            )
        )
        assert "Comparing revisions adds no review." in correction.text

        withdrawal = compare("3", "4")
        assert withdrawal.status_code == 200
        assert "No description fields changed between these revisions." in withdrawal.text
        table = withdrawal.text.split('aria-label="Selected revision comparison"', 1)[1]
        table = table.split("</table>", 1)[0]
        assert table.count('class="badge">Changed') == 1
        assert "Self-reported" in table and "Withdrawn" in table
        assert table.count("اصلاح") == 2

        for first, second in (("", ""), ("2", ""), ("2", "2"), ("2", "999"), ("bogus", "4")):
            refused = compare(first, second)
            assert refused.status_code == 422
            assert "Choose two different revisions of this record." in refused.text
            assert 'aria-label="Selected revision comparison"' not in refused.text
        assert compare("2", "3", csrf_token="bad").status_code == 403
        assert compare("2", "3", claim_id="missing").status_code == 404
        assert client.get("/personal-evidence/history").status_code == 405
        assert (
            client.post(
                "/personal-evidence/history",
                data=form
                | {
                    "csrf_token": "bad",
                },
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/personal-evidence/history",
                data=form
                | {
                    "claim_id": "missing",
                },
            ).status_code
            == 404
        )
        assert panel(client) == daily
        assert rows() == before and not app.state.operations.recent()
        assert description.claim not in client.get("/jobs").text
    restarted = build_runtime_app(settings)
    with TestClient(restarted, **opts) as client:
        response = client.post(
            "/personal-evidence/history",
            data=form
            | {
                "csrf_token": restarted.state.csrf_token,
            },
        )
        assert response.status_code == 200
        assert "Revision 4 · Withdrawn" in response.text and panel(client) == daily
        assert rows() == before
    assert files(out) == public
    gc.collect()
    assert files(decoy.parent) == decoy_before
    # Deliberately damaged isolated copy, not a supported writer or restore.
    corrupt = tmp_path / "corrupt.sqlite3"
    with (
        closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as src,
        closing(sqlite3.connect(corrupt)) as dst,
    ):
        src.backup(dst)
    with closing(sqlite3.connect(corrupt)) as conn, conn:
        conn.execute("DELETE FROM personal_evidence_revisions WHERE revision=2")
    bad_app = build_runtime_app(_settings(corrupt))
    with TestClient(bad_app, **opts) as client:
        response = client.post(
            "/personal-evidence/history",
            data=form
            | {
                "csrf_token": bad_app.state.csrf_token,
                "compare_revisions": "true",
                "first_revision": "3",
                "second_revision": "4",
            },
        )
        assert response.status_code == 409 and "History unavailable" in response.text
        assert description.claim not in response.text


def test_private_evidence_review_bilingual_demo(tmp_path: Path):
    from dataclasses import replace

    from jobhunter.personal_evidence import EvidenceDescription, PersonalEvidenceStore

    db = tmp_path / "fabricated.sqlite3"
    store = PersonalEvidenceStore(db)
    description = EvidenceDescription(
        "Fabricated Python notebook",
        "نمونهٔ ساختگی برای تمرین یادگیری",
        "practice",
        "",
        "",
        "Synthetic exercise",
        "Manual walkthrough",
    )
    corrected = store.create(replace(description, claim="Fabricated packet notes"))
    store.change(corrected, 1, action="review", confirmed=True)
    store.change(
        corrected,
        2,
        action="correct",
        description=replace(description, claim="Fabricated packet notes", evidence="نسخه تازه"),
    )
    reviewed = store.create(replace(description, evidence="تمرینِ کد\u200cنویسی"))
    store.change(reviewed, 1, action="review", confirmed=True)
    withdrawn = store.create(replace(description, claim="Fabricated retired notebook"))
    store.change(withdrawn, 1, action="withdraw", confirmed=True)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}
    app = build_runtime_app(_settings(db))
    opts = {"base_url": "http://127.0.0.1", "client": ("127.0.0.1", 50000)}
    route = "/personal-evidence/search"

    def search(client, query="", state="active", **overrides):
        return client.post(
            route,
            data={
                "csrf_token": client.app.state.csrf_token,
                "query": query,
                "state": state,
                **overrides,
            },
        )

    with TestClient(app, **opts) as client:
        default = client.get("/personal-evidence")
        assert "2 records · Active records" in default.text
        assert "Fabricated retired notebook" not in default.text
        english = search(client, "PYTHON notebook")
        assert "1 record · Active records" in english.text
        assert str(english.url) == "http://127.0.0.1/personal-evidence/search"
        assert english.headers["cache-control"] == "no-store"
        assert english.headers["referrer-policy"] == "no-referrer"
        persian = search(client, "كد نويسي", "user_reviewed")
        assert "1 record · User-reviewed" in persian.text
        assert "کد\u200cنویسی" in persian.text
        assert 'value="user_reviewed" selected' in persian.text
        assert "No records match" in search(client, "كد نويسي", "self_reported").text
        corrected_view = search(client, "نسخه تازه", "self_reported")
        assert "1 record · Self-reported" in corrected_view.text
        assert "Revision 3" in corrected_view.text
        assert "No records match" in search(client, "یادگیری", "self_reported").text
        assert "No records match" in search(client, "retired").text
        retired = search(client, "retired", "withdrawn")
        assert "1 record · Withdrawn" in retired.text
        assert "Withdrawn; not active" in retired.text
        assert 'action="/personal-evidence/change"' not in retired.text
        assert "View revision history" in retired.text
        history = client.post(
            "/personal-evidence/history",
            data={"csrf_token": app.state.csrf_token, "claim_id": withdrawn},
        )
        assert "Revision 2 · Withdrawn" in history.text

        escaped = search(client, '"><script>fabricated</script>')
        assert "&lt;script&gt;fabricated&lt;/script&gt;" in escaped.text
        assert "<script>fabricated</script>" not in escaped.text
        assert search(client, "a" * 161).status_code == 422
        assert search(client, state="unknown").status_code == 422
        assert search(client, csrf_token="invalid").status_code == 403
        assert client.get(route).status_code == 405
        assert not app.state.operations.recent()

    with TestClient(build_runtime_app(_settings(db), personal_evidence_enabled=False), **opts) as c:
        assert search(c, "fabricated").status_code == 404
    with TestClient(
        app, base_url="http://127.0.0.1", client=("192.0.2.1", 50000)
    ) as client:
        assert search(client, "fabricated").status_code == 403

    assert {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()} == before


def test_private_daily_evidence_upkeep_demo(tmp_path: Path, monkeypatch):
    import re
    import sqlite3
    from contextlib import closing
    from dataclasses import replace

    from jobhunter.personal_evidence import EvidenceDescription, PersonalEvidenceStore

    db = tmp_path / "fabricated.sqlite3"
    _seed_preparation_overview(db)
    settings = _settings(db)
    store = PersonalEvidenceStore(db)
    app = build_runtime_app(settings)
    opts = {"base_url": "http://127.0.0.1", "client": ("127.0.0.1", 50000)}

    def panel(page, marker):
        return page.text.split(marker, 1)[1].split("</section>", 1)[0]

    evidence_marker = 'aria-labelledby="daily-evidence-heading"'
    job_marker = 'aria-labelledby="daily-review-heading"'

    def counts(html):
        return re.findall(r'class="daily-review-count">(\d+)</strong>', html)

    def landing(client):
        def forbidden(*args, **kwargs):
            pytest.fail("The dashboard must not load ledger descriptions.")

        with monkeypatch.context() as guard:
            guard.setattr(PersonalEvidenceStore, "list_current", forbidden)
            response = client.get("/")
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        return response

    with TestClient(app, **opts) as client:
        empty = landing(client)
        empty_panel = panel(empty, evidence_marker)
        assert counts(empty_panel) == ["0", "0", "0"]
        assert "No personal evidence recorded yet" in empty_panel
        assert 'href="/personal-evidence"' in empty_panel
        with closing(sqlite3.connect(db)) as conn:
            assert not conn.execute(
                "SELECT 1 FROM sqlite_schema WHERE name='personal_evidence_revisions'"
            ).fetchone()

        example = EvidenceDescription(
            "Fabricated notebook for upkeep",
            "نشانه ساختگی داشبورد",
            "practice",
            "",
            "",
            "Fabricated limitations",
            "Manual exercise",
        )
        corrected = store.create(replace(example, claim="Fabricated corrected notebook"))
        store.change(corrected, 1, action="review", confirmed=True)
        store.change(corrected, 2, action="correct", description=example)
        reviewed = store.create(replace(example, claim="Fabricated reviewed exercise"))
        store.change(reviewed, 1, action="review", confirmed=True)
        withdrawn = store.create(replace(example, claim="Fabricated withdrawn log"))
        store.change(withdrawn, 1, action="withdraw", confirmed=True)
        keys = (corrected, reviewed, withdrawn)
        histories = tuple(store.history(key) for key in keys)

        filled = landing(client)
        filled_panel = panel(filled, evidence_marker)
        assert counts(filled_panel) == ["1", "1", "1"]
        assert "No personal evidence recorded yet" not in filled_panel
        assert panel(filled, job_marker) == panel(empty, job_marker)
        assert all(record not in filled.text for record in keys)
        assert all(
            marker not in filled.text
            for marker in (example.claim, example.evidence, example.limitations)
        )

        for state, label, claim in (
            ("self_reported", "Self-reported", example.claim),
            ("user_reviewed", "User-reviewed", "Fabricated reviewed exercise"),
            ("withdrawn", "Withdrawn", "Fabricated withdrawn log"),
        ):
            target = f"/personal-evidence?state={state}"
            assert f'href="{target}"' in filled_panel
            result = client.get(target)
            assert result.status_code == 200
            assert f"1 record · {label}" in result.text and claim in result.text
            assert example.evidence in result.text
        assert client.get("/personal-evidence?state=invalid").status_code == 422
        assert tuple(store.history(key) for key in keys) == histories
        assert not app.state.operations.recent()

    def forbidden_count(*args, **kwargs):
        pytest.fail("Private ledger counts must stay inside the loopback boundary.")

    with monkeypatch.context() as guard:
        guard.setattr(PersonalEvidenceStore, "current_state_counts", forbidden_count)
        with TestClient(build_runtime_app(settings, personal_evidence_enabled=False), **opts) as c:
            assert evidence_marker not in c.get("/").text
            assert c.get("/personal-evidence?state=withdrawn").status_code == 404
        with TestClient(
            app, base_url="http://127.0.0.1", client=("192.0.2.1", 50000)
        ) as client:
            assert evidence_marker not in client.get("/").text
            assert client.get("/personal-evidence?state=withdrawn").status_code == 403
        with TestClient(app, **opts) as client:
            assert evidence_marker not in client.get("/", headers={"host": "remote.invalid"}).text


def test_saved_posting_retained_source_change_demo(tmp_path: Path, monkeypatch):
    import sqlite3
    from contextlib import closing

    db = tmp_path / "fabricated.sqlite3"
    _seed_full_chain(db)
    store = JobHunterStore(db)
    workflow = JobWorkflowStore(db)
    workflow.set_shortlisted("fa01", shortlisted=True)
    reminder = "Fabricated checklist reminder"
    task_id = workflow.add_review_task("fa01", reminder)
    workflow.update_review_task("fa01", task_id, 1, action="done")
    posting = store.get_job("fa01")
    previous = store.get_latest_job_detail("fa01")
    assert posting and previous

    def record_edit(label, description):
        return store.record_job_detail(
            job_posting_id=posting.id,
            fetched_at=datetime(2026, 8, 16, 19, 0, tzinfo=UTC),
            requested_url=posting.canonical_url,
            final_url=posting.canonical_url,
            status_code=200,
            content_sha256=f"fabricated-content-{label}",
            semantic_sha256=f"fabricated-source-{label}",
            evidence_path=tmp_path / "never-opened.html",
            metadata_path=tmp_path / "never-opened.json",
            parser_version="jobinja-detail-v2",
            parse_status="parsed",
            fields=previous.fields | {"description": description},
        )

    record_edit("intermediate", "Fabricated intermediate wording")
    latest = record_edit(
        "latest", "نسخهٔ تازه آگهی\nPython support is now hybrid. <script>fabricated</script>"
    )
    store.upsert_job(
        job=DiscoveredJobLink(
            source_job_id="en02",
            company_slug="example-company",
            canonical_url="https://jobinja.ir/companies/example-company/jobs/en02",
            observed_text="Fabricated English role",
        ),
        observed_at=datetime(2026, 8, 16, 18, 30, tzinfo=UTC),
    )
    workflow.set_shortlisted("en02", shortlisted=True)
    absent_id = workflow.add_review_task("en02", "Fabricated reminder before source existed")
    other_version_id, _ = _seed_source(db, native=True)

    def state():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            return tuple(conn.iterdump())

    app = build_runtime_app(_settings(db))
    base = "http://127.0.0.1"
    opts = {"base_url": base, "client": ("127.0.0.1", 50000)}
    route = f"/jobs/fa01/review-tasks/{task_id}/source-change"
    absent = f"/jobs/en02/review-tasks/{absent_id}/source-change"
    with TestClient(app, **opts) as client:
        for job, link in (("fa01", route), ("en02", absent)):
            page = client.get(f"/jobs/{job}")
            assert f'href="{link}">Compare source revisions</a>' in page.text

        def no_init(*args, **kwargs):
            pytest.fail("The source comparison must not initialize workflow or source storage.")

        with monkeypatch.context() as guard:
            guard.setattr(JobHunterStore, "initialize", no_init)
            guard.setattr(JobWorkflowStore, "initialize", no_init)
            before = state()
            result = client.get(route)
            assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
            assert "At task creation · #1" in result.text
            assert f"Latest retained · #{latest.version_id}" in result.text
            assert _FA_DESCRIPTION in result.text and "نسخهٔ تازه آگهی" in result.text
            assert "Python support is now hybrid." in result.text
            assert "Fabricated intermediate wording" not in result.text
            assert "&lt;script&gt;fabricated&lt;/script&gt;" in result.text
            assert "<script>fabricated</script>" not in result.text
            assert "Derived interpretations" in result.text and _EN_DESCRIPTION not in result.text
            assert reminder not in result.text
            assert f'href="/jobs/fa01#review-task-{task_id}"' in result.text
            missing = client.get(absent)
            assert missing.status_code == 200
            assert "No previous source revision was recorded" in missing.text
            assert "A comparison is unavailable" in missing.text
            assert 'aria-label="Retained source changes"' not in missing.text
            assert client.get(route.replace("fa01", "en02")).status_code == 404
            assert state() == before and not app.state.operations.recent()

        # A recorded ID referring to another posting must never supply prior text.
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute(
                "UPDATE job_user_review_tasks SET created_source_version_id=? WHERE id=?",
                (other_version_id, task_id),
            )
        missing = client.get(route)
        assert "is unavailable for this posting" in missing.text
        assert 'aria-label="Retained source changes"' not in missing.text

    with TestClient(build_runtime_app(_settings(db), personal_evidence_enabled=False), **opts) as c:
        assert c.get(route).status_code == 404
        assert route not in c.get("/jobs/fa01").text
    with TestClient(app, base_url=base, client=("192.0.2.1", 50000)) as client:
        assert client.get(route).status_code == 403


def test_saved_checklist_source_recheck_demo(tmp_path: Path):
    import re
    import sqlite3
    from contextlib import closing

    db = tmp_path / "fabricated.sqlite3"
    _seed_full_chain(db)
    store = JobHunterStore(db)
    posting = store.get_job("fa01")
    assert posting is not None
    workflow = JobWorkflowStore(db)
    workflow.set_shortlisted("fa01", shortlisted=True)
    task_id = workflow.add_review_task("fa01", "Fabricated checklist · بررسی شرایط")
    (original,) = workflow.list_review_tasks("fa01")

    # Simulate the task table published before the nullable review marker.
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("ALTER TABLE job_user_review_tasks DROP COLUMN reviewed_source_version_id")

    def capture(step, description):
        return store.record_job_detail(
            job_posting_id=posting.id,
            fetched_at=datetime(2026, 8, 16, 18 + step, 0, tzinfo=UTC),
            requested_url=posting.canonical_url,
            final_url=posting.canonical_url,
            status_code=200,
            content_sha256=f"fabricated-review-content-{step}",
            semantic_sha256=f"fabricated-review-fields-{step}",
            evidence_path=tmp_path / "unopened.html",
            metadata_path=tmp_path / "unopened.json",
            parser_version="jobinja-detail-v2",
            parse_status="parsed",
            fields={"title": "تمرین پایتون · Python practice", "description": description},
        ).version_id

    second = capture(2, "نسخهٔ دوم · Python support is hybrid.")
    app = build_runtime_app(_settings(db))
    base = "http://127.0.0.1"
    opts = {"base_url": base, "client": ("127.0.0.1", 50000)}
    route = f"/jobs/fa01/review-tasks/{task_id}/source-change"
    shortlist = "/jobs?triage=review_later&preparation=changed"

    def read_form(client):
        view = client.get(route)
        assert view.status_code == 200 and view.headers["cache-control"] == "no-store"
        assert "Mark reviewed against source" in view.text
        fields = dict(
            re.findall(r'name="(csrf_token|revision|source_version_id)" value="([^"]+)"', view.text)
        )
        assert fields.keys() == {"csrf_token", "revision", "source_version_id"}
        return view, fields

    def summary():
        return workflow.review_task_summaries(("fa01",))["fa01"]

    def dashboard_changed(client):
        html = client.get("/").text
        card = html.split("<h3>Changed source context</h3>", 1)[1]
        return int(re.search(r'class="daily-review-count">(\d+)</strong>', card).group(1))

    with TestClient(app, **opts) as client:
        view, submitted = read_form(client)
        assert "نسخهٔ دوم · Python support is hybrid." in view.text
        assert submitted["source_version_id"] == str(second)
        assert summary().changed_context_count == dashboard_changed(client) == 1
        assert 'href="/jobs/fa01"' in client.get(shortlist).text
        assert client.post(route, data=submitted | {"csrf_token": "bad"}).status_code == 403
        accepted = client.post(route, data=submitted, follow_redirects=False)
        assert accepted.status_code == 303
        assert accepted.headers["location"] == f"/jobs/fa01#review-task-{task_id}"
        (reviewed,) = workflow.list_review_tasks("fa01")
        assert reviewed.reviewed_source_version_id == second
        assert reviewed.created_source_version_id == original.created_source_version_id
        assert reviewed.text == original.text and not reviewed.done
        assert reviewed.created_at == original.created_at
        assert summary().changed_context_count == dashboard_changed(client) == 0
        assert summary().open_count == 1
        assert 'href="/jobs/fa01"' not in client.get(shortlist).text
        detail = client.get("/jobs/fa01")
        assert f"Last reviewed against source #{second}." in detail.text
        assert "Source changed since" not in detail.text

        _, prior_page = read_form(client)
        third = capture(3, "نسخهٔ سوم · Python support is on-site.")
        changed = client.get("/jobs/fa01")
        assert "Source changed since your last review of this task." in changed.text
        assert f'href="{route}"' in changed.text
        assert summary().changed_context_count == dashboard_changed(client) == 1
        assert 'href="/jobs/fa01"' in client.get(shortlist).text
        (before_refusal,) = workflow.list_review_tasks("fa01")
        refused = client.post(route, data=prior_page, follow_redirects=False)
        assert refused.status_code == 409 and "Source changed" in refused.json()["detail"]
        (after_refusal,) = workflow.list_review_tasks("fa01")
        assert after_refusal == before_refusal
        assert after_refusal.current_source_version_id == third

        refreshed, current_form = read_form(client)
        assert "نسخهٔ سوم · Python support is on-site." in refreshed.text
        workflow.update_review_task("fa01", task_id, reviewed.revision, action="done")
        refused = client.post(route, data=current_form, follow_redirects=False)
        assert refused.status_code == 409 and "Task changed" in refused.json()["detail"]
        _, current_form = read_form(client)
        assert client.post(route, data=current_form, follow_redirects=False).status_code == 303
        (reviewed_again,) = workflow.list_review_tasks("fa01")
        assert reviewed_again.done and reviewed_again.reviewed_source_version_id == third
        assert reviewed_again.created_source_version_id == original.created_source_version_id
        assert summary().done_count == 1 and summary().changed_context_count == 0
        assert not app.state.operations.recent()

    with TestClient(build_runtime_app(_settings(db), personal_evidence_enabled=False), **opts) as c:
        assert c.post(route, data=current_form).status_code == 404
    with TestClient(app, base_url=base, client=("192.0.2.1", 50000)) as client:
        assert client.post(route, data=current_form).status_code == 403


def test_saved_checklist_copy_bilingual_demo(tmp_path: Path):
    import re
    import sqlite3
    from contextlib import closing

    db = tmp_path / "fabricated.sqlite3"
    _seed_full_chain(db)
    source_version, _ = _seed_source(db, native=True)
    workflow = JobWorkflowStore(db)
    workflow.set_state(("fa01",), triage_state="review_later", note="Destination private note")
    workflow.set_state(("en02",), triage_state="review_later", note="Source private note")
    selected = (
        workflow.add_review_task(
            "en02", "تمرین پایتون · Review Python examples", due_date="2027-01-01"
        ),
        workflow.add_review_task("en02", "بررسی شرایط · Check schedule <fabricated>"),
    )
    unselected = workflow.add_review_task("en02", "Fabricated unselected reminder")
    workflow.review_task_against_source("en02", selected[0], 1, source_version)
    workflow.update_review_task("en02", selected[0], 2, action="done")
    original_source = workflow.list_review_tasks("en02")
    original_note = workflow.get_state("fa01")

    # The operation upgrades an older workflow schema without altering its saved postings.
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("ALTER TABLE job_user_workflow DROP COLUMN checklist_copy_revision")

    app = build_runtime_app(_settings(db))
    base = "http://127.0.0.1"
    opts = {"base_url": base, "client": ("127.0.0.1", 50000)}
    route = "/jobs/fa01/review-tasks/copy"

    def preview(client):
        result = client.get(route, params={"from_job": "en02"})
        assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
        assert "تمرین پایتون · Review Python examples" in result.text
        assert "&lt;fabricated&gt;" in result.text and "<fabricated>" not in result.text
        assert "Source private note" not in result.text
        assert "Destination private note" not in result.text
        fields = dict(
            re.findall(r'name="(csrf_token|from_job|token)" value="([^"]+)"', result.text)
        )
        assert fields.keys() == {"csrf_token", "from_job", "token"}
        return fields | {"task": list(selected)}

    with TestClient(app, **opts) as client:
        assert f'href="{route}"' in client.get("/jobs/fa01").text
        choose_source = client.get(route)
        assert choose_source.status_code == 200 and 'value="en02"' in choose_source.text
        assert "Review Python examples" not in choose_source.text
        assert client.get(route, params={"from_job": "fa01"}).status_code == 422

        old = preview(client)
        assert workflow.list_review_tasks("fa01") == ()
        _revise_source(db)
        stale = client.post(route, data=old)
        assert stale.status_code == 409 and workflow.list_review_tasks("fa01") == ()

        form = preview(client)
        assert client.post(route, data=form | {"csrf_token": "bad"}).status_code == 403
        repeated_selection = form | {"task": [selected[0], selected[0]]}
        assert client.post(route, data=repeated_selection).status_code == 422
        assert client.post(route, data=form | {"task": [selected[0], 99999]}).status_code == 422
        assert workflow.list_review_tasks("fa01") == ()

        accepted = client.post(route, data=form, follow_redirects=False)
        assert accepted.status_code == 303 and accepted.headers["location"] == (
            "/jobs/fa01#review-checklist"
        )
        copied = workflow.list_review_tasks("fa01")
        assert [row.text for row in copied] == [row.text for row in original_source[:2]]
        assert all(not row.done and row.reviewed_source_version_id is None for row in copied)
        assert all(row.due_date is None for row in copied)
        assert all(
            row.created_source_version_id == row.current_source_version_id != source_version
            and row.revision == 1
            and row.id not in (*selected, unselected)
            for row in copied
        )
        assert workflow.list_review_tasks("en02") == original_source
        assert workflow.get_state("fa01") == original_note
        assert client.post(route, data=form).status_code == 409
        assert workflow.list_review_tasks("fa01") == copied

        # Removing the copies does not revive the accepted preview.
        for row in copied:
            workflow.update_review_task(
                "fa01", row.id, row.revision, action="remove", confirm_remove=True
            )
        assert client.post(route, data=form).status_code == 409
        assert workflow.list_review_tasks("fa01") == ()

        fresh = preview(client)
        workflow.update_review_task(
            "en02", unselected, 1, action="edit", text="Changed source task"
        )
        assert client.post(route, data=fresh).status_code == 409
        assert workflow.list_review_tasks("fa01") == ()
        assert not app.state.operations.recent()

    with TestClient(build_runtime_app(_settings(db), personal_evidence_enabled=False), **opts) as c:
        assert c.get(route, params={"from_job": "en02"}).status_code == 404
        assert c.post(route, data=form).status_code == 404
    with TestClient(app, base_url=base, client=("192.0.2.1", 50000)) as client:
        assert client.get(route, params={"from_job": "en02"}).status_code == 403
        assert client.post(route, data=form).status_code == 403


def test_private_checklist_evidence_link_demo(tmp_path: Path):
    import sqlite3
    from contextlib import closing
    from dataclasses import replace

    from jobhunter.personal_evidence import EvidenceDescription, PersonalEvidenceStore

    db = tmp_path / "fabricated.sqlite3"
    _seed_shortlist_comparison(db)
    workflow = JobWorkflowStore(db)
    task_id = workflow.add_review_task("fa01", "Fabricated checklist · بررسی تمرین")
    workflow.update_review_task("fa01", task_id, 1, action="done")
    (original_task,) = workflow.list_review_tasks("fa01")
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("ALTER TABLE job_user_review_tasks DROP COLUMN evidence_claim_id")
        conn.execute("ALTER TABLE job_user_review_tasks DROP COLUMN evidence_revision")

    ledger = PersonalEvidenceStore(db)
    description = EvidenceDescription(
        "Fabricated Python notes · یادداشت پایتون",
        "شرح ساختگی نخست · Practice only",
        "practice",
        "",
        "",
        "Synthetic limit",
        "Manual exercise",
    )
    claim = ledger.create(description)
    second = ledger.create(replace(description, claim="Fabricated separate record"))
    ledger.change(second, 1, action="withdraw", confirmed=True)

    app = build_runtime_app(_settings(db))
    base = "http://127.0.0.1"
    opts = {"base_url": base, "client": ("127.0.0.1", 50000)}
    route = f"/jobs/fa01/review-tasks/{task_id}/evidence"
    form = {
        "csrf_token": app.state.csrf_token,
        "revision": original_task.revision,
        "action": "link",
        "selected": f"{claim}:1",
    }

    def assert_task_context(task):
        assert task.done and task.text == original_task.text
        assert task.created_source_version_id == original_task.created_source_version_id
        assert task.reviewed_source_version_id == original_task.reviewed_source_version_id

    with TestClient(app, **opts) as client:
        choose = client.get(route)
        assert choose.status_code == 200 and description.claim in choose.text
        assert "Fabricated separate record" not in choose.text
        assert description.evidence not in choose.text
        assert client.post(route, data=form | {"csrf_token": "bad"}).status_code == 403
        assert client.post(route.replace("fa01", "en02"), data=form).status_code == 404
        assert client.post(route, data=form | {"selected": f"{second}:1"}).status_code == 409
        assert client.post(route, data=form, follow_redirects=False).status_code == 303
        (linked,) = workflow.list_review_tasks("fa01")
        assert linked.evidence_link == (claim, 1)
        assert_task_context(linked)
        assert client.get(route).status_code == 409
        assert client.post(route, data=form | {"revision": linked.revision}).status_code == 409

        history_form = {"csrf_token": app.state.csrf_token, "claim_id": claim, "linked_revision": 1}
        history = client.post("/personal-evidence/history", data=history_form)
        assert history.status_code == 200 and "Linked checklist revision" in history.text
        assert 'href="#evidence-revision-1"' in history.text
        assert description.evidence in history.text and claim not in str(history.url)

        ledger.change(claim, 1, action="review", confirmed=True)
        page = client.get("/jobs/fa01")
        assert "A later revision corrected the description." not in page.text
        ledger.change(
            claim, 2, action="correct", description=replace(description, evidence="اصلاح")
        )
        assert "A later revision corrected the description." in client.get("/jobs/fa01").text
        ledger.change(claim, 3, action="withdraw", confirmed=True)
        page = client.get("/jobs/fa01")
        assert "A later revision corrected the description." in page.text
        assert "This evidence was withdrawn." in page.text
        assert "Linked personal evidence · revision 1." in page.text
        assert description.evidence not in page.text
        assert workflow.list_review_tasks("fa01") == (linked,)
        withdrawn = client.post("/personal-evidence/history", data=history_form)
        assert withdrawn.status_code == 200 and "Revision 4 · Withdrawn" in withdrawn.text
        assert "Linked checklist revision" in withdrawn.text

        saved_history = ledger.history(claim)
        unlink = form | {"action": "unlink", "revision": linked.revision}
        assert client.post(route, data=unlink, follow_redirects=False).status_code == 303
        (unlinked,) = workflow.list_review_tasks("fa01")
        assert unlinked.evidence_link is None
        assert_task_context(unlinked)
        assert ledger.history(claim) == saved_history
        assert "Open linked evidence" not in client.get("/jobs/fa01").text
        assert "Link personal evidence" in client.get("/jobs/fa01").text
        assert not app.state.operations.recent()

    with TestClient(build_runtime_app(_settings(db), personal_evidence_enabled=False), **opts) as c:
        assert c.get(route).status_code == 404 and c.post(route, data=form).status_code == 404
        assert "Link personal evidence" not in c.get("/jobs/fa01").text
    with TestClient(app, base_url=base, client=("192.0.2.1", 50000)) as client:
        assert client.get(route).status_code == 403


def test_private_daily_task_evidence_review_demo(tmp_path: Path):
    import re
    from dataclasses import replace

    from jobhunter.personal_evidence import EvidenceDescription, PersonalEvidenceStore

    db = tmp_path / "fabricated.sqlite3"
    _seed_shortlist_comparison(db)
    workflow = JobWorkflowStore(db)
    corrected_task = workflow.add_review_task("fa01", "Fabricated checklist · بررسی یادداشت")
    withdrawn_task = workflow.add_review_task("fa01", "Fabricated checklist · بررسی تمرین")
    workflow.update_review_task("fa01", corrected_task, 1, action="done")
    ledger = PersonalEvidenceStore(db)
    description = EvidenceDescription(
        "Fabricated Python notes · یادداشت پایتون",
        "متن ساختگی قدیمی · Original sample",
        "practice", "", "", "Synthetic limitation", "Manual exercise",
    )
    corrected = ledger.create(description)
    withdrawn = ledger.create(replace(description, claim="Fabricated second note · تمرین"))
    workflow.set_review_task_evidence("fa01", corrected_task, 2, (corrected, 1))
    workflow.set_review_task_evidence("fa01", withdrawn_task, 1, (withdrawn, 1))
    ledger.change(
        corrected, 1, action="correct",
        description=replace(description, evidence="متن اصلاحی ساختگی · Corrected sample"),
    )
    ledger.change(withdrawn, 1, action="withdraw", confirmed=True)

    app = build_runtime_app(_settings(db))
    base = "http://127.0.0.1"
    opts = {"base_url": base, "client": ("127.0.0.1", 50000)}
    destination = "/task-evidence-review"
    move = f"/jobs/fa01/review-tasks/{corrected_task}/evidence/review"
    unlink = f"/jobs/fa01/review-tasks/{withdrawn_task}/evidence/review"

    def by_id():
        return {task.id: task for task in workflow.list_review_tasks("fa01")}

    def form_from(html, action):
        form = html.split(f'action="{action}"', 1)[1].split("</form>", 1)[0]
        return dict(re.findall(r'type="hidden" name="([^"]+)" value="([^"]+)"', form))

    with TestClient(app, **opts) as client:
        before = by_id()
        dashboard = client.get("/")
        assert "1 with corrected evidence · 1 with withdrawn evidence" in dashboard.text
        assert f'href="{destination}"' in dashboard.text
        assert all(
            marker not in dashboard.text
            for marker in (description.claim, description.evidence, before[corrected_task].text)
        )
        review = client.get(destination)
        assert review.status_code == 200 and review.headers["cache-control"] == "no-store"
        assert before[corrected_task].text in review.text
        assert "Linked revision 1 · Current revision 2 · Corrected" in review.text
        assert "Linked revision 1 · Current revision 2 · Withdrawn" in review.text
        assert "Move link to selected revision" in review.text
        assert "Unlink withdrawn evidence" in review.text
        assert by_id() == before

        history_form = form_from(review.text, "/personal-evidence/history")
        compare = client.post("/personal-evidence/history", data=history_form)
        assert compare.status_code == 200
        assert 'aria-label="Selected revision comparison"' in compare.text
        assert description.evidence in compare.text and "Corrected sample" in compare.text
        assert f'href="{destination}"' in compare.text

        stale = form_from(review.text, move) | {"action": "move", "selected_revision": "2"}
        assert client.post(move, data=stale | {"csrf_token": "bad"}).status_code == 403
        assert client.post(move, data=stale | {"selected_revision": ""}).status_code == 422
        ledger.change(corrected, 2, action="review", confirmed=True)
        assert client.post(move, data=stale).status_code == 409
        assert by_id() == before

        refreshed = client.get(destination)
        current = form_from(refreshed.text, move) | {"action": "move", "selected_revision": "3"}
        assert client.post(move, data=current | {"selected_revision": "2"}).status_code == 409
        accepted = client.post(move, data=current, follow_redirects=False)
        assert accepted.status_code == 303 and accepted.headers["location"] == destination
        moved = by_id()[corrected_task]
        assert moved.evidence_link == (corrected, 3) and moved.done
        assert moved.created_source_version_id == before[corrected_task].created_source_version_id
        assert moved.text == before[corrected_task].text
        assert client.post(move, data=current).status_code == 409

        remaining = client.get(destination)
        withdraw_form = form_from(remaining.text, unlink) | {"action": "unlink"}
        assert client.post(
            unlink, data=withdraw_form | {"action": "move", "selected_revision": "2"}
        ).status_code == 409
        ledger_before = ledger.history(withdrawn)
        assert client.post(unlink, data=withdraw_form, follow_redirects=False).status_code == 303
        assert by_id()[withdrawn_task].evidence_link is None
        assert not by_id()[withdrawn_task].done
        assert ledger.history(withdrawn) == ledger_before
        assert "No task links need review" in client.get(destination).text
        assert "0 with corrected evidence · 0 with withdrawn evidence" in client.get("/").text

    with TestClient(build_runtime_app(_settings(db), personal_evidence_enabled=False), **opts) as c:
        assert c.get(destination).status_code == 404
        assert c.post(unlink, data=withdraw_form).status_code == 404
        assert "daily-task-evidence-heading" not in c.get("/").text
    with TestClient(app, base_url=base, client=("192.0.2.1", 50000)) as client:
        assert client.get(destination).status_code == 403
        assert client.post(move, data=current).status_code == 403
        assert "daily-task-evidence-heading" not in client.get("/").text


def test_private_saved_comparison_note_demo(tmp_path: Path):
    import re
    import sqlite3
    from contextlib import closing

    db = tmp_path / "fabricated.sqlite3"
    _seed_shortlist_comparison(db)
    workflow = JobWorkflowStore(db)
    task = workflow.add_review_task("fa01", "Fabricated checklist · بررسی شرایط")
    workflow.update_review_task("fa01", task, 1, action="done")
    original_task = workflow.list_review_tasks("fa01")
    original_workflow = tuple(workflow.get_state(job) for job in ("fa01", "en02"))
    settings = _settings(db)
    app = build_runtime_app(settings)
    base = "http://127.0.0.1"
    opts = {"base_url": base, "client": ("127.0.0.1", 50000)}
    pair = "/compare?from_shortlist=1&job=fa01&job=en02"
    reversed_pair = "/compare?from_shortlist=1&job=en02&job=fa01"
    post = "/compare/note"
    note = "یادداشت ساختگی · Discuss Python support <example>"
    updated = note + "\nسؤال دوم · Ask about schedule"

    def read_form(page):
        html = page.text.split(f'action="{post}"', 1)[1].split("</form>", 1)[0]
        return {
            **dict(re.findall(r'name="(csrf_token|token)" value="([^"]+)"', html)),
            "job": re.findall(r'name="job" value="([^"]+)"', html),
        }

    with TestClient(app, **opts) as client:
        preview = client.get(pair)
        assert preview.status_code == 200 and preview.headers["cache-control"] == "no-store"
        assert "Source revision #1" in preview.text and "Source revision #2" in preview.text
        fields = read_form(preview)
        assert fields["job"] == ["fa01", "en02"]
        assert workflow.get_comparison_note(("fa01", "en02")) is None
        bad_token = fields | {"note": note, "csrf_token": "bad"}
        assert client.post(post, data=bad_token).status_code == 403
        assert client.post(
            post, data=fields | {"note": note, "job": ["fa01", "new03"]}
        ).status_code == 409
        saved = client.post(post, data=fields | {"note": note}, follow_redirects=False)
        assert saved.status_code == 303 and saved.headers["location"].endswith(
            "#private-comparison-note"
        )
        reopened = client.get(reversed_pair)
        assert "یادداشت ساختگی · Discuss Python support &lt;example&gt;" in reopened.text
        assert "<example>" not in reopened.text
        assert reopened.text.count("· Current</li>") == 2
        assert note not in reopened.request.url.query.decode()
        assert "Discuss Python support" not in client.get("/compare?job=fa01&job=en02").text
        assert "Discuss Python support" not in client.get(
            "/compare?from_shortlist=1&job=fa01&job=en02&job=new03"
        ).text
        assert workflow.list_review_tasks("fa01") == original_task
        assert tuple(workflow.get_state(job) for job in ("fa01", "en02")) == original_workflow

        edit_form = read_form(reopened)
        edit = client.post(post, data=edit_form | {"note": updated}, follow_redirects=False)
        assert edit.status_code == 303
        assert client.post(post, data=edit_form | {"note": note}).status_code == 409
        fresh = read_form(client.get(pair))
        _revise_source(db)
        assert client.post(post, data=fresh | {"note": "Stale edit"}).status_code == 409
        changed = client.get(pair)
        assert "Saved source revision #1 · Changed" in changed.text
        assert "سؤال دوم · Ask about schedule" in changed.text
        assert f'action="{post}"' not in changed.text

    # Remove one retained revision only from this fabricated fixture.
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("DELETE FROM job_detail_versions WHERE id = 2")
    with TestClient(build_runtime_app(settings), **opts) as client:
        missing = client.get(pair)
        assert missing.status_code == 200
        assert "Saved source revision #2 · Missing" in missing.text
        assert "سؤال دوم · Ask about schedule" in missing.text
        assert f'action="{post}"' not in missing.text
        assert not client.app.state.operations.recent()

    with TestClient(build_runtime_app(settings, personal_evidence_enabled=False), **opts) as c:
        assert "Discuss Python support" not in c.get(pair).text
        assert c.post(post, data=fields | {"note": note}).status_code == 404
    with TestClient(app, base_url=base, client=("192.0.2.1", 50000)) as client:
        assert "Discuss Python support" not in client.get(pair).text
        assert client.post(post, data=fields | {"note": note}).status_code == 403


def test_private_saved_comparison_history_demo(tmp_path: Path):
    import re
    import sqlite3
    from contextlib import closing
    from html import unescape

    db = tmp_path / "fabricated.sqlite3"
    _seed_shortlist_comparison(db)
    workflow = JobWorkflowStore(db)
    task_id = workflow.add_review_task("fa01", "Fabricated checklist · بررسی شرایط")
    workflow.update_review_task("fa01", task_id, 1, action="done")
    states = tuple(workflow.get_state(job) for job in ("fa01", "en02"))
    settings = _settings(db)
    app = build_runtime_app(settings)
    base = "http://127.0.0.1"
    opts = {"base_url": base, "client": ("127.0.0.1", 50000)}
    pair = "/compare?from_shortlist=1&job=fa01&job=en02"
    post = "/compare/note"
    first_note = "یادداشت نخست · Fabricated Python comparison"
    second_note = "بازبینی دوم · Fabricated hybrid work comparison"

    def read_form(page):
        html = page.text.split(f'action="{post}"', 1)[1].split("</form>", 1)[0]
        return {
            **dict(re.findall(r'name="(csrf_token|token|new_revision)" value="([^"]+)"', html)),
            "job": re.findall(r'name="job" value="([^"]+)"', html),
        }

    def link(page, label):
        match = re.search(r'href="([^"]+)">' + re.escape(label) + r"</a>", page.text)
        assert match is not None
        return unescape(match.group(1))

    with TestClient(app, **opts) as client:
        assert 'href="/compare/saved"' in client.get("/jobs?triage=review_later").text
        assert "No comparison notes saved yet" in client.get("/compare/saved").text
        fields = read_form(client.get(pair))
        accepted = client.post(post, data=fields | {"note": first_note}, follow_redirects=False)
        assert accepted.status_code == 303
        # A note written by the previous version has no history table yet.
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("DROP TABLE job_user_comparison_note_history")
        listing = client.get("/compare/saved")
        assert listing.headers["cache-control"] == "no-store"
        assert "مهندس پایتون" in listing.text and "Python Knowledge Reviewer" in listing.text
        assert first_note not in listing.text
        saved_url = link(listing, "Open saved comparison")
        reopened = client.get(saved_url)
        assert first_note in reopened.text
        old_revision_form = read_form(client.get(link(reopened, "Write new revision")))
        ordinary_form = read_form(reopened)
        assert client.post(
            post, data=ordinary_form | {"new_revision": "true", "note": second_note}
        ).status_code == 409

        _revise_source(db)
        assert client.post(post, data=old_revision_form | {"note": second_note}).status_code == 409
        changed = client.get(saved_url)
        assert first_note in changed.text and "Saved source revision #1 · Changed" in changed.text
        assert f'action="{post}"' not in changed.text

        current_form = client.get(link(changed, "Write new revision"))
        assert first_note in current_form.text and "Save new revision" in current_form.text
        assert "Source revision #3" in current_form.text
        form = read_form(current_form)
        assert form["new_revision"] == "true"
        accepted = client.post(post, data=form | {"note": second_note}, follow_redirects=False)
        assert accepted.status_code == 303
        assert client.post(post, data=form | {"note": "Replay"}).status_code == 409
        latest = client.get(saved_url)
        assert "Note revision 2" in latest.text and second_note in latest.text
        assert "Saved source revision #3 · Current" in latest.text
        earlier_url = link(latest, "Open note revision 1")
        earlier = client.get(earlier_url)
        assert first_note in earlier.text and second_note not in earlier.text
        assert "Saved source revision #1 · Changed" in earlier.text
        assert f'action="{post}"' not in earlier.text

        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("DELETE FROM job_detail_versions WHERE id = 1")
        missing = client.get(earlier_url)
        assert first_note in missing.text and "Saved source revision #1 · Missing" in missing.text
        assert tuple(workflow.get_state(job) for job in ("fa01", "en02")) == states
        (task,) = workflow.list_review_tasks("fa01")
        assert task.done and task.created_source_version_id == 1
        assert not app.state.operations.recent()

    with TestClient(build_runtime_app(settings, personal_evidence_enabled=False), **opts) as c:
        assert c.get("/compare/saved").status_code == 404
        assert c.get(earlier_url).status_code == 404
        assert second_note not in c.get(pair).text
    with TestClient(app, base_url=base, client=("192.0.2.1", 50000)) as client:
        assert client.get("/compare/saved").status_code == 403
        assert client.get(earlier_url).status_code == 403


def test_private_task_due_date_boundaries_demo(tmp_path: Path, monkeypatch):
    import re
    import sqlite3
    from contextlib import closing
    from dataclasses import replace
    from datetime import date

    import jobhunter.web.queries as queries

    db = tmp_path / "fabricated.sqlite3"
    _seed_shortlist_comparison(db)
    workflow = JobWorkflowStore(db)
    inherited = workflow.add_review_task("fa01", "Fabricated legacy task")
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("ALTER TABLE job_user_review_tasks DROP COLUMN due_date")

    store = JobHunterStore(db)
    posting = store.get_job("new03")
    assert posting is not None
    store.record_job_detail(
        job_posting_id=posting.id,
        fetched_at=datetime(2026, 12, 31, 12, tzinfo=UTC),
        requested_url=posting.canonical_url,
        final_url=posting.canonical_url,
        status_code=200,
        content_sha256="fabricated-deadline-content",
        semantic_sha256="fabricated-deadline-fields",
        evidence_path=tmp_path / "unopened.html",
        metadata_path=tmp_path / "unopened.json",
        parser_version="jobinja-detail-v2",
        parse_status="parsed",
        fields={"title": "Fabricated deadline · مهلت نمونه", "valid_through": "2027-01-01"},
    )
    day = date(2027, 1, 1)
    monkeypatch.setattr(queries, "task_review_date", lambda: day)
    settings = _settings(db)
    app = build_runtime_app(settings)
    base = "http://127.0.0.1"
    opts = {"base_url": base, "client": ("127.0.0.1", 50000)}
    token = {"csrf_token": app.state.csrf_token}

    def add(client, job, text, due_date):
        return client.post(
            f"/jobs/{job}/review-tasks",
            data=token | {"task_text": text, "due_date": due_date},
            follow_redirects=False,
        )

    def task_rows(job):
        return {task.id: task for task in workflow.list_review_tasks(job)}

    def due_jobs(client, bucket):
        result = client.get(f"/jobs?triage=review_later&due={bucket}")
        assert result.status_code == 200
        return re.findall(
            r'form="shortlist-compare" name="job" value="([^"]+)"', result.text
        )

    with TestClient(app, **opts) as client:
        assert task_rows("fa01")[inherited].due_date is None
        old_date = add(client, "fa01", "بازبینی کد · Review the example", "2026-12-31")
        next_date = add(client, "fa01", "تمرین پایتون · Practice Python", "2027-01-02")
        assert old_date.status_code == next_date.status_code == 303
        assert add(client, "en02", "Review SQL · بررسی شرایط", "2027-01-01").status_code == 303
        assert add(client, "new03", "Keep undated", "").status_code == 303
        assert add(client, "new03", "Completed old task", "2026-12-30").status_code == 303
        undated, completed = tuple(task_rows("new03").values())
        assert undated.due_date is None
        workflow.update_review_task("new03", completed.id, completed.revision, action="done")
        assert add(client, "new03", "Bad calendar date", "2027-02-29").status_code == 422
        assert add(client, "new03", "Bad date format", "20270101").status_code == 422
        assert len(task_rows("new03")) == 2

        dashboard = client.get("/")
        panel = dashboard.text.split('aria-labelledby="daily-task-dates-heading"', 1)[1]
        panel = panel.split("</section>", 1)[0]
        assert "2027-01-01" in panel
        assert re.findall(r'class="daily-review-count">(\d+)</strong>', panel) == ["1", "1", "1"]
        assert due_jobs(client, "overdue") == ["fa01"]
        assert due_jobs(client, "today") == ["en02"]
        assert due_jobs(client, "upcoming") == ["fa01"]

        future = next(task for task in task_rows("fa01").values() if task.due_date == "2027-01-02")
        source_version = future.current_source_version_id
        assert source_version is not None
        workflow.review_task_against_source("fa01", future.id, future.revision, source_version)
        before = task_rows("fa01")[future.id]
        path = f"/jobs/fa01/review-tasks/{future.id}"
        assert "Change or clear due date" in client.get("/jobs/fa01").text
        data = token | {"revision": before.revision, "task_action": "due_date", "due_date": ""}
        assert client.post(path, data=data, follow_redirects=False).status_code == 303
        after = task_rows("fa01")[future.id]
        assert after == replace(
            before, due_date=None, revision=before.revision + 1, updated_at=after.updated_at
        )
        assert client.post(path, data=data | {"due_date": "2027-01-04"}).status_code == 409
        assert due_jobs(client, "upcoming") == []

        day = date(2027, 1, 2)
        assert set(due_jobs(client, "overdue")) == {"fa01", "en02"}
        assert due_jobs(client, "today") == []
        assert not app.state.operations.recent()

    with TestClient(build_runtime_app(settings, personal_evidence_enabled=False), **opts) as c:
        assert "daily-task-dates-heading" not in c.get("/").text
        assert c.get("/jobs?triage=review_later&due=today").status_code == 404
        assert c.post(path, data=data).status_code == 404
    with TestClient(app, base_url=base, client=("192.0.2.1", 50000)) as client:
        assert client.get("/jobs?triage=review_later&due=today").status_code == 403
        assert client.post(path, data=data).status_code == 403


def test_private_employer_deadline_demo(tmp_path: Path):
    import re
    import sqlite3
    from contextlib import closing

    db = tmp_path / "fabricated.sqlite3"
    _seed_shortlist_comparison(db)
    store = JobHunterStore(db)
    workflow = JobWorkflowStore(db)
    task_id = workflow.add_review_task(
        "fa01", "بازبینی خصوصی · Private task", due_date="2027-01-03"
    )
    workflow.update_review_task("fa01", task_id, 1, action="done")
    states = tuple(workflow.get_state(job) for job in ("fa01", "en02"))

    def capture(job_id, title, source_text, due_date, version):
        posting = store.get_job(job_id)
        assert posting is not None
        return store.record_job_detail(
            job_posting_id=posting.id,
            fetched_at=datetime(2026, 12, 31, 12, tzinfo=UTC),
            requested_url=posting.canonical_url,
            final_url=posting.canonical_url,
            status_code=200,
            content_sha256=f"fabricated-deadline-content-{version}",
            semantic_sha256=f"fabricated-deadline-fields-{version}",
            evidence_path=tmp_path / "unopened.html",
            metadata_path=tmp_path / "unopened.json",
            parser_version="jobinja-detail-v2",
            parse_status="parsed",
            fields={"title": title, "description": source_text, "valid_through": due_date},
        ).version_id

    fa_title = "مهندس آزمایشی · Fabricated developer"
    en_title = "Fabricated reviewer · بازبین آزمایشی"
    first_fa = capture("fa01", fa_title, "مهلت کارفرما 2027-01-06", "2027-01-06", "fa1")
    first_en = capture("en02", en_title, "Apply by 2027-01-08", "2027-01-08", "en1")
    settings = _settings(db)
    app = build_runtime_app(settings)
    base = "http://127.0.0.1"
    opts = {"base_url": base, "client": ("127.0.0.1", 50000)}
    fa_url = "/jobs/fa01/employer-deadline"
    en_url = "/jobs/en02/employer-deadline"
    view = "/employer-deadlines"

    def read_form(page):
        return dict(re.findall(r'type="hidden" name="([^"]+)" value="([^"]+)"', page.text))

    with TestClient(app, **opts) as client:
        shortlist = client.get("/jobs?triage=review_later")
        assert f'href="{view}"' in shortlist.text
        assert "No employer deadlines recorded" in client.get(view).text
        assert f'href="{fa_url}"' in client.get("/jobs/fa01").text
        fa = client.get(fa_url)
        en = client.get(en_url)
        assert fa.status_code == en.status_code == 200 and fa.headers["cache-control"] == "no-store"
        assert "مهلت کارفرما 2027-01-06" in fa.text and "Apply by 2027-01-08" in en.text
        assert 'name="deadline_date" id="employer-deadline" required value=""' in fa.text
        fa_form = read_form(fa) | {"deadline_date": "2027-01-06", "action": "save"}
        en_form = read_form(en) | {"deadline_date": "2027-01-08", "action": "save"}
        assert client.post(fa_url, data=fa_form | {"csrf_token": "bad"}).status_code == 403
        invalid_date = client.post(fa_url, data=fa_form | {"deadline_date": "2027-02-29"})
        assert invalid_date.status_code == 422
        assert client.post(fa_url, data=fa_form, follow_redirects=False).status_code == 303
        assert client.post(en_url, data=en_form, follow_redirects=False).status_code == 303
        listing = client.get(view)
        assert fa_title in listing.text and en_title in listing.text
        assert f"Revision #{first_fa}" in listing.text and f"Revision #{first_en}" in listing.text
        assert "2027-01-03" not in listing.text

        stale = read_form(client.get(fa_url)) | {"deadline_date": "2027-01-07", "action": "save"}
        second_fa = capture(
            "fa01", fa_title, "مهلت اصلاح‌شده 2027-01-09 · Apply by 9 Jan", "2027-01-09", "fa2"
        )
        assert client.post(fa_url, data=stale).status_code == 409
        listing = client.get(view)
        assert "Changed source · Recheck" in listing.text and "2027-01-06" in listing.text
        assert "2027-01-09" not in listing.text
        fresh = client.get(fa_url)
        assert 'name="deadline_date" id="employer-deadline" required value=""' in fresh.text
        correction = read_form(fresh) | {"deadline_date": "2027-01-09", "action": "save"}
        assert client.post(fa_url, data=correction, follow_redirects=False).status_code == 303
        record = workflow.get_employer_deadline("fa01")
        assert record is not None
        assert (record.date, record.source_version_id, record.context) == (
            "2027-01-09", second_fa, "Current source"
        )
        assert client.post(fa_url, data=correction).status_code == 409

        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("DELETE FROM job_detail_versions WHERE id = ?", (first_en,))
        missing = client.get(view)
        assert "Missing source · Recheck" in missing.text and "2027-01-08" in missing.text
        clear = read_form(client.get(en_url)) | {"action": "clear"}
        assert client.post(en_url, data=clear, follow_redirects=False).status_code == 303
        assert en_title not in client.get(view).text
        assert tuple(workflow.get_state(job) for job in ("fa01", "en02")) == states
        (task,) = workflow.list_review_tasks("fa01")
        assert task.done and task.due_date == "2027-01-03"
        assert not app.state.operations.recent()

    with TestClient(build_runtime_app(settings, personal_evidence_enabled=False), **opts) as c:
        assert c.get(view).status_code == 404 and c.post(fa_url, data=correction).status_code == 404
        assert "Employer deadlines" not in c.get("/jobs?triage=review_later").text
    with TestClient(app, base_url=base, client=("192.0.2.1", 50000)) as client:
        assert client.get(view).status_code == 403
        assert client.post(fa_url, data=correction).status_code == 403


def test_private_posting_activity_history_demo(tmp_path: Path):
    from jobhunter.job_workflow import employer_deadline_token

    db = tmp_path / "fabricated.sqlite3"
    _seed_shortlist_comparison(db)
    store = JobHunterStore(db)
    workflow = JobWorkflowStore(db)
    task_id = workflow.add_review_task(
        "fa01", "بازبینی خصوصی · Private task", due_date="2027-01-03"
    )
    workflow.update_review_task("fa01", task_id, 1, action="done")
    detail = store.get_latest_job_detail("fa01")
    assert detail is not None and detail.version_id is not None
    key = b"fabricated-activity-test-key"
    deadline_token = employer_deadline_token(
        key, "fa01", 0, (detail.version_id, detail.content_sha256, detail.semantic_sha256)
    )
    workflow.set_employer_deadline(
        "fa01", "2027-01-09", revision=0, token=deadline_token, key=key
    )
    original_state = workflow.get_state("fa01")
    original_tasks = workflow.list_review_tasks("fa01")
    original_deadline = workflow.get_employer_deadline("fa01")
    settings = _settings(db)
    app = build_runtime_app(settings)
    opts = {"base_url": "http://127.0.0.1", "client": ("127.0.0.1", 50000)}
    route = "/jobs/fa01/activity"
    other = "/jobs/en02/activity"
    auth = {"csrf_token": app.state.csrf_token}
    first = {"activity_date": "2027-01-03", "text": "آماده‌سازی انجام شد · Prepared <fabricated>"}
    second = {"activity_date": "2027-01-04", "text": "مصاحبه هماهنگ شد · Interview scheduled"}
    correction = {"activity_date": "2027-01-05", "text": "زمان اصلاح شد · Interview rescheduled"}

    with TestClient(app, **opts) as client:
        assert f'href="{route}"' in client.get("/jobs/fa01").text
        empty = client.get(route)
        assert empty.status_code == 200 and empty.headers["cache-control"] == "no-store"
        assert "No activity recorded" in empty.text and "takes no action on them" in empty.text
        assert 'name="activity_date" type="date" value="" required' in empty.text
        assert client.post(route, data=first | {"csrf_token": "bad"}).status_code == 403
        assert client.post(
            route, data=auth | first | {"activity_date": "2027-02-29"}
        ).status_code == 422
        assert client.post(route, data=auth | first | {"text": " "}).status_code == 422
        assert workflow.posting_activity("fa01").histories == ()

        prepared = client.post(route, data=auth | first, follow_redirects=False)
        scheduled = client.post(route, data=auth | second, follow_redirects=False)
        assert prepared.status_code == scheduled.status_code == 303
        assert scheduled.headers["location"].startswith(f"{route}#activity-")
        scheduled_id = int(scheduled.headers["location"].rsplit("-", 1)[1])
        page = client.get(route)
        assert "آماده‌سازی انجام شد · Prepared &lt;fabricated&gt;" in page.text
        assert "<fabricated>" not in page.text
        assert page.text.index(second["text"]) < page.text.index("Prepared &lt;fabricated&gt;")
        assert "No activity recorded" in client.get(other).text

        change = auth | correction | {"corrects_id": scheduled_id}
        assert client.post(other, data=change).status_code == 404
        assert client.post(route, data=change, follow_redirects=False).status_code == 303
        assert client.post(route, data=change).status_code == 409
        corrected = client.get(route)
        assert "2027-01-05</time> · Corrected entry" in corrected.text
        assert "2027-01-04</time> · Original entry" in corrected.text
        assert correction["text"] in corrected.text and second["text"] in corrected.text
        assert corrected.text.count("Earlier versions (1)") == 1
        latest, earlier = workflow.posting_activity("fa01").histories
        assert [(row.activity_date, row.text) for row in latest] == [
            (second["activity_date"], second["text"]),
            (correction["activity_date"], correction["text"]),
        ]
        assert latest[-1].corrects_id == scheduled_id and earlier[0].text == first["text"]
        assert workflow.get_state("fa01") == original_state
        assert workflow.list_review_tasks("fa01") == original_tasks
        assert workflow.get_employer_deadline("fa01") == original_deadline
        assert not app.state.operations.recent()

    with TestClient(build_runtime_app(settings, personal_evidence_enabled=False), **opts) as c:
        assert c.get(route).status_code == 404 and c.post(route, data=change).status_code == 404
        assert "Activity history" not in c.get("/jobs/fa01").text
    with TestClient(app, base_url="http://127.0.0.1", client=("192.0.2.1", 50000)) as client:
        assert client.get(route).status_code == 403
        assert client.post(route, data=change).status_code == 403


def test_private_saved_posting_activity_demo(tmp_path: Path, monkeypatch):
    from datetime import date

    import jobhunter.web.app as web_app

    class DemoDate(date):
        @classmethod
        def today(cls):
            return cls(2027, 1, 1)

    monkeypatch.setattr(web_app, "date", DemoDate)
    db = tmp_path / "fabricated.sqlite3"
    _seed_shortlist_comparison(db)
    workflow = JobWorkflowStore(db)
    original = workflow.record_posting_activity(
        "fa01", "2026-12-27", "تاریخ اولیه · Fabricated previous date"
    )
    corrected_id = workflow.record_posting_activity(
        "fa01", "2026-12-28", "تاریخ اصلاح شد · Fabricated corrected date", corrects_id=original
    )
    moved_out = workflow.record_posting_activity(
        "fa01", "2027-01-02", "زمان اولیه · Fabricated old interview day"
    )
    workflow.record_posting_activity(
        "fa01", "2027-01-04", "زمان جدید · Fabricated new interview day", corrects_id=moved_out
    )
    english_id = workflow.record_posting_activity(
        "en02", "2027-01-03", "Prepared examples · نمونه‌های تمرینی"
    )
    workflow.record_posting_activity("new03", "2027-01-01", "Fabricated unsaved activity")
    workflow.set_shortlisted("new03", shortlisted=False)
    initial = workflow.posting_activity("fa01")

    app = build_runtime_app(_settings(db))
    base = "http://127.0.0.1"
    opts = {"base_url": base, "client": ("127.0.0.1", 50000)}
    route = "/saved-activity"
    with TestClient(app, **opts) as client:
        assert f'href="{route}"' in client.get("/jobs?triage=review_later").text

        def no_initialize(*args, **kwargs):
            pytest.fail("The activity overview must not initialize or write storage.")

        with monkeypatch.context() as guard:
            guard.setattr(JobWorkflowStore, "initialize", no_initialize)
            weekly = client.get(route)
            assert weekly.status_code == 200 and weekly.headers["cache-control"] == "no-store"
            assert 'name="start" type="date" value="2026-12-28"' in weekly.text
            assert 'name="end" type="date" value="2027-01-03"' in weekly.text
            assert "تاریخ اصلاح شد · Fabricated corrected date" in weekly.text
            assert "Prepared examples · نمونه‌های تمرینی" in weekly.text
            assert weekly.text.index("Prepared examples") < weekly.text.index(
                "Fabricated corrected"
            )
            assert f'href="/jobs/fa01/activity#activity-{corrected_id}"' in weekly.text
            assert f'href="/jobs/en02/activity#activity-{english_id}"' in weekly.text
            assert "Recorded <time" in weekly.text and "Corrected entry" in weekly.text
            for excluded in (
                "Fabricated previous date", "Fabricated old interview day",
                "Fabricated new interview day", "Fabricated unsaved activity",
            ):
                assert excluded not in weekly.text

            future = client.get(route, params={"start": "2027-01-04", "end": "2027-01-04"})
            assert future.status_code == 200 and "Fabricated new interview day" in future.text
            assert "Prepared examples" not in future.text
            older = client.get(route, params={"end": "2026-12-27"})
            assert "No recorded activity on saved postings in this date range." in older.text
            assert "Fabricated previous date" not in older.text
            assert client.get(route, params={"start": "2027-02-29"}).status_code == 422
            assert client.get(
                route, params={"start": "2027-01-04", "end": "2027-01-03"}
            ).status_code == 422
            assert client.post(route).status_code == 405

        history = client.get("/jobs/fa01/activity")
        assert "Fabricated previous date" in history.text
        assert "Fabricated old interview day" in history.text
        assert workflow.posting_activity("fa01") == initial
        assert not app.state.operations.recent()

    settings = _settings(db)
    with TestClient(build_runtime_app(settings, personal_evidence_enabled=False), **opts) as client:
        assert client.get(route).status_code == 404
        assert f'href="{route}"' not in client.get("/jobs?triage=review_later").text
    with TestClient(app, base_url=base, client=("192.0.2.1", 50000)) as client:
        assert client.get(route).status_code == 403


def test_private_weekly_planning_demo(tmp_path: Path, monkeypatch):
    import sqlite3
    from contextlib import closing
    from datetime import date

    import jobhunter.web.app as web_app
    from jobhunter.job_workflow import employer_deadline_token

    class DemoDate(date):
        @classmethod
        def today(cls):
            return cls(2027, 1, 1)

    monkeypatch.setattr(web_app, "date", DemoDate)
    db = tmp_path / "fabricated.sqlite3"
    _seed_shortlist_comparison(db)
    store = JobHunterStore(db)
    workflow = JobWorkflowStore(db)
    prep_id = workflow.add_review_task(
        "fa01", "تمرین پایتون · Fabricated preparation", due_date="2026-12-28"
    )
    completed = workflow.add_review_task("fa01", "Fabricated completed", due_date="2027-01-01")
    workflow.update_review_task("fa01", completed, 1, action="done")
    workflow.add_review_task("en02", "Fabricated outside week", due_date="2027-01-04")
    workflow.add_review_task("en02", "Fabricated without date")
    workflow.add_review_task("new03", "Fabricated unsaved prep", due_date="2027-01-01")

    key = b"fabricated-weekly-planning-key"
    pins = {}
    for job, day in (("fa01", "2027-01-03"), ("en02", "2027-01-01")):
        detail = store.get_latest_job_detail(job)
        assert detail is not None and detail.version_id is not None
        pins[job] = detail.version_id
        token = employer_deadline_token(
            key, job, 0, (detail.version_id, detail.content_sha256, detail.semantic_sha256)
        )
        workflow.set_employer_deadline(job, day, revision=0, token=token, key=key)
    _revise_source(db)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("DELETE FROM job_detail_versions WHERE id = ?", (pins["en02"],))

    original = workflow.record_posting_activity("en02", "2027-01-01", "Fabricated earlier version")
    updated = workflow.record_posting_activity(
        "en02", "2027-01-03", "Interview scheduled · زمان ثبت شد", corrects_id=original
    )
    workflow.record_posting_activity("new03", "2027-01-02", "Fabricated unsaved activity")
    workflow.set_shortlisted("new03", shortlisted=False)
    initial = workflow.posting_activity("en02")

    settings = _settings(db)
    app = build_runtime_app(settings)
    base = "http://127.0.0.1"
    opts = {"base_url": base, "client": ("127.0.0.1", 50000)}
    route = "/weekly-planning"
    with TestClient(app, **opts) as client:
        assert f'href="{route}">Weekly planning' in client.get("/").text

        def no_initialize(*args, **kwargs):
            pytest.fail("Weekly planning must not initialize or write storage.")

        with monkeypatch.context() as guard:
            guard.setattr(JobWorkflowStore, "initialize", no_initialize)
            response = client.get(route)
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
            assert "2026-12-28</time> through" in response.text
            assert "2027-01-03</time> · Local calendar week" in response.text

            def section(marker):
                return response.text.split(f'aria-labelledby="{marker}"', 1)[1].split(
                    "</section>", 1
                )[0]

            prep = section("weekly-preparation")
            deadlines = section("weekly-deadlines")
            activity = section("weekly-activity")
            assert "تمرین پایتون · Fabricated preparation" in prep
            assert f'href="/jobs/fa01#review-task-{prep_id}"' in prep
            assert f"Changed source · Recheck · Source revision #{pins['fa01']}" in deadlines
            assert f"Missing source · Recheck · Source revision #{pins['en02']}" in deadlines
            assert 'href="/jobs/fa01/employer-deadline"' in deadlines
            assert "Interview scheduled · زمان ثبت شد" in activity
            assert f'href="/jobs/en02/activity#activity-{updated}"' in activity
            assert "2027-01-01" not in activity
            for excluded in (
                "Fabricated completed", "Fabricated outside week", "Fabricated without date",
                "Fabricated unsaved prep", "Fabricated earlier version",
                "Fabricated unsaved activity",
            ):
                assert excluded not in response.text
            assert client.post(route).status_code == 405
        assert workflow.posting_activity("en02") == initial
        assert not app.state.operations.recent()

    with TestClient(build_runtime_app(_settings(tmp_path / "empty.sqlite3")), **opts) as client:
        empty = client.get(route)
        assert empty.status_code == 200
        assert "No open preparation tasks are due this week." in empty.text
        assert "No employer deadlines are recorded for this week." in empty.text
        assert "No activity is recorded for this week." in empty.text
    with TestClient(build_runtime_app(settings, personal_evidence_enabled=False), **opts) as c:
        assert c.get(route).status_code == 404
        assert f'href="{route}"' not in c.get("/").text
    with TestClient(app, base_url=base, client=("192.0.2.1", 50000)) as client:
        assert client.get(route).status_code == 403


def test_private_set_aside_round_trip_demo(tmp_path: Path, monkeypatch):
    import sqlite3
    from contextlib import closing
    from datetime import date

    import jobhunter.job_workflow as workflow_module
    import jobhunter.web.app as web_app
    from jobhunter.job_workflow import employer_deadline_token

    class DemoDate(date):
        @classmethod
        def today(cls):
            return cls(2027, 1, 1)

    monkeypatch.setattr(web_app, "date", DemoDate)
    monkeypatch.setattr(workflow_module, "date", DemoDate)
    db = tmp_path / "fabricated.sqlite3"
    _seed_shortlist_comparison(db)
    store = JobHunterStore(db)
    workflow = JobWorkflowStore(db)
    workflow.set_shortlisted("new03", shortlisted=False)
    initial_state = workflow.get_state("fa01")
    prep = "Fabricated checklist · تمرین پایتون"
    activity = "Fabricated preparation logged · آماده‌سازی ثبت شد"
    workflow.add_review_task("fa01", prep, due_date="2027-01-01")
    completed = workflow.add_review_task("fa01", "Fabricated done task")
    workflow.update_review_task("fa01", completed, 1, action="done")
    first = workflow.record_posting_activity("fa01", "2026-12-29", "Fabricated older activity")
    workflow.record_posting_activity("fa01", "2027-01-02", activity, corrects_id=first)
    workflow.add_review_task("en02", "Fabricated active preparation", due_date="2027-01-01")
    detail = store.get_latest_job_detail("fa01")
    assert detail is not None and detail.version_id is not None
    pin = detail.version_id
    key = b"fabricated-set-aside-key"
    token = employer_deadline_token(
        key, "fa01", 0, (pin, detail.content_sha256, detail.semantic_sha256)
    )
    workflow.set_employer_deadline("fa01", "2027-01-03", revision=0, token=token, key=key)
    original_deadline = workflow.get_employer_deadline("fa01")

    def private_rows():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            return tuple(
                conn.execute(f'SELECT * FROM "{table}"').fetchall()
                for table in (
                    "job_user_review_tasks", "job_user_employer_deadlines",
                    "job_user_posting_activity",
                )
            )

    original_rows = private_rows()
    original_lifecycle = store.get_job("fa01").lifecycle_state

    # A previous-version profile can still render date views without applying the migration.
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("ALTER TABLE job_user_workflow DROP COLUMN set_aside")
    assert workflow.saved_preparation_due_dates(DemoDate.today(), DemoDate.today())
    assert workflow.list_employer_deadlines() == (original_deadline,)
    assert workflow.saved_posting_activity("", "")[0].entry.text == activity
    with closing(sqlite3.connect(db)) as conn, conn:
        assert "set_aside" not in {
            row[1] for row in conn.execute("PRAGMA table_info(job_user_workflow)")
        }

    settings = _settings(db)
    app = build_runtime_app(settings)
    opts = {"base_url": "http://127.0.0.1", "client": ("127.0.0.1", 50000)}
    set_aside = "/shortlist/set-aside"
    shortlist = "/jobs?triage=review_later"
    action = "/jobs/fa01/shortlist-planning"
    dates = ("2026-12-28", "2027-01-03")
    with TestClient(app, **opts) as client:
        csrf = app.state.csrf_token

        def move(intent):
            return client.post(
                action, data={"csrf_token": csrf, "planning_action": intent},
                follow_redirects=False,
            )

        assert "No set-aside postings" in client.get(set_aside).text
        posting_page = client.get("/jobs/fa01").text
        assert 'value="set_aside">Set aside' in posting_page
        assert client.post(action, data={"csrf_token": "invalid", "planning_action": "set_aside"}
                           ).status_code == 403
        assert client.post("/jobs/new03/shortlist-planning", data={
            "csrf_token": csrf, "planning_action": "set_aside",
        }).status_code == 409
        assert not workflow.get_state("fa01").set_aside
        assert prep in client.get("/weekly-planning").text

        assert move("set_aside").status_code == 303
        assert move("set_aside").status_code == 303
        assert workflow.get_state("fa01").set_aside
        assert private_rows() == original_rows
        _revise_source(db)

        aside = client.get(set_aside)
        assert aside.status_code == 200 and aside.headers["cache-control"] == "no-store"
        assert "مهندس ارشد پایتون" in aside.text
        assert "Python Knowledge Reviewer" not in aside.text
        assert 'value="bring_back"' in aside.text
        assert 'href="/jobs/fa01"' not in client.get(shortlist).text
        assert 'href="/jobs/fa01"' not in client.get(shortlist + "&due=today").text

        week = client.get("/weekly-planning").text
        assert "Fabricated active preparation" in week
        assert prep not in week and activity not in week and 'href="/jobs/fa01/' not in week
        assert not workflow.saved_posting_activity(*dates)
        assert "مهندس ارشد پایتون" not in client.get("/employer-deadlines").text
        assert activity not in client.get("/saved-activity").text
        page = client.get("/jobs/fa01").text
        assert "Dates stay here, outside active planning" in page and prep in page
        deadline = client.get("/jobs/fa01/employer-deadline").text
        assert "Changed source · Recheck" in deadline and f"Source revision #{pin}" in deadline
        history = client.get("/jobs/fa01/activity").text
        assert "outside active planning" in history and activity in history
        assert "Fabricated older activity" in history
        assert private_rows() == original_rows

        assert move("bring_back").status_code == 303
        assert workflow.get_state("fa01") == initial_state
        assert private_rows() == original_rows
        assert store.get_job("fa01").lifecycle_state == original_lifecycle
        assert "No set-aside postings" in client.get(set_aside).text
        assert 'href="/jobs/fa01"' in client.get(shortlist + "&due=today").text
        week = client.get("/weekly-planning").text
        assert prep in week and activity in week
        assert f"Changed source · Recheck · Source revision #{pin}" in week
        assert "Fabricated older activity" not in week
        assert not app.state.operations.recent()

    with TestClient(build_runtime_app(settings, personal_evidence_enabled=False), **opts) as c:
        assert c.get(set_aside).status_code == 404
        assert c.post(action, data={"csrf_token": csrf, "planning_action": "set_aside"}
                      ).status_code == 404
    with TestClient(app, base_url=opts["base_url"], client=("192.0.2.1", 50000)) as c:
        assert c.get(set_aside).status_code == 403
        assert c.post(action, data={"csrf_token": csrf, "planning_action": "set_aside"}
                      ).status_code == 403


def test_set_aside_deadline_context_demo(tmp_path: Path, monkeypatch):
    import sqlite3
    from contextlib import closing
    from datetime import date

    import jobhunter.web.app as web_app
    from jobhunter.job_workflow import employer_deadline_token

    class DemoDate(date):
        @classmethod
        def today(cls):
            return cls(2027, 1, 1)

    monkeypatch.setattr(web_app, "date", DemoDate)
    db = tmp_path / "fabricated.sqlite3"
    _seed_shortlist_comparison(db)
    store = JobHunterStore(db)
    workflow = JobWorkflowStore(db)
    key = b"fabricated-set-aside-deadline-key"
    pins = {}
    for job, day in (("fa01", "2027-01-02"), ("en02", "2027-01-03")):
        detail = store.get_latest_job_detail(job)
        assert detail is not None and detail.version_id is not None
        pins[job] = detail.version_id
        token = employer_deadline_token(
            key, job, 0, (detail.version_id, detail.content_sha256, detail.semantic_sha256)
        )
        workflow.set_employer_deadline(job, day, revision=0, token=token, key=key)
    for job in ("fa01", "en02", "new03"):
        workflow.set_shortlist_aside(job, set_aside=True)
    _revise_source(db)

    def posting_card(html, job):
        return html.split(f'<h2><a href="/jobs/{job}">', 1)[1].split("</li>", 1)[0]

    app = build_runtime_app(_settings(db))
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        route = "/shortlist/set-aside"
        response = client.get(route)
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        stale = posting_card(response.text, "fa01")
        assert "مهندس ارشد پایتون" in stale
        assert 'Saved employer deadline <time datetime="2027-01-02">2027-01-02</time>' in stale
        assert "Changed source" in stale
        assert 'href="/jobs/fa01/employer-deadline">Recheck deadline source</a>' in stale
        assert 'value="bring_back"' in stale
        current = posting_card(response.text, "en02")
        assert "Python Knowledge Reviewer" in current
        assert 'Saved employer deadline <time datetime="2027-01-03">2027-01-03</time>' in current
        assert "Current source" in current and "Recheck deadline source" not in current
        absent = posting_card(response.text, "new03")
        assert "No employer deadline recorded." in absent and "<time" not in absent

        old = client.get("/jobs/fa01/employer-deadline").text
        assert f"Source revision #{pins['fa01']}" in old and "Changed source · Recheck" in old
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("DELETE FROM job_detail_versions WHERE id = ?", (pins["en02"],))
        missing = posting_card(client.get(route).text, "en02")
        assert 'datetime="2027-01-03"' in missing and "Missing source" in missing
        assert 'href="/jobs/en02/employer-deadline">Recheck deadline source</a>' in missing

        for active_route in ("/employer-deadlines", "/weekly-planning"):
            html = client.get(active_route).text
            assert 'href="/jobs/fa01/employer-deadline"' not in html
            assert 'href="/jobs/en02/employer-deadline"' not in html
        assert not app.state.operations.recent()
