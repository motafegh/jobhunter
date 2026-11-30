import json

import pytest

from jobhunter.p16_lab_context_admission import propose_reservation, reconcile_usage


def request(**changes):
    return json.dumps(
        {
            "model": "owned",
            "messages": [{"role": "user", "content": "synthetic"}],
            "response_format": {"type": "json_schema", "json_schema": {}},
            "max_tokens": 8192,
            **changes,
        }
    ).encode()


def reserve(body, n=100):
    return propose_reservation(
        body,
        instance="owned",
        model="M0",
        artifact_sha256="a" * 64,
        runtime_sha256="b" * 64,
        template_sha256="c" * 64,
        rendered_prompt_sha256="d" * 64,
        lease_id="lease",
        sdk_input_tokens=n,
    )


def response(p=101, c=30, **changes):
    return {
        "model": "owned",
        "choices": [{"finish_reason": "stop"}],
        "usage": {"prompt_tokens": p, "completion_tokens": c, "total_tokens": p + c},
        **changes,
    }


def test_margin_not_exact():
    r = reserve(request())
    assert r.reserved_input_tokens == 1124
    assert r.authority == "proposal_only_not_exact_fit"
    assert reconcile_usage(r, request(), response()) == "observed_within_reservation_not_idle_proof"


@pytest.mark.parametrize(
    "changes",
    [
        {"stream": True},
        {"model": "other"},
        {"tools": []},
        {"max_tokens": 8193},
        {"messages": [{"role": "user", "content": []}]},
    ],
)
def test_unqualified_shapes(changes):
    with pytest.raises(ValueError):
        reserve(request(**changes))


def test_capacity():
    with pytest.raises(ValueError):
        reserve(request(), 8192)


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, "unknown_terminal_stop"),
        (response(usage=None), "unknown_usage_stop"),
        (response(p=99), "quarantine_capacity_stop"),
        (response(p=1125), "quarantine_capacity_stop"),
        (response(c=8193), "quarantine_capacity_stop"),
        (response(choices=[{"finish_reason": None}]), "unknown_terminal_stop"),
        (response(model="foreign"), "unknown_terminal_stop"),
    ],
)
def test_stop_dispositions(value, expected):
    assert reconcile_usage(reserve(request()), request(), value) == expected


def test_request_mutation():
    assert reconcile_usage(reserve(request()), request(seed=1), response()) == (
        "quarantine_request_identity_stop"
    )
