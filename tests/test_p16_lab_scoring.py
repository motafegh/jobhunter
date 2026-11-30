"""Replay frozen scoring design controls without changing them."""

from __future__ import annotations

import json
from fractions import Fraction

import pytest

from jobhunter.p16_lab import ROOT, digest, load_requirements
from jobhunter.p16_lab_scoring import (
    at,
    efficiency,
    materialize_planned_counts,
    ratio,
    score_subset,
)

CONTROL = "docs/working-memory/2026-11-26_p16_e2/SCORING_DESIGN_CONTROLS.json"


def frozen_controls():
    f, _ = load_requirements(ROOT)
    raw = (ROOT / CONTROL).read_bytes()
    assert digest(raw) == f["design_inputs_sha256"][CONTROL]
    return json.loads(raw)["checks"]


@pytest.mark.parametrize(
    "control", [x for x in frozen_controls() if "input" in x], ids=lambda x: x["id"]
)
def test_frozen_count_controls(control):
    assert score_subset(**control["input"]) == control["observed"]


def test_frozen_extra_controls():
    actual = {
        "95_pct_exact": at(Fraction(19, 20), 95),
        "rounding_not_allowed": at(Fraction(9499, 10000), 95),
        "efficiency_three_equal_boundary": efficiency([(8, 10, True)] * 3),
        "efficiency_two_pairs_insufficient": efficiency([(1, 10, True)] * 2),
        "fast_failed_not_speed_gain": efficiency([(1, 100, False)] * 3 + [(10, 10, True)] * 3),
        "unknown_usage_not_zero": ratio(0, 0) is None,
    }
    assert actual == {c["id"]: c["expected"] for c in frozen_controls() if "input" not in c}


def test_missing_case_retains_denominator():
    planned = {"a": {"ref_total": 10, "task_total": 5}, "b": {"ref_total": 20, "task_total": 5}}
    good = {
        "ref_supported": 10,
        "ref_total": 10,
        "claim_supported": 10,
        "claim_total": 10,
        "task_correct": 5,
        "task_total": 5,
        "usd": True,
        "critical": 0,
    }
    rows, missing = materialize_planned_counts(planned, {"a": good})
    assert missing == ["b"]
    assert rows[1]["ref_total"] == 20 and rows[1]["ref_supported"] == 0
    result = score_subset(rows)
    assert result["metrics"]["planned_macro_recall"] == "1/2"
    assert result["metrics"]["pooled_precision"] == "1"
    assert not result["pass_subset"]


@pytest.mark.parametrize(
    "change",
    [
        {"ref_total": 9},
        {"ref_supported": 11},
        {"claim_supported": 0},
        {"critical": 1},
        {"task_total": 6},
        {"usd": "yes"},
        {"ref_supported": True},
    ],
)
def test_invalid_review_counts(change):
    good = {
        "ref_supported": 10,
        "ref_total": 10,
        "claim_supported": 10,
        "claim_total": 10,
        "task_correct": 5,
        "task_total": 5,
        "usd": True,
        "critical": 0,
    }
    with pytest.raises(ValueError):
        materialize_planned_counts(
            {"a": {"ref_total": 10, "task_total": 5}}, {"a": {**good, **change}}
        )


def test_unplanned_case_denied():
    with pytest.raises(ValueError):
        materialize_planned_counts({"a": {"ref_total": 10, "task_total": 5}}, {"b": {}})
