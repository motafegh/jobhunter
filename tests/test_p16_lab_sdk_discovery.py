"""Read-only discovery plan boundary tests; never contact the runtime."""

import runpy
from pathlib import Path

import pytest

from jobhunter.p16_lab import ROOT, digest

SCRIPT = ROOT / "scripts/probe_p16_lmstudio_sdk_readonly.py"
probe = runpy.run_path(str(SCRIPT))


def test_discovery_plan_is_not_inference_authorization():
    p = probe["plan"]()
    assert p["script_sha256"] == digest(SCRIPT.read_bytes())
    assert p["endpoint"] == "ws://127.0.0.1:18080/llm"
    assert p["allowed_rpc"] == {"listLoaded": 1, "getModelInfo": 3}
    assert p["max_tcp_connects"] == p["max_websocket_upgrades"] == 1
    assert p["timeout_seconds"] == 15
    assert not p["generation_allowed"] and not p["model_mutation_allowed"]
    assert not p["actual_experiment_cell"]


@pytest.mark.parametrize("run_id", ["../escape", "a/b", "", "a.b", "/tmp"])
def test_invalid_discovery_path(run_id):
    with pytest.raises(ValueError, match="identifier"):
        probe["run"](run_id)


def test_child_without_matching_plan_cannot_connect(tmp_path: Path):
    (tmp_path / "plan.json").write_text("{}")
    with pytest.raises(ValueError, match="plan mismatch"):
        probe["child"](tmp_path)
    assert not (tmp_path / "events.jsonl").exists()
