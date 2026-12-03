"""Owned primary-model technical qualification: load/tokenization or fixed synthetic generation.

Parent reserves each fixed SDK operation, supervises time/resources, and
records actual outcomes. The structured mode admits only two fixed fictional
predictions, never a comparative cell or source data.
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
STRUCTURED_OPS = (*OPS[:-2], "http_structured", "cancel_prediction", *OPS[-2:])
SERVING_OPS = (*OPS[:-2], "http_structured", *OPS[-2:])
SERVING_RUNS = {"serving-m0-20261130-03": "M0", "serving-m1-20261130-01": "M1"}
SERVING_PROMPT = {
    "system": PROMPT["system"],
    "user": "P16-SYNTHETIC-SERVING-20261130. Fictional catalogue. "
    + "The red circle and the blue triangle are distractors. "
    + "The square is green. مربع سبز است. " * 12
    + "Return the color of the square in English.",
}
GEN_OPS = {"http_structured", "cancel_prediction"}
CANCEL_PROMPT = (
    "Write the numbers from one through five hundred, one number per line. Do not summarize."
)
HTTP_ROUTE = "http://" + HOST + "/v1/chat/completions"
SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}
TECH_PLAN = ROOT / "docs/working-memory/2026-11-30_P16_M0_SYNTHETIC_PROBE_PROTOCOL.md"


def structured_body(instance, output_cap=128, prompt=None):
    prompt = PROMPT if prompt is None else prompt
    if output_cap not in (128, 512):
        raise ValueError("unexpected technical output cap")
    return {
        "model": instance,
        "stream": False,
        "temperature": 0,
        "seed": 17,
        "max_tokens": output_cap,
        "messages": [
            {"role": "system", "content": prompt["system"]},
            {"role": "user", "content": prompt["user"]},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "synthetic_color", "schema": SCHEMA},
        },
    }


def summarize_http(status, body, instance):
    result = {
        "http_status": status,
        "terminal_response": True,
        "schema_valid": False,
        "correct_answer": False,
        "usage": None,
        "model_match": False,
        "finish_reason": None,
    }
    if status != 200:
        return result
    try:
        data = json.loads(body)
        result["model_match"] = data.get("model") == instance
        usage = data.get("usage")
        if (
            isinstance(usage, dict)
            and all(
                type(usage.get(k)) is int and usage[k] >= 0
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            )
            and usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"]
        ):
            result["usage"] = usage
        choice = data["choices"][0]
        result["finish_reason"] = choice.get("finish_reason")
        answer = json.loads(choice["message"]["content"])
        result["schema_valid"] = (
            isinstance(answer, dict)
            and set(answer) == {"answer"}
            and isinstance(answer["answer"], str)
        )
        result["correct_answer"] = (
            result["schema_valid"] and answer["answer"].strip().casefold() == "green"
        )
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        pass
    return result


def cancel_terminal_confirmed(value, instance):
    """Server terminal reason and exact target are separate from usage."""
    return (
        value.get("cancel_sent") is True
        and value.get("requested_model_specifier")
        == {"type": "query", "query": {"identifier": instance}}
        and value.get("returned_model_matches") is True
        and value.get("server_terminal") is True
        and value.get("stats", {}).get("stopReason") == "userStopped"
    )


def cancel_usage_within_budget(value):
    count = value.get("stats", {}).get("predictedTokensCount")
    return type(count) is int and 0 <= count < 512


def cancel_confirmed(value, instance):
    """Full terminal and measured accounting gate; unknown usage is not zero."""
    return cancel_terminal_confirmed(value, instance) and cancel_usage_within_budget(value)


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


def probe_role(run_id):
    if run_id in SERVING_RUNS:
        return SERVING_RUNS[run_id]
    if run_id.startswith("serving-"):
        raise ValueError("unapproved serving run")
    if run_id == "structured-m1-20261130-01":
        return "M1"
    if run_id.startswith("structured-") and run_id != "structured-m0-20261130-02":
        raise ValueError("no further structured run admitted by the recorded protocol")
    return "M0"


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
    role = probe_role(run_id)
    artifact = next(a for a in artifacts["artifacts"] if a["role"] == role)
    rehash_path = REHASH if role == "M0" else PRIVATE / "m1-weight-rehash-20261130.json"
    rehash = json.loads(rehash_path.read_bytes())
    rights = json.loads(RIGHTS.read_bytes())
    if (
        rehash["sha256"] != artifact["sha256"]
        or rehash["bytes"] != artifact["bytes"]
        or rehash["status"] != "bytes_verified"
        or rights["local_rehash"][role]["sha256"] != artifact["sha256"]
        or not rights["local_rehash"][role]["verified"]
    ):
        raise ValueError("artifact/provenance receipt mismatch")
    structured = run_id.startswith("structured-")
    result = {
        "scope": "owned_non_generating_M0_technical_probe",
        "actual_experiment_cell": False,
        "generation_allowed": False,
        "requirements_sha256": FROZEN,
        "script_sha256": sha(Path(__file__).read_bytes()),
        "host_monitor_sha256": sha((ROOT / "scripts/p16_windows_host_monitor.py").read_bytes()),
        "model_role": role,
        "rehash_sha256": sha(rehash_path.read_bytes()),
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
    if run_id.startswith("broker-controls-"):
        result.update(
            {
                "scope": "parent_broker_read_only_controls",
                "operations": list(OPS[:3]),
                "control_cap": 9,
                "max_wall_seconds": 25,
                "generation_allowed": False,
            }
        )
    if structured:
        protocol = (
            ROOT
            / "docs/working-memory"
            / (
                "2026-11-30_P16_M0_SYNTHETIC_PROBE_REV2.md"
                if role == "M0"
                else "2026-11-30_P16_M1_SYNTHETIC_PROBE_PROTOCOL.md"
            )
        )
        result.update(
            {
                "scope": f"owned_synthetic_{role}_generation_probe",
                "generation_allowed": True,
                "generation_cap": 2,
                "output_caps": {"http_structured": 512, "cancel_prediction": 512},
                "template_opts": {"omitBosToken": False},
                "control_cap": 17,
                "max_tcp": 4,
                "max_wall_seconds": 120,
                "ttl_seconds": 150,
                "operations": list(STRUCTURED_OPS),
                "http_route": HTTP_ROUTE,
                "http_request": structured_body(result["instance"], 512),
                "cancel_prompt": CANCEL_PROMPT,
                "technical_protocol_sha256": sha(TECH_PLAN.read_bytes()),
                "technical_revision_sha256": sha(protocol.read_bytes()),
            }
        )
    if run_id in SERVING_RUNS:
        protocol = ROOT / "docs/working-memory/2026-11-30_P16_SERVING_OBSERVATION_PROTOCOL.md"
        result.update(
            {
                "scope": f"owned_synthetic_{role}_serving_observation",
                "generation_allowed": True,
                "generation_cap": 1,
                "output_caps": {"http_structured": 512},
                "template_opts": {"omitBosToken": False},
                "control_cap": 16,
                "max_tcp": 4,
                "max_wall_seconds": 120,
                "ttl_seconds": 150,
                "operations": list(SERVING_OPS),
                "http_route": HTTP_ROUTE,
                "prompt": SERVING_PROMPT,
                "http_request": structured_body(result["instance"], 512, SERVING_PROMPT),
                "technical_protocol_sha256": sha(protocol.read_bytes()),
                "observer_sha256": sha(
                    (ROOT / "scripts/p16_windows_serving_observer.py").read_bytes()
                ),
                "observer_required": True,
            }
        )
    return result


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
    original_cancel = sync_api.SyncChannel.cancel

    def audit(name, args):
        if name == "socket.connect":
            if (
                args[1] != ("127.0.0.1", 18080)
                or counts["tcp"] >= spec["max_tcp"]
                or (current not in NAMESPACES and current != "http_structured")
            ):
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
        allowed = (current == "load" and endpoint._API_ENDPOINT == "loadModel") or (
            spec["generation_allowed"]
            and current == "cancel_prediction"
            and endpoint._API_ENDPOINT == "predict"
        )
        if not allowed or self.API_NAMESPACE != "llm" or counts["op:" + current]:
            raise RuntimeError("unexpected channel")
        counts["op:" + current] += 1
        if current == "cancel_prediction":
            selector = endpoint.creation_params["modelSpecifier"]
            if selector != {"type": "query", "query": {"identifier": spec["instance"]}}:
                raise RuntimeError("foreign prediction selector")
            new(path / "cancel-request.json", endpoint.creation_params)
            event(
                journal,
                "prediction_target_verified",
                request_sha256=sha(encode(endpoint.creation_params)),
            )
        event(
            journal, "load_channel_reserved" if current == "load" else "prediction_channel_reserved"
        )
        with original_channel(self, endpoint) as ch:
            yield ch

    def cancel(self):
        if current != "cancel_prediction" or not spec["generation_allowed"] or counts["cancel"]:
            raise RuntimeError("unexpected cancellation")
        counts["cancel"] += 1
        event(journal, "cancel_message_reserved")
        original_cancel(self)
        event(journal, "cancel_message_sent")

    _ws_impl.aconnect_ws = connect
    _ws_impl.AsyncWebsocketHandler._authenticate = auth
    sync_api._SyncSession.remote_call = rpc
    sync_api._SyncSession._create_channel = channel
    sync_api.SyncChannel.cancel = cancel
    sys.addaudithook(audit)
    lmstudio.set_sync_api_timeout(55)
    client = lmstudio.Client(HOST)
    selected = None
    owned = None
    formatted = None
    seen = []
    operations = spec["operations"]
    token_count = None
    verified_info = False
    verified_config = False
    http_terminal = False
    empty_inventories = set()
    try:
        for line in sys.stdin:
            command = json.loads(line)
            current = command["op"]
            if current not in operations or current in seen or command["ordinal"] != len(seen) + 1:
                raise ValueError("invalid parent operation")
            if (
                current != "unload"
                and current != "final_inventory"
                and current != operations[len(seen)]
            ):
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
                    verified_info = True
                elif current == "config":
                    value = owned.get_load_config().to_dict()
                    verified_config = (
                        value["contextLength"] == 16384
                        and value["gpu"]["ratio"] == 0.65
                        and value["gpuStrictVramCap"] is True
                        and value["offloadKVCacheToGpu"] is False
                    )
                elif current == "template":
                    chat = lmstudio.Chat(spec["prompt"]["system"])
                    chat.add_user_message(spec["prompt"]["user"])
                    formatted = owned.apply_prompt_template(
                        chat, opts=spec.get("template_opts", {})
                    )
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
                    token_count = len(tokens)
                    value = {"token_count": token_count, "token_ids_sha256": sha(encode(tokens))}
                elif current == "http_structured":
                    if (
                        not verified_info
                        or not verified_config
                        or not token_count
                        or token_count + spec["http_request"]["max_tokens"] > 16384
                        or owned.identifier != spec["instance"]
                    ):
                        raise ValueError("generation prerequisites missing")
                    body = encode(spec["http_request"])
                    new(path / "http-request.json", spec["http_request"])

                    def http_hook(req, body=body):
                        if (
                            str(req.url) != HTTP_ROUTE
                            or req.method != "POST"
                            or req.content != body
                            or counts["http"]
                        ):
                            raise RuntimeError("unexpected HTTP generation")
                        counts["http"] += 1
                        event(journal, "http_generation_reserved", request_sha256=sha(body))

                    with (
                        httpx.Client(
                            trust_env=False,
                            follow_redirects=False,
                            timeout=30,
                            event_hooks={"request": [http_hook]},
                        ) as http,
                        http.stream(
                            "POST",
                            HTTP_ROUTE,
                            content=body,
                            headers={"Content-Type": "application/json"},
                        ) as response,
                    ):
                        chunks = []
                        total = 0
                        for chunk in response.iter_bytes():
                            total += len(chunk)
                            if total > 128 * 1024:
                                raise ValueError("response cap exceeded")
                            chunks.append(chunk)
                        raw = b"".join(chunks)
                        with (path / "http-response.bin").open("xb") as f:
                            f.write(raw)
                            f.flush()
                            os.fsync(f.fileno())
                        value = summarize_http(response.status_code, raw, spec["instance"])
                        value["response_sha256"] = sha(raw)
                        value["sdk_prompt_tokens"] = token_count
                        value["usage_count_match"] = (
                            value["usage"] is not None
                            and value["usage"]["prompt_tokens"] == token_count
                        )
                        http_terminal = (
                            response.status_code == 200
                            and value["model_match"]
                            and value["finish_reason"] in {"stop", "length"}
                        )
                elif current == "cancel_prediction":
                    if not http_terminal or not verified_info or not verified_config:
                        raise ValueError("prediction prerequisites missing")
                    count = 0
                    sent_at = None
                    stream = owned.respond_stream(
                        CANCEL_PROMPT, config={"maxTokens": 512, "temperature": 0}
                    )
                    for _fragment in stream:
                        count += 1
                        if sent_at is None:
                            stream.cancel()
                            sent_at = time.monotonic()
                    result = stream.result()
                    value = {
                        "cancel_sent": counts["cancel"] == 1,
                        "fragments_seen": count,
                        "requested_model_specifier": json.loads(
                            (path / "cancel-request.json").read_bytes()
                        )["modelSpecifier"],
                        "returned_model": result.model_info.to_dict(),
                        "returned_model_matches": model_matches(
                            result.model_info.to_dict(), spec["artifact"]
                        )
                        and result.model_info.model_key == selected.model_key,
                        "server_terminal": True,
                        "stats": result.stats.to_dict(),
                        "seconds_after_cancel": time.monotonic() - sent_at
                        if sent_at is not None
                        else None,
                    }
                    new(path / "cancel-result.json", {**value, "content": result.content})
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


def read_observer_heartbeat(path, now=None):
    raw = path.read_bytes()
    if not raw or len(raw) > 1024 * 1024:
        raise ValueError("observer heartbeat unavailable")
    rows = raw.split(b"\n")[:-1]
    if not rows:
        raise ValueError("no complete observer heartbeat")
    r = json.loads(rows[-1])
    now = time.time() if now is None else now
    if not -1 <= now - path.stat().st_mtime <= 2:
        raise ValueError("stale observer heartbeat")
    return r


def resource_failures(local, safety):
    """Report each failed observation without changing the existing safety caps."""
    errors = []
    g = local["gpu"]
    w = local["wsl"]
    if g is None:
        errors.append("gpu_unavailable")
    elif g["free_mib"] < 512:
        errors.append("gpu_below_floor")
    if w is None:
        errors.append("wsl_memory_unavailable")
    elif w["MemAvailable"] < 8 * 1024**2:
        errors.append("wsl_memory_below_floor")
    if not safety["local_observation_complete"]:
        errors.append("local_safety_observation_incomplete")
    if safety["gpu_thermal_throttling"] is not False:
        errors.append("gpu_thermal_active_or_unknown")
    if safety["wsl_oom_kill_delta"] != 0:
        errors.append("wsl_oom_delta_nonzero_or_unknown")
    if safety["wsl_swap_growth_mib"] is None or safety["wsl_swap_growth_mib"] > 512:
        errors.append("wsl_swap_growth_unsafe_or_unknown")
    if local["duration_seconds"] + safety["duration_seconds"] > 1:
        errors.append("local_sample_deadline_exceeded")
    return errors


def run(run_id):
    from jobhunter.p16_lab_qualification import (
        _file_identity,
        local_safety_baseline,
        observe_local_resources,
        sample_local_safety,
    )

    spec = plan(run_id)
    broker_controls = spec["scope"] == "parent_broker_read_only_controls"
    weight = Path("/mnt/f/LLM") / spec["artifact"]["artifact_catalog_path"]
    if list(_file_identity(weight)) != spec["file_identity"]:
        raise ValueError("weight changed since rehash")
    path = PRIVATE / run_id
    host = PRIVATE / (run_id + ".host.jsonl")
    if spec.get("observer_required"):
        ready = PRIVATE / (run_id + ".observer-ready.jsonl")
        observation = read_observer_heartbeat(ready)
        if (
            observation["instance"] != spec["instance"]
            or observation["script_sha256"] != spec["observer_sha256"]
            or observation["subscription_reserved"] != 1
        ):
            raise ValueError("serving observer not ready")
    path.mkdir(mode=0o700)
    new(path / "plan.json", spec)
    (path / "executed-script.py").write_bytes(Path(__file__).read_bytes())
    log = path / "parent.jsonl"
    lock = (PRIVATE / "owned-runtime.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    baseline = local_safety_baseline()
    started = time.monotonic()
    results = {}
    control = 0
    generation = 0
    samples = 0
    last_sample = None
    max_sample_gap = 0.0
    degraded_cleanup_monitoring = False
    minimum = {"gpu_free_mib": None, "windows_available_bytes": None, "wsl_available_kib": None}
    worker = None
    owned = False
    unknown = False
    error = None

    def sample():
        nonlocal samples, last_sample, max_sample_gap
        local = observe_local_resources()
        safety = sample_local_safety(baseline)
        try:
            h = host_samples(host)
        except (OSError, ValueError) as exc:
            event(
                log,
                "resource_sample_rejected",
                reason="host_observation_invalid",
                detail=str(exc),
                local=local,
                safety=safety,
            )
            raise
        g = local["gpu"]
        w = local["wsl"]
        failures = resource_failures(local, safety)
        if failures:
            event(
                log,
                "resource_sample_rejected",
                reason="local_observation_invalid",
                failures=failures,
                local=local,
                safety=safety,
                host=h,
            )
            raise ValueError("unsafe local resources: " + ",".join(failures))
        for key, value in (
            ("gpu_free_mib", g["free_mib"]),
            ("windows_available_bytes", h["available_bytes"]),
            ("wsl_available_kib", w["MemAvailable"]),
        ):
            minimum[key] = value if minimum[key] is None else min(minimum[key], value)
        samples += 1
        measured_at = time.monotonic()
        gap = measured_at - last_sample if last_sample is not None else 0.0
        last_sample = measured_at
        max_sample_gap = max(max_sample_gap, gap)
        event(
            log, "resource_sample", host=h, gpu=g, wsl=w, safety=safety, monotonic_gap_seconds=gap
        )
        if gap > 1:
            raise ValueError("resource sampling cadence exceeded")

    def invoke(op, *, cleanup=False):
        nonlocal control, generation, unknown, degraded_cleanup_monitoring

        def monitor():
            nonlocal degraded_cleanup_monitoring
            try:
                sample()
            except Exception as exc:
                if not cleanup:
                    raise
                degraded_cleanup_monitoring = True
                event(log, "cleanup_monitor_degraded", error_type=type(exc).__name__)

        if broker_controls and (op not in OPS[:3] or cleanup):
            raise ValueError("broker control operation forbidden")
        monitor()
        gen = int(op in GEN_OPS)
        cost = 3 if op in NAMESPACES else 0 if op == "http_structured" else 1
        if (
            control + cost > spec["control_cap"]
            or generation + gen > spec.get("generation_cap", 0)
            or time.monotonic() - started > spec["max_wall_seconds"]
        ):
            raise ValueError("probe budget exhausted")
        control += cost
        generation += gen
        ordinal = len(results) + 1
        event(log, "operation_reserved", op=op, ordinal=ordinal, control=cost, generation=gen)
        worker.stdin.write(encode({"op": op, "ordinal": ordinal}))
        worker.stdin.flush()
        target = path / f"result-{ordinal:02d}.json"
        deadline = min(
            started + spec["max_wall_seconds"],
            time.monotonic() + (55 if op == "load" else 35 if op in GEN_OPS else 8),
        )
        next_sample = time.monotonic()
        while not target.is_file():
            if worker.poll() is not None or time.monotonic() >= deadline:
                unknown = True
                raise RuntimeError("operation outcome unknown")
            if time.monotonic() >= next_sample:
                try:
                    monitor()
                except Exception:
                    unknown = True
                    raise
                next_sample = time.monotonic() + 0.2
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
            if op == "load" or op in GEN_OPS:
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
        if broker_controls:
            from jobhunter.p16_lab_broker import OWNED_CONTROL_OPS, OwnedControlBroker

            broker = OwnedControlBroker(invoke)
            for ordinal, op in enumerate(OWNED_CONTROL_OPS, 1):
                broker.dispatch({"op": op, "ordinal": ordinal})
        else:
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
            if spec["generation_allowed"]:
                http_result = invoke("http_structured")
                if (
                    http_result["http_status"] != 200
                    or not http_result["model_match"]
                    or http_result["finish_reason"] not in {"stop", "length"}
                ):
                    unknown = True
                    raise RuntimeError("HTTP generation terminal status unverified")
                if "cancel_prediction" in spec["operations"]:
                    cancel_result = invoke("cancel_prediction")
                    if not cancel_confirmed(cancel_result, spec["instance"]):
                        error = (
                            "cancellation usage unknown or outside budget"
                            if cancel_terminal_confirmed(cancel_result, spec["instance"])
                            else "cancellation terminal not established"
                        )
                if not (
                    http_result["correct_answer"]
                    and http_result["usage_count_match"]
                    and http_result["finish_reason"] == "stop"
                ):
                    error = error or "fixed HTTP correctness or token parity not established"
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
    if error is None and not removed and not broker_controls:
        error = "cleanup not confirmed"
    if degraded_cleanup_monitoring or max_sample_gap > 1:
        error = error or "resource monitoring cadence/cleanup qualification incomplete"
    result = {
        "scope": spec["scope"],
        "status": "completed" if error is None and not unknown else "stopped",
        "error": error,
        "unknown_outcome": unknown,
        "control_reserved": control,
        "resource_samples": samples,
        "max_sample_gap_seconds": max_sample_gap,
        "cleanup_monitoring_degraded": degraded_cleanup_monitoring,
        "minimum": minimum,
        "elapsed_seconds": time.monotonic() - started,
        "results": results,
        "owned_instance_removed": removed,
        **({"model_mutations": 0, "broker_controls_only": True} if broker_controls else {}),
        "weight_identity_stable": stable,
        "generation_requests": generation,
        "actual_experiment_cell": False,
        "http_template_parity_established": False,
        "fixed_http_usage_count_match": results.get("http_structured", {})
        .get("value", {})
        .get("usage_count_match"),
        "sdk_cancellation_confirmed": cancel_terminal_confirmed(
            results.get("cancel_prediction", {}).get("value", {}), spec["instance"]
        ),
        "sdk_cancellation_usage_within_budget": cancel_usage_within_budget(
            results.get("cancel_prediction", {}).get("value", {})
        ),
        "sdk_cancellation_full_gate": cancel_confirmed(
            results.get("cancel_prediction", {}).get("value", {}), spec["instance"]
        ),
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
