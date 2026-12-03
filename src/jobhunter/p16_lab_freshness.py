"""Offline-only causal freshness experiment; no runtime or admission integration.

All clocks and limits are injected synthetic evidence. Trust in a producer's
measurement provenance and clock qualification is an explicit prerequisite,
not something a digest, nonce, or this validator can establish in reality.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass

VERSION = "e3-freshness-offline-v1"


class Rejected(ValueError):
    """Sticky fail-closed disposition."""


def tick(value):
    return type(value) is int and value >= 0


def identifier(value):
    return (
        type(value) is str
        and 0 < len(value) <= 128
        and all(c.isascii() and (c.isalnum() or c in "._:-") for c in value)
    )


@dataclass(frozen=True)
class ClockReading:
    epoch: str
    time: int
    qualified: bool


@dataclass(frozen=True)
class Identity:
    run: str
    lease: str
    parent_session: str
    parent_epoch: str
    producer_session: str
    producer_epoch: str


@dataclass(frozen=True)
class Limits:
    sample_age: int
    receipt_age: int
    producer_age: int
    cadence: int
    deadline: int


@dataclass(frozen=True)
class Sample:
    oldest: int
    completed: int
    safe: bool
    value: int  # fictional sensor, no actual resource authority


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def decode(raw):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError("duplicate key")
            result[k] = v
        return result

    def invalid(_):
        raise ValueError("noninteger numeric value")

    if type(raw) is not bytes or not 0 < len(raw) <= 16384:
        raise ValueError("invalid envelope size")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid, parse_float=invalid)


class SessionLease:
    """Synthetic one-use session qualification; not a durable lease or OS authority.

    Both participants share this fixture's explicit qualification. Losing it or
    trying to initialize a role again stops the entire simulated session.
    """

    def __init__(self, identity: Identity):
        if type(identity) is not Identity or not all(
            identifier(v) for v in asdict(identity).values()
        ):
            raise ValueError("identity missing")
        self.identity = identity
        self.claimed = set()
        self.limits = None
        self.reason = None

    def revoke(self, reason="lease_lost"):
        if self.reason is None:
            self.reason = reason

    def claim(self, role, limits):
        if self.reason is not None:
            raise Rejected(self.reason)
        if role not in {"parent", "producer"} or role in self.claimed:
            self.revoke("session_restart")
            raise Rejected(self.reason)
        if self.limits is not None and limits != self.limits:
            self.revoke("timing_policy_mismatch")
            raise Rejected(self.reason)
        self.limits = limits
        self.claimed.add(role)


class State:
    def __init__(
        self, lease: SessionLease, limits: Limits, clock: Callable[[], ClockReading], role
    ):
        if type(lease) is not SessionLease:
            raise ValueError("session qualification missing")
        if type(limits) is not Limits or not all(
            tick(v) and v > 0 for v in asdict(limits).values()
        ):
            lease.revoke("timing_bounds_missing")
            raise ValueError("timing bounds missing")
        lease.claim(role, limits)
        self.lease = lease
        self.identity = lease.identity
        self.limits = limits
        self.clock = clock
        self.epoch = (
            self.identity.parent_epoch if role == "parent" else self.identity.producer_epoch
        )
        self.last = None
        self.reason = None

    def stop(self, reason):
        if self.reason is None:
            self.reason = reason
        self.lease.revoke(self.reason)
        raise Rejected(self.reason)

    def now(self):
        if self.reason is not None:
            self.stop(self.reason)
        if self.lease.reason is not None:
            self.stop(self.lease.reason)
        try:
            r = self.clock()
        except Exception:
            self.stop("clock_unavailable")
        if self.lease.reason is not None:
            self.stop(self.lease.reason)
        if (
            type(r) is not ClockReading
            or r.epoch != self.epoch
            or r.qualified is not True
            or not tick(r.time)
            or (self.last is not None and r.time < self.last)
        ):
            self.stop("clock_identity_or_continuity")
        self.last = r.time
        return r.time

    def frame(self, raw):
        try:
            return decode(raw)
        except (ValueError, TypeError, RecursionError):
            self.stop("partial_or_malformed")

    def header(self, sequence):
        return {"version": VERSION, "identity": asdict(self.identity), "sequence": sequence}

    def check_header(self, obj, sequence, fields):
        expected = self.header(sequence)
        if (
            type(obj) is not dict
            or set(obj) != set(expected) | fields
            or type(obj.get("sequence")) is not int
            or any(obj.get(k) != v for k, v in expected.items())
        ):
            self.stop("identity_sequence_or_shape")


class Parent(State):
    def __init__(self, lease, limits, clock, nonce: Callable[[], str]):
        super().__init__(lease, limits, clock, "parent")
        self.nonce = nonce
        self.used = set()
        self.sequence = 0
        self.pending = None
        self.receipt = None
        self.history = []
        self.native_prepared = None
        self.started = self.now()

    def _watchdog(self, now):
        if now - self.started > self.limits.deadline:
            self.stop("session_deadline")
        if self.receipt is None:
            if now - self.started > self.limits.cadence:
                self.stop("first_receipt_missing")
        else:
            if now - self.receipt["received"] > self.limits.cadence:
                self.stop("receipt_cadence")
            if now - self.receipt["sent"] > self.limits.sample_age:
                self.stop("sample_age")
            if now - self.receipt["received"] > self.limits.receipt_age:
                self.stop("receipt_age")
        if self.pending is not None and now - self.pending["sent"] > self.limits.sample_age:
            self.stop("challenge_expired")

    def issue(self):
        now = self.now()
        self._watchdog(now)
        if self.pending is not None:
            self.stop("challenge_pending")
        try:
            challenge = self.nonce()
        except Exception:
            self.stop("challenge_unavailable")
        if not identifier(challenge) or challenge in self.used:
            self.stop("challenge_reuse")
        now = self.now()
        self._watchdog(now)
        self.used.add(challenge)
        self.pending = {"challenge": challenge, "sent": now}
        return encoded({**self.header(self.sequence), "challenge": challenge})

    def receive(self, raw):
        now = self.now()
        self._watchdog(now)
        if self.pending is None:
            self.stop("unsolicited_or_replayed")
        obj = self.frame(raw)
        self.check_header(obj, self.sequence, {"challenge", "proof", "digest"})
        if obj["challenge"] != self.pending["challenge"]:
            self.stop("challenge_mismatch")
        if "producer" not in self.lease.claimed:
            self.stop("producer_session_missing")
        p = obj["proof"]
        if type(p) is not dict or set(p) != {
            "received",
            "oldest",
            "completed",
            "prepared",
            "safe",
            "value",
            "qualified",
        }:
            self.stop("incomplete_proof")
        if p["qualified"] is not True or p["safe"] is not True or not tick(p["value"]):
            self.stop("unsafe_or_unknown_sample")
        times = [p[k] for k in ("received", "oldest", "completed", "prepared")]
        if not all(tick(v) for v in times) or times != sorted(times):
            self.stop("noncausal_measurement")
        if self.native_prepared is not None:
            if times[0] < self.native_prepared:
                self.stop("producer_rollback")
            if times[-1] - self.native_prepared > self.limits.cadence:
                self.stop("producer_cadence")
        if times[-1] - times[1] > self.limits.producer_age:
            self.stop("producer_sample_age")
        if obj["digest"] != digest({k: v for k, v in obj.items() if k != "digest"}):
            self.stop("digest_mismatch")
        # Record verified receipt after validation, not arrival of unverified bytes.
        now = self.now()
        self._watchdog(now)
        self.receipt = {
            "sent": self.pending["sent"],
            "received": now,
            "sequence": self.sequence,
            "digest": obj["digest"],
            "wire_sha256": hashlib.sha256(raw).hexdigest(),
        }
        self.history.append(self.receipt.copy())
        self.native_prepared = times[-1]
        self.pending = None
        self.sequence += 1
        return self._decision(now)

    def poll(self):
        now = self.now()
        self._watchdog(now)
        if self.receipt is None:
            return {"status": "awaiting_receipt", "live_authority": False}
        return self._decision(now)

    def evaluate(self):
        now = self.now()
        self._watchdog(now)
        if self.receipt is None:
            self.stop("missing_receipt")
        return self._decision(now)

    def _decision(self, now):
        sample_age = now - self.receipt["sent"]
        receipt_age = now - self.receipt["received"]
        return {
            "status": "synthetic_fresh",
            "sample_age_upper": sample_age,
            "receipt_age": receipt_age,
            "sequence": self.receipt["sequence"],
            "live_authority": False,
        }


class Producer(State):
    def __init__(self, lease, limits, clock, measure: Callable[[], Sample]):
        super().__init__(lease, limits, clock, "producer")
        self.measure = measure
        self.sequence = 0
        self.used = set()
        self.started = self.now()
        self.previous = self.started

    def watchdog(self):
        now = self.now()
        if now - self.started > self.limits.deadline or now - self.previous > self.limits.cadence:
            self.stop("producer_watchdog")
        return now

    def respond(self, raw):
        received = self.watchdog()
        obj = self.frame(raw)
        self.check_header(obj, self.sequence, {"challenge"})
        challenge = obj["challenge"]
        if not identifier(challenge) or challenge in self.used:
            self.stop("challenge_reuse")
        self.used.add(challenge)
        try:
            sample = self.measure()
        except Exception:
            self.stop("measurement_unavailable")
        prepared = self.now()
        if (
            type(sample) is not Sample
            or sample.safe is not True
            or not tick(sample.value)
            or not tick(sample.oldest)
            or not tick(sample.completed)
            or not received <= sample.oldest <= sample.completed <= prepared
        ):
            self.stop("unsafe_or_noncausal_measurement")
        if prepared - sample.oldest > self.limits.producer_age:
            self.stop("producer_sample_age")
        if (
            prepared - self.started > self.limits.deadline
            or prepared - self.previous > self.limits.cadence
        ):
            self.stop("producer_watchdog")
        proof = {
            "received": received,
            "oldest": sample.oldest,
            "completed": sample.completed,
            "prepared": prepared,
            "safe": sample.safe,
            "value": sample.value,
            "qualified": True,
        }
        response = {**self.header(self.sequence), "challenge": challenge, "proof": proof}
        self.previous = prepared
        self.sequence += 1
        return encoded({**response, "digest": digest(response)})


def mapped_age_upper(
    *, now, native_sample, offset_low, offset_high, uncertainty, valid_from, valid_until, qualified
):
    """Comparison-only B interval arithmetic; no calibration or live mapping."""
    values = (now, native_sample, offset_low, offset_high, uncertainty, valid_from, valid_until)
    if qualified is not True or any(type(v) is not int for v in values):
        raise Rejected("mapping_unqualified")
    if min(now, native_sample, uncertainty, valid_from) < 0 or offset_low > offset_high:
        raise Rejected("mapping_invalid")
    if not valid_from <= now <= valid_until:
        raise Rejected("mapping_expired")
    earliest = native_sample + offset_low - uncertainty
    latest = native_sample + offset_high + uncertainty
    if not valid_from <= earliest <= latest <= now:
        raise Rejected("mapping_causality")
    return now - earliest
