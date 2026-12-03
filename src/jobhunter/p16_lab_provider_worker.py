"""Offline provider rehearsal; accepts only pinned retained sources or fixed fixtures.

The child uses trusted code with a Python audit hook, not an OS sandbox.
"""

from __future__ import annotations

import contextlib
import json
import os
import platform
import re
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import httpx

from jobhunter.p16_lab import (
    ROOT,
    SNAPSHOTS,
    LabStopped,
    OfflineGuard,
    OfflineRun,
    Resources,
    checked_path,
    digest,
    file_digest,
    inspect_journal,
    load_requirements,
    read_events,
)
from jobhunter.p16_lab_qualification import (
    ExactFit,
    RuntimeBinding,
    guarded_synthetic_fit,
    pinned_artifacts,
)

SCENARIOS = frozenset(
    {
        "success",
        "nested",
        "malformed",
        "unowned",
        "network_denied",
        "stall",
        "a0-retained",
        "a0-synthetic",
        "a1-synthetic",
        "a1-motivation",
        "a1-missing-duty",
        "a2-whole",
        "a2-sections",
        "a2-malformed",
        "a2-overflow",
        "a2-second-fails",
        "a2-shared",
        "a2-repair",
        "a2-repair-loss",
        "a2-repair-overflow",
    }
)
BASE = "http://127.0.0.1:18080/v1"


def scenario_cell(root, scenario):
    if not scenario.startswith("scheduled:"):
        return None
    _, protocol = load_requirements(root)
    matches = [c for c in protocol["cells"] if c["cell_id"] == scenario.removeprefix("scheduled:")]
    if len(matches) != 1:
        raise ValueError("unknown scheduled rehearsal")
    return matches[0]


def _child(root: Path, run_id: str, scenario: str, *, broker=None) -> dict:
    scheduled = scenario_cell(root, scenario)
    if (scenario not in SCENARIOS and scheduled is None) or not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", run_id
    ):
        raise ValueError("unsupported fixed scenario or run ID")
    a2 = scenario.startswith("a2-") or bool(scheduled and scheduled["architecture"] == "A2")
    a1 = scenario.startswith("a1-") or bool(scheduled and scheduled["architecture"] == "A1")
    a0 = scenario in {"a0-retained", "a0-synthetic"} or bool(
        scheduled and scheduled["architecture"] == "A0"
    )
    run_path = checked_path(root, f"data/local-acceptance/p16-evolution-e3/{run_id}")
    allowed_sqlite = (
        {
            str(run_path / "working.sqlite3"),
            (run_path / "nov23.copy.tmp").as_uri() + "?mode=ro&immutable=1",
            (run_path / "nov23.sqlite3").as_uri() + "?mode=ro&immutable=1",
        }
        if a0
        else set()
    )
    if scheduled:
        _, protocol = load_requirements(root)
        group = next(c["snapshot"] for c in protocol["cases"] if c["alias"] == scheduled["case"])
        frozen_path = checked_path(root, SNAPSHOTS[group])
        allowed_sqlite.add(frozen_path.as_uri() + "?mode=ro&immutable=1")
        if a0:
            allowed_sqlite.update(
                {
                    (run_path / f"{group}.copy.tmp").as_uri() + "?mode=ro&immutable=1",
                    (run_path / f"{group}.sqlite3").as_uri() + "?mode=ro&immutable=1",
                }
            )
    denied = []
    blocked_import_probes = []

    sqlite_pending = False

    def deny(event, args):
        nonlocal sqlite_pending
        if event == "sqlite3.connect":
            sqlite_pending = bool(args and str(args[0]) in allowed_sqlite)
            if sqlite_pending:
                return
        if event == "sqlite3.connect/handle" and sqlite_pending:
            sqlite_pending = False
            return
        if (
            event.startswith("socket.")
            or event.startswith("sqlite3.connect")
            or event in {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"}
        ):
            # urllib3 catches this import-time IPv6 capability probe. Deny it
            # physically as before, but distinguish the known probe from a bypass.
            frame = sys._getframe(1)
            known_probe = False
            while frame is not None:
                if (
                    frame.f_globals.get("__name__") == "urllib3.util.connection"
                    and frame.f_code.co_name == "_has_ipv6"
                ):
                    known_probe = True
                    break
                frame = frame.f_back
            if event == "socket.__new__" and known_probe:
                blocked_import_probes.append(event)
            else:
                denied.append(event)
            raise PermissionError("offline rehearsal denied external operation")

    sys.addaudithook(deny)
    from jobhunter import analysis_runtime_v16 as rt16
    from jobhunter import analysis_runtime_v20 as rt20
    from jobhunter.analysis_runtime_v30 import V30CandidateAnalysisProvider
    from jobhunter.analysis_service import AnalysisValidationError
    from jobhunter.analysis_service_v30 import JobAnalysisServiceV30
    from jobhunter.inference import instructor_lm_studio_v20 as v20
    from jobhunter.inference.lm_studio_runtime import ensure_lm_studio_model_context

    # Prevent SDK user-agent platform discovery from spawning a host subprocess.
    # Synthetic header metadata only; no change to semantic messages or schema.
    platform.platform = lambda *args, **kwargs: "offline-rehearsal"
    run = OfflineRun(
        root,
        run_id,
        diagnostic_only=True,
        rehearsal_cell=scheduled["cell_id"] if scheduled else None,
    )
    run.start_session()
    if a2:
        run.event("a2_rehearsal_scope", actual_experiment_cell=False)
    if a1:
        run.event("a1_rehearsal_scope", actual_experiment_cell=False)
    if a0:
        run.event(
            "a0_rehearsal_scope",
            fixture_kind=("retained_response_replay" if scenario == "a0-retained" else "synthetic"),
            actual_experiment_cell=False,
        )
    a0_input = None
    bound = None
    replay = []
    if scheduled:
        from jobhunter.p16_lab_schedule import bind_rehearsal, prepare_a0, retained_replies

        bound = bind_rehearsal(run, scheduled)
        if a0:
            a0_input = prepare_a0(run, bound)
        if a0 or a1:
            replay = retained_replies(run, bound)
    elif a0:
        from jobhunter.p16_lab_a0 import prepare_retained_d1, prepare_synthetic

        a0_input = prepare_retained_d1(run) if scenario == "a0-retained" else prepare_synthetic(run)
    run.start_cell(run.cells[0]["cell_id"])
    model = run.models[run.cell["model_role"]]
    attempts = {"v15": 0, "v16": 0}
    reply_index = 0
    original15 = rt20.validate_v15_candidate_structured
    original16 = rt16.validate_v16_candidate_structured

    def mock(req):
        nonlocal reply_index
        if req.method == "GET":
            models = [
                {
                    "key": model,
                    "type": "llm",
                    "loaded_instances": [{"id": model, "config": {"context_length": 16384}}],
                }
            ]
            if scenario == "unowned":
                models.append(
                    {"key": "other", "type": "llm", "loaded_instances": [{"id": "other-instance"}]}
                )
            return httpx.Response(200, json={"models": models})
        if scenario == "stall":
            time.sleep(3600)
        content = (
            "not valid JSON"
            if scenario == "malformed"
            else json.dumps(
                {
                    "role_purpose": [],
                    "responsibilities": [],
                    "requirements": [],
                    "coverage_exclusions": [],
                }
            )
        )
        if a2:
            reply_index += 1
            user = json.loads(json.loads(req.content)["messages"][1]["content"])
            primary = user["primary_handles"]
            evidence = next(
                (
                    u
                    for u in user["units"]
                    if u["handle"] in primary
                    and u["kind"].startswith("description")
                    and not u.get("structure", {}).get("in_html_heading")
                ),
                user["units"][0],
            )
            content = json.dumps(
                {
                    "statements": [
                        {
                            "ref": "s1",
                            "meaning": evidence["value"],
                            "basis": "explicit",
                            "evidence": [evidence["handle"]],
                        }
                    ]
                }
            )
            if scenario == "a2-shared":
                title = next(u for u in user["units"] if u.get("field") == "title")
                payload = json.loads(content)
                payload["statements"].append(
                    {
                        "ref": "s2",
                        "meaning": title["value"],
                        "basis": "explicit",
                        "evidence": [title["handle"]],
                    }
                )
                content = json.dumps(payload)
            if scenario.startswith("a2-repair"):
                payload = json.loads(content)
                extra = {
                    "ref": "s2",
                    "meaning": "Rust or Go are work tooling alternatives",
                    "basis": "explicit",
                    "evidence": [evidence["handle"]],
                }
                if reply_index == 1:
                    payload["statements"].append({**extra, "evidence": ["g999"]})
                elif "repair" in user:
                    if scenario == "a2-repair-loss":
                        payload["statements"] = [extra]
                    else:
                        payload["statements"].append(extra)
                content = json.dumps(payload)
            if scenario == "a2-malformed" or (scenario == "a2-second-fails" and reply_index == 2):
                content = "not valid JSON"
        if a1 and not scheduled:
            from jobhunter.p16_lab_a1 import synthetic_reply

            reply = synthetic_reply(motivation=scenario == "a1-motivation")
            if scenario == "a1-missing-duty":
                reply["responsibilities"] = []
            content = json.dumps(reply)
        if scheduled and replay:
            if reply_index >= len(replay):
                run.event("scheduled_replay_exhausted")
                content = "not valid JSON"
            else:
                content = replay[reply_index]
                run.event(
                    "scheduled_retained_reply_supplied",
                    index=reply_index,
                    sha256=digest(content.encode()),
                )
            reply_index += 1
        if scenario == "a0-retained":
            replies = a0_input[3]
            if reply_index >= len(replies):
                run.stop("retained_replay_exhausted")
            content = replies[reply_index]
            reply_index += 1
        return httpx.Response(
            200,
            json={
                "id": "synthetic",
                "object": "chat.completion",
                "created": 1,
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": content},
                    }
                ],
                "usage": None
                if scenario == "a0-retained" or scheduled
                else {"prompt_tokens": 10, "completion_tokens": 10},
            },
        )

    expected = pinned_artifacts(root)
    identity = expected["M1" if run.cell["model_role"] == "challenger" else run.cell["model_role"]]

    # These are explicitly synthetic fixtures, not measured tokenizer, rights or
    # runtime evidence. The request digest is computed at the HTTP seam.
    def binding():
        return RuntimeBinding(
            model_key=model,
            artifact_sha256=identity["sha256"],
            runtime_sha256="a" * 64,
            tokenizer_sha256="b" * 64,
            effective_template_sha256="c" * 64,
            rights_receipt_sha256="d" * 64,
            instance_id=model,
            allocated_context=16384,
            lease_id=run.path.name,
            idle_confirmed=True,
            synthetic=True,
            observed_at=run.clock(),
        )

    def measure(body):
        tokens = 100
        if a2:
            user = json.loads(json.loads(body)["messages"][1]["content"])
            if scenario == "a2-overflow" or (
                (
                    scenario in {"a2-sections", "a2-second-fails", "a2-shared"}
                    or scenario.startswith("a2-repair")
                )
                and user["whole_context"]
            ):
                tokens = 9000
            if scenario == "a2-repair-overflow" and "repair" in user:
                tokens = 9000
        return ExactFit(
            request_sha256=digest(body),
            artifact_sha256=identity["sha256"],
            runtime_sha256="a" * 64,
            tokenizer_sha256="b" * 64,
            effective_template_sha256="c" * 64,
            input_tokens=tokens,
            output_tokens=json.loads(body)["max_tokens"],
            context_tokens=16384,
            synthetic=True,
        )

    def proof(req):
        return measure(req.content)

    def broker_request(req):
        nonlocal reply_index
        response = broker(req)
        # Fixed fault injection: parent already returned the mock generation
        # result; stall the adapter before consuming it. Never a real request.
        if scenario == "stall" and req.method == "POST" and req.url.path == "/v1/chat/completions":
            time.sleep(3600)
        if scheduled and replay and req.method == "POST" and req.url.path == "/v1/chat/completions":
            content = response.json()["choices"][0]["message"]["content"]
            if reply_index >= len(replay) or content != replay[reply_index]:
                run.stop("broker_retained_response_mismatch")
            run.event(
                "scheduled_retained_reply_supplied",
                index=reply_index,
                sha256=digest(content.encode()),
            )
            reply_index += 1
        return response

    g = OfflineGuard(
        run,
        inner=httpx.MockTransport(mock if broker is None else broker_request),
        fit=guarded_synthetic_fit(run, expected, binding=binding, proof=proof),
        resources=lambda: Resources(run.clock(), 1024, 16, 16, 0),
    )

    def client(**kw):
        if kw.get("trust_env") is not False:
            run.stop("unexpected_client_configuration")
        return httpx.Client(**kw, transport=g, follow_redirects=False)

    def control(**kw):
        return ensure_lm_studio_model_context(**kw, transport=g)

    def validate15(structured, fields):
        original15(structured, fields)
        attempts["v15"] += 1
        if scenario == "nested" and attempts["v15"] in {1, 3}:
            raise AnalysisValidationError("synthetic V15 boundary failure")

    def validate16(structured, fields):
        original16(structured, fields)
        attempts["v16"] += 1
        if scenario == "nested" and attempts["v16"] == 1:
            raise AnalysisValidationError("synthetic V16 boundary failure")

    # Only in this disposable child; preserve actual provider, SDK and recovery chain.
    rt20.ensure_lm_studio_model_context = control
    v20.httpx = SimpleNamespace(Client=client, Timeout=httpx.Timeout)
    rt20.validate_v15_candidate_structured = validate15
    rt16.validate_v16_candidate_structured = validate16
    error = None
    a0_result = None
    a1_result = None
    a2_result = None
    try:
        if scenario == "network_denied":
            try:
                socket.socket()
            except PermissionError:
                run.stop("network_denied")
            run.stop("network_denial_not_observed")
        p = V30CandidateAnalysisProvider(
            base_url=BASE,
            configured_model=model,
            api_token=None,
            timeout_seconds=30,
            max_retries=0,
        )
        if a2:
            from jobhunter.p16_lab_a2_execution import execute_a2, synthetic_case

            a2_result = execute_a2(
                run,
                g,
                bound if scheduled else synthetic_case(),
                language=scheduled["language"] if scheduled else "L2",
                binding=binding(),
                expected=identity,
                measure=measure,
            )
            if a2_result["failed"]:
                run.stop("a2_incomplete_or_failed")
        elif a1:
            from jobhunter.p16_lab_a1 import execute_a1, synthetic_input

            a1_result = (
                execute_a1(run, g, bound.source, bound.projection)
                if scheduled
                else execute_a1(run, g, *synthetic_input(motivation=scenario == "a1-motivation"))
            )
        elif a0:
            from jobhunter.p16_lab_a0 import analyze_fresh

            result = analyze_fresh(run, *a0_input[:3], provider=p)
            a0_result = {
                "artifact_id": result.artifact_id,
                "outcome": result.outcome,
                "semantic_review_status": result.semantic_review_status,
            }
        else:
            result = p.complete_structured(
                model=model,
                system_prompt=JobAnalysisServiceV30.system_prompt,
                user_payload={
                    "analysis_fields": {"title": "Synthetic"},
                    "analysis_mode": "english",
                },
                max_tokens=8192,
                seed=17,
            )
            if set(result.structured) != {
                "role_purpose",
                "responsibilities",
                "requirements",
                "coverage_exclusions",
            }:
                run.stop("unexpected_response_shape")
        if denied or run.stopped:
            run.stop("unexpected_denial")
        run.finish_cell(idle_confirmed=True)  # only synthetic, not server evidence
    except Exception as exc:
        error = type(exc).__name__
        if not run.stopped:
            with contextlib.suppress(LabStopped):
                run.stop("provider_failed")
    a0_storage = None
    if a0:
        database = a0_input[0]
        with closing(sqlite3.connect(database)) as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            integrity = db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            fk = db.execute("PRAGMA foreign_key_check").fetchone() is None
            latest_attempt = db.execute(
                "SELECT outcome,artifact_id FROM job_analysis_attempts ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if scenario == "a0-synthetic":
                history = db.execute(
                    "SELECT semantic_review_status FROM job_analysis_artifacts WHERE id=1"
                ).fetchone()
                history_preserved = history == ("accepted",)
            else:
                history_preserved = None
        frozen_preserved = (
            file_digest(run.path / f"{bound.snapshot_group}.sqlite3") == bound.snapshot_sha256
            if scheduled
            else file_digest(run.path / "nov23.sqlite3") == run.snapshot_hashes["nov23"]
            if scenario == "a0-retained"
            else None
        )
        a0_storage = {
            "integrity": integrity,
            "foreign_keys": fk,
            "latest_attempt": list(latest_attempt) if latest_attempt else None,
            "history_preserved": history_preserved,
            "frozen_preserved": frozen_preserved,
            "working_sha256": file_digest(database),
            "replayed_completions": reply_index,
        }
        run.event("a0_storage_verified", **a0_storage)
        expected_attempt = (
            ["completed", a0_result["artifact_id"]] if a0_result else ["failed", None]
        )
        if (
            not integrity
            or not fk
            or list(latest_attempt or ()) != expected_attempt
            or history_preserved is False
            or frozen_preserved is False
            or (scenario == "a0-retained" and reply_index != len(a0_input[3]))
        ):
            with contextlib.suppress(LabStopped):
                run.stop("a0_storage_or_replay_unverified")
            a0_result = None
            error = "A0StorageOrReplayUnverified"
    if scheduled:
        from jobhunter.p16_lab import canonical, publish_new

        result = {
            "cell_id": scheduled["cell_id"],
            "binding_sha256": file_digest(run.path / "scheduled-binding.json"),
            "architecture": scheduled["architecture"],
            "language": scheduled["language"],
            "actual_experiment_cell": False,
            "authority": "candidate_only",
            "fixture_kind": "retained_m0_response_replay" if replay else "authored_mock",
            "error_type": error,
            "generation_reservations": run.gen,
            "control_reservations": run.control,
            "stopped": run.stopped,
            "a0_result": a0_result,
            "a0_storage": a0_storage,
            "a1_result": a1_result,
            "a2_result": a2_result,
        }
        data = canonical(result)
        publish_new(run.path / "scheduled-result.json", data)
        run.event(
            "scheduled_result_published", result_sha256=digest(data), cell_id=scheduled["cell_id"]
        )
    report = run.seal()
    return {
        "scenario": scenario,
        "scheduled_cell": scheduled["cell_id"] if scheduled else None,
        "a0_result": a0_result,
        "a1_result": a1_result,
        "a2_result": a2_result,
        "a0_storage": a0_storage,
        "synthetic_only": True,
        "fixture_kind": ("retained_m0_response_replay" if replay else "authored_mock")
        if scheduled
        else ("retained_response_replay" if scenario == "a0-retained" else "synthetic"),
        "error_type": error,
        "validation_calls": attempts,
        "denied_operations": len(denied),
        "denied_event_names": sorted(set(denied)),
        "blocked_import_probe_events": sorted(set(blocked_import_probes)),
        "generation_reservations": report["generation_reservations"],
        "control_reservations": report["control_reservations"],
        "stopped": report["stopped"],
        "finished": report["simulated_cells_finished"],
        "real_dispatches": 0,
        "server_idle_established": False,
    }


def rehearse_provider(root: Path, run_id: str, scenario: str, timeout: float = 20) -> dict:
    """Run the fixed child with a parent deadline; never retry an uncertain child."""
    scheduled = scenario_cell(root, scenario)
    if (
        (scenario not in SCENARIOS and scheduled is None)
        or not 0 < timeout <= 240
        or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", run_id)
    ):
        raise ValueError("invalid rehearsal specification")
    root = root.resolve(strict=True)
    path = checked_path(root, f"data/local-acceptance/p16-evolution-e3/{run_id}")
    if path.exists():
        raise FileExistsError("run ID already exists")
    cmd = [
        sys.executable,
        "-I",
        "-B",
        "-m",
        "jobhunter.p16_lab_provider_worker",
        "--child",
        str(root),
        run_id,
        scenario,
    ]
    start = time.monotonic()
    result = None
    report = None
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout,
            check=False,
            env={"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8"},
        )
        status = "child_failed" if result.returncode else "child_completed"
        if not result.returncode:
            report = json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        status = "child_timeout"
    except (OSError, ValueError):
        status = "child_or_report_failed"
    status, inspection = verify_child_report(root, path, scenario, status, report)
    return {
        "status": status,
        "elapsed_seconds": time.monotonic() - start,
        "journal": inspection,
        "child": report if status == "child_completed" else None,
        "real_dispatch_enabled": False,
        "server_idle_established": False,
        "retry_allowed": False,
    }


def verify_child_report(root, path, scenario, status, report):
    """Reuse candidate and receipt checks for local and parent-broker workers."""
    scheduled = scenario_cell(root, scenario)
    journal = path / "dispatch.jsonl"
    inspection = inspect_journal(journal) if journal.is_file() else None
    if status == "child_completed":
        if not inspection or not inspection["sealed"] or not isinstance(report, dict):
            status = "child_receipt_unverified"
        else:
            rows = read_events(journal)
            counts = {
                kind: sum(row["event"] == "reserved" and row.get("kind") == kind for row in rows)
                for kind in ("generation", "control")
            }
            if (
                report.get("scenario") != scenario
                or report.get("real_dispatches") != 0
                or report.get("synthetic_only") is not True
                or any(
                    report.get(kind + "_reservations") != count for kind, count in counts.items()
                )
            ):
                status = "child_receipt_unverified"
    if status == "child_completed" and (
        scenario.startswith("a1-") or scheduled and scheduled["architecture"] == "A1"
    ):
        candidate = path / "a1-candidate.json"
        summary = report.get("a1_result")
        events = [r for r in read_events(journal) if r["event"] == "a1_candidate_published"]
        if summary is None:
            if candidate.exists() or events or not report["stopped"]:
                status = "child_receipt_unverified"
        elif (
            not isinstance(summary, dict)
            or report["stopped"]
            or not candidate.is_file()
            or candidate.is_symlink()
            or file_digest(candidate) != summary.get("candidate_sha256")
            or len(events) != 1
            or any(events[0].get(k) != v for k, v in summary.items())
        ):
            status = "child_receipt_unverified"
    if status == "child_completed" and (
        scenario.startswith("a2-") or scheduled and scheduled["architecture"] == "A2"
    ):
        from jobhunter.p16_lab_a2_execution import verify_manifest

        summary = report.get("a2_result")
        rows = read_events(journal)
        events = [r for r in rows if r["event"] == "a2_manifest_published"]
        if (
            not isinstance(summary, dict)
            or len(events) != 1
            or any(events[0].get(k) != v for k, v in summary.items())
            or report["stopped"] != summary["failed"]
            or not verify_manifest(path, summary, rows)
        ):
            status = "child_receipt_unverified"
    if status == "child_completed" and scheduled:
        from jobhunter.p16_lab_schedule import verify_scheduled_result

        if not verify_scheduled_result(root, path, scheduled, report, read_events(journal)):
            status = "child_receipt_unverified"
    return status, inspection


def main() -> int:
    if len(sys.argv) == 5 and sys.argv[1] == "--broker-child":
        from jobhunter.p16_lab_broker import child_transport

        result = _child(Path(sys.argv[2]), sys.argv[3], sys.argv[4], broker=child_transport)
        print(json.dumps({"kind": "done", "report": result}), flush=True)
        return 0
    if len(sys.argv) == 5 and sys.argv[1] == "--child":
        print(json.dumps(_child(Path(sys.argv[2]), sys.argv[3], sys.argv[4])))
        return 0
    if len(sys.argv) != 3 or (
        sys.argv[2] not in SCENARIOS and not sys.argv[2].startswith("scheduled:")
    ):
        return 2
    print(json.dumps(rehearse_provider(ROOT, sys.argv[1], sys.argv[2]), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
