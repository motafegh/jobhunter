"""Test-only local subprocess harness. No host sensors or deployed entrypoints.

Synthetic clocks feed the offline validator. Real monotonic time is used only
for bounded test pipe I/O and process teardown, not clock qualification.
"""

from __future__ import annotations

import contextlib
import json
import os
import select
import struct
import subprocess
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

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

CAP = 16384
STARTUP = 5.0
IO = 1.0
SESSION = 10.0
CHILD_IDLE = 2.0
LIMITS = Limits(12, 6, 5, 16, 60)
IDENTITY = Identity(
    "test-run", "test-lease", "parent-1", "parent-epoch-1", "producer-1", "producer-epoch-1"
)
MODES = {
    "healthy",
    "stall",
    "stall_after_first",
    "crash",
    "partial_eof",
    "partial_stall",
    "oversize",
    "replay",
    "remote_lease_loss",
    "local_lease_loss",
    "restart",
    "producer_idle",
    "foreign_epoch",
    "unsafe",
    "parent_disconnect",
    "bad_hello",
    "fragmented",
    "partial_header",
    "bad_digest",
    "trickle",
    "malformed",
    "zero_size",
}


class WireError(ValueError):
    pass


class Wire:
    """One bounded length-prefixed frame; absolute deadline across all bytes."""

    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        os.set_blocking(reader.fileno(), False)
        os.set_blocking(writer.fileno(), False)

    @staticmethod
    def remaining(deadline, reason):
        left = deadline - time.monotonic()
        if left <= 0:
            raise WireError(reason)
        return left

    def _read(self, size, deadline, *, body=False):
        data = bytearray()
        while len(data) < size:
            partial = body or bool(data)
            reason = "partial_deadline" if partial else "read_deadline"
            if not select.select([self.reader], [], [], self.remaining(deadline, reason))[0]:
                raise WireError(reason)
            try:
                chunk = os.read(self.reader.fileno(), size - len(data))
            except BlockingIOError:
                continue
            if not chunk:
                raise WireError("partial_eof" if partial else "peer_eof")
            data.extend(chunk)
            self.remaining(deadline, "partial_deadline")
        return bytes(data)

    def recv(self, deadline):
        size = struct.unpack("!I", self._read(4, deadline))[0]
        if not 0 < size <= CAP:
            raise WireError("frame_size")
        return self._read(size, deadline, body=True)

    def write(self, data, deadline):
        while data:
            if not select.select([], [self.writer], [], self.remaining(deadline, "write_deadline"))[
                1
            ]:
                raise WireError("write_deadline")
            try:
                n = os.write(self.writer.fileno(), data)
            except BlockingIOError:
                continue
            except BrokenPipeError as exc:
                raise WireError("peer_eof") from exc
            if n <= 0:
                raise WireError("write_failed")
            data = data[n:]
            self.remaining(deadline, "write_deadline")

    def send(self, raw, deadline):
        if not 0 < len(raw) <= CAP:
            raise WireError("frame_size")
        self.write(struct.pack("!I", len(raw)) + raw, deadline)


class TickClock:
    def __init__(self, epoch, start):
        self.epoch = epoch
        self.tick = start

    def __call__(self):
        return ClockReading(self.epoch, self.tick, True)


def hello(role, identity, pid):
    return {
        "kind": "hello",
        "role": role,
        "identity": asdict(identity),
        "limits": asdict(LIMITS),
        "pid": pid,
    }


def terminal(identity, reason):
    return encoded({"kind": "stop", "identity": asdict(identity), "reason": reason})


def verify_hello(raw, role, identity, pid):
    try:
        valid = decode(raw) == hello(role, identity, pid)
    except (ValueError, RecursionError):
        valid = False
    if not valid:
        raise WireError("handshake_identity")


def producer_main(mode, identity):
    # This lease is created inside the producer. No inherited/shared lease.
    lease = SessionLease(identity)
    clock = TickClock(identity.producer_epoch, 9000)

    def measure():
        start = clock.tick
        clock.tick += 3
        return Sample(start, clock.tick, mode != "unsafe", 7)

    producer = Producer(lease, LIMITS, clock, measure)
    wire = Wire(sys.stdin.buffer, sys.stdout.buffer)
    end = time.monotonic() + SESSION
    prior = None
    try:
        announced = hello("producer", identity, os.getpid())
        if mode == "bad_hello":
            announced["limits"]["sample_age"] += 1
        wire.send(encoded(announced), min(end, time.monotonic() + STARTUP))
        verify_hello(
            wire.recv(min(end, time.monotonic() + STARTUP)), "parent", identity, os.getppid()
        )
        lease.claim("parent", LIMITS)  # local qualification only, after wire handshake
        while True:
            try:
                raw = wire.recv(
                    min(end, time.monotonic() + (0.25 if mode == "producer_idle" else CHILD_IDLE))
                )
            except WireError as exc:
                reason = "producer_deadline" if str(exc) == "read_deadline" else str(exc)
                lease.revoke(reason)
                wire.send(terminal(identity, reason), min(end, time.monotonic() + IO))
                return 0
            if mode == "stall" or (mode == "stall_after_first" and prior is not None):
                time.sleep(60)  # parent must terminate and reap this test child
            if mode == "crash":
                os._exit(17)
            if mode == "partial_header":
                wire.write(b"\x00\x00", end)
                return 0
            if mode in {"partial_eof", "partial_stall"}:
                wire.write(struct.pack("!I", 100) + b'{"a":', end)
                if mode == "partial_stall":
                    time.sleep(60)
                return 0
            if mode in {"oversize", "zero_size"}:
                wire.write(struct.pack("!I", CAP + 1 if mode == "oversize" else 0), end)
                return 0
            if mode == "malformed":
                wire.send(b'{"incomplete":', end)
                return 0
            if mode == "trickle":
                wire.write(struct.pack("!I", 100) + b"{", end)
                while True:
                    time.sleep(0.1)
                    wire.write(b" ", end)  # progress cannot renew the parent's deadline
            if mode == "remote_lease_loss" and prior is not None:
                lease.revoke("lease_lost")
                wire.send(terminal(identity, "lease_lost"), end)
                return 0
            if mode == "replay" and prior is not None:
                wire.send(prior, end)
                return 0
            clock.tick += 2
            reply = producer.respond(raw)
            clock.tick += 1
            if mode == "foreign_epoch":
                from jobhunter.p16_lab_freshness import digest

                obj = decode(reply)
                obj["identity"]["producer_epoch"] = "foreign"
                obj["digest"] = digest({k: v for k, v in obj.items() if k != "digest"})
                reply = encoded(obj)
            if mode == "bad_digest":
                obj = decode(reply)
                obj["proof"]["value"] += 1
                reply = encoded(obj)
            if mode == "fragmented":
                frame = struct.pack("!I", len(reply)) + reply
                for pos in range(0, len(frame), 7):
                    wire.write(frame[pos : pos + 7], end)
            else:
                wire.send(reply, end)
            prior = reply
            if mode == "restart":
                return 0
    except (WireError, Rejected) as exc:
        # A local rejection propagates by a bounded terminal message or EOF.
        lease.revoke(str(exc))
        with contextlib.suppress(WireError):
            wire.send(terminal(identity, str(exc)), min(end, time.monotonic() + IO))
        return 0


class Child:
    def __init__(self, mode, identity):
        self.process = subprocess.Popen(
            [
                sys.executable,
                "-I",
                "-B",
                str(Path(__file__).resolve()),
                "producer",
                mode,
                encoded(asdict(identity)).decode(),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
        try:
            self.wire = Wire(self.process.stdout, self.process.stdin)
        except BaseException:
            self.process.kill()
            self.process.wait(timeout=2)
            self.process.stdin.close()
            self.process.stdout.close()
            raise
        self.closed = False

    def handshake(self, identity, end):
        verify_hello(
            self.wire.recv(min(end, time.monotonic() + STARTUP)),
            "producer",
            identity,
            self.process.pid,
        )
        self.wire.send(
            encoded(hello("parent", identity, os.getpid())), min(end, time.monotonic() + IO)
        )

    def close_input(self):
        if not self.process.stdin.closed:
            self.process.stdin.close()

    def close(self):
        """Own only this child; terminate/kill/reap, close descriptors on every path."""
        if self.closed:
            raise AssertionError("duplicate teardown")
        self.closed = True
        self.close_input()
        killed = False
        try:
            self.process.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            killed = True
            self.process.kill()
            self.process.wait(timeout=2)
        finally:
            self.process.stdout.close()
        assert self.process.poll() is not None
        return {
            "reaped": True,
            "pipes_closed": self.process.stdin.closed and self.process.stdout.closed,
            "forced_kill": killed,
            "exit_code": self.process.returncode,
        }


def parent_main(mode):
    # Parent owns a separate lease and clock; producer role is qualified only
    # after checking actual child's startup message against expected identity.
    identity = IDENTITY
    lease = SessionLease(identity)
    clock = TickClock(identity.parent_epoch, 1000)
    counter = 0

    def nonce():
        nonlocal counter
        counter += 1
        return f"challenge-{counter}"

    parent = Parent(lease, LIMITS, clock, nonce)
    children = []
    teardown = []
    decisions = []
    reason = None
    restart_rejected = False
    peer_disconnect = False
    distinct_process = True
    end = time.monotonic() + SESSION

    def launch(which, target):
        nonlocal distinct_process
        child = Child(which, target)
        children.append(child)
        distinct_process &= child.process.pid != os.getpid()
        return child

    def receive(child, deadline):
        raw = child.wire.recv(deadline)
        try:
            obj = decode(raw)
        except (ValueError, RecursionError):
            obj = None  # The actual validator owns malformed response rejection.
        if isinstance(obj, dict) and obj.get("kind") == "stop":
            if set(obj) != {"kind", "identity", "reason"} or obj["identity"] != asdict(identity):
                raise WireError("terminal_identity")
            allowed = {"lease_lost", "producer_deadline", "unsafe_or_noncausal_measurement"}
            if type(obj["reason"]) is not str or obj["reason"] not in allowed:
                raise WireError("unexpected_terminal")
            raise WireError(obj["reason"])
        clock.tick += 6
        return parent.receive(raw)

    def exchange(child):
        deadline = min(end, time.monotonic() + IO)
        raw = parent.issue()
        child.wire.send(raw, deadline)
        decisions.append(receive(child, deadline))

    try:
        child = launch(mode, identity)
        child.handshake(identity, end)
        lease.claim("producer", LIMITS)
        if mode == "producer_idle":
            # Deliberately no challenge; independent producer idle deadline.
            receive(child, min(end, time.monotonic() + IO))
        else:
            exchange(child)
            if mode == "local_lease_loss":
                lease.revoke("lease_lost")
                parent.evaluate()
            elif mode == "parent_disconnect":
                child.close_input()
                obj = decode(child.wire.recv(min(end, time.monotonic() + IO)))
                if obj != decode(terminal(identity, "peer_eof")):
                    raise WireError("disconnect_unverified")
                peer_disconnect = True
                raise WireError("parent_disconnect")
            elif mode == "restart":
                # Old producer ends after one response. Observe exit, invalidate
                # lease, and inspect a replacement hello only; never send a challenge.
                child.process.wait(timeout=IO)
                teardown.append(child.close())
                parent.lease.revoke("producer_exit")
                replacement = launch(
                    "healthy",
                    replace(
                        identity, producer_session="producer-2", producer_epoch="producer-epoch-2"
                    ),
                )
                try:
                    replacement.handshake(identity, end)
                except WireError as exc:
                    if str(exc) != "handshake_identity":
                        raise
                    restart_rejected = True
                parent.evaluate()
            else:
                exchange(child)
    except (WireError, Rejected) as exc:
        reason = str(exc)
        # Transport failures invalidate parent state; don't overwrite first cause.
        lease.revoke(reason)
        try:
            parent.evaluate()
        except Rejected as stopped:
            assert str(stopped) == reason
        else:
            raise AssertionError("transport failure did not stop parent")
    finally:
        for c in children:
            if not c.closed:
                teardown.append(c.close())
    sticky = False
    if reason is not None:
        before = parent.history.copy()
        for call in (parent.issue, parent.evaluate, parent.poll):
            try:
                call()
            except Rejected as exc:
                assert str(exc) == reason
            else:
                raise AssertionError("stopped session reopened")
        assert parent.history == before
        sticky = True
    return {
        "mode": mode,
        "scope": "test_only",
        "live_authority": False,
        "status": "stopped" if reason else "synthetic_completed",
        "reason": reason,
        "decisions": decisions,
        "accepted_receipts": len(parent.history),
        "sticky": sticky,
        "distinct_process": distinct_process,
        "restart_rejected": restart_rejected,
        "peer_disconnect": peer_disconnect,
        "teardown": teardown,
    }


def main():
    role, mode = sys.argv[1:3]
    assert mode in MODES
    if role == "producer":
        return producer_main(mode, Identity(**json.loads(sys.argv[3])))
    assert role == "parent"
    print(json.dumps(parent_main(mode), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
