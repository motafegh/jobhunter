"""Bounded native Windows observation of only named fictional model inputs.

The CLI subscription is global; discard all nonmatching events in memory.
Never publish unrelated event content or output. One subscription per run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import threading
import time
from pathlib import Path

IDS = {"serving-m0-20261130-03", "serving-m1-20261130-01"}
CLI = Path.home() / ".cache/lm-studio/bin/lms.exe"
BACKEND = (
    Path.home()
    / ".cache/lm-studio/extensions/backends/llama.cpp-win-x86_64-nvidia-cuda12-avx2-2.83.0"
)
MARKER = "P16-SYNTHETIC-SERVING-20261130."


def match_input(row, instance):
    if not isinstance(row, dict) or row.get("modelIdentifier") != instance:
        return None
    if row.get("type") != "llm.prediction.input":
        return None
    value = row.get("input")
    if not isinstance(value, str) or MARKER not in value or len(value) > 20000:
        return None
    return {"modelIdentifier": instance, "type": row["type"], "input": value}


def save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=True, sort_keys=True)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())


def backend_observation():
    # Query only the expected inference executable, not process command lines.
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "Get-Process -Name llama-server -ErrorAction SilentlyContinue | "
            "Select-Object Id,Path | ConvertTo-Json -Compress",
        ],
        capture_output=True,
        text=True,
        timeout=3,
        check=False,
    )
    if not r.stdout.strip():
        return []
    value = json.loads(r.stdout)
    rows = value if isinstance(value, list) else [value]
    out = []
    for row in rows:
        path = Path(row["Path"])
        if path.resolve() != (BACKEND / "llama-server.exe").resolve():
            continue
        out.append({"pid": row["Id"], "path": str(path), "observed_at": time.time()})
    return out


def run(root, run_id):
    if os.name != "nt" or run_id not in IDS:
        raise ValueError("invalid native serving run")
    instance = "jobhunter-e3-" + run_id
    matched = []
    dropped = 0
    lock = threading.Lock()
    proc = subprocess.Popen(
        [str(CLI), "log", "stream", "--source", "model", "--filter", "input", "--json"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        encoding="utf-8",
        errors="replace",
    )

    def reader():
        nonlocal dropped
        for line in proc.stdout:
            try:
                row = match_input(json.loads(line), instance)
            except ValueError:
                row = None
            with lock:
                if row is not None and len(matched) < 3:
                    matched.append(row)
                else:
                    dropped += 1

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    start = time.monotonic()
    backend = []
    observed_load = False
    try:
        time.sleep(1)
        if proc.poll() is not None:
            raise RuntimeError("CLI subscription exited")
        ready = root / (run_id + ".observer-ready.jsonl")
        identity = {
            "instance": instance,
            "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "subscription_reserved": 1,
        }

        def heartbeat():
            with ready.open("a", encoding="utf-8") as f:
                f.write(json.dumps(identity, sort_keys=True) + "\n")
                f.flush()
                os.fsync(f.fileno())

        heartbeat()
        while time.monotonic() - start < 140 and not (root / (run_id + ".host.stop")).exists():
            if proc.poll() is not None:
                break
            heartbeat()
            if (root / run_id / "result-04.json").exists() and not observed_load:
                observed_load = True
                try:
                    backend = backend_observation()
                except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
                    backend = []
            time.sleep(0.15)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        thread.join(timeout=3)
    files = {}
    if backend:
        for name in (
            "llama-server.exe",
            "llama-server-impl.dll",
            "llama.dll",
            "ggml-cuda.dll",
            "backend-manifest.json",
        ):
            p = BACKEND / name
            before = p.stat()
            with p.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            after = p.stat()
            if (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns):
                files[name] = {"bytes": after.st_size, "sha256": digest}
    with lock:
        result = {
            "instance": instance,
            "matching_input_events": matched,
            "discarded_lines": dropped,
            "backend_process_observations": backend,
            "backend_disk_files": files,
            "observer_exited": proc.poll() is not None,
            "subscription_reserved": 1,
        }
    save(root / (run_id + ".observer.json"), result)
    print(json.dumps({k: v for k, v in result.items() if k != "matching_input_events"}))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("run_id")
    a = p.parse_args()
    run(a.root, a.run_id)
