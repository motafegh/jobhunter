"""Adversarial controls for source-first review aggregation, fictional only."""

from __future__ import annotations

from copy import deepcopy

import pytest

from jobhunter.p16_lab import canonical, digest
from jobhunter.p16_lab_evaluator import compare_arms, score_arm, score_cell, unattempted
from jobhunter.p16_lab_reference import validate_case


def fixture(alias="X", n=4):
    cell = {"cell_id": alias + "-M0-A2-L2", "case": alias}
    case = {
        "alias": alias,
        "assertions": [
            {
                "id": f"{alias}-m{i}",
                "basis": "explicit_original",
                "roles": ["duty" if i % 2 == 0 else "qualification"],
            }
            for i in range(n)
        ],
        "relations": [{"id": alias + "-r"}],
        "ambiguity_targets": [{"id": alias + "-u"}],
        "tasks": [{"id": f"{alias}-q{i}"} for i in range(5)],
        "reviewer_unresolved": [],
    }
    ids = [f"claim{i}" for i in range(n)]
    e = {
        **unattempted(cell),
        "state": "qualified_partial",
        "receipt_sha256": "a" * 64,
        "inventories": {"raw": ids.copy(), "normalized": ids.copy(), "displayed": ids.copy()},
        "resource_verified": True,
        "maintenance_verified": True,
        "elapsed_ms": 1000,
        "generation_attempts": 2,
    }
    claims = [
        {
            "id": i,
            "meaning_id": i,
            "state": "supported_complete",
            "basis": "explicit",
            "association": "exact_original",
            "authority_correct": True,
            "material_useful": True,
            "model_derived": True,
            "critical_dimensions": [],
            "reference_ids": [a["id"]],
            "reason": "fictional review",
        }
        for i, a in zip(ids, case["assertions"], strict=True)
    ]
    r = {
        "cell_id": cell["cell_id"],
        "case_sha256": digest(canonical(case)),
        "execution_sha256": digest(canonical(e)),
        "reviewer_class": "assistant_prior_context_exposed",
        "independent": False,
        "layers": {k: deepcopy(claims) for k in e["inventories"]},
        "references": [
            {
                "id": a["id"],
                "state": "supported_complete",
                "claim_ids": [i],
                "silent_material_omission": False,
                "reason": "fictional review",
            }
            for i, a in zip(ids, case["assertions"], strict=True)
        ],
        "relations": [
            {"id": alias + "-r", "state": "correct", "critical_dimensions": [], "reason": "review"}
        ],
        "ambiguity": [
            {"id": alias + "-u", "state": "correct", "critical_dimensions": [], "reason": "review"}
        ],
        "tasks": [
            {
                "id": t["id"],
                "model_state": "correct",
                "with_source_state": "correct",
                "model_claim_ids": [ids[0]],
                "critical_dimensions": [],
                "reason": "review",
            }
            for t in case["tasks"]
        ],
    }
    for row in r["relations"] + r["ambiguity"]:
        row["model_claim_ids"] = [ids[0]]
    return case, cell, e, r


def refresh(r, e):
    r["execution_sha256"] = digest(canonical(e))


def test_reviewed_partial_not_whole():
    c, s, e, r = fixture()
    result = score_cell(c, s, e, r)
    assert result["counts"]["ref_supported"] == 4 and result["counts"]["usd"]
    assert not result["whole"]
    assert result["groups"] == result["ambiguity"] == [1, 1]
    assert result["duties"] == result["quals"] == [2, 2]


def test_unattempted_keeps_reference_denominator():
    c, s, _, _ = fixture()
    a = score_arm({c["alias"]: c}, [s], {}, {})
    assert a["rows"][0]["counts"]["ref_total"] == 4
    assert a["metrics"]["planned_macro_recall"] == "0"
    assert a["metrics"]["pooled_precision"] is None
    assert not a["absolute_pass"]


def test_missing_review_not_success():
    c, s, e, _ = fixture()
    a = score_cell(c, s, e)
    assert a["unresolved"] and not a["counts"]["usd"] and a["counts"]["ref_supported"] == 0


def test_source_fallback_only_no_credit():
    c, s, e, r = fixture()
    e["state"] = "source_only"
    e["inventories"] = {k: [] for k in e["inventories"]}
    r["layers"] = {k: [] for k in r["layers"]}
    for x in r["references"]:
        x.update(state="omitted", claim_ids=[])
    for x in r["relations"] + r["ambiguity"]:
        x["state"] = "omitted"
        x["model_claim_ids"] = []
    for t in r["tasks"]:
        t.update(model_state="unanswered", model_claim_ids=[])
    refresh(r, e)
    result = score_cell(c, s, e, r)
    assert result["task_with_source_correct"] == 5
    assert result["counts"]["task_correct"] == 0 and not result["counts"]["usd"]


def test_inference_cannot_earn_explicit_recall():
    c, s, e, r = fixture()
    r["layers"]["displayed"][0]["basis"] = "inferred"
    with pytest.raises(ValueError, match="inferred"):
        score_cell(c, s, e, r)


def test_quarantined_raw_error_separate():
    c, s, e, r = fixture()
    e["inventories"]["raw"].append("extra")
    r["layers"]["raw"].append(
        {
            **r["layers"]["raw"][0],
            "id": "extra",
            "meaning_id": "extra",
            "state": "unsupported",
            "material_useful": False,
            "critical_dimensions": ["obligation"],
        }
    )
    refresh(r, e)
    a = score_cell(c, s, e, r)
    assert a["layers"]["raw"]["critical"] == 1 and a["counts"]["critical"] == 0
    assert a["counts"]["usd"]


def test_duplicate_meaning_only_one_claim_credit():
    c, s, e, r = fixture()
    e["inventories"]["displayed"].append("repeat")
    r["layers"]["displayed"].append({**r["layers"]["displayed"][0], "id": "repeat"})
    refresh(r, e)
    result = score_cell(c, s, e, r)
    assert result["counts"]["claim_total"] == 4
    assert result["layers"]["displayed"]["repeats"] == 1


@pytest.mark.parametrize(
    "change",
    [
        "stale",
        "missing_ref",
        "foreign_claim",
        "duplicate",
        "invalid_association",
        "wrong_authority",
        "source_task",
        "contradiction",
    ],
)
def test_bad_review_refused(change):
    c, s, e, r = fixture()
    if change == "stale":
        r["execution_sha256"] = "0" * 64
    elif change == "missing_ref":
        r["references"].pop()
    elif change == "foreign_claim":
        r["references"][0]["claim_ids"] = ["foreign"]
    elif change == "duplicate":
        r["layers"]["displayed"].append(deepcopy(r["layers"]["displayed"][0]))
    elif change == "invalid_association":
        r["layers"]["displayed"][0]["association"] = "invalid"
    elif change == "wrong_authority":
        r["layers"]["displayed"][0]["authority_correct"] = False
    elif change == "source_task":
        r["tasks"][0]["model_claim_ids"] = []
    else:
        r["layers"]["displayed"][0]["state"] = "contradicted"
    with pytest.raises(ValueError):
        score_cell(c, s, e, r)


def test_critical_displayed_blocks_useful():
    c, s, e, r = fixture()
    r["ambiguity"][0].update(state="wrong", critical_dimensions=["absence"])
    a = score_cell(c, s, e, r)
    assert a["counts"]["critical"] == 1 and not a["counts"]["usd"]


def test_complete_arm_and_pair_benefit():
    cases = {}
    cells = []
    executions = {}
    reviews = {}
    for i in range(5):
        c, s, e, r = fixture(f"X{i}")
        cases[c["alias"]] = c
        cells.append(s)
        executions[s["cell_id"]] = e
        reviews[s["cell_id"]] = r
    a = score_arm(cases, cells, executions, reviews)
    b = score_arm(cases, cells, {}, {})
    assert a["absolute_pass"]
    result = compare_arms(a, b)
    assert result["quality_path"] and not result["candidate_retain_for_e4_eligible"]
    assert not result["comparison_ready"]
    assert result["deltas"]["pooled_precision"] is None
    assert not result["elapsed_efficiency_path"]
    assert not compare_arms(a, a)["candidate_retain_for_e4_eligible"]


def test_loss_on_other_metric_blocks_retain():
    cases = {}
    cells = []
    executions = {}
    reviews = {}
    for i in range(5):
        c, s, e, r = fixture(f"X{i}")
        cases[c["alias"]] = c
        cells.append(s)
        executions[s["cell_id"]] = e
        reviews[s["cell_id"]] = r
    a = score_arm(cases, cells, executions, reviews)
    b = deepcopy(a)
    a["metrics"]["task_correctness"] = "9/10"
    a["metrics"]["usd"] = 5
    b["metrics"]["usd"] = 4
    assert not compare_arms(a, b)["tradeoff_pass"]


def test_reference_inventory_detects_tamper():
    source = {"version": 1}
    u = {"handle": "g1", "kind": "description_group", "value": "fictional"}
    case = {
        "alias": "X",
        "source": source,
        "packet_sha256": "packet",
        "assertions": [
            {
                "id": "X-m1",
                "meaning": "fictional",
                "roles": ["duty"],
                "state": "definite",
                "inclusion_rationale": "material",
                "scope": "scope",
                "obligation": "duty",
                "severity": "material",
                "basis": "explicit_original",
                "evidence": [u],
            }
        ],
        "relations": [],
        "ambiguity_targets": [],
        "tasks": [
            {
                "id": f"X-q{i}",
                "state": "reviewed_source_first",
                "question": "q",
                "answer_key": "a",
                "whole_source_check": True,
                "evidence": [u],
            }
            for i in range(5)
        ],
        "headings": [],
        "context": [],
        "metadata_inventory": [],
        "reviewer_unresolved": [],
    }
    packet = {"source": source, "packet_sha256": "packet", "units": [u]}
    assert validate_case(case, packet)["assertions"] == 1
    bad = deepcopy(case)
    bad["assertions"][0]["evidence"][0]["value"] = "foreign"
    with pytest.raises(ValueError, match="altered"):
        validate_case(bad, packet)


def test_deterministic_source_observation_cannot_earn_model_credit():
    c, s, e, r = fixture()
    r["layers"]["displayed"][0].update(model_derived=False, material_useful=False)
    with pytest.raises(ValueError, match="inferred"):
        score_cell(c, s, e, r)


def test_relation_credit_cannot_be_fallback_only():
    c, s, e, r = fixture()
    r["relations"][0]["model_claim_ids"] = []
    with pytest.raises(ValueError, match="target credit"):
        score_cell(c, s, e, r)


def test_completed_matched_failures_can_establish_quality_gain():
    cases = {}
    cells = []
    executions = {}
    reviews = {}
    failed = {}
    fail_reviews = {}
    for i in range(5):
        c, s, e, r = fixture(f"X{i}")
        cases[c["alias"]] = c
        cells.append(s)
        executions[s["cell_id"]] = e
        reviews[s["cell_id"]] = r
        x = {**e, "state": "failed", "inventories": {"raw": [], "normalized": [], "displayed": []}}
        q = deepcopy(r)
        q["layers"] = {k: [] for k in x["inventories"]}
        for row in q["references"]:
            row.update(state="omitted", claim_ids=[])
        for row in q["relations"] + q["ambiguity"]:
            row.update(state="omitted", model_claim_ids=[])
        for row in q["tasks"]:
            row.update(model_state="unanswered", model_claim_ids=[])
        refresh(q, x)
        failed[s["cell_id"]] = x
        fail_reviews[s["cell_id"]] = q
    a = score_arm(cases, cells, executions, reviews)
    b = score_arm(cases, cells, failed, fail_reviews)
    result = compare_arms(a, b)
    assert result["comparison_ready"] and result["candidate_retain_for_e4_eligible"]
