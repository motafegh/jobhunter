"""Synthetic source-first interpretation diagnostics; no provider or DB access."""

from __future__ import annotations

import html
import runpy
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest
from p16_interpretation_quality import (
    FIXTURE,
    FIXTURE_SHA,
    baseline_report,
    canonical,
    fault_probes,
    improved_report,
    load_fixture,
    make_source,
    parse_case,
    replay,
    sha,
    verify_review,
)

from jobhunter.jobinja_details import _strip_html
from jobhunter.source_item_candidate_b2 import verify_b2_candidate
from jobhunter.source_span_identity import bind_original_source_span


@pytest.fixture(scope="module")
def result():
    return replay()


def test_authored_fixture_is_exact_and_reproducible():
    authored = runpy.run_path(str(FIXTURE.with_name("author_challenge.py")))["ADS"]
    fixture = load_fixture()
    assert sha(FIXTURE.read_bytes()) == FIXTURE_SHA
    assert len(authored) == len(fixture["ads"]) == 6
    for (name, language, sections), ad in zip(authored, fixture["ads"], strict=True):
        assert (name, language) == (ad["id"], ad["language"])
        markup = "".join(
            "<h3>"
            + html.escape(heading)
            + "</h3><ul>"
            + "".join("<li>" + html.escape(row[0]) + "</li>" for row in rows)
            + "</ul>"
            for heading, rows in sections
        )
        assert markup == ad["markup"]
        assert _strip_html(markup) == ad["description"]
        assert ad["description"] == " ".join(
            s for heading, rows in sections for s in [heading, *[r[0] for r in rows]]
        )
        for row, anchor in zip(
            (row for _, rows in sections for row in rows), ad["anchors"], strict=True
        ):
            quote, kind, strength, modality, rationale, options = row
            assert (quote, kind, strength, modality, rationale) == (
                anchor["original_quote"],
                anchor["kind"],
                anchor["strength"],
                anchor["modality_source_first"],
                anchor["rationale"],
            )
            assert [o["quote"] for o in anchor.get("option_spans", [])] == (options or [])
        verify_review(ad)


def test_replay_deterministic_and_denominator_fixed(result):
    assert canonical(result) == canonical(replay())
    assert result["denominator"] == {"ads": 6, "assertions": 38, "explicit_or": 4}
    assert result["baseline"]["role_states"] == {
        "exact_role": 34,
        "different_role": 3,
        "compatible_broad_qualification": 1,
    }
    assert result["development"]["role_states"] == result["baseline"]["role_states"]
    assert result["development"]["coverage"] == {"full": 38}
    assert not result["candidate_interpretation_changed"]
    assert not result["accepted_eligibility"]
    assert result["model_requests"] == result["actual_experiment_cells"] == 0


def rows(result):
    return {r["anchor_id"]: r for c in result["cases"] for r in c["after"]["rows"]}


def test_required_strength_separate_from_correct_category(result):
    r = rows(result)["fa-security-02"]
    assert r["role_state"] == "exact_role"
    assert r["strength_state"] == "required_strength_incomplete"
    assert {i["strength"] for i in r["candidate_items"]} == {"required", "unresolved"}


def test_conditions_and_behavior_not_flattened_into_technical_requirements(result):
    r = rows(result)
    assert r["en-platform-04"]["strength_state"] == "behavior_heading_strength_review"
    assert r["en-ambiguous-03"]["role_state"] == "compatible_broad_qualification"
    for id_ in ("fa-platform-07", "fa-security-06"):
        assert r[id_]["role_state"] == "different_role"
        assert r[id_]["candidate_items"][0]["category"] == "work_duty"
    assert r["en-platform-03"]["strength_state"] == "negative_preserved"
    assert r["fa-platform-03"]["strength_state"] == "negative_preserved"


def test_shared_items_visible_and_duty_hints_do_not_assert_prior_experience(result):
    r = rows(result)
    assert result["development"]["shared_item_review_anchors"] == 5
    assert result["development"]["cross_role_boundary_anchors"] == 3
    assert r["fa-security-06"]["cross_role_boundary"]
    assert r["fa-security-06"]["shared_item_other_review_anchors"] == [
        "fa-security-04",
        "fa-security-05",
    ]
    assert r["fa-security-06"]["work_hints"]
    assert all(
        h["association"] == "shared_or_broader_source_item_not_clause_specific"
        for h in r["fa-security-06"]["work_hints"]
    )
    for row in r.values():
        assert all(h["employer_prior_experience_required"] is None for h in row["work_hints"])
    assert {h["capability"] for h in r["en-platform-05"]["work_hints"]} == {"Python", "Docker"}


def test_alternative_scope_graph_and_ambiguity_separate(result):
    assert result["baseline"]["alternative_status"]["source_scope_present_unreviewed"] == 4
    assert result["development"]["alternative_states"] == {
        "exact_flat_or_graph_candidate_unreviewed": 1,
        "scope_present_graph_unresolved": 3,
        "illustrative_not_eligibility": 4,
        "ambiguous_visible": 2,
    }
    for row in rows(result).values():
        if row["alternative"]:
            assert not row["alternative"]["eligibility_established"]


def test_fault_probes_actual_before_after(result):
    faults = {r["fault"]: r for r in result["injected_faults"]}
    assert len(faults) == 6
    assert faults["overlapping_conflicting_item"]["baseline_role_state"] == "exact_role"
    assert sum(r.get("development_integrity") == "rejected" for r in faults.values()) == 4
    assert sum(r.get("development_alternative") == "partial_scope" for r in faults.values()) == 2
    assert fault_probes(load_fixture()) == result["injected_faults"]


@pytest.mark.parametrize("index", range(6))
def test_exact_source_identity_and_no_candidate_relabel(index):
    ad = load_fixture()["ads"][index]
    source, candidate = parse_case(ad, index + 1)
    before = repr(candidate)
    baseline_report(ad, candidate)
    improved_report(ad, source, candidate)
    assert repr(candidate) == before
    verify_b2_candidate(candidate, source)


@pytest.mark.parametrize(
    "field,value",
    [
        ("original_description_start", True),
        ("original_description_end", 0),
        ("utf8_start", -1),
        ("quote_sha256", "0" * 64),
        ("original_quote", "invented"),
    ],
)
def test_review_anchor_tamper(field, value):
    ad = load_fixture()["ads"][3]
    ad["anchors"][0][field] = value
    with pytest.raises(ValueError, match="review anchor identity"):
        verify_review(ad)


def test_option_tamper_and_missing_option_rejected():
    ad = load_fixture()["ads"][4]
    broken = deepcopy(ad)
    broken["anchors"][0]["option_spans"][1]["quote"] = "invented"
    with pytest.raises(ValueError, match="review option identity"):
        verify_review(broken)
    broken = deepcopy(ad)
    broken["anchors"][0]["option_spans"].pop()
    with pytest.raises(ValueError, match="review alternative incomplete"):
        verify_review(broken)


def test_partial_original_word_not_counted_as_complete():
    ad = load_fixture()["ads"][0]
    source, candidate = parse_case(ad, 1)
    item = candidate.items[0]
    shortened = replace(
        item,
        anchor=bind_original_source_span(
            source, char_start=item.anchor.char_start + 1, char_end=item.anchor.char_end
        ),
    )
    mutant = replace(candidate, items=(shortened, *candidate.items[1:]))
    r = improved_report(ad, source, mutant)["rows"][0]
    assert r["coverage"] == "incomplete"
    assert r["role_state"] == "source_not_fully_covered"
    assert r["strength_state"] == "coverage_unresolved"


def test_source_version_mismatch_is_not_repaired():
    ads = load_fixture()["ads"]
    source, candidate = parse_case(ads[0], 1)
    foreign, _ = make_source(ads[1], 2)
    with pytest.raises(ValueError, match="review/candidate source mismatch"):
        improved_report(ads[0], foreign, candidate)
    with pytest.raises(ValueError, match="identity"):
        improved_report(ads[1], foreign, candidate)


def test_false_required_and_lost_negation_visible():
    ad = load_fixture()["ads"][0]
    source, candidate = parse_case(ad, 1)
    item = next(i for i in candidate.items if i.anchor.exact_text == "A degree is not required")
    changed = replace(item, employer_strength="required", qualifier="positive_explicit")
    mutant = replace(candidate, items=tuple(changed if i == item else i for i in candidate.items))
    assert (
        improved_report(ad, source, mutant)["rows"][2]["strength_state"] == "unsupported_required"
    )
    changed = replace(item, qualifier="unresolved")
    mutant = replace(candidate, items=tuple(changed if i == item else i for i in candidate.items))
    assert (
        improved_report(ad, source, mutant)["rows"][2]["strength_state"] == "negative_not_preserved"
    )


def test_graph_with_and_instead_of_or_not_counted(monkeypatch):
    from jobhunter.source_eligibility_candidate_b2 import build_candidate_eligibility_logic

    ad = load_fixture()["ads"][4]
    source, candidate = parse_case(ad, 5)
    logic = build_candidate_eligibility_logic(source, candidate)
    graph = logic.graphs[0]
    changed = replace(
        graph,
        nodes=tuple(
            dict(n, operator="all_of") if n["id"] == graph.root_id else n for n in graph.nodes
        ),
    )
    monkeypatch.setattr(
        "p16_interpretation_quality.build_candidate_eligibility_logic",
        lambda *_: replace(logic, graphs=(changed,)),
    )
    r = improved_report(ad, source, candidate)["rows"][0]["alternative"]
    assert r["state"] == "scope_present_graph_unresolved"
    assert not r["eligibility_established"]


def test_no_external_payload_paths():
    # Test-only entrypoint and fixtures are in the development tree.
    assert FIXTURE.is_relative_to(Path(__file__).resolve().parent)
