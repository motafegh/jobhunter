"""Resource safety measurements fail closed across missing/reset counters."""

from __future__ import annotations

import pytest

from jobhunter import p16_lab_qualification as q


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Not Active, Not Active", False),
        ("Active, Not Active", True),
        ("Not Active, Active", True),
    ],
)
def test_gpu_thermal_flags(text, expected):
    assert q._thermal_flags(text) is expected


@pytest.mark.parametrize(
    "text", ["N/A, Not Active", "Not Active", "Not Active, Not Active\\nActive, Active"]
)
def test_unknown_gpu_thermal_flags(text):
    with pytest.raises(ValueError):
        q._thermal_flags(text)


@pytest.mark.parametrize("text", ["", "oom_kill -1", "oom_kill 0\\noom_kill 1", "oom_kill abc"])
def test_missing_or_invalid_oom_count(text):
    with pytest.raises(ValueError):
        q._oom_kills(text)


def test_actual_counter_delta_and_host_unknown(monkeypatch):
    baseline = q.LocalSafetyBaseline("boot", 1024, 3)
    monkeypatch.setattr(
        q, "local_safety_baseline", lambda: q.LocalSafetyBaseline("boot", 1024 + 524288, 4)
    )
    monkeypatch.setattr(q.subprocess, "check_output", lambda *a, **kw: "Not Active, Active")
    result = q.sample_local_safety(baseline)
    assert result["gpu_thermal_throttling"] is True
    assert result["wsl_oom_kill_delta"] == 1
    assert result["wsl_swap_growth_mib"] == 512
    assert result["windows_available_gib"] is None and not result["qualified"]


@pytest.mark.parametrize(
    "current",
    [
        q.LocalSafetyBaseline("different", 0, 3),
        q.LocalSafetyBaseline("boot", 0, 2),
    ],
)
def test_counter_reset_not_safe(monkeypatch, current):
    baseline = q.LocalSafetyBaseline("boot", 1024, 3)
    monkeypatch.setattr(q, "local_safety_baseline", lambda: current)
    monkeypatch.setattr(q.subprocess, "check_output", lambda *a, **kw: "Not Active, Not Active")
    result = q.sample_local_safety(baseline)
    assert result["wsl_oom_kill_delta"] is None
    assert result["wsl_swap_growth_mib"] is None
    assert not result["local_observation_complete"]


def test_gpu_error_not_safe(monkeypatch):
    baseline = q.LocalSafetyBaseline("boot", 1024, 3)
    monkeypatch.setattr(q, "local_safety_baseline", lambda: baseline)

    def fail(*args, **kwargs):
        raise OSError("missing")

    monkeypatch.setattr(q.subprocess, "check_output", fail)
    result = q.sample_local_safety(baseline)
    assert result["gpu_thermal_throttling"] is None
    assert not result["qualified"]
