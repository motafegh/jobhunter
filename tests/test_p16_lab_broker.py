"""Parent dispatch boundary and immutable mock exchange lineage."""

from __future__ import annotations

import base64
import json

import pytest
from test_p16_lab import root  # noqa: F401

from jobhunter.p16_lab import digest, read_events
from jobhunter.p16_lab_broker import _json, decode_request, rehearse_broker, verify_broker_result


def frame(body=b"{}"):
    return {
        "kind": "request",
        "sequence": 1,
        "method": "POST",
        "url": "http://127.0.0.1:18080/v1/chat/completions",
        "body": base64.b64encode(body).decode(),
        "body_sha256": digest(body),
    }


@pytest.mark.parametrize(
    "change",
    [
        {"url": "http://example.invalid/v1/chat/completions"},
        {"url": "http://localhost:18080/v1/chat/completions"},
        {"url": "http://127.0.0.1:18080/v1/chat/completions?x=1"},
        {"url": "http://127.0.0.1:18080/v1/chat/completions#x"},
        {"method": "GET"},
        {"sequence": True},
        {"sequence": 2},
        {"body_sha256": "0" * 64},
        {"body": "**not base64**"},
        {"headers": {"authorization": "ignored"}},
    ],
)
def test_wire_rejects_unadmitted_frame(change):
    with pytest.raises(ValueError):
        decode_request({**frame(), **change}, 1)


def test_wire_preserves_exact_bytes():
    raw = b'{"messages": [], "max_tokens": 512}\n'
    assert decode_request(frame(raw), 1).content == raw
    with pytest.raises(ValueError):
        _json(b'{"kind":"request","kind":"done"}')
    with pytest.raises(ValueError):
        _json(b'{"value":NaN}')


@pytest.mark.parametrize(
    "scenario,gen,control,stopped",
    [
        ("a0-synthetic", 1, 1, False),
        ("a1-synthetic", 1, 1, False),
        ("a2-whole", 1, 1, False),
        ("nested", 4, 4, False),
        ("a2-malformed", 1, 1, True),
    ],
)
def test_actual_adapters_through_parent_mock(request, scenario, gen, control, stopped):
    root_path = request.getfixturevalue("root")
    result = rehearse_broker(root_path, scenario, scenario)
    assert result["status"] == ("verified_adapter_rejection" if stopped else "verified_completed")
    assert result["parent_receipt"]["generation_reservations"] == gen
    assert result["parent_receipt"]["control_reservations"] == control
    assert result["parent_receipt"]["stopped"] is stopped
    assert result["exchange_count"] == gen + control
    assert not result["real_dispatch_enabled"] and not result["server_idle_established"]
    assert result["actual_experiment_cells_executed"] == 0 and not result["retry_allowed"]
    assert verify_broker_result(root_path, scenario)
    path = root_path / "data/local-acceptance/p16-evolution-e3" / scenario
    # Changing the exact response invalidates the combined receipt, not just
    # the child's interpretation.
    body = path / "exchange-002-response.bin"
    body.write_bytes(body.read_bytes() + b" ")
    assert not verify_broker_result(root_path, scenario)


def test_parent_deadline_after_mock_generation(request):
    root_path = request.getfixturevalue("root")
    result = rehearse_broker(root_path, "stall", "stall", timeout=8)
    assert result["status"] == "adapter_deadline"
    assert result["parent_receipt"]["stopped"]
    assert result["parent_receipt"]["generation_reservations"] == 1
    assert result["parent_receipt"]["control_reservations"] == 1
    assert result["exchange_count"] == 2
    assert result["adapter_report"] is None
    assert not result["server_idle_established"] and not result["retry_allowed"]
    assert not verify_broker_result(root_path, "stall")
    path = root_path / "data/local-acceptance/p16-evolution-e3/stall"
    events = read_events(path / "dispatch.jsonl")
    assert not any(e["event"] == "broker_verified" for e in events)
    # Parent knows the mock response, but the child has no terminal receipt.
    assert not (path.parent / "stall-adapter/receipt.json").exists()


def test_broker_cannot_start_unknown_or_reuse(request):
    root_path = request.getfixturevalue("root")
    with pytest.raises(ValueError):
        rehearse_broker(root_path, "invalid", "a0-retained")
    with pytest.raises(ValueError):
        rehearse_broker(root_path, "invalid", "scheduled:invented")
    assert not (root_path / "data/local-acceptance/p16-evolution-e3/invalid").exists()
    r = rehearse_broker(root_path, "valid", "a2-whole")
    assert r["status"] == "verified_completed"
    with pytest.raises(FileExistsError):
        rehearse_broker(root_path, "valid", "a2-whole")
    path = root_path / "data/local-acceptance/p16-evolution-e3/valid"
    data = json.loads((path / "broker-result.json").read_bytes())
    data["adapter_report"]["finished"] = 999
    (path / "broker-result.json").write_text(json.dumps(data))
    assert not verify_broker_result(root_path, "valid")


def test_owned_control_broker_parent_accounting():
    from jobhunter.p16_lab_broker import OWNED_CONTROL_OPS, OwnedControlBroker

    reservations = []

    def invoke(op):
        reservations.append((op, 3))
        return {"op": op}

    broker = OwnedControlBroker(invoke)
    for ordinal, op in enumerate(OWNED_CONTROL_OPS, 1):
        assert broker.dispatch({"op": op, "ordinal": ordinal}) == {"op": op}
    assert reservations == [("catalog", 3), ("inventory", 3), ("embeddings", 3)]
    assert broker.completed == 3
    with pytest.raises(ValueError):
        broker.dispatch({"op": "catalog", "ordinal": 4})
    assert sum(cost for _, cost in reservations) == 9


@pytest.mark.parametrize(
    "frame",
    [
        {"op": "http_structured", "ordinal": 1},
        {"op": "cancel_prediction", "ordinal": 1},
        {"op": "load", "ordinal": 1},
        {"op": "unload", "ordinal": 1},
        {"op": "info", "ordinal": 1, "instance": "foreign"},
        {"op": "catalog", "ordinal": 1, "instance": "foreign"},
        {"op": "template", "ordinal": 1},
        {"op": "tokenize", "ordinal": 1},
        {"op": "inventory", "ordinal": 1},
        {"op": "catalog", "ordinal": True},
    ],
)
def test_owned_control_broker_rejects_before_supervisor(frame):
    from jobhunter.p16_lab_broker import OwnedControlBroker

    calls = []
    broker = OwnedControlBroker(calls.append)
    with pytest.raises(ValueError):
        broker.dispatch(frame)
    with pytest.raises(ValueError):
        broker.dispatch({"op": "catalog", "ordinal": 1})
    assert not calls and broker.stopped


def test_owned_control_broker_failure_cannot_retry():
    from jobhunter.p16_lab_broker import OwnedControlBroker

    calls = []

    def invoke(op):
        calls.append(op)
        raise TimeoutError

    broker = OwnedControlBroker(invoke)
    with pytest.raises(TimeoutError):
        broker.dispatch({"op": "catalog", "ordinal": 1})
    with pytest.raises(ValueError):
        broker.dispatch({"op": "catalog", "ordinal": 1})
    assert calls == ["catalog"]
