from __future__ import annotations

import json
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

_CURRENT_PROVIDER = "lm-studio-translation-v2"
_FA_DESCRIPTION = "دانش پایتون الزامی است"
_EN_DESCRIPTION = "Knowledge of Python is required."
_SPARSE_EXPORT_ONLY = {"requirements": [{"concept": "Python", "strength": "required"}]}
_ENGLISH_RESPONSE_MODELS = {
    20: JobAnalysisResponseV20,
    21: JobAnalysisResponseV21,
    23: JobAnalysisResponseV23,
    28: JobAnalysisResponseV27,
    30: JobAnalysisResponseV30,
}


def _structured_requirement(fields, *, version: int):
    original = version == 9
    requirement = {
        "concept": "دانش پایتون" if original else "Python knowledge",
        "depth_signal": None,
        "requirement_type": "required",
        "concept_type": "knowledge",
        "evidence": fields["description"],
        "confidence": "high",
        "rationale": "",
    }
    if version >= 21:
        requirement["item_excerpt"] = fields["description"]
    return {
        "role_purpose": [],
        "responsibilities": [],
        "requirements": [requirement],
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
    # This qualification-only fixture deliberately has no duty coverage plan.
    # It does not purport to exercise dense or partitioned historical planners.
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


def _seed_source(database_path: Path) -> tuple[int, dict[str, object]]:
    store = JobHunterStore(database_path)
    store.initialize()
    now = datetime(2026, 8, 16, 18, 0, tzinfo=UTC)
    posting = store.upsert_job(
        job=DiscoveredJobLink(
            source_job_id="fa01",
            company_slug="example-company",
            canonical_url="https://jobinja.ir/companies/example-company/jobs/fa01",
            observed_text="مهندس پایتون",
        ),
        observed_at=now,
    )
    fields: dict[str, object] = {
        "language": "fa",
        "parser_version": "jobinja-detail-v2",
        "title": "مهندس پایتون",
        "description": _FA_DESCRIPTION,
    }
    detail = store.record_job_detail(
        job_posting_id=posting.job_posting_id,
        fetched_at=now,
        requested_url="https://jobinja.ir/companies/example-company/jobs/fa01",
        final_url="https://jobinja.ir/companies/example-company/jobs/fa01",
        status_code=200,
        content_sha256="content-1",
        semantic_sha256="semantic-1",
        evidence_path=Path("/private/local/evidence/fa01.html"),
        metadata_path=Path("/private/local/evidence/fa01.json"),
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
) -> None:
    """Seed through storage APIs; only the named negative controls bypass conformance."""
    detail_id, source_fields = _seed_source(database_path)
    now = datetime(2026, 8, 16, 18, 5, tzinfo=UTC)

    translation_store = TranslationStore(database_path)
    source = translation_store.latest_source_version("fa01")
    assert source is not None
    projection = build_english_projection(
        source_fields,
        translations={"مهندس پایتون": "Python Engineer", _FA_DESCRIPTION: _EN_DESCRIPTION},
    )
    require_translation_integrity(source_fields, projection)
    translation_id = translation_store.record_artifact(
        source=source,
        target_language="en",
        provider_name=provider_name,
        provider_model="translation-model",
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
            "fa01",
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
        evidence_path=Path("/private/local/evidence/fa01-v2.html"),
        metadata_path=Path("/private/local/evidence/fa01-v2.json"),
        parser_version="jobinja-detail-v2",
        parse_status="parsed",
        fields={
            "language": "fa",
            "parser_version": "jobinja-detail-v2",
            "title": "مهندس ارشد پایتون",
            "description": "نسخه جدید آگهی",
        },
    )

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
