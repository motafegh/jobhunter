"""Synthetic rights admission and preflight fallback controls."""

from __future__ import annotations

import httpx
import pytest
from test_p16_lab import Clock, guard, preflight, root  # noqa: F401

from jobhunter.p16_lab import LabStopped, OfflineRun, read_events


def test_known_rights_blocker_zero_requests_and_resume(request):
    root_path = request.getfixturevalue("root")
    clock = Clock()
    r = OfflineRun(root_path, "rights-zero", clock=clock)
    r.start_session()
    preflight(r, clock, "M0")
    r.start_preflight("M1", rights_blocked=True)
    r.finish_preflight(outcome="blocked", idle_confirmed=True, blocker="rights")
    preflight(r, clock, "M2")
    r.finish_session()
    r.pause()
    r = OfflineRun.resume(root_path, "rights-zero", clock=clock)
    assert r.models["challenger"] == r.models["M2"]
    assert r.preflight_gen == 4 and r.preflight_control == 0
    receipt = r.seal()
    assert receipt["preflight_results"] == {"M0": "qualified", "M1": "blocked", "M2": "qualified"}
    rows = read_events(r.path / "dispatch.jsonl")
    assert not any(e["event"] == "reserved" and e["cell_id"] == "preflight-M1" for e in rows)


@pytest.mark.parametrize("route", ["generation", "control"])
def test_rights_blocker_denies_before_reservation(request, route):
    root_path = request.getfixturevalue("root")
    clock = Clock()
    r = OfflineRun(root_path, "rights-denied", clock=clock)
    r.start_session()
    r.start_preflight("M0", rights_blocked=True)
    g = guard((r, clock), handler=lambda _: pytest.fail("dispatch forbidden"))
    req = (
        httpx.Request("GET", "http://127.0.0.1:18080/api/v1/models")
        if route == "control"
        else httpx.Request(
            "POST",
            "http://127.0.0.1:18080/v1/chat/completions",
            json={"model": r.models["M0"], "max_tokens": 512},
        )
    )
    with pytest.raises(LabStopped, match="preflight_rights_dispatch_forbidden"):
        g.handle_request(req)
    receipt = r.seal()
    assert receipt["generation_reservations"] == receipt["control_reservations"] == 0


def test_late_rights_classification_rejected(request):
    clock = Clock()
    r = OfflineRun(request.getfixturevalue("root"), "late-rights", clock=clock)
    r.start_session()
    r.start_preflight("M0")
    g = guard((r, clock))
    g.handle_request(httpx.Request("GET", "http://127.0.0.1:18080/api/v1/models"))
    with pytest.raises(LabStopped, match="rights_blocker_requires_prior_admission"):
        r.finish_preflight(outcome="blocked", idle_confirmed=True, blocker="rights")
    assert r.seal()["control_reservations"] == 1


def test_both_challengers_blocked_requires_amendment(request):
    clock = Clock()
    r = OfflineRun(request.getfixturevalue("root"), "no-challenger", clock=clock)
    r.start_session()
    preflight(r, clock, "M0")
    r.start_preflight("M1", rights_blocked=True)
    r.finish_preflight(outcome="blocked", idle_confirmed=True, blocker="rights")
    r.start_preflight("M2", rights_blocked=True)
    with pytest.raises(LabStopped, match="no_qualified_challenger"):
        r.finish_preflight(outcome="blocked", idle_confirmed=True, blocker="rights")
    receipt = r.seal()
    assert receipt["simulated_cells_finished"] == 0
    assert receipt["preflight_generation_reservations"] == 2
    assert len(receipt["remaining_cell_ids"]) == 47
