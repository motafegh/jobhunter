"""Parent-owned physical-request seam for A0/A1/A2, mock-only.

The adapter subprocess never owns the physical transport. Every request goes
through a bounded pipe exchange and the parent's independent guard and journal.
This does not qualify a real LM Studio transport, tokenizer, or server idle state.
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import re
import select
import subprocess
import sys
import time
from pathlib import Path

import httpx

from jobhunter.p16_lab import (
    CONTROL_ROUTES,
    GEN_ROUTE,
    ROOT,
    Fit,
    LabStopped,
    OfflineGuard,
    OfflineRun,
    Resources,
    canonical,
    checked_path,
    digest,
    file_digest,
    publish_new,
    read_events,
)

# Bounded fixed diagnostic paths. No arbitrary child, endpoint or command.
FIXTURES = frozenset(
    {"a0-synthetic", "a1-synthetic", "a2-whole", "nested", "a2-malformed", "stall"}
)
MAX_FRAME = 4 * 1024 * 1024
MAX_BODY = 2 * 1024 * 1024
_child_seq = 0


def _b64(data):
    if len(data) > MAX_BODY:
        raise ValueError("body too large")
    return base64.b64encode(data).decode("ascii")


def _bytes(value):
    if not isinstance(value, str):
        raise ValueError("invalid body")
    data = base64.b64decode(value, validate=True)
    if len(data) > MAX_BODY:
        raise ValueError("body too large")
    return data


def _json(data):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError("duplicate key")
            result[k] = v
        return result

    def invalid(_):
        raise ValueError("invalid JSON constant")

    if len(data) > MAX_FRAME:
        raise ValueError("frame too large")
    obj = json.loads(data, object_pairs_hook=pairs, parse_constant=invalid)
    if not isinstance(obj, dict):
        raise ValueError("invalid frame")
    return obj


def child_transport(req: httpx.Request) -> httpx.Response:
    """Used only as the audited child's inner mock transport."""
    global _child_seq
    _child_seq += 1
    frame = {
        "kind": "request",
        "sequence": _child_seq,
        "method": req.method,
        "url": str(req.url),
        "body": _b64(req.content),
        "body_sha256": digest(req.content),
    }
    wire = canonical(frame)
    if len(wire) > MAX_FRAME:
        raise ValueError("frame too large")
    sys.stdout.buffer.write(wire)
    sys.stdout.buffer.flush()
    reply = sys.stdin.buffer.readline(MAX_FRAME + 1)
    if not reply.endswith(b"\n"):
        raise ValueError("missing broker response")
    obj = _json(reply)
    if (
        set(obj) != {"kind", "sequence", "request_sha256", "status", "body", "body_sha256"}
        or obj["kind"] != "response"
        or obj["sequence"] != _child_seq
        or obj["request_sha256"] != frame["body_sha256"]
        or type(obj["status"]) is not int
        or not 100 <= obj["status"] <= 599
    ):
        raise ValueError("broker response identity mismatch")
    data = _bytes(obj["body"])
    if digest(data) != obj["body_sha256"]:
        raise ValueError("broker response bytes mismatch")
    return httpx.Response(obj["status"], content=data, headers={"content-type": "application/json"})


class Pipe:
    """Parent-side nonblocking bounded line framing under one absolute deadline."""

    def __init__(self, process, deadline):
        self.process = process
        self.deadline = deadline
        self.buffer = bytearray()
        self.reader = process.stdout.fileno()
        self.writer = process.stdin.fileno()
        os.set_blocking(self.reader, False)
        os.set_blocking(self.writer, False)

    def remaining(self):
        n = self.deadline - time.monotonic()
        if n <= 0:
            raise TimeoutError("broker deadline")
        return n

    def receive(self):
        while True:
            end = self.buffer.find(b"\n")
            if end >= 0:
                if end + 1 > MAX_FRAME:
                    raise ValueError("frame too large")
                data = bytes(self.buffer[: end + 1])
                del self.buffer[: end + 1]
                return _json(data)
            if len(self.buffer) >= MAX_FRAME:
                raise ValueError("frame too large")
            if not select.select([self.reader], [], [], self.remaining())[0]:
                raise TimeoutError("broker deadline")
            chunk = os.read(self.reader, min(65536, MAX_FRAME - len(self.buffer)))
            if not chunk:
                raise EOFError("adapter pipe closed")
            self.buffer.extend(chunk)

    def send(self, value):
        data = canonical(value)
        if len(data) > MAX_FRAME:
            raise ValueError("frame too large")
        offset = 0
        while offset < len(data):
            if not select.select([], [self.writer], [], self.remaining())[1]:
                raise TimeoutError("broker deadline")
            offset += os.write(self.writer, data[offset:])


def decode_request(frame, sequence):
    if (
        set(frame) != {"kind", "sequence", "method", "url", "body", "body_sha256"}
        or frame["kind"] != "request"
        or type(frame["sequence"]) is not int
        or frame["sequence"] != sequence
    ):
        raise ValueError("unexpected broker request")
    data = _bytes(frame["body"])
    if digest(data) != frame["body_sha256"]:
        raise ValueError("request digest mismatch")
    method, url = frame["method"], frame["url"]
    allowed = {
        ("GET", "http://127.0.0.1:18080" + path) for verb, path in CONTROL_ROUTES if verb == "GET"
    }
    allowed |= {
        ("POST", "http://127.0.0.1:18080" + path)
        for verb, path in CONTROL_ROUTES | {GEN_ROUTE}
        if verb == "POST"
    }
    if not isinstance(method, str) or not isinstance(url, str) or (method, url) not in allowed:
        raise ValueError("broker route forbidden")
    if method == "GET" and data:
        raise ValueError("unexpected GET body")
    return httpx.Request(method, url, content=data, headers={"content-type": "application/json"})


# Separate SDK control seam: never forward an adapter HTTP generation or
# mutation to the owned-runtime supervisor. Global discovery has no selector.
OWNED_CONTROL_OPS = ("catalog", "inventory", "embeddings")


class OwnedControlBroker:
    """One fixed parent-side discovery sequence, with sticky refusal.

    invoke is the existing owned supervisor's monitored, reserving operation
    dispatcher. Its journal is the physical accounting authority; this seam
    does not create a second budget or grant instance ownership.
    """

    def __init__(self, invoke):
        self.invoke = invoke
        self.completed = 0
        self.stopped = False

    def dispatch(self, frame):
        if (
            self.stopped
            or not isinstance(frame, dict)
            or set(frame) != {"op", "ordinal"}
            or type(frame["ordinal"]) is not int
            or frame["ordinal"] != self.completed + 1
            or self.completed >= len(OWNED_CONTROL_OPS)
            or frame["op"] != OWNED_CONTROL_OPS[self.completed]
        ):
            self.stopped = True
            raise ValueError("owned control route forbidden")
        try:
            result = self.invoke(frame["op"])
        except BaseException:
            self.stopped = True
            raise
        self.completed += 1
        return result


def _fixture_handler(run, scenario, replay):
    model = run.models[run.cells[0]["model_role"]]
    is_a2 = scenario.startswith("a2-") or run.cells[0]["architecture"] == "A2"
    index = 0

    def dispatch(req):
        nonlocal index
        if req.method == "GET":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "key": model,
                            "type": "llm",
                            "loaded_instances": [
                                {"id": model, "config": {"context_length": 16384}}
                            ],
                        }
                    ]
                },
            )
        if req.url.path != GEN_ROUTE[1]:
            run.stop("broker_unexpected_control_mutation")
        if replay:
            if index >= len(replay):
                run.stop("broker_replay_exhausted")
            content = replay[index]
        elif scenario == "a1-synthetic":
            from jobhunter.p16_lab_a1 import synthetic_reply

            content = json.dumps(synthetic_reply())
        elif is_a2:
            user = json.loads(json.loads(req.content)["messages"][1]["content"])
            evidence = next(
                (
                    u
                    for u in user["units"]
                    if u["handle"] in user["primary_handles"]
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
            if scenario == "a2-malformed":
                content = "not valid JSON"
        else:
            content = json.dumps(
                {
                    "role_purpose": [],
                    "responsibilities": [],
                    "requirements": [],
                    "coverage_exclusions": [],
                }
            )
        index += 1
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
                "usage": None if replay else {"prompt_tokens": 10, "completion_tokens": 10},
            },
        )

    return dispatch


def _verify_exchange(path, parent, child, exchanges):
    """Match both independently written journals, body files and response bytes."""
    prepared = [r for r in parent if r["event"] == "broker_request_prepared"]
    recorded = [r for r in parent if r["event"] == "broker_exchange_recorded"]
    if len(prepared) != len(recorded) or len(recorded) != len(exchanges):
        return False
    for i, (p, r, e) in enumerate(zip(prepared, recorded, exchanges, strict=True), 1):
        if (
            e["sequence"] != i
            or p["sequence"] != i
            or {k: v for k, v in r.items() if k not in {"seq", "event"}} != e
            or p["route"] != e["route"]
            or p["request_sha256"] != e["request_sha256"]
            or p["method"] != ("GET" if e["route"] == "/api/v1/models" else "POST")
            or file_digest(checked_path(path, f"exchange-{i:03d}-request.bin"))
            != e["request_sha256"]
            or file_digest(checked_path(path, f"exchange-{i:03d}-response.bin"))
            != e["response_sha256"]
        ):
            return False
    for rows in (parent, child):
        reserves = [r for r in rows if r["event"] == "reserved"]
        results = {r["reservation"]: r for r in rows if r["event"] == "result"}
        if len(reserves) != len(exchanges) or len(results) != len(exchanges):
            return False
        for i, (r, e) in enumerate(zip(reserves, exchanges, strict=True)):
            result = results[r["seq"]]
            if (
                r["route"] != e["route"]
                or r["kind"] != e["kind"]
                or r["request_sha256"] != e["request_sha256"]
                or result["status"] != e["status"]
                or result["response_sha256"] != e["response_sha256"]
                or result["mock_dispatched"] is not True
                or result["error"] is not None
                or r["seq"] >= result["seq"]
            ):
                return False
            if (
                rows is parent
                and not prepared[i]["seq"] < r["seq"] < result["seq"] < recorded[i]["seq"]
            ):
                return False
    parent_reserved = [
        {k: v for k, v in r.items() if k != "seq"} for r in parent if r["event"] == "reserved"
    ]
    child_reserved = [
        {k: v for k, v in r.items() if k != "seq"} for r in child if r["event"] == "reserved"
    ]
    return parent_reserved == child_reserved


def _sealed_receipt(path, rows):
    receipt_path = checked_path(path, "receipt.json")
    receipt = json.loads(receipt_path.read_bytes())
    if (
        rows[-1]["event"] != "run_sealed"
        or rows[-1]["receipt_sha256"] != file_digest(receipt_path)
        or rows[0]["event"] != "run_started"
        or rows[0]["manifest_sha256"] != file_digest(checked_path(path, "manifest.json"))
        or receipt["real_dispatches"] != 0
        or receipt["actual_experiment_cells_executed"] != 0
    ):
        raise ValueError("unverified sealed receipt")
    return receipt


def _verify_adapter(root, path, scenario, report, parent_path, parent_rows, exchanges, identity):
    from jobhunter.p16_lab_provider_worker import verify_child_report

    status, inspection = verify_child_report(root, path, scenario, "child_completed", report)
    if status != "child_completed" or report["denied_operations"] != 0:
        raise ValueError("unverified adapter")
    child_rows = read_events(path / "dispatch.jsonl")
    child_receipt = _sealed_receipt(path, child_rows)
    manifest = json.loads(checked_path(path, "manifest.json").read_bytes())
    parent_manifest = json.loads(checked_path(parent_path, "manifest.json").read_bytes())
    if (
        child_receipt["execution_identity"] != identity
        or manifest["execution_identity"] != identity
        or manifest["real_dispatch_enabled"] is not False
        or manifest["cells"] != parent_manifest["cells"]
        or child_receipt["stopped"] != report["stopped"]
        or any(
            child_receipt[k] != report[k]
            for k in ("generation_reservations", "control_reservations")
        )
        or not _verify_exchange(parent_path, parent_rows, child_rows, exchanges)
    ):
        raise ValueError("unverified adapter exchange")
    if report["a0_storage"] is not None:
        storage = report["a0_storage"]
        if (
            not storage["integrity"]
            or not storage["foreign_keys"]
            or storage["history_preserved"] is False
            or storage["working_sha256"] != file_digest(checked_path(path, "working.sqlite3"))
        ):
            raise ValueError("unverified adapter storage")
    return inspection


def verify_broker_result(root, run_id):
    """Revalidate a completed/rejected mock exchange; never grant live authority."""
    try:
        path = checked_path(root, "data/local-acceptance/p16-evolution-e3/" + run_id)
        result = json.loads(checked_path(path, "broker-result.json").read_bytes())
        if (
            result["status"] not in {"verified_completed", "verified_adapter_rejection"}
            or result["adapter_id"] != run_id + "-adapter"
            or result["actual_experiment_cells_executed"] != 0
            or result["real_dispatch_enabled"] is not False
            or result["server_idle_established"] is not False
            or result["retry_allowed"] is not False
        ):
            return False
        child = checked_path(root, "data/local-acceptance/p16-evolution-e3/" + result["adapter_id"])
        rows = read_events(path / "dispatch.jsonl")
        receipt = _sealed_receipt(path, rows)
        verified = [r for r in rows if r["event"] == "broker_verified"]
        if (
            len(verified) != 1
            or receipt != result["parent_receipt"]
            or receipt["stopped"] != (result["status"] == "verified_adapter_rejection")
            or receipt["stopped"] != result["adapter_report"]["stopped"]
            or result["exchange_count"] != len(result["exchanges"])
            or result["parent_journal_sha256"] != file_digest(path / "dispatch.jsonl")
            or result["adapter_journal_sha256"] != file_digest(child / "dispatch.jsonl")
            or verified[0]["adapter_journal_sha256"] != result["adapter_journal_sha256"]
            or verified[0]["adapter_report_sha256"] != digest(canonical(result["adapter_report"]))
            or verified[0]["exchange_sha256"] != digest(canonical(result["exchanges"]))
        ):
            return False
        inspection = _verify_adapter(
            root,
            child,
            result["scenario"],
            result["adapter_report"],
            path,
            rows,
            result["exchanges"],
            receipt["execution_identity"],
        )
        return inspection == result["adapter_inspection"]
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        return False


def rehearse_broker(root: Path, run_id: str, scenario: str, timeout: float = 20) -> dict:
    """Run actual adapter seams, parent dispatches fixed mock only. Never retry."""
    from jobhunter.p16_lab_provider_worker import scenario_cell

    root = root.resolve(strict=True)
    scheduled = scenario_cell(root, scenario)
    if (
        scenario not in FIXTURES
        and scheduled is None
        or not 0 < timeout <= 240
        or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,54}", run_id)
    ):
        raise ValueError("invalid broker specification")
    child_id = run_id + "-adapter"
    child_path = checked_path(root, "data/local-acceptance/p16-evolution-e3/" + child_id)
    if child_path.exists():
        raise FileExistsError("adapter ID exists")
    run = OfflineRun(
        root,
        run_id,
        diagnostic_only=True,
        rehearsal_cell=scheduled["cell_id"] if scheduled else None,
    )
    run.start_session()
    started = time.monotonic()
    report = None
    inspection = None
    status = "not_started"
    exchanges = []
    replay = []
    process = None
    verified = False
    try:
        if scheduled:
            from jobhunter.p16_lab_schedule import bind_rehearsal, retained_replies

            bound = bind_rehearsal(run, scheduled)
            if scheduled["architecture"] in {"A0", "A1"}:
                replay = retained_replies(run, bound)
        run.start_cell(run.cells[0]["cell_id"])
        deadline = min(started + timeout, run.cell_start + run.unit_wall_limit)
        run.event(
            "broker_started", adapter_id=child_id, scenario=scenario, real_dispatch_enabled=False
        )

        # Independent parent proof, explicitly synthetic, not a child's token count.
        def fit(req):
            return Fit(digest(req.content), 100, json.loads(req.content)["max_tokens"], 16384)

        guard = OfflineGuard(
            run,
            inner=httpx.MockTransport(_fixture_handler(run, scenario, replay)),
            fit=fit,
            resources=lambda: Resources(run.clock(), 1024, 16, 16, 0),
        )
        cmd = [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "jobhunter.p16_lab_provider_worker",
            "--broker-child",
            str(root),
            child_id,
            scenario,
        ]
        with (run.path / "adapter.stderr").open("xb") as err:
            process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=err,
                env={"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8"},
            )
            pipe = Pipe(process, deadline)
            while True:
                frame = pipe.receive()
                run.check_time()
                if frame.get("kind") == "done":
                    if set(frame) != {"kind", "report"} or not isinstance(frame["report"], dict):
                        raise ValueError("invalid adapter report")
                    report = frame["report"]
                    if process.wait(timeout=pipe.remaining()) != 0 or pipe.buffer:
                        raise ValueError("adapter completion unverified")
                    # Child has exited; reject any trailing bytes not in the read buffer.
                    if os.read(pipe.reader, 1):
                        raise ValueError("trailing adapter bytes")
                    break
                seq = len(exchanges) + 1
                request = decode_request(frame, seq)
                prefix = f"exchange-{seq:03d}"
                # Persist exact body before dispatch, with route and identity.
                publish_new(run.path / (prefix + "-request.bin"), request.content)
                run.event(
                    "broker_request_prepared",
                    sequence=seq,
                    method=request.method,
                    route=request.url.path,
                    request_sha256=digest(request.content),
                )
                response = guard.handle_request(request)
                response.read()
                data = response.content
                publish_new(run.path / (prefix + "-response.bin"), data)
                evidence = {
                    "sequence": seq,
                    "kind": "generation" if request.url.path == GEN_ROUTE[1] else "control",
                    "route": request.url.path,
                    "request_sha256": digest(request.content),
                    "response_sha256": digest(data),
                    "status": response.status_code,
                }
                run.event("broker_exchange_recorded", **evidence)
                exchanges.append(evidence)
                pipe.send(
                    {
                        "kind": "response",
                        "sequence": seq,
                        "request_sha256": evidence["request_sha256"],
                        "status": response.status_code,
                        "body": _b64(data),
                        "body_sha256": digest(data),
                    }
                )
        inspection = _verify_adapter(
            root,
            child_path,
            scenario,
            report,
            run.path,
            read_events(run.path / "dispatch.jsonl"),
            exchanges,
            run.execution,
        )
        pipe.remaining()
        run.check_time()
        run.event(
            "broker_verified",
            adapter_journal_sha256=file_digest(child_path / "dispatch.jsonl"),
            adapter_report_sha256=digest(canonical(report)),
            exchange_sha256=digest(canonical(exchanges)),
        )
        verified = True
        if report["stopped"]:
            run.stop("broker_adapter_stopped")
        run.finish_cell(idle_confirmed=True)  # only mock, no server touched
        status = "verified_completed"
    except (TimeoutError, subprocess.TimeoutExpired):
        status = "adapter_deadline"
        with contextlib.suppress(LabStopped):
            run.stop(status)
    except LabStopped:
        status = (
            "verified_adapter_rejection"
            if verified and report and report["stopped"]
            else "broker_stopped"
        )
    except (OSError, ValueError, TypeError, KeyError, EOFError):
        status = "broker_protocol_or_io_failure"
        with contextlib.suppress(LabStopped):
            run.stop(status)
    finally:
        if process is not None:
            if process.poll() is None:
                process.kill()
                process.wait()
            for f in (process.stdin, process.stdout):
                if f is not None:
                    f.close()
        if run.cell is not None and not run.stopped:
            with contextlib.suppress(LabStopped):
                run.stop("broker_unfinished")
    receipt = run.seal()
    result = {
        "status": status,
        "scenario": scenario,
        "adapter_id": child_id,
        "exchange_count": len(exchanges),
        "exchanges": exchanges,
        "parent_receipt": receipt,
        "parent_journal_sha256": file_digest(run.path / "dispatch.jsonl"),
        "adapter_journal_sha256": file_digest(child_path / "dispatch.jsonl")
        if (child_path / "dispatch.jsonl").is_file()
        else None,
        "adapter_report": report
        if status in {"verified_completed", "verified_adapter_rejection"}
        else None,
        "adapter_inspection": inspection,
        "actual_experiment_cells_executed": 0,
        "real_dispatch_enabled": False,
        "server_idle_established": False,
        "retry_allowed": False,
    }
    publish_new(run.path / "broker-result.json", canonical(result))
    return result


def main():
    if len(sys.argv) != 3:
        return 2
    print(json.dumps(rehearse_broker(ROOT, sys.argv[1], sys.argv[2]), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
