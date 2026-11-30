"""Host trace and owned model technical-probe controls, no live requests."""

from __future__ import annotations

import json
import os
import runpy

import pytest

from jobhunter.p16_lab import ROOT

P = runpy.run_path(str(ROOT / "scripts/p16_owned_model_probe.py"))


def record(**change):
    return {
        "seq": 0,
        "error": None,
        "resource_exhaustion_changed": False,
        "available_bytes": 16 * 1024**3,
        "available_commit_bytes": 20 * 1024**3,
        "observed_at": 100.0,
        "duration_seconds": 0.05,
        **change,
    }


def trace(tmp_path, rows, mtime=100.6):
    p = tmp_path / "host.jsonl"
    p.write_text("".join(json.dumps(r) + "\\n" for r in rows).replace("\\n", "\n"))
    os.utime(p, (mtime, mtime))
    return p


def test_native_clock_offset_and_fresh_arrival(tmp_path):
    p = trace(tmp_path, [record(), record(seq=1, observed_at=100.25)], mtime=100.85)
    r = P["host_samples"](p, now=101.0)
    assert r["seq"] == 1
    assert r["wsl_arrival_age_seconds"] == pytest.approx(0.15)
    assert r["native_to_wsl_timestamp_difference_seconds"] == pytest.approx(0.6)


@pytest.mark.parametrize(
    "change",
    [
        {"error": "OSError"},
        {"resource_exhaustion_changed": True},
        {"available_bytes": 8 * 1024**3 - 1},
        {"available_commit_bytes": 1},
        {"duration_seconds": 1.01},
        {"seq": 1},
    ],
)
def test_unsafe_host_row_stops_even_if_later_sample_safe(tmp_path, change):
    p = trace(tmp_path, [record(**change), record(seq=1, observed_at=100.25)])
    with pytest.raises(ValueError, match="unsafe"):
        P["host_samples"](p, now=100.7)


def test_stale_and_future_arrival(tmp_path):
    p = trace(tmp_path, [record()])
    for now in (101.61, 100.5):
        with pytest.raises(ValueError, match="stale"):
            P["host_samples"](p, now=now)


def test_discontinuous_host_samples(tmp_path):
    p = trace(tmp_path, [record(), record(seq=1, observed_at=101.01)], mtime=101.6)
    with pytest.raises(ValueError, match="discontinuous"):
        P["host_samples"](p, now=101.7)


def test_catalog_path_and_size_match_exactly():
    a = {"artifact_catalog_path": "repo/file.gguf", "bytes": 100}
    ok = {"path": "repo/file.gguf", "sizeBytes": 100, "format": "gguf"}
    assert P["model_matches"](ok, a)
    assert P["model_matches"](
        {**ok, "path": "F:\\\\LLM\\\\repo\\\\file.gguf".replace("\\\\", "\\")}, a
    )
    assert not P["model_matches"]({**ok, "path": "other/file.gguf"}, a)
    assert not P["model_matches"]({**ok, "sizeBytes": 101}, a)


def test_cleanup_requires_exact_unload_and_inventory_absence():
    key = "owned"
    result = {
        "unload": {"status": "completed", "value": {"unloaded_identifier": key}},
        "final_inventory": {"status": "completed", "value": []},
    }
    assert P["cleanup_confirmed"](result, key)
    assert not P["cleanup_confirmed"](
        {**result, "final_inventory": {"status": "completed", "value": [key]}}, key
    )
    assert not P["cleanup_confirmed"]({"final_inventory": result["final_inventory"]}, key)


def test_fixed_control_accounting_and_no_prediction():
    assert sum(3 if op in P["NAMESPACES"] else 1 for op in P["OPS"]) == 16
    assert not any("predict" in endpoint.lower() for _, endpoint in P["RPC"].values())
    assert P["CONFIG"]["contextLength"] == 16384
