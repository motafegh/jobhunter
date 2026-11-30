"""Structured technical probe: no live calls in automated tests."""

from __future__ import annotations

import json
import runpy

import pytest

from jobhunter.p16_lab import ROOT

P = runpy.run_path(str(ROOT / "scripts/p16_owned_model_probe.py"))


def response(content='{"answer":"green"}', model="owned", usage=None):
    if usage is None:
        usage = {"prompt_tokens": 41, "completion_tokens": 8, "total_tokens": 49}
    return json.dumps(
        {
            "model": model,
            "usage": usage,
            "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        }
    ).encode()


def test_fixed_body_and_budget():
    b = P["structured_body"]("owned")
    assert b["model"] == "owned" and b["stream"] is False
    assert b["max_tokens"] == 128 and b["seed"] == 17
    assert P["structured_body"]("owned", 512)["max_tokens"] == 512
    with pytest.raises(ValueError):
        P["structured_body"]("owned", 513)
    assert b["response_format"]["json_schema"]["schema"]["additionalProperties"] is False
    ops = P["STRUCTURED_OPS"]
    assert (
        sum(3 if op in P["NAMESPACES"] else 0 if op == "http_structured" else 1 for op in ops) == 17
    )
    assert set(ops) - set(P["OPS"]) == P["GEN_OPS"]
    assert (
        ops.index("tokenize")
        < ops.index("http_structured")
        < ops.index("cancel_prediction")
        < ops.index("unload")
    )


def test_actual_response_shape():
    r = P["summarize_http"](200, response(), "owned")
    assert r["model_match"] and r["schema_valid"] and r["correct_answer"]
    assert r["usage"]["prompt_tokens"] == 41


@pytest.mark.parametrize(
    "content", ['{"answer":"blue"}', '{"answer":5}', '{"answer":"green","extra":0}', "not json"]
)
def test_correctness_not_assumed(content):
    assert not P["summarize_http"](200, response(content), "owned")["correct_answer"]


@pytest.mark.parametrize(
    "usage",
    [
        {"prompt_tokens": 41, "completion_tokens": 8, "total_tokens": 50},
        {"prompt_tokens": True, "completion_tokens": 8, "total_tokens": 9},
        {"prompt_tokens": -1, "completion_tokens": 8, "total_tokens": 7},
        {},
    ],
)
def test_bad_usage_not_zero(usage):
    assert P["summarize_http"](200, response(usage=usage), "owned")["usage"] is None


def test_http_error_and_foreign_model():
    assert not P["summarize_http"](503, response(), "owned")["schema_valid"]
    assert not P["summarize_http"](200, response(model="foreign"), "owned")["model_match"]


def test_cancellation_requires_server_terminal_reason_and_owned_identity():
    r = {
        "cancel_sent": True,
        "requested_model_specifier": {"type": "query", "query": {"identifier": "owned"}},
        "returned_model_matches": True,
        "server_terminal": True,
        "stats": {"stopReason": "userStopped", "predictedTokensCount": 3},
    }
    assert P["cancel_confirmed"](r, "owned")
    assert not P["cancel_confirmed"]({**r, "cancel_sent": False}, "owned")
    assert not P["cancel_confirmed"](r, "foreign")
    assert not P["cancel_confirmed"](
        {**r, "stats": {"stopReason": "eosFound", "predictedTokensCount": 3}}, "owned"
    )
    assert not P["cancel_confirmed"](
        {**r, "stats": {"stopReason": "userStopped", "predictedTokensCount": 512}}, "owned"
    )


def test_terminal_cancel_without_usage_is_not_accounting_pass():
    r = {
        "cancel_sent": True,
        "requested_model_specifier": {"type": "query", "query": {"identifier": "owned"}},
        "returned_model_matches": True,
        "server_terminal": True,
        "stats": {"stopReason": "userStopped"},
    }
    assert P["cancel_terminal_confirmed"](r, "owned")
    assert not P["cancel_usage_within_budget"](r)
    assert not P["cancel_confirmed"](r, "owned")


def test_primary_role_selection_is_explicit():
    assert P["probe_role"]("structured-m1-20261130-01") == "M1"
    assert P["probe_role"]("structured-m0-20261130-02") == "M0"
    assert P["probe_role"]("owned-m0-20261130-03") == "M0"
    for name in (
        "structured-m1-20261130-02",
        "structured-m2-20261130-01",
        "structured-m0-20261130-03",
    ):
        with pytest.raises(ValueError, match="no further structured"):
            P["probe_role"](name)
