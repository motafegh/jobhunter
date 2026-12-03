"""Actual subprocess boundaries, synthetic sensor and timing contract only."""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.name != "posix", reason="POSIX selectable pipes and process groups"
)

HARNESS = Path(__file__).resolve().with_name("p16_freshness_process_harness.py")
# Cases and expected receipts before fail-closed termination. No exact real
# scheduling durations, PIDs or absolute timestamps are part of the assertions.
CASES = {
    "healthy": (None, 2),
    "fragmented": (None, 2),
    "stall": ("read_deadline", 0),
    "stall_after_first": ("read_deadline", 1),
    "crash": ("peer_eof", 0),
    "partial_eof": ("partial_eof", 0),
    "partial_header": ("partial_eof", 0),
    "partial_stall": ("partial_deadline", 0),
    "trickle": ("partial_deadline", 0),
    "oversize": ("frame_size", 0),
    "zero_size": ("frame_size", 0),
    "malformed": ("partial_or_malformed", 0),
    "replay": ("identity_sequence_or_shape", 1),
    "remote_lease_loss": ("lease_lost", 1),
    "local_lease_loss": ("lease_lost", 1),
    "restart": ("producer_exit", 1),
    "producer_idle": ("producer_deadline", 0),
    "foreign_epoch": ("identity_sequence_or_shape", 0),
    "unsafe": ("unsafe_or_noncausal_measurement", 0),
    "parent_disconnect": ("parent_disconnect", 1),
    "bad_hello": ("handshake_identity", 0),
    "bad_digest": ("digest_mismatch", 0),
}


def group_exists(pid):
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        return False
    return True


def run_case(mode, cwd):
    """External test controller owns parent; parent owns each producer.

    A test-only process group is the last-resort containment boundary if the
    parent fails to return its bounded result. Never adopt or kill external PIDs.
    """
    process = subprocess.Popen(
        [sys.executable, "-I", "-B", str(HARNESS), "parent", mode],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        close_fds=True,
    )
    try:
        try:
            out, err = process.communicate(timeout=18)
        except subprocess.TimeoutExpired as exc:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.communicate(timeout=4)
            raise AssertionError(f"outer test watchdog: {mode}") from exc
        assert process.returncode == 0, (mode, err.decode(errors="replace"))
        assert not err, (mode, err.decode(errors="replace"))
        assert not group_exists(process.pid), f"test group survived: {mode}"
        result = json.loads(out)
        assert result["mode"] == mode
        return result
    finally:
        if group_exists(process.pid):
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
        if process.poll() is None:
            process.wait(timeout=4)
        process.stdout.close()
        process.stderr.close()


def check_case(mode, result):
    expected_reason, expected_receipts = CASES[mode]
    assert result["scope"] == "test_only"
    assert result["distinct_process"] is True
    assert result["live_authority"] is False
    assert result["reason"] == expected_reason
    assert result["status"] == ("stopped" if expected_reason else "synthetic_completed")
    assert result["sticky"] is (expected_reason is not None)
    assert result["accepted_receipts"] == expected_receipts == len(result["decisions"])
    for seq, decision in enumerate(result["decisions"]):
        assert decision == {
            "status": "synthetic_fresh",
            "sample_age_upper": 6,
            "receipt_age": 0,
            "sequence": seq,
            "live_authority": False,
        }
    assert len(result["teardown"]) == (2 if mode == "restart" else 1)
    assert all(t["reaped"] and t["pipes_closed"] for t in result["teardown"])
    if mode == "crash":
        assert result["teardown"][0]["exit_code"] == 17
    if mode in {"stall", "stall_after_first", "partial_stall", "trickle"}:
        assert result["teardown"][0]["forced_kill"]
        assert result["teardown"][0]["exit_code"] == -signal.SIGKILL
    else:
        assert all(not t["forced_kill"] for t in result["teardown"])
        if mode != "crash":
            assert all(t["exit_code"] == 0 for t in result["teardown"])
    assert result["restart_rejected"] is (mode == "restart")
    assert result["peer_disconnect"] is (mode == "parent_disconnect")


@pytest.mark.parametrize("mode", CASES)
def test_process_boundary(mode, tmp_path):
    result = run_case(mode, tmp_path)
    check_case(mode, result)
    assert not list(tmp_path.iterdir()), "test pipes must not persist artifacts"


@pytest.mark.parametrize("mode", ["healthy", "crash", "partial_stall", "restart", "replay"])
def test_repeatable_process_dispositions(mode, tmp_path):
    first = run_case(mode, tmp_path)
    second = run_case(mode, tmp_path)
    check_case(mode, first)
    check_case(mode, second)
    assert first == second
