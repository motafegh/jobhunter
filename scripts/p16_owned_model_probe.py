"""One owned M0 non-generating load/tokenization qualification.

Parent reserves each fixed SDK operation, supervises time/resources, and
records the actual child outcomes. This separate technical probe is not a
frozen comparative cell and cannot send generation or source data.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/local-acceptance/p16-runtime-qualification"
HOST = "127.0.0.1:18080"
SDK = PRIVATE / "sdk-venv/bin/python"
FREEZE = ROOT / "docs/working-memory/2026-11-27_p16_e2_freeze/E3_REQUIREMENTS_FREEZE.json"
FROZEN = "e687bac59e54ed4e137e67a0944325aaecc56149e17c5da8612ef18b0fee8df4"
REHASH = PRIVATE / "m0-weight-rehash-20261130.json"
RIGHTS = ROOT / "docs/working-memory/2026-11-29_p16_e3_1b/SAFE_E3_READINESS_RESOLUTION.json"
CONFIG = {
    "contextLength": 16384,
    "gpu": {"ratio": 0.65},
    "gpuStrictVramCap": True,
    "offloadKVCacheToGpu": False,
}
PROMPT = {
    "system": "Return a JSON object with a single field named answer.",
    "user": "Synthetic test: state the color of a green square. مثال آزمایشی.",
}
OPS = (
    "catalog",
    "inventory",
    "embeddings",
    "load",
    "info",
    "config",
    "template",
    "tokenize",
    "unload",
    "final_inventory",
)
RPC = {
    "catalog": ("system", "listDownloadedModels"),
    "inventory": ("llm", "listLoaded"),
    "embeddings": ("embedding", "listLoaded"),
    "info": ("llm", "getModelInfo"),
    "config": ("llm", "getLoadConfig"),
    "template": ("llm", "applyPromptTemplate"),
    "tokenize": ("llm", "tokenize"),
    "unload": ("llm", "unloadModel"),
    "final_inventory": ("llm", "listLoaded"),
}
NAMESPACES = {"catalog": "system", "inventory": "llm", "embeddings": "embedding"}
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


def encode(value):
    return (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()


def new(path, value):
    with path.open("xb") as f:
        f.write(encode(value))
        f.flush()
        os.fsync(f.fileno())


def event(path, kind, **values):
    with path.open("ab") as f:
        f.write(encode({"event": kind, "at": time.time(), **values}))
        f.flush()
        os.fsync(f.fileno())


def valid_id(run_id):
    return run_id.isascii() and 8 <= len(run_id) <= 48 and run_id.replace("-", "").isalnum()


def plan(run_id):
    if not valid_id(run_id) or sha(FREEZE.read_bytes()) != FROZEN:
        raise ValueError("invalid run or freeze")
    artifacts = json.loads(
        (ROOT / "docs/working-memory/2026-11-26_p16_e2/MODEL_ARTIFACT_IDENTITIES.json").read_bytes()
    )
    # Freeze binds the model register, not just its name.
    frozen = json.loads(FREEZE.read_bytes())
    rel = "docs/working-memory/2026-11-26_p16_e2/MODEL_ARTIFACT_IDENTITIES.json"
    if sha((ROOT / rel).read_bytes()) != frozen["design_inputs_sha256"][rel]:
        raise ValueError("model register differs")
    artifact = next(a for a in artifacts["artifacts"] if a["role"] == "M0")
    rehash = json.loads(REHASH.read_bytes())
    rights = json.loads(RIGHTS.read_bytes())
    if (
        rehash["sha256"] != artifact["sha256"]
        or rehash["bytes"] != artifact["bytes"]
        or rehash["status"] != "bytes_verified"
        or rights["local_rehash"]["M0"]["sha256"] != artifact["sha256"]
        or not rights["local_rehash"]["M0"]["verified"]
    ):
        raise ValueError("artifact/provenance receipt mismatch")
    return {
        "scope": "owned_non_generating_M0_technical_probe",
        "actual_experiment_cell": False,
        "generation_allowed": False,
        "requirements_sha256": FROZEN,
        "script_sha256": sha(Path(__file__).read_bytes()),
        "host_monitor_sha256": sha((ROOT / "scripts/p16_windows_host_monitor.py").read_bytes()),
        "rehash_sha256": sha(REHASH.read_bytes()),
        "rights_review_sha256": sha(RIGHTS.read_bytes()),
        "artifact": artifact,
        "file_identity": rehash["file_identity"],
        "dependencies": LOCK,
        "endpoint": HOST,
        "instance": "jobhunter-e3-" + run_id,
        "config": CONFIG,
        "prompt": PROMPT,
        "ttl_seconds": 90,
        "control_cap": 16,
        "max_tcp": 3,
        "max_wall_seconds": 100,
        "operations": list(OPS),
    }


def host_samples(path, *, now=None):
    """Check every complete row; a stale, missing, reset or unsafe sample blocks."""
    # The Windows and WSL wall clocks have an observed ~0.58s offset.
    # Measure arrival freshness using the WSL filesystem's local mtime, not
    # a cross-clock subtraction. Retain the native cadence and source timestamp.
    deadline = time.monotonic() + 0.2
    while True:
        before = path.stat()
        raw = path.read_bytes()
        after = path.stat()
        if (
            before.st_size == after.st_size == len(raw)
            and before.st_mtime_ns == after.st_mtime_ns
            and raw.endswith(b"\n")
        ):
            break
        if time.monotonic() >= deadline:
            raise ValueError("unstable host sample publication")
        time.sleep(0.01)
    now = time.time() if now is None else now
    if not raw or len(raw) > 1024 * 1024:
        raise ValueError("missing or oversized host trace")
    rows = [json.loads(line) for line in raw.split(b"\n")[:-1]]
    if not rows:
        raise ValueError("host sample unavailable")
    last = None
    for i, r in enumerate(rows):
        if (
            type(r.get("seq")) is not int
            or r["seq"] != i
            or r.get("error") is not None
            or r.get("resource_exhaustion_changed") is not False
            or type(r.get("available_bytes")) is not int
            or r["available_bytes"] < 8 * 1024**3
            or type(r.get("available_commit_bytes")) is not int
            or r["available_commit_bytes"] < 8 * 1024**3
            or not isinstance(r.get("observed_at"), (float, int))
            or not math.isfinite(r["observed_at"])
            or not isinstance(r.get("duration_seconds"), (float, int))
            or not 0 <= r["duration_seconds"] <= 1
            or (last is not None and not 0 < r["observed_at"] - last <= 1.0)
        ):
            raise ValueError("unsafe or discontinuous host trace")
        last = r["observed_at"]
    if not -0.05 <= now - after.st_mtime <= 1.0 or not -1.0 <= after.st_mtime - last <= 1.0:
        raise ValueError("host sample stale or clock association uncertain")
    return {
        **rows[-1],
        "wsl_arrival_mtime": after.st_mtime,
        "wsl_arrival_age_seconds": now - after.st_mtime,
        "native_to_wsl_timestamp_difference_seconds": after.st_mtime - last,
    }


def path_matches(value, expected):
    return isinstance(value, str) and value.replace("\\", "/").casefold() in {
        expected.casefold(),
        ("F:/LLM/" + expected).casefold(),
    }


def model_matches(info, expected):
    return (
        path_matches(info.get("path"), expected["artifact_catalog_path"])
        and info.get("sizeBytes") == expected["bytes"]
        and info.get("format") == "gguf"
    )


def child(path):
    from collections import Counter
    from contextlib import asynccontextmanager, contextmanager
    from importlib.metadata import version

    spec = json.loads((path / "plan.json").read_bytes())
    if spec != plan(path.name) or any(version(k) != v for k, v in LOCK.items()):
        raise ValueError("probe plan or SDK dependency drift")
    import httpx
    import lmstudio
    from lmstudio import _ws_impl, sync_api

    journal = path / "sdk.jsonl"
    counts = Counter()
    current = None
    connected = set()
    original_connect = _ws_impl.aconnect_ws
    original_auth = _ws_impl.AsyncWebsocketHandler._authenticate
    original_rpc = sync_api._SyncSession.remote_call
    original_channel = sync_api._SyncSession._create_channel

    def audit(name, args):
        if name == "socket.connect":
            if args[1] != ("127.0.0.1", 18080) or counts["tcp"] >= 3:
                raise RuntimeError("out-of-scope socket")
            counts["tcp"] += 1
            event(journal, "tcp_reserved", op=current)
        elif name in {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"}:
            raise RuntimeError("out-of-scope child process")

    @asynccontextmanager
    async def connect(url):
        namespace = NAMESPACES.get(current)
        if namespace is None or url != f"ws://{HOST}/{namespace}" or namespace in connected:
            raise RuntimeError("unexpected SDK connection")
        connected.add(namespace)

        async def hook(request):
            if (
                request.method != "GET"
                or str(request.url) not in {url, f"http://{HOST}/{namespace}"}
                or counts["upgrade:" + namespace]
            ):
                raise RuntimeError("unexpected upgrade")
            counts["upgrade:" + namespace] += 1
            event(journal, "upgrade_reserved", op=current, namespace=namespace)

        async with (
            httpx.AsyncClient(
                trust_env=False, follow_redirects=False, timeout=3, event_hooks={"request": [hook]}
            ) as client,
            original_connect(url, client=client, keepalive_ping_interval_seconds=None) as ws,
        ):
            yield ws

    async def auth(self):
        namespace = NAMESPACES.get(current)
        if (
            namespace is None
            or self._ws_url != f"ws://{HOST}/{namespace}"
            or counts["auth:" + namespace]
        ):
            raise RuntimeError("unexpected authentication")
        counts["auth:" + namespace] += 1
        event(journal, "auth_reserved", op=current, namespace=namespace)
        return await original_auth(self)

    def rpc(self, endpoint, params=None, notice_prefix="RPC"):
        if RPC.get(current) != (self.API_NAMESPACE, endpoint) or counts["op:" + current]:
            raise RuntimeError("unexpected RPC")
        counts["op:" + current] += 1
        event(journal, "rpc_reserved", op=current, rpc=endpoint)
        value = original_rpc(self, endpoint, params, notice_prefix)
        event(journal, "rpc_completed", op=current)
        return value

    @contextmanager
    def channel(self, endpoint):
        if (
            current != "load"
            or self.API_NAMESPACE != "llm"
            or endpoint._API_ENDPOINT != "loadModel"
            or counts["op:load"]
        ):
            raise RuntimeError("unexpected channel")
        counts["op:load"] += 1
        event(journal, "load_channel_reserved")
        with original_channel(self, endpoint) as ch:
            yield ch

    _ws_impl.aconnect_ws = connect
    _ws_impl.AsyncWebsocketHandler._authenticate = auth
    sync_api._SyncSession.remote_call = rpc
    sync_api._SyncSession._create_channel = channel
    sys.addaudithook(audit)
    lmstudio.set_sync_api_timeout(55)
    client = lmstudio.Client(HOST)
    selected = None
    owned = None
    formatted = None
    seen = []
    empty_inventories = set()
    try:
        for line in sys.stdin:
            command = json.loads(line)
            current = command["op"]
            if current not in OPS or current in seen or command["ordinal"] != len(seen) + 1:
                raise ValueError("invalid parent operation")
            if current != "unload" and current != "final_inventory" and current != OPS[len(seen)]:
                raise ValueError("out-of-order operation")
            seen.append(current)
            try:
                if current == "catalog":
                    matches = [
                        m
                        for m in client.llm.list_downloaded()
                        if model_matches(m.info.to_dict(), spec["artifact"])
                    ]
                    if len(matches) != 1:
                        raise ValueError("exact catalog association unavailable")
                    selected = matches[0]
                    value = selected.info.to_dict()
                elif current in {"inventory", "final_inventory"}:
                    value = [m.identifier for m in client.llm.list_loaded()]
                    if current == "inventory" and not value:
                        empty_inventories.add("llm")
                elif current == "embeddings":
                    value = [m.identifier for m in client.embedding.list_loaded()]
                    if not value:
                        empty_inventories.add("embedding")
                elif current == "load":
                    if (
                        selected is None
                        or seen[:4] != list(OPS[:4])
                        or empty_inventories != {"llm", "embedding"}
                    ):
                        raise ValueError("load prerequisites absent")
                    m = client.llm.load_new_instance(
                        selected.model_key,
                        spec["instance"],
                        ttl=spec["ttl_seconds"],
                        config=spec["config"],
                    )
                    if m.identifier != spec["instance"]:
                        raise ValueError("owned identifier not returned")
                    owned = m
                    value = {"identifier": m.identifier}
                elif current == "info":
                    value = owned.get_info().to_dict()
                    if (
                        value["identifier"] != spec["instance"]
                        or not model_matches(value, spec["artifact"])
                        or value["modelKey"] != selected.model_key
                        or value["contextLength"] != 16384
                    ):
                        raise ValueError("loaded identity/context mismatch")
                elif current == "config":
                    value = owned.get_load_config().to_dict()
                elif current == "template":
                    chat = lmstudio.Chat(PROMPT["system"])
                    chat.add_user_message(PROMPT["user"])
                    formatted = owned.apply_prompt_template(chat)
                    if not formatted:
                        raise ValueError("empty formatted prompt")
                    new(path / "formatted-prompt.json", {"formatted": formatted})
                    value = {"sha256": sha(formatted.encode()), "characters": len(formatted)}
                elif current == "tokenize":
                    if not formatted:
                        raise ValueError("no formatted prompt")
                    tokens = list(owned.tokenize(formatted))
                    if not tokens or any(type(t) is not int or t < 0 for t in tokens):
                        raise ValueError("invalid tokens")
                    new(path / "tokens.json", {"tokens": tokens})
                    value = {"token_count": len(tokens), "token_ids_sha256": sha(encode(tokens))}
                elif current == "unload":
                    if owned is None or owned.identifier != spec["instance"]:
                        raise ValueError("no owned instance")
                    owned.unload()
                    value = {"unloaded_identifier": owned.identifier}
                    owned = None
                new(
                    path / f"result-{command['ordinal']:02d}.json",
                    {"op": current, "status": "completed", "value": value},
                )
            except Exception as exc:
                new(
                    path / f"result-{command['ordinal']:02d}.json",
                    {"op": current, "status": "error", "error_type": type(exc).__name__},
                )
    finally:
        client.close()


def cleanup_confirmed(results, instance):
    unload = results.get("unload", {})
    inventory = results.get("final_inventory", {})
    return (
        unload.get("status") == "completed"
        and unload.get("value", {}).get("unloaded_identifier") == instance
        and inventory.get("status") == "completed"
        and isinstance(inventory.get("value"), list)
        and instance not in inventory["value"]
    )


def run(run_id):
    from jobhunter.p16_lab_qualification import (
        _file_identity,
        local_safety_baseline,
        observe_local_resources,
        sample_local_safety,
    )

    spec = plan(run_id)
    weight = Path("/mnt/f/LLM") / spec["artifact"]["artifact_catalog_path"]
    if list(_file_identity(weight)) != spec["file_identity"]:
        raise ValueError("weight changed since rehash")
    path = PRIVATE / run_id
    host = PRIVATE / (run_id + ".host.jsonl")
    path.mkdir(mode=0o700)
    new(path / "plan.json", spec)
    log = path / "parent.jsonl"
    lock = (PRIVATE / "owned-runtime.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    baseline = local_safety_baseline()
    started = time.monotonic()
    results = {}
    control = 0
    samples = 0
    minimum = {"gpu_free_mib": None, "windows_available_bytes": None, "wsl_available_kib": None}
    worker = None
    owned = False
    unknown = False
    error = None

    def sample():
        nonlocal samples
        local = observe_local_resources()
        safety = sample_local_safety(baseline)
        h = host_samples(host)
        g = local["gpu"]
        w = local["wsl"]
        if (
            g is None
            or w is None
            or g["free_mib"] < 512
            or w["MemAvailable"] < 8 * 1024**2
            or not safety["local_observation_complete"]
            or safety["gpu_thermal_throttling"] is not False
            or safety["wsl_oom_kill_delta"] != 0
            or safety["wsl_swap_growth_mib"] > 512
            or local["duration_seconds"] + safety["duration_seconds"] > 1
        ):
            raise ValueError("unsafe local resources")
        for key, value in (
            ("gpu_free_mib", g["free_mib"]),
            ("windows_available_bytes", h["available_bytes"]),
            ("wsl_available_kib", w["MemAvailable"]),
        ):
            minimum[key] = value if minimum[key] is None else min(minimum[key], value)
        samples += 1
        event(log, "resource_sample", host=h, gpu=g, wsl=w, safety=safety)

    def invoke(op, *, cleanup=False):
        nonlocal control, unknown
        if not cleanup:
            sample()
        cost = 3 if op in NAMESPACES else 1
        if control + cost > 16 or time.monotonic() - started > 100:
            raise ValueError("probe budget exhausted")
        control += cost
        ordinal = len(results) + 1
        event(log, "operation_reserved", op=op, ordinal=ordinal, control=cost)
        worker.stdin.write(encode({"op": op, "ordinal": ordinal}))
        worker.stdin.flush()
        target = path / f"result-{ordinal:02d}.json"
        deadline = min(started + 100, time.monotonic() + (55 if op == "load" else 8))
        next_sample = time.monotonic()
        while not target.is_file():
            if worker.poll() is not None or time.monotonic() >= deadline:
                unknown = True
                raise RuntimeError("operation outcome unknown")
            if not cleanup and time.monotonic() >= next_sample:
                try:
                    sample()
                except Exception:
                    unknown = True
                    raise
                next_sample = time.monotonic() + 0.4
            time.sleep(0.05)
        # Exclusive file publication is not atomic; wait for its complete JSON line.
        while True:
            try:
                result = json.loads(target.read_bytes())
                break
            except ValueError:
                if time.monotonic() >= deadline:
                    unknown = True
                    raise
                time.sleep(0.02)
        if result["op"] != op:
            unknown = True
            raise ValueError("worker response mismatch")
        results[op] = result
        event(log, "operation_completed", op=op, status=result["status"])
        if result["status"] != "completed":
            if op == "load":
                unknown = True
            raise RuntimeError(f"{op}: {result.get('error_type')}")
        return result["value"]

    try:
        sample()
        worker = subprocess.Popen(
            [str(SDK), "-I", "-B", str(Path(__file__).resolve()), path.name, "--child"],
            cwd=ROOT,
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=(path / "sdk-stderr.log").open("xb"),
        )
        catalog = invoke("catalog")
        if not model_matches(catalog, spec["artifact"]):
            raise ValueError("catalog mismatch")
        if invoke("inventory") or invoke("embeddings"):
            raise ValueError("pre-existing loaded model; refuse load")
        loaded = invoke("load")
        owned = loaded["identifier"] == spec["instance"]
        if not owned:
            raise ValueError("ownership mismatch")
        invoke("info")
        invoke("config")
        invoke("template")
        invoke("tokenize")
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    finally:
        if worker is not None:
            if owned and not unknown and worker.poll() is None:
                try:
                    invoke("unload", cleanup=True)
                    owned = False
                    remaining = invoke("final_inventory", cleanup=True)
                    if spec["instance"] in remaining:
                        raise ValueError("owned instance remains")
                except Exception as exc:
                    unknown = True
                    error = error or f"cleanup: {type(exc).__name__}"
            try:
                worker.stdin.close()
                worker.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                worker.kill()
                worker.wait()
                unknown = True
        try:
            sample()
        except Exception as exc:
            error = error or f"final resource: {type(exc).__name__}: {exc}"
        (PRIVATE / (run_id + ".host.stop")).touch(exist_ok=False)
        lock.close()
    stable = list(_file_identity(weight)) == spec["file_identity"]
    removed = cleanup_confirmed(results, spec["instance"])
    if not stable:
        error = error or "weight identity changed"
    if error is None and not removed:
        error = "cleanup not confirmed"
    result = {
        "scope": spec["scope"],
        "status": "completed" if error is None and not unknown else "stopped",
        "error": error,
        "unknown_outcome": unknown,
        "control_reserved": control,
        "resource_samples": samples,
        "minimum": minimum,
        "elapsed_seconds": time.monotonic() - started,
        "results": results,
        "owned_instance_removed": removed,
        "weight_identity_stable": stable,
        "generation_requests": 0,
        "actual_experiment_cell": False,
        "http_template_parity_established": False,
        "server_idle_established": False,
        "inference_authorized": False,
    }
    new(path / "receipt.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    parser.add_argument("--child", action="store_true")
    args = parser.parse_args()
    if args.child:
        child(PRIVATE / args.run_id)
    else:
        print(json.dumps(run(args.run_id), indent=2, sort_keys=True))
