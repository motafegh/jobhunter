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


def test_broker_controls_use_supervisor_reservations(tmp_path, monkeypatch):
    """Exercise the actual parent run with a fake SDK worker and safe sensors."""
    from pathlib import Path
    from types import SimpleNamespace

    import jobhunter.p16_lab_qualification as q

    run = P["run"]
    g = run.__globals__
    run_id = "broker-controls-offline"
    instance = "jobhunter-e3-" + run_id
    spec = {
        "scope": "parent_broker_read_only_controls",
        "artifact": {"artifact_catalog_path": "fake.gguf"},
        "file_identity": [1],
        "instance": instance,
        "generation_allowed": False,
        "control_cap": 9,
        "max_wall_seconds": 25,
        "operations": list(P["OPS"][:3]),
    }
    monkeypatch.setitem(g, "PRIVATE", tmp_path)
    monkeypatch.setitem(g, "plan", lambda _: spec)
    monkeypatch.setattr(q, "_file_identity", lambda _: [1])
    monkeypatch.setattr(q, "local_safety_baseline", lambda: {})
    monkeypatch.setattr(
        q,
        "observe_local_resources",
        lambda: {
            "gpu": {"free_mib": 1024},
            "wsl": {"MemAvailable": 16 * 1024**2},
            "duration_seconds": 0.01,
        },
    )
    monkeypatch.setattr(
        q,
        "sample_local_safety",
        lambda _: {
            "local_observation_complete": True,
            "gpu_thermal_throttling": False,
            "wsl_oom_kill_delta": 0,
            "wsl_swap_growth_mib": 0,
            "duration_seconds": 0.01,
        },
    )
    monkeypatch.setitem(g, "host_samples", lambda _: {"available_bytes": 16 * 1024**3})
    commands = []

    def write(raw):
        command = json.loads(raw)
        commands.append(command)
        rows = [
            json.loads(line)
            for line in (tmp_path / run_id / "parent.jsonl").read_text().splitlines()
        ]
        assert rows[-1]["event"] == "operation_reserved"
        assert rows[-1]["op"] == command["op"]
        assert rows[-1]["control"] == 3 and rows[-1]["generation"] == 0
        target = tmp_path / run_id / f"result-{command['ordinal']:02d}.json"
        target.write_text(json.dumps({"op": command["op"], "status": "completed", "value": []}))

    def launch(*args, **kwargs):
        kwargs["stderr"].close()
        return SimpleNamespace(
            stdin=SimpleNamespace(write=write, flush=lambda: None, close=lambda: None),
            poll=lambda: None,
            wait=lambda **_: 0,
        )

    monkeypatch.setattr(g["subprocess"], "Popen", launch)
    result = run(run_id)
    assert [c["op"] for c in commands] == ["catalog", "inventory", "embeddings"]
    assert result["status"] == "completed"
    assert result["control_reserved"] == 9
    assert result["generation_requests"] == result["model_mutations"] == 0
    assert not result["owned_instance_removed"] and not result["server_idle_established"]
    assert not result["inference_authorized"]
    assert (Path(tmp_path) / f"{run_id}.host.stop").exists()
