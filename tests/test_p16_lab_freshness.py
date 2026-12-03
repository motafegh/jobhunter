"""Offline-only tests of the prospective E3 causal freshness contract."""

from __future__ import annotations

from dataclasses import replace

import pytest

from jobhunter.p16_lab_freshness import (
    ClockReading,
    Limits,
    Parent,
    Producer,
    Rejected,
    Sample,
    SessionLease,
    decode,
    digest,
    encoded,
    mapped_age_upper,
)
from jobhunter.p16_lab_freshness_replay import Harness, replay


def assert_stop(h, action, reason):
    history = h.parent.history.copy()
    sequence = h.parent.sequence
    receipt = h.parent.receipt.copy() if h.parent.receipt else None
    with pytest.raises(Rejected, match=f"^{reason}$"):
        action()
    for attempt in (h.parent.poll, h.parent.issue, h.parent.evaluate, h.producer.watchdog):
        with pytest.raises(Rejected, match=f"^{reason}$"):
            attempt()
    assert h.parent.history == history
    assert h.parent.sequence == sequence
    assert h.parent.receipt == receipt


def resign(obj):
    obj["digest"] = digest({k: v for k, v in obj.items() if k != "digest"})
    return encoded(obj)


def test_deterministic_parent_producer_replay():
    a, b = replay(), replay()
    assert encoded(a) == encoded(b)
    assert a["live_authority"] is False
    assert a["generation_requests"] == a["actual_experiment_cells"] == 0
    assert len(a["scenarios"]) == 11
    first = a["scenarios"][0]
    assert [r["sequence"] for r in first["history"]] == [0, 1]
    assert [(r["sample_age_upper"], r["receipt_age"]) for r in first["decisions"]] == [
        (6, 0),
        (6, 0),
        (8, 2),
    ]
    assert all(r["status"] == "stopped" for r in a["scenarios"][1:])


def test_missing_first_receipt_is_unknown_not_fresh():
    h = Harness()
    assert h.parent.poll() == {"status": "awaiting_receipt", "live_authority": False}
    assert_stop(h, h.parent.evaluate, "missing_receipt")


@pytest.mark.parametrize(
    "limits,age,expected",
    [
        (Limits(12, 20, 5, 20, 60), 6, "sample_age"),
        (Limits(30, 6, 5, 20, 60), 6, "receipt_age"),
    ],
)
def test_independent_age_inclusive_boundary_and_one_tick_over(limits, age, expected):
    h = Harness(limits)
    h.exchange()
    h.advance(age)
    r = h.parent.evaluate()
    assert (r["sample_age_upper"], r["receipt_age"]) == (12, 6)
    h.advance(1)
    assert_stop(h, h.parent.evaluate, expected)


def test_challenge_expiry_inclusive_boundary():
    h = Harness(Limits(12, 20, 5, 20, 60))
    reply = h.prepare()
    h.advance(7)
    assert h.parent.receive(reply)["sample_age_upper"] == 12
    h.advance(1)
    assert_stop(h, h.parent.evaluate, "sample_age")


def test_late_valid_response_cannot_heal_gap():
    h = Harness(Limits(12, 20, 5, 20, 60))
    h.exchange()
    h.advance(2)
    reply = h.prepare()
    assert_stop(h, lambda: h.parent.receive(reply), "sample_age")


def test_no_new_challenge_after_expiry_without_prior_poll():
    h = Harness()
    h.exchange()
    h.advance(7)
    assert_stop(h, h.parent.issue, "sample_age")


def test_receipt_timestamp_after_validation_and_absolute_deadline():
    h = Harness(Limits(30, 20, 5, 20, 13))
    reply = h.prepare()
    h.advance(1)
    assert h.parent.receive(reply)["receipt_age"] == 0
    assert h.parent.receipt["received"] == 1006
    h.exchange()
    h.advance(1)
    assert h.parent.evaluate()["sample_age_upper"] == 7
    h.advance(1)
    assert_stop(h, h.parent.poll, "session_deadline")


def test_first_receipt_cadence_timeout():
    h = Harness(Limits(30, 20, 5, 8, 60))
    h.parent.issue()
    h.advance(8)
    assert h.parent.poll()["status"] == "awaiting_receipt"
    h.advance(1)
    assert_stop(h, h.parent.poll, "first_receipt_missing")


def test_receipt_cadence_independent_of_age_limits():
    h = Harness(Limits(30, 20, 5, 8, 60))
    h.exchange()
    h.advance(9)
    assert_stop(h, h.parent.poll, "receipt_cadence")


def test_producer_watchdog_without_requests():
    h = Harness()
    h.advance(17)
    assert_stop(h, h.producer.watchdog, "producer_watchdog")


def test_repeated_challenge_and_pending_rejected():
    h = Harness()
    h.parent.issue()
    assert_stop(h, h.parent.issue, "challenge_pending")
    h = Harness()
    h.exchange()
    h.parent.nonce = lambda: "challenge-1"
    assert_stop(h, h.parent.issue, "challenge_reuse")


def test_producer_replayed_request():
    h = Harness()
    request = h.parent.issue()
    response = h.producer.respond(request)
    h.parent.receive(response)
    assert_stop(h, lambda: h.producer.respond(request), "identity_sequence_or_shape")


def test_old_response_during_new_challenge():
    h = Harness()
    reply = h.prepare()
    h.parent.receive(reply)
    h.parent.issue()
    assert_stop(h, lambda: h.parent.receive(reply), "identity_sequence_or_shape")


@pytest.mark.parametrize(
    "field",
    ["run", "lease", "parent_session", "parent_epoch", "producer_session", "producer_epoch"],
)
def test_foreign_identity_even_with_recomputed_digest(field):
    h = Harness()
    obj = decode(h.prepare())
    obj["identity"][field] = "foreign"
    assert_stop(h, lambda: h.parent.receive(resign(obj)), "identity_sequence_or_shape")


@pytest.mark.parametrize("sequence", [-1, 1, 2, True, None, "0"])
def test_wrong_sequence(sequence):
    h = Harness()
    obj = decode(h.prepare())
    obj["sequence"] = sequence
    assert_stop(h, lambda: h.parent.receive(resign(obj)), "identity_sequence_or_shape")


@pytest.mark.parametrize(
    "field", ["version", "identity", "sequence", "challenge", "proof", "digest"]
)
def test_missing_response_fields(field):
    h = Harness()
    obj = decode(h.prepare())
    del obj[field]
    assert_stop(h, lambda: h.parent.receive(encoded(obj)), "identity_sequence_or_shape")


@pytest.mark.parametrize(
    "field", ["received", "oldest", "completed", "prepared", "safe", "value", "qualified"]
)
def test_missing_proof_fields(field):
    h = Harness()
    obj = decode(h.prepare())
    del obj["proof"][field]
    assert_stop(h, lambda: h.parent.receive(resign(obj)), "incomplete_proof")


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"{",
        b'{"a":1,"a":2}',
        b'{"a":NaN}',
        b'{"a":1e999}',
        b'{"a":1.0}',
        b"\xff",
        b" " * 16385,
    ],
)
def test_bad_publication(raw):
    h = Harness()
    h.parent.issue()
    assert_stop(h, lambda: h.parent.receive(raw), "partial_or_malformed")


def test_changed_digest_or_challenge():
    h = Harness()
    obj = decode(h.prepare())
    obj["proof"]["value"] += 1
    assert_stop(h, lambda: h.parent.receive(encoded(obj)), "digest_mismatch")
    h = Harness()
    obj = decode(h.prepare())
    obj["challenge"] = "different"
    assert_stop(h, lambda: h.parent.receive(resign(obj)), "challenge_mismatch")


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"safe": False}, "unsafe_or_unknown_sample"),
        ({"safe": None}, "unsafe_or_unknown_sample"),
        ({"qualified": False}, "unsafe_or_unknown_sample"),
        ({"qualified": None}, "unsafe_or_unknown_sample"),
        ({"value": None}, "unsafe_or_unknown_sample"),
        ({"value": True}, "unsafe_or_unknown_sample"),
        ({"oldest": 9001}, "noncausal_measurement"),
        ({"completed": 9006}, "noncausal_measurement"),
        ({"prepared": True}, "noncausal_measurement"),
        ({"prepared": 9010}, "producer_sample_age"),
    ],
)
def test_parent_independently_rejects_bad_proof(changes, reason):
    h = Harness()
    obj = decode(h.prepare())
    obj["proof"].update(changes)
    assert_stop(h, lambda: h.parent.receive(resign(obj)), reason)


def test_producer_rejects_cached_measurement():
    h = Harness()
    request = h.parent.issue()
    h.advance(2)
    h.producer.measure = lambda: Sample(9000, 9001, True, 7)
    assert_stop(h, lambda: h.producer.respond(request), "unsafe_or_noncausal_measurement")


@pytest.mark.parametrize(
    "sample", [None, Sample(9000, 9000, False, 7), Sample(9000, 9000, True, None)]
)
def test_producer_missing_unsafe_sensor(sample):
    h = Harness()
    request = h.parent.issue()
    h.producer.measure = lambda: sample
    assert_stop(h, lambda: h.producer.respond(request), "unsafe_or_noncausal_measurement")


def test_producer_age_limit():
    h = Harness()
    request = h.parent.issue()

    def measure():
        h.advance(6)
        return Sample(9000, h.nc.time, True, 7)

    h.producer.measure = measure
    assert_stop(h, lambda: h.producer.respond(request), "producer_sample_age")


def test_parent_rejects_native_rollback_across_samples():
    h = Harness()
    h.exchange()
    obj = decode(h.prepare())
    obj["proof"].update(received=9000, oldest=9000, completed=9001, prepared=9001)
    assert_stop(h, lambda: h.parent.receive(resign(obj)), "producer_rollback")


def test_parent_rejects_native_cadence_break():
    h = Harness()
    h.exchange()
    obj = decode(h.prepare())
    obj["proof"].update(received=9022, oldest=9022, completed=9023, prepared=9023)
    assert_stop(h, lambda: h.parent.receive(resign(obj)), "producer_cadence")


@pytest.mark.parametrize("role", ["parent", "producer"])
def test_role_restart_invalidates_session(role):
    h = Harness()
    h.exchange()
    action = (
        (lambda: Parent(h.lease, h.limits, h.pc, h.nonce))
        if role == "parent"
        else (lambda: Producer(h.lease, h.limits, h.nc, h.measure))
    )
    assert_stop(h, action, "session_restart")


def test_explicit_new_session_does_not_accept_old_reply():
    h = Harness()
    reply = h.prepare()
    identity = replace(h.identity, parent_session="parent-2")
    lease = SessionLease(identity)
    parent = Parent(lease, h.limits, h.pc, lambda: "challenge-1")
    parent.issue()
    with pytest.raises(Rejected, match="identity_sequence_or_shape"):
        parent.receive(reply)


@pytest.mark.parametrize("role", ["parent", "producer"])
@pytest.mark.parametrize("fault", ["rollback", "epoch", "unqualified", "unknown", "bad_tick"])
def test_clock_faults(role, fault):
    h = Harness()
    h.exchange()
    clock = h.pc if role == "parent" else h.nc
    if fault == "rollback":
        clock.time -= 20
    elif fault == "epoch":
        clock.epoch = "new-epoch"
    elif fault == "unqualified":
        clock.qualified = False
    elif fault == "unknown":
        clock.qualified = None
    else:
        clock.time = True
    action = h.parent.evaluate if role == "parent" else h.producer.watchdog
    assert_stop(h, action, "clock_identity_or_continuity")


def test_clock_callback_failure_and_missing_reading():
    h = Harness()
    h.exchange()

    def unavailable():
        raise OSError("no reading")

    h.parent.clock = unavailable
    assert_stop(h, h.parent.evaluate, "clock_unavailable")
    h = Harness()
    h.parent.clock = lambda: None
    assert_stop(h, h.parent.issue, "clock_identity_or_continuity")


def test_continuity_lost_during_collection():
    h = Harness()
    request = h.parent.issue()

    def measure():
        sample = h.measure()
        h.nc.qualified = False
        return sample

    h.producer.measure = measure
    assert_stop(h, lambda: h.producer.respond(request), "clock_identity_or_continuity")


def test_lease_revocation_and_policy_mismatch():
    h = Harness()
    h.lease.revoke()
    assert_stop(h, h.parent.issue, "lease_lost")
    h = Harness()
    lease = SessionLease(h.identity)
    parent = Parent(lease, h.limits, h.pc, h.nonce)
    with pytest.raises(Rejected, match="timing_policy_mismatch"):
        Producer(lease, replace(h.limits, sample_age=13), h.nc, h.measure)
    with pytest.raises(Rejected, match="timing_policy_mismatch"):
        parent.issue()


@pytest.mark.parametrize("limits", [None, Limits(0, 1, 1, 1, 1), Limits(True, 1, 1, 1, 1)])
def test_missing_timing_bounds(limits):
    h = Harness()
    with pytest.raises(ValueError, match="timing bounds missing"):
        Parent(SessionLease(h.identity), limits, h.pc, h.nonce)


def test_missing_session_authority():
    h = Harness()
    with pytest.raises(ValueError, match="session qualification missing"):
        Parent(None, h.limits, h.pc, h.nonce)
    with pytest.raises(ValueError, match="identity missing"):
        SessionLease(replace(h.identity, lease=""))


def test_bad_clock_reading_type():
    h = Harness()
    h.parent.clock = lambda: ClockReading(h.identity.parent_epoch, 1000, 1)
    assert_stop(h, h.parent.issue, "clock_identity_or_continuity")


def mapping(**changes):
    return mapped_age_upper(
        **{
            "now": 105,
            "native_sample": 900,
            "offset_low": -805,
            "offset_high": -803,
            "uncertainty": 2,
            "valid_from": 90,
            "valid_until": 110,
            "qualified": True,
            **changes,
        }
    )


def test_mapping_comparison_conservative_earliest_endpoint():
    assert mapping() == 12
    assert mapping(uncertainty=4) == 14


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"qualified": False}, "mapping_unqualified"),
        ({"uncertainty": None}, "mapping_unqualified"),
        ({"uncertainty": -1}, "mapping_invalid"),
        ({"offset_low": -802}, "mapping_invalid"),
        ({"now": 111}, "mapping_expired"),
        ({"valid_from": 94}, "mapping_causality"),
        ({"uncertainty": 20}, "mapping_causality"),
        ({"offset_high": -790}, "mapping_causality"),
    ],
)
def test_mapping_comparison_rejects_unqualified_expired_or_inconsistent(changes, reason):
    with pytest.raises(Rejected, match=reason):
        mapping(**changes)


def test_receipt_time_is_after_validation_not_first_observation():
    h = Harness()
    response = h.prepare()
    h.advance(1)
    times = iter([1006, 1009])
    h.parent.clock = lambda: ClockReading(h.identity.parent_epoch, next(times), True)
    decision = h.parent.receive(response)
    assert decision["sample_age_upper"] == 9
    assert decision["receipt_age"] == 0
    assert h.parent.receipt["received"] == 1009


def test_response_expiring_during_validation_is_not_recorded():
    h = Harness()
    response = h.prepare()
    times = iter([1005, 1013])
    h.parent.clock = lambda: ClockReading(h.identity.parent_epoch, next(times), True)
    assert_stop(h, lambda: h.parent.receive(response), "challenge_expired")


def test_nonce_callback_time_cannot_evade_watchdog():
    h = Harness()

    def delayed_nonce():
        h.advance(17)
        return "late"

    h.parent.nonce = delayed_nonce
    assert_stop(h, h.parent.issue, "first_receipt_missing")
    assert h.parent.pending is None


def test_matching_payload_without_qualified_producer_is_not_accepted():
    h = Harness()
    response = h.prepare()
    lease = SessionLease(h.identity)
    parent = Parent(lease, h.limits, h.pc, lambda: "challenge-1")
    parent.issue()
    with pytest.raises(Rejected, match="producer_session_missing"):
        parent.receive(response)
    assert not parent.history


def test_invalid_configuration_attempt_revokes_existing_lease():
    h = Harness()
    with pytest.raises(ValueError, match="timing bounds missing"):
        Producer(h.lease, None, h.nc, h.measure)
    assert_stop(h, h.parent.evaluate, "timing_bounds_missing")


def test_lease_loss_during_clock_callback():
    h = Harness()
    h.exchange()

    def revoked():
        h.lease.revoke()
        return h.pc()

    h.parent.clock = revoked
    assert_stop(h, h.parent.evaluate, "lease_lost")
