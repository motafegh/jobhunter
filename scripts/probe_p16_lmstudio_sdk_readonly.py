"""One bounded read-only SDK discovery, outside the frozen inference schedule.

No prompts, loading, unloading, predictions, or user source data. This is not
a live experiment runner or a tokenizer parity proof. SDK 1.5.0 only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HOST = "127.0.0.1:18080"
WS = "ws://" + HOST + "/llm"
ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "data/local-acceptance/p16-runtime-qualification/sdk-venv"
FROZEN = "e687bac59e54ed4e137e67a0944325aaecc56149e17c5da8612ef18b0fee8df4"
FREEZE = ROOT / "docs/working-memory/2026-11-27_p16_e2_freeze/E3_REQUIREMENTS_FREEZE.json"
LOCK = {
    "anyio": "4.16.0",
    "certifi": "2026.11.20",
    "h11": "0.16.0",
    "httpcore": "1.0.9",
    "httpx": "0.29.0",
    "httpx-ws": "0.10.0",
    "idna": "3.20",
    "lmstudio": "1.5.0",
    "msgspec": "0.23.0",
    "typing-extensions": "4.16.0",
    "wsproto": "1.3.2",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()


def write_new(path, value):
    with path.open("xb") as f:
        f.write(encoded(value))
        f.flush()
        os.fsync(f.fileno())


def event(path, kind, **values):
    with path.open("ab") as f:
        f.write(encoded({"event": kind, **values}))
        f.flush()
        os.fsync(f.fileno())


def plan():
    if sha(FREEZE.read_bytes()) != FROZEN:
        raise ValueError("frozen requirements differ")
    return {
        "scope": "read_only_sdk_discovery_not_experiment",
        "requirements_sha256": FROZEN,
        "script_sha256": sha(Path(__file__).read_bytes()),
        "dependencies": LOCK,
        "endpoint": WS,
        "max_websocket_upgrades": 1,
        "max_tcp_connects": 1,
        "allowed_rpc": {"listLoaded": 1, "getModelInfo": 3},
        "timeout_seconds": 15,
        "generation_allowed": False,
        "model_mutation_allowed": False,
        "actual_experiment_cell": False,
    }


def child(path):
    from collections import Counter
    from contextlib import asynccontextmanager
    from importlib.metadata import version

    if json.loads((path / "plan.json").read_bytes()) != plan():
        raise ValueError("readiness plan mismatch")
    if any(version(k) != v for k, v in LOCK.items()):
        raise ValueError("SDK dependency lock differs")
    import httpx
    import lmstudio
    from lmstudio import _ws_impl, sync_api

    journal = path / "events.jsonl"
    counts = Counter()
    orig_connect = _ws_impl.aconnect_ws
    orig_rpc = sync_api._SyncSession.remote_call

    def audit(name, args):
        if name == "socket.connect":
            _, addr = args
            if addr != ("127.0.0.1", 18080) or counts["tcp"] >= 1:
                raise RuntimeError("socket outside discovery scope")
            counts["tcp"] += 1
            event(journal, "tcp_reserved")
        elif name in {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"}:
            raise RuntimeError("process creation outside discovery scope")

    async def check_request(request):
        if (
            request.method != "GET"
            or str(request.url) not in {WS, "http://" + HOST + "/llm"}
            or counts["upgrade"] >= 1
        ):
            raise RuntimeError("unexpected upgrade request")
        counts["upgrade"] += 1
        event(journal, "upgrade_reserved")

    @asynccontextmanager
    async def controlled_connect(url):
        if url != WS or counts["websocket"] >= 1:
            raise RuntimeError("unexpected websocket")
        counts["websocket"] += 1
        event(journal, "websocket_reserved")
        async with (
            httpx.AsyncClient(
                trust_env=False,
                follow_redirects=False,
                timeout=2,
                event_hooks={"request": [check_request]},
            ) as client,
            orig_connect(url, client=client, keepalive_ping_interval_seconds=None) as ws,
        ):
            yield ws

    def controlled_rpc(self, endpoint, params=None, notice_prefix="RPC"):
        limits = {"listLoaded": 1, "getModelInfo": 3}
        if (
            self.API_NAMESPACE != "llm"
            or endpoint not in limits
            or counts[endpoint] >= limits[endpoint]
        ):
            raise RuntimeError("RPC outside discovery scope")
        counts[endpoint] += 1
        event(journal, "rpc_reserved", rpc=endpoint)
        value = orig_rpc(self, endpoint, params, notice_prefix)
        event(journal, "rpc_completed", rpc=endpoint)
        return value

    def deny_channel(*args, **kwargs):
        raise RuntimeError("model mutation/generation channel forbidden")

    _ws_impl.aconnect_ws = controlled_connect
    sync_api._SyncSession.remote_call = controlled_rpc
    sync_api._SyncSession._create_channel = deny_channel
    sys.addaudithook(audit)
    lmstudio.set_sync_api_timeout(3)
    client = lmstudio.Client(HOST)
    rows = []
    try:
        handles = client.llm.list_loaded()
        if len(handles) > 3:
            raise ValueError("loaded inventory exceeds read-only inspection cap")
        for model in handles:
            info = model.get_info().to_dict()
            rows.append(
                {
                    k: info[k]
                    for k in (
                        "modelKey",
                        "identifier",
                        "sizeBytes",
                        "contextLength",
                        "maxContextLength",
                        "format",
                    )
                }
            )
        result = {"status": "observed", "loaded": rows, "counts": dict(counts)}
    except Exception as exc:
        result = {
            "status": "blocked_or_unavailable",
            "error_type": type(exc).__name__,
            "loaded": rows,
            "counts": dict(counts),
        }
    finally:
        client.close()
    result["generation_requests"] = 0
    result["model_mutations"] = 0
    result["actual_experiment_cell"] = False
    write_new(path / "child-result.json", result)
    event(journal, "child_completed")


def run(run_id):
    if not run_id.isascii() or not run_id.replace("-", "").isalnum():
        raise ValueError("invalid discovery identifier")
    path = SDK.parent / run_id
    path.mkdir(mode=0o700)
    write_new(path / "plan.json", plan())
    event(
        path / "parent.jsonl",
        "bounded_worker_reserved",
        plan_sha256=sha((path / "plan.json").read_bytes()),
    )
    started = time.monotonic()
    status = "worker_failed"
    try:
        p = subprocess.run(
            [
                str(SDK / "bin/python"),
                "-I",
                "-B",
                str(Path(__file__).resolve()),
                "--child",
                str(path),
            ],
            cwd=ROOT,
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
            timeout=15,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if p.returncode == 0 and (path / "child-result.json").is_file():
            status = "worker_completed"
    except subprocess.TimeoutExpired:
        status = "worker_timeout"
    record = {
        "status": status,
        "elapsed_seconds": time.monotonic() - started,
        "plan_sha256": sha((path / "plan.json").read_bytes()),
        "events_sha256": sha((path / "events.jsonl").read_bytes())
        if (path / "events.jsonl").is_file()
        else None,
        "child": json.loads((path / "child-result.json").read_bytes())
        if status == "worker_completed"
        else None,
        "inference_authorized": False,
        "actual_experiment_cell": False,
        "server_idle_established": False,
        "loaded_weight_identity_established": False,
    }
    write_new(path / "receipt.json", record)
    event(
        path / "parent.jsonl",
        "worker_reaped",
        status=status,
        receipt_sha256=sha((path / "receipt.json").read_bytes()),
    )
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    parser.add_argument("--child", action="store_true")
    args = parser.parse_args()
    if args.child:
        child(Path(args.run_id))
    else:
        print(json.dumps(run(args.run_id), indent=2, sort_keys=True))
