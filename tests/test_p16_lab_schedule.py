# ruff: noqa: F811
"""Isolated schedule controls; actual frozen sources checked by local harness."""

import json

import pytest
from test_p16_lab import root  # noqa: F401, F811

from jobhunter.p16_lab import LabStopped, OfflineRun, load_requirements
from jobhunter.p16_lab_provider_worker import rehearse_provider, scenario_cell
from jobhunter.p16_lab_schedule import bind_rehearsal


def test_exact_schedule_and_isolation(root):
    _, protocol = load_requirements(root)
    for cell in protocol["cells"]:
        assert scenario_cell(root, "scheduled:" + cell["cell_id"]) == cell
    with pytest.raises(ValueError, match="unknown"):
        scenario_cell(root, "scheduled:invented")
    cell = protocol["cells"][-1]
    with pytest.raises(ValueError, match="isolated"):
        OfflineRun(root, "bad", rehearsal_cell=cell["cell_id"])
    run = OfflineRun(root, "isolated", diagnostic_only=True, rehearsal_cell=cell["cell_id"])
    run.start_session()
    assert run.cells == (cell,)
    run.start_cell(cell["cell_id"])
    run.finish_cell(idle_confirmed=True)
    receipt = run.seal()
    assert receipt["simulated_cells_finished"] == 1
    assert receipt["actual_experiment_cells_executed"] == 0
    assert receipt["remaining_cell_ids"] == []
    assert receipt["rehearsal_cell"] == cell["cell_id"]
    manifest = json.loads((run.path / "manifest.json").read_bytes())
    assert manifest["real_dispatch_enabled"] is False
    assert manifest["cells"] == [cell]


def test_isolated_rehearsal_cannot_resume(root):
    run = OfflineRun(root, "isolated", diagnostic_only=True, rehearsal_cell="D3-M0-A2-L3")
    run.start_session()
    run.finish_session()
    with pytest.raises(LabStopped, match="unsafe_checkpoint"):
        run.pause()
    run.seal()
    with pytest.raises((ValueError, BlockingIOError)):
        OfflineRun.resume(root, "isolated")


def test_binding_requires_exact_selected_cell(root):
    _, protocol = load_requirements(root)
    cell = protocol["cells"][1]
    run = OfflineRun(root, "isolated", diagnostic_only=True, rehearsal_cell=cell["cell_id"])
    with pytest.raises(ValueError, match="isolated"):
        bind_rehearsal(run, protocol["cells"][0])
    with pytest.raises(ValueError, match="isolated"):
        bind_rehearsal(run, {**cell, "architecture": "A2"})
    run.seal()


def test_missing_private_inputs_no_dispatch(root):
    result = rehearse_provider(root, "no-private", "scheduled:D1-M0-A0-L0")
    assert result["status"] != "child_completed"
    path = root / "data/local-acceptance/p16-evolution-e3/no-private/dispatch.jsonl"
    assert path.exists()
    assert not any(
        json.loads(line)["event"] == "reserved" for line in path.read_text().splitlines()
    )


@pytest.mark.parametrize("invalid", ["scheduled:", "scheduled:D1-M2-A0-L0", "scheduled:../../foo"])
def test_unknown_cell_not_started(root, invalid):
    with pytest.raises(ValueError, match="unknown"):
        rehearse_provider(root, "unknown", invalid)
    assert not (root / "data/local-acceptance/p16-evolution-e3/unknown").exists()
