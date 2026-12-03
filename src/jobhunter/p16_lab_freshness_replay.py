"""Deterministic synthetic transport replay, never imports a runtime or real clock."""

from __future__ import annotations

import json
from dataclasses import dataclass

from jobhunter.p16_lab_freshness import (
    ClockReading,
    Identity,
    Limits,
    Parent,
    Producer,
    Rejected,
    Sample,
    SessionLease,
    decode,
    encoded,
)


@dataclass
class SyntheticClock:
    epoch: str
    time: int
    qualified: bool = True
    wall: int = 0  # intentionally ignored by freshness logic

    def __call__(self):
        return ClockReading(self.epoch, self.time, self.qualified)


class Harness:
    """Independent clocks and byte envelopes with deterministic simulated latency."""

    def __init__(self, limits=None):
        self.identity = Identity(
            "synthetic-run", "lease-1", "parent-1", "p-epoch", "producer-1", "n-epoch"
        )
        self.lease = SessionLease(self.identity)
        self.limits = limits or Limits(12, 6, 5, 16, 60)  # fictional ticks, not runtime policy
        self.pc = SyntheticClock(self.identity.parent_epoch, 1000)
        self.nc = SyntheticClock(self.identity.producer_epoch, 9000)
        self.counter = 0
        self.parent = Parent(self.lease, self.limits, self.pc, self.nonce)
        self.producer = Producer(self.lease, self.limits, self.nc, self.measure)

    def nonce(self):
        self.counter += 1
        return f"challenge-{self.counter}"

    def advance(self, ticks):
        self.pc.time += ticks
        self.nc.time += ticks

    def measure(self):
        oldest = self.nc.time
        self.advance(3)
        return Sample(oldest, self.nc.time, True, 7)

    def prepare(self):
        request = self.parent.issue()
        self.advance(2)
        response = self.producer.respond(request)
        return response

    def exchange(self):
        response = self.prepare()
        self.advance(1)
        return self.parent.receive(response)


def replay():
    results = []
    h = Harness()
    initial = h.parent.poll()
    first = h.exchange()
    # Wall clocks can move independently; the injected monotonic domains do not.
    h.pc.wall += 100000
    h.nc.wall -= 500000
    second = h.exchange()
    h.advance(2)
    later = h.parent.evaluate()
    results.append(
        {
            "scenario": "ordered_two_exchange_wall_drift",
            "initial": initial,
            "decisions": [first, second, later],
            "history": h.parent.history,
        }
    )

    def stopped(name, h, action, expected):
        before = h.parent.history.copy()
        try:
            action()
        except Rejected as exc:
            if str(exc) != expected:
                raise AssertionError((name, str(exc), expected)) from exc
        else:
            raise AssertionError((name, "unexpected acceptance"))
        try:
            h.parent.issue()
        except Rejected as exc:
            if str(exc) != expected:
                raise AssertionError((name, "nonsticky", str(exc))) from exc
        else:
            raise AssertionError((name, "stop reopened"))
        assert h.parent.history == before
        results.append(
            {
                "scenario": name,
                "status": "stopped",
                "reason": expected,
                "accepted_receipts_before_stop": len(before),
            }
        )

    h = Harness()
    reply = h.prepare()
    h.advance(8)
    stopped("delayed_response", h, lambda: h.parent.receive(reply), "challenge_expired")
    h = Harness(Limits(12, 20, 5, 20, 60))
    h.exchange()
    h.advance(7)
    stopped("sample_expired_receipt_recent", h, h.parent.evaluate, "sample_age")
    h = Harness(Limits(30, 6, 5, 20, 60))
    h.exchange()
    h.advance(7)
    stopped("receipt_expired_sample_recent", h, h.parent.evaluate, "receipt_age")
    h = Harness()
    reply = h.prepare()
    h.parent.receive(reply)
    stopped("replayed_response", h, lambda: h.parent.receive(reply), "unsolicited_or_replayed")
    h = Harness()
    reply = h.prepare()
    stopped("partial_response", h, lambda: h.parent.receive(reply[:-1]), "partial_or_malformed")
    h = Harness()
    h.parent.issue()
    h.advance(17)
    stopped("missing_response", h, h.parent.poll, "first_receipt_missing")
    h = Harness()
    reply = decode(h.prepare())
    reply["sequence"] = 2
    stopped(
        "out_of_order", h, lambda: h.parent.receive(encoded(reply)), "identity_sequence_or_shape"
    )
    h = Harness()
    h.exchange()
    stopped(
        "producer_restart",
        h,
        lambda: Producer(h.lease, h.limits, h.nc, h.measure),
        "session_restart",
    )
    h = Harness()
    h.exchange()
    h.pc.qualified = False
    stopped("unqualified_continuity", h, h.parent.evaluate, "clock_identity_or_continuity")
    h = Harness()
    h.exchange()
    h.lease.revoke()
    stopped("lease_loss", h, h.parent.evaluate, "lease_lost")
    return {
        "scope": "synthetic_offline_only",
        "live_authority": False,
        "actual_experiment_cells": 0,
        "generation_requests": 0,
        "scenarios": results,
    }


if __name__ == "__main__":
    print(json.dumps(replay(), sort_keys=True, indent=2))
