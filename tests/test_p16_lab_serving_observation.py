"""Serving observation boundaries and rejected resource diagnostics."""

from __future__ import annotations

import json
import os
import runpy

import pytest

from jobhunter.p16_lab import ROOT

P = runpy.run_path(str(ROOT / "scripts/p16_owned_model_probe.py"))
OBSERVER = runpy.run_path(str(ROOT / "scripts/p16_windows_serving_observer.py"))


def test_serving_runs_fixed_and_one_generation():
    assert P["probe_role"]("serving-m0-20261130-03") == "M0"
    assert P["probe_role"]("serving-m1-20261130-01") == "M1"
    for name in ("serving-m0-20261130-01", "serving-m0-20261130-02", "serving-m2-20261130-01"):
        with pytest.raises(ValueError):
            P["probe_role"](name)
    assert set(P["SERVING_OPS"]) - set(P["OPS"]) == {"http_structured"}
    assert (
        P["structured_body"]("owned", 512, P["SERVING_PROMPT"])["messages"][1]["content"]
        == P["SERVING_PROMPT"]["user"]
    )


def test_log_filter_rejects_unrelated_or_wrong_kind():
    row = {
        "modelIdentifier": "owned",
        "type": "llm.prediction.input",
        "input": OBSERVER["MARKER"] + " fictional input",
        "other": "do not persist",
    }
    assert OBSERVER["match_input"](row, "owned") == {
        k: row[k] for k in ("modelIdentifier", "type", "input")
    }
    for change in (
        {"modelIdentifier": "other"},
        {"type": "llm.prediction.output"},
        {"input": "unrelated"},
        {"input": OBSERVER["MARKER"] + "a" * 20000},
    ):
        assert OBSERVER["match_input"]({**row, **change}, "owned") is None


def test_heartbeat_last_complete_and_stale(tmp_path):
    p = tmp_path / "heartbeat.jsonl"
    row = {"instance": "owned", "subscription_reserved": 1}
    p.write_text(json.dumps(row) + "\n{")
    os.utime(p, (100, 100))
    assert P["read_observer_heartbeat"](p, now=101) == row
    with pytest.raises(ValueError, match="stale"):
        P["read_observer_heartbeat"](p, now=103)


def valid_samples():
    return (
        {"gpu": {"free_mib": 1024}, "wsl": {"MemAvailable": 9 * 1024**2}, "duration_seconds": 0.1},
        {
            "local_observation_complete": True,
            "gpu_thermal_throttling": False,
            "wsl_oom_kill_delta": 0,
            "wsl_swap_growth_mib": 0,
            "duration_seconds": 0.1,
        },
    )


def test_valid_resource_sample():
    assert P["resource_failures"](*valid_samples()) == []


@pytest.mark.parametrize(
    ("which", "change", "expected"),
    [
        (0, {"gpu": None}, "gpu_unavailable"),
        (0, {"gpu": {"free_mib": 511}}, "gpu_below_floor"),
        (0, {"wsl": None}, "wsl_memory_unavailable"),
        (0, {"wsl": {"MemAvailable": 8 * 1024**2 - 1}}, "wsl_memory_below_floor"),
        (1, {"local_observation_complete": False}, "local_safety_observation_incomplete"),
        (1, {"gpu_thermal_throttling": None}, "gpu_thermal_active_or_unknown"),
        (1, {"wsl_oom_kill_delta": 1}, "wsl_oom_delta_nonzero_or_unknown"),
        (1, {"wsl_swap_growth_mib": None}, "wsl_swap_growth_unsafe_or_unknown"),
        (1, {"wsl_swap_growth_mib": 513}, "wsl_swap_growth_unsafe_or_unknown"),
        (0, {"duration_seconds": 1.0}, "local_sample_deadline_exceeded"),
    ],
)
def test_specific_failed_resource_observation(which, change, expected):
    rows = list(valid_samples())
    rows[which].update(change)
    assert expected in P["resource_failures"](*rows)
