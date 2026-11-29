"""Pinned schedule adapter binding for isolated, non-comparative rehearsals."""

from __future__ import annotations

import json
import shutil
import sqlite3
from contextlib import closing

from jobhunter.p16_lab import (
    OfflineRun,
    canonical,
    checked_path,
    digest,
    file_digest,
    publish_new,
)
from jobhunter.p16_lab_a0 import FrozenProjection
from jobhunter.p16_lab_inputs import BoundCase, bind_cell
from jobhunter.p16_lab_qualification import pinned_artifacts
from jobhunter.translation_store import TranslationStore


def bind_rehearsal(run: OfflineRun, cell: dict):
    if not run.diagnostic_only or run.rehearsal_cell != cell["cell_id"] or run.cells != (cell,):
        raise ValueError("isolated scheduled rehearsal required")
    spec, bound = bind_cell(cell["cell_id"], run.root)
    if spec != cell:
        raise ValueError("cell identity mismatch")
    role = "M1" if cell["model_role"] == "challenger" else cell["model_role"]
    artifact = pinned_artifacts(run.root)[role]
    if run.models[cell["model_role"]] != artifact["key"]:
        raise ValueError("model role mismatch")
    record = {
        "cell": spec,
        "actual_experiment_cell": False,
        "authority": "candidate_only",
        "model_role": role,
        "model_key": artifact["key"],
        "artifact_sha256": artifact["sha256"],
        "selection_sha256": bound.selection_sha256,
        "snapshot_group": bound.snapshot_group,
        "snapshot_sha256": bound.snapshot_sha256,
        "source_version": bound.source.job_detail_version_id,
        "source_semantic_sha256": bound.source.semantic_sha256,
        "source_fields_sha256": digest(canonical(bound.source.fields)),
        "original_html_sha256": bound.original_html_sha256,
        "projection_id": bound.projection.id,
        "projection_sha256": bound.projection.translation_sha256,
        "projection_model": bound.projection.provider_model,
        "execution_identity": run.execution,
    }
    data = canonical(record)
    publish_new(run.path / "scheduled-binding.json", data)
    run.event(
        "scheduled_rehearsal_bound",
        cell_id=cell["cell_id"],
        binding_sha256=digest(data),
        actual_experiment_cell=False,
    )
    return bound


def prepare_a0(run: OfflineRun, bound: BoundCase):
    """Private clone, exact current source association, no cache or translation."""
    frozen = run.clone_snapshot(bound.snapshot_group)
    database = checked_path(run.path, "working.sqlite3")
    with frozen.open("rb") as src, database.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    if file_digest(database) != bound.snapshot_sha256:
        raise ValueError("working snapshot mismatch")
    store = TranslationStore(database)
    source = store.latest_source_version(bound.source.source_job_id)
    if source != bound.source:
        raise ValueError("frozen source not current in isolated snapshot")
    a = bound.projection
    projection = FrozenProjection(
        store,
        {
            "translation_id": a.id,
            "source_version": source.job_detail_version_id,
            "source_semantic_sha256": source.semantic_sha256,
            "translation_sha256": a.translation_sha256,
            "translation_model": a.provider_model,
        },
    )
    if projection.current_artifact(source.source_job_id) != a:
        raise ValueError("projection differs from frozen binding")
    return database, source.source_job_id, projection, []


def retained_replies(run: OfflineRun, bound: BoundCase):
    """Only replay matching retained M0 failures; never attribute to challenger."""
    if bound.snapshot_group != "nov23" or run.cells[0]["model_role"] != "M0":
        return []
    from jobhunter.p16_lab import SNAPSHOTS

    path = checked_path(run.root, SNAPSHOTS[bound.snapshot_group])
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        replies = [
            r[0]
            for r in db.execute(
                """SELECT d.completion_text FROM job_analysis_failure_diagnostics d
               JOIN job_analysis_attempts a ON a.id=d.attempt_id
               WHERE a.job_detail_version_id=? AND a.model=?
                 AND a.prompt_version='job-analysis-english-v30' AND a.outcome='failed'
               ORDER BY d.id""",
                (bound.source.job_detail_version_id, run.models["M0"]),
            )
        ]
    if file_digest(path) != bound.snapshot_sha256 or len(replies) != 2:
        raise ValueError("retained replay inventory changed")
    if not all(isinstance(json.loads(r), dict) for r in replies):
        raise ValueError("invalid retained reply")
    run.event("scheduled_retained_replies", sha256=[digest(r.encode()) for r in replies])
    return replies


def verify_scheduled_result(root, path, cell, report, rows):
    """Rebind source/model selection and verify published outcome with journal."""
    try:
        spec, bound = bind_cell(cell["cell_id"], root)
        role = "M1" if spec["model_role"] == "challenger" else spec["model_role"]
        artifact = pinned_artifacts(root)[role]
        binding = checked_path(path, "scheduled-binding.json")
        record = json.loads(binding.read_bytes())
        result_file = checked_path(path, "scheduled-result.json")
        result = json.loads(result_file.read_bytes())
        be = [r for r in rows if r["event"] == "scheduled_rehearsal_bound"]
        re = [r for r in rows if r["event"] == "scheduled_result_published"]
        starts = [r for r in rows if r["event"] == "cell_started"]
        receipt = json.loads(checked_path(path, "receipt.json").read_bytes())
        if not (
            len(be) == len(re) == len(starts) == 1
            and spec == cell == record["cell"]
            and starts[0]["cell_id"] == cell["cell_id"] == report["scheduled_cell"]
            and receipt["rehearsal_cell"] == cell["cell_id"]
            and receipt["actual_experiment_cells_executed"] == 0
            and be[0]["binding_sha256"] == file_digest(binding) == result["binding_sha256"]
            and re[0]["result_sha256"] == file_digest(result_file)
            and record["model_role"] == role
            and record["model_key"] == artifact["key"]
            and record["artifact_sha256"] == artifact["sha256"]
            and record["selection_sha256"] == bound.selection_sha256
            and record["snapshot_sha256"] == bound.snapshot_sha256
            and record["source_version"] == bound.source.job_detail_version_id
            and record["source_semantic_sha256"] == bound.source.semantic_sha256
            and record["source_fields_sha256"] == digest(canonical(bound.source.fields))
            and record["original_html_sha256"] == bound.original_html_sha256
            and record["projection_id"] == bound.projection.id
            and record["projection_sha256"] == bound.projection.translation_sha256
            and record["actual_experiment_cell"] is False
            and result["actual_experiment_cell"] is False
            and result["authority"] == "candidate_only"
            and report["denied_operations"] == 0
            and all(
                result[k] == report[k]
                for k in (
                    "stopped",
                    "generation_reservations",
                    "control_reservations",
                    "error_type",
                    "a0_result",
                    "a0_storage",
                    "a1_result",
                    "a2_result",
                )
            )
        ):
            return False
        if spec["architecture"] == "A0":
            storage = result["a0_storage"]
            if not (
                storage["integrity"]
                and storage["foreign_keys"]
                and storage["frozen_preserved"]
                and storage["working_sha256"] == file_digest(checked_path(path, "working.sqlite3"))
                and verify_a0_storage(path, bound, artifact["key"], result["a0_result"])
            ):
                return False
        elif spec["architecture"] == "A1" and result["a1_result"] is not None:
            candidate = json.loads(checked_path(path, "a1-candidate.json").read_bytes())
            if (
                candidate["source"]["job_detail_version_id"] != bound.source.job_detail_version_id
                or candidate["source"]["source_job_id"] != bound.source.source_job_id
                or candidate["source"]["semantic_sha256"] != bound.source.semantic_sha256
                or candidate["source"]["fields_sha256"] != record["source_fields_sha256"]
                or candidate["projection"]["artifact_id"] != bound.projection.id
                or candidate["projection"]["translation_sha256"]
                != bound.projection.translation_sha256
                or candidate["model"] != artifact["key"]
                or candidate["actual_experiment_cell"] is not False
                or candidate["semantic_review_status"] != "pending"
            ):
                return False
        elif spec["architecture"] == "A2":
            packet = json.loads(checked_path(path, "a2-packet.json").read_bytes())
            from jobhunter.p16_lab_a2_context import verify_packet

            verify_packet(packet, bound, expected_language=spec["language"])
            manifest = json.loads(checked_path(path, "a2-manifest.json").read_bytes())
            plan = json.loads(checked_path(path, "a2-plan.json").read_bytes())
            for req in plan["requests"]:
                n = req["scope"]["request_ordinal"]
                body = json.loads(checked_path(path, f"a2-{n:02d}-request.json").read_bytes())
                if (
                    body["model"] != artifact["key"]
                    or req["fit"]["artifact_sha256"] != artifact["sha256"]
                ):
                    return False
            if manifest["execution_identity"] != record["execution_identity"]:
                return False
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def verify_a0_storage(path, bound, model, result):
    """Compare historical rows and exact new attempt/artifact in private clone."""
    frozen = checked_path(path, f"{bound.snapshot_group}.sqlite3")
    working = checked_path(path, "working.sqlite3")
    if file_digest(frozen) != bound.snapshot_sha256:
        return False
    for suffix in ("-wal", "-journal"):
        sidecar = working.with_name(working.name + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            return False
    with (
        closing(sqlite3.connect(frozen.as_uri() + "?mode=ro&immutable=1", uri=True)) as old,
        closing(sqlite3.connect(working.as_uri() + "?mode=ro&immutable=1", uri=True)) as new,
    ):
        for db in (old, new):
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
        for table in ("job_postings", "job_detail_versions", "job_translation_artifacts"):
            if (
                old.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
                != new.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
            ):
                return False
        for table in ("job_analysis_artifacts", "job_analysis_attempts"):
            before = old.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
            after = new.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
            # Compare every pre-existing column (store may add compatible columns).
            if len(after) < len(before) or any(
                any(a[k] != b[k] for k in list(b.keys()))
                for a, b in zip(after[: len(before)], before, strict=True)
            ):
                return False
            added = after[len(before) :]
            if table == "job_analysis_attempts":
                if len(added) != 1:
                    return False
                a = added[0]
                if (
                    a["job_detail_version_id"] != bound.source.job_detail_version_id
                    or a["model"] != model
                    or a["prompt_version"] != "job-analysis-english-v30"
                    or a["schema_version"] != "job-analysis-v5"
                    or a["outcome"] != ("completed" if result else "failed")
                    or a["artifact_id"] != (result["artifact_id"] if result else None)
                ):
                    return False
            elif result:
                if len(added) != 1:
                    return False
                a = added[0]
                if (
                    a["id"] != result["artifact_id"]
                    or a["job_detail_version_id"] != bound.source.job_detail_version_id
                    or a["translation_artifact_id"] != bound.projection.id
                    or a["model"] != model
                    or a["prompt_version"] != "job-analysis-english-v30"
                    or a["schema_version"] != "job-analysis-v5"
                    or a["semantic_review_status"] != "pending"
                ):
                    return False
            elif added:
                return False
    return True
