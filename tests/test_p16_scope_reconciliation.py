"""Source-first synthetic scope and mock-response regression."""

from __future__ import annotations

import runpy
from copy import deepcopy

import pytest
from p16_interpretation_quality import canonical, make_source, sha
from p16_mock_semantic_review import execute, report
from p16_scope_replay import HOLDOUT, HOLDOUT_SHA, MODES, replay, sealed
from p16_segmentation_replay import fabricate

from jobhunter.p16_lab import canonical as wire_canonical
from jobhunter.p16_lab import digest


@pytest.fixture(scope="module")
def result():
    return replay()


def test_holdout_authorship_and_identity():
    assert sha(HOLDOUT.read_bytes()) == HOLDOUT_SHA
    authored = runpy.run_path(str(HOLDOUT.with_name("author.py")))["ADS"]
    for row, ad in zip(authored, sealed(), strict=True):
        rebuilt = fabricate(*row)
        assert rebuilt["description"] == ad["description"]
        assert rebuilt["markup"] == ad["markup"]
        for a, b in zip(rebuilt["anchors"], ad["anchors"], strict=True):
            assert {k: v for k, v in a.items() if k != "rationale"} == {
                k: v for k, v in b.items() if k != "rationale"
            }
        make_source(ad, 1)


def test_deterministic(result):
    assert canonical(result) == canonical(replay())
    assert result["model_requests"] == result["actual_experiment_cells"] == 0


def test_no_scope_regression_and_preserved_evidence(result):
    for group in (
        "exposed",
        "previous_holdout",
        "orthography",
        "new_holdout",
        "paired",
        "confirmation",
    ):
        for case in result[group]["cases"]:
            before, after = (case["engines"][e] for e in ("candidate", "v3"))
            assert before["graph_signature"] == after["graph_signature"]
            assert before["alternative_groups"] == after["alternative_groups"]
            assert [i["anchor"] for i in before["items"]] == [i["anchor"] for i in after["items"]]
            assert before["work_hints"] == after["work_hints"]
            assert after["offsets_verified"]
            for a, b in zip(before["rows"], after["rows"], strict=True):
                assert a["coverage"] == b["coverage"]
                if a["role"] in {
                    "exact_role",
                    "unknown_preserved",
                    "compatible_broad_qualification",
                }:
                    assert b["role"] == a["role"]
                if a["strength"] in {"matched", "negative_preserved", "unknown_preserved"}:
                    assert a["strength"] == b["strength"]
                assert a["cross_role"] == b["cross_role"]


def test_new_holdout_and_prior_residuals(result):
    h = result["new_holdout"]["summary"]
    assert h["v3"]["roles"]["exact_role"] == h["candidate"]["roles"]["exact_role"] + 1
    assert h["v3"]["roles"]["unknown_preserved"] == h["candidate"]["roles"]["unknown_preserved"]
    assert h["v3"]["duties_exact"] == h["candidate"]["duties_exact"]
    prior = result["previous_holdout"]["summary"]
    assert prior["v3"]["roles"] == {"exact_role": 18, "unknown_preserved": 2}
    assert prior["v3"]["strengths"]["negative_preserved"] == 2
    assert result["exposed"]["differences"] == result["orthography"]["differences"] == []


def test_separate_fallback_causes(result):
    pairs = {a["id"]: a for a in result["paired"]["cases"]}
    a = pairs["pair-Must Have"]["engines"]
    for offset in (1, 2):
        assert a["v6"]["rows"][offset]["items"][0]["category"] == "work_arrangement"
        assert a["v7"]["rows"][offset]["items"][0]["heading"] == "Must Have"
        assert a["v7"]["rows"][offset]["items"][0]["category"] == "work_arrangement"
        assert a["v3"]["rows"][offset]["role"] == "exact_role"
    fa = pairs["pair-fa-context"]["engines"]
    assert fa["v6"]["rows"][1]["role"] == "unknown_preserved"
    assert fa["v7"]["rows"][1]["role"] == "unknown_overinterpreted"
    assert fa["v3"]["rows"][1]["role"] == "unknown_preserved"
    for h in ("Further details", "About the role"):
        r = pairs["pair-" + h]["engines"]["v3"]["rows"][1]
        assert all(i["employer_strength"] != "required" for i in r["items"])


@pytest.mark.parametrize("language", ["en", "fa"])
@pytest.mark.parametrize("mode", MODES)
def test_mock_reconciliation(language, mode):
    packet, _, _, raw, incumbent, _, view = execute(language, mode)
    assert view["source"] == packet
    assert view["raw_sha256"] == digest(raw)
    assert view["incumbent_view"]["revision_sha256"] == incumbent["revision_sha256"]
    assert view["eligibility_summary"] is None
    assert not view["employer_confirmation"] and not view["absence_established"]
    assert all(not c["employer_confirmation"] for c in view["claims"])
    rows = {r["claim"]["local_refs"][0]: r for r in view["claims"]}
    assert rows["duty"]["disposition"] == "reviewed_candidate_only"
    assert all(r["claim"] in incumbent["claims"] for r in rows.values())
    if mode == "conflicts":
        assert len(rows) == 9
        assert all(r["disposition"] == "held_for_review" for k, r in rows.items() if k != "duty")
        assert rows["tag"]["claim"]["delivery"] == "withheld_board_only"
        assert rows["degree"]["claim"]["delivery"] == "unreviewed_proposal"
        assert "contradicted" in rows["degree"]["reasons"]
        assert "board_observation_only" in rows["metadata_only"]["reasons"]
        assert "unsupported" in rows["experience"]["reasons"]
        assert len(rows["degree"]["review_context"]) == 2
        assert view["open_questions"]
    elif mode in {"partial", "relation_partial"}:
        assert incumbent["relations"][0]["consistency"] == "resolved_candidate"
        assert view["relations"][0]["disposition"] == "held_for_review"
        assert rows["one"]["disposition"] == rows["two"]["disposition"] == "held_for_review"
        if mode == "partial":
            assert "reviewed_evidence_incomplete" in rows["two"]["reasons"]
        else:
            assert view["relations"][0]["missing_direct_leaf_associations"]
    elif mode == "complete":
        assert view["relations"][0]["disposition"] == "candidate_relation_only"
        assert all(r["disposition"] == "reviewed_candidate_only" for r in rows.values())
    elif mode == "broken":
        assert view["quarantine"] and rows["one"]["disposition"] == "held_for_review"
        assert rows["two"]["disposition"] == "reviewed_candidate_only"
    else:
        assert rows["unknown"]["disposition"] == "held_for_review"
        assert view["open_questions"]


@pytest.mark.parametrize("fault", ["packet", "raw", "claim", "unit", "duplicate", "out_of_scope"])
def test_review_binding_fails_closed_even_after_rehash(fault):
    p, b, s, raw, r, review, _ = execute("en", "conflicts")
    x = deepcopy(review)
    if fault == "packet":
        x["packet_sha256"] = "0" * 64
    elif fault == "raw":
        x["raw_sha256"] = "0" * 64
    elif fault == "claim":
        x["entries"][0]["claim_id"] = "0" * 64
    elif fault == "unit":
        h = x["entries"][0]["review_handles"][0]
        x["entries"][0]["unit_sha256"][h] = "0" * 64
    elif fault == "duplicate":
        x["entries"].append(deepcopy(x["entries"][0]))
    else:
        x["entries"][0]["required_handles"].append("g999")
    x["review_sha256"] = digest(
        wire_canonical({k: v for k, v in x.items() if k != "review_sha256"})
    )
    with pytest.raises(ValueError, match="review (binding|entry) mismatch"):
        report(p, b, s, raw, r, x)


def test_missing_review_and_stale_record():
    p, b, s, raw, r, _, _ = execute("en", "complete")
    a = report(p, b, s, raw, r)
    assert all(row["disposition"] == "held_for_review" for row in a["claims"])
    altered = deepcopy(r)
    altered["authority"] = "accepted"
    with pytest.raises(ValueError, match="candidate revision mismatch"):
        report(p, b, s, raw, altered)


def test_rejected_trial_and_fresh_confirmation(result):
    from p16_scope_replay import CONFIRMATION, CONFIRMATION_SHA, confirmation

    assert sha(CONFIRMATION.read_bytes()) == CONFIRMATION_SHA
    authored = runpy.run_path(str(CONFIRMATION.with_name("author_final.py")))["ADS"]
    assert [fabricate(*row) for row in authored] == confirmation()
    pair = next(c for c in result["paired"]["cases"] if c["id"] == "pair-Further details")
    old, trial, final = (pair["engines"][name]["rows"][3] for name in ("candidate", "v2", "v3"))
    assert old["role"] == trial["role"] == final["role"] == "different_role"
    assert old["strength"] == final["strength"] == "matched"
    assert trial["strength"] == "strength_mismatch"
    h = result["confirmation"]["summary"]
    assert h["v3"]["roles"] == {"exact_role": 12, "different_role": 3, "unknown_preserved": 1}
    assert h["candidate"]["roles"] == {
        "exact_role": 10,
        "different_role": 5,
        "unknown_overinterpreted": 1,
    }
    assert h["v3"]["duties_exact"] == h["candidate"]["duties_exact"]
