"""Bounded native Windows memory/resource-exhaustion sampling for P16 lab.

Run on the Windows host, not inside WSL. No model or server operations.
Writes private JSONL to a caller-selected existing directory.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path


class MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_uint32),
        ("load", ctypes.c_uint32),
        *[
            (name, ctypes.c_uint64)
            for name in (
                "total_physical",
                "available_physical",
                "total_page",
                "available_page",
                "total_virtual",
                "available_virtual",
                "available_extended_virtual",
            )
        ],
    ]


def memory():
    if os.name != "nt":
        raise RuntimeError("native Windows required")
    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    fn = ctypes.windll.kernel32.GlobalMemoryStatusEx
    fn.argtypes = [ctypes.POINTER(MemoryStatus)]
    fn.restype = ctypes.c_int
    if not fn(ctypes.byref(status)):
        raise OSError("GlobalMemoryStatusEx failed")
    return {
        "total_bytes": status.total_physical,
        "available_bytes": status.available_physical,
        "available_commit_bytes": status.available_page,
    }


def exhaustion_record():
    # The latest recorded Windows resource-exhaustion detection, not a
    # comprehensive detector of every application allocation failure.
    result = subprocess.run(
        [
            "wevtutil.exe",
            "qe",
            "System",
            "/q:*[System[Provider[@Name='Microsoft-Windows-Resource-Exhaustion-Detector']"
            " and (EventID=2004)]]",
            "/rd:true",
            "/c:1",
            "/f:xml",
        ],
        capture_output=True,
        timeout=1,
        check=True,
    )
    if not result.stdout.strip():
        return 0
    root = ET.fromstring(result.stdout)
    rows = root.findall(".//{*}EventRecordID")
    if len(rows) != 1 or rows[0].text is None:
        raise ValueError("unexpected Windows event log response")
    return int(rows[0].text)


def run(path, seconds):
    if not 1 <= seconds <= 180:
        raise ValueError("invalid bounded sampling duration")
    baseline = exhaustion_record()
    start = time.monotonic()
    with path.open("x", encoding="utf-8") as f:
        seq = 0
        while time.monotonic() - start < seconds and not path.with_suffix(".stop").exists():
            sample_start = time.monotonic()
            try:
                status = memory()
                current = exhaustion_record()
                status["resource_exhaustion_changed"] = current != baseline
                status["latest_resource_exhaustion_record"] = current
                status["error"] = None
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                status = {"error": type(exc).__name__}
            status.update(
                {
                    "seq": seq,
                    "observed_at": time.time(),
                    "duration_seconds": time.monotonic() - sample_start,
                }
            )
            f.write(json.dumps(status, sort_keys=True, allow_nan=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
            seq += 1
            if (
                status["error"] is not None
                or status.get("resource_exhaustion_changed")
                or status.get("available_bytes", 0) < 8 * 1024**3
            ):
                break
            time.sleep(max(0, 0.25 - (time.monotonic() - sample_start)))
    print(json.dumps({"samples": seq, "baseline_resource_exhaustion_record": baseline}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--seconds", type=int, default=10)
    args = parser.parse_args()
    run(args.path, args.seconds)
