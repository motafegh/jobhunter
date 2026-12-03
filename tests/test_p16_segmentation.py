"""Offline segmentation evidence; no deployed routes or candidate records."""

from __future__ import annotations

import html
import runpy

import pytest
from p16_interpretation_quality import canonical, load_fixture, make_source, sha
from p16_segmentation_candidate_v1 import evaluate, explicit_repair, heading_role
from p16_segmentation_replay import (
    HOLDOUT,
    HOLDOUT_SHA,
    controls,
    fabricate,
    holdout,
    replay,
    run_engine,
    score,
)

from jobhunter.source_item_candidate_b2_v4_dom import exact_dom_groups
from jobhunter.source_span_identity import verify_original_source_anchor


@pytest.fixture(scope="module")
def record():
    return replay()


def test_holdout_author_and_seal():
    assert sha(HOLDOUT.read_bytes()) == HOLDOUT_SHA
    authored = runpy.run_path(str(HOLDOUT.with_name("author_holdout.py")))["ADS"]
    for (name, language, sections), ad in zip(authored, holdout(), strict=True):
        assert (name, language) == (ad["id"], ad["language"])
        assert ad["markup"] == "".join(
            "<h3>"
            + html.escape(h)
            + "</h3><ul>"
            + "".join("<li>" + html.escape(row[0]) + "</li>" for row in rows)
            + "</ul>"
            for h, rows in sections
        )
        for row, anchor in zip(
            (row for _, rows in sections for row in rows), ad["anchors"], strict=True
        ):
            assert row == tuple(
                anchor[k]
                for k in (
                    "original_quote",
                    "kind",
                    "strength",
                    "modality_source_first",
                    "rationale",
                )
            )
    assert len(holdout()) == 4


def test_reproducible(record):
    assert canonical(record) == canonical(replay())
    assert record["actual_experiment_cells"] == record["model_requests"] == 0
    assert not record["eligibility_established"]


def test_causal_trace(record):
    traces = {a["id"]: a for a in record["diagnosis"]["exposed"]}
    first = next(h for h in traces["fa-platform"]["headings"] if h["text"] == "شرایط کاری")
    assert first["v4"] is first["v5_extra"] is first["v7"] is None
    second = next(h for h in traces["fa-security"]["headings"] if h["text"] == "شرایط و ساعت کاری")
    assert second["v4"] is None and second["v5_extra"] == second["v7"] == "work_arrangement"
    assert traces["fa-security"]["v4_items_equal_v3"]
    assert traces["fa-security"]["v3_graphs"] == ["candidate_certificate_or_knowledge"]
    assert record["diagnosis"]["recognized_heading_retention"] == [
        {"source": "حضور در شیفت شب الزامی است", "before": "work_duty", "after": "work_duty"}
    ]


def test_exposed_comparison_and_stronger_baselines(record):
    r = record["exposed"]["summary"]
    assert r["v7"]["roles"]["exact_role"] == r["heading_only"]["roles"]["exact_role"] == 34
    assert r["dom_first"]["roles"]["exact_role"] == 34
    assert r["candidate"]["roles"] == {
        "exact_role": 36,
        "different_role": 1,
        "compatible_broad_qualification": 1,
    }
    assert r["v7"]["strengths"]["required_strength_incomplete"] == 1
    assert "required_strength_incomplete" not in r["candidate"]["strengths"]
    assert r["v7"]["cross_role"] == 3 and r["candidate"]["cross_role"] == 0
    assert r["candidate"]["duties_exact"] == r["candidate"]["duty_denominator"] == 10
    assert r["candidate"]["graphs"] == r["v7"]["graphs"] == 1
    assert r["dom_first"]["graphs"] == 0
    for case in record["exposed"]["cases"]:
        assert (
            case["engines"]["candidate"]["graph_signature"]
            == case["engines"]["v7"]["graph_signature"]
        )


@pytest.mark.parametrize("ad", list(controls()), ids=lambda ad: ad["id"])
def test_factorized_controls(ad):
    source, raw = make_source(ad, 1)
    candidate, trace = evaluate(source, raw)
    assert trace["status"] in {"repaired", "unchanged"}
    scored = score(ad, source, candidate)
    assert all(
        r["coverage"] == "full" and r["role"] in {"exact_role", "unknown_preserved"}
        for r in scored["rows"]
    )
    assert all(
        r["strength"] in {"matched", "negative_preserved", "unknown_preserved"}
        for r in scored["rows"]
    )
    assert all(
        h.employer_prior_experience_required is None for h in candidate.work_capability_links
    )
    for i in candidate.items:
        verify_original_source_anchor(i.anchor, source)
        assert (
            i.anchor.exact_text.encode()
            == source.fields["description"].encode()[i.anchor.utf8_start : i.anchor.utf8_end]
        )


@pytest.mark.parametrize("variant", ["native", "yeh", "kaf", "both"])
def test_arabic_letters_and_negative_minimum(variant):
    tr = str.maketrans(
        {
            "native": {},
            "yeh": {"ی": "ي"},
            "kaf": {"ک": "ك"},
            "both": {"ی": "ي", "ک": "ك"},
        }[variant]
    )
    ad = fabricate(
        "negative-" + variant,
        "fa",
        [
            (
                "مهارت‌های ضروری".translate(tr),
                [
                    ("تسلط بر Python".translate(tr), "qualification", "required"),
                    (
                        "داشتن مدرک دانشگاهی الزامی نیست".translate(tr),
                        "qualification",
                        "nonrequired",
                    ),
                    (
                        "حداقل دو سال سابقه الزامی نیست".translate(tr),
                        "qualification",
                        "nonrequired",
                    ),
                ],
            ),
        ],
    )
    source, raw = make_source(ad, 1)
    c, _ = evaluate(source, raw)
    result = score(ad, source, c)
    assert [r["strength"] for r in result["rows"]] == [
        "matched",
        "negative_preserved",
        "negative_preserved",
    ]
    assert all(r["role"] == "exact_role" for r in result["rows"])


def test_no_new_minimum_from_duty_or_mixed_negation():
    ad = fabricate(
        "no-promotion",
        "fa",
        [
            ("وظایف اصلی", [("بررسی API", "duty", "na")]),
            (
                "شرایط احراز:",
                [
                    ("حداقل دو سال سابقه در امنیت لازم نیست", "qualification", "nonrequired"),
                    ("حداقل دو سال سابقه در امنیت یا شبکه", "qualification", "unresolved"),
                ],
            ),
        ],
    )
    s, raw = make_source(ad, 1)
    groups = exact_dom_groups(s, raw_job_page=raw)
    for g in groups:
        if g.in_list:
            role = "work_duty" if g.exact_text == "بررسی API" else "candidate_qualification"
            assert explicit_repair(g, role) is None
    c, _ = evaluate(s, raw)
    old, _ = run_engine("v7", s, raw)
    # No new requirements created from unknown compound or negation forms.
    assert [
        (i.anchor, i.employer_strength) for i in c.items if i.anchor.exact_text.startswith("حداقل")
    ] == [
        (i.anchor, i.employer_strength)
        for i in old.items
        if i.anchor.exact_text.startswith("حداقل")
    ]


def test_unknown_html_heading_terminates_scope():
    ad = next(a for a in controls() if a["id"] == "control-unknown-heading")
    source, raw = make_source(ad, 1)
    groups = exact_dom_groups(source, raw_job_page=raw)
    unknown = next(g for g in groups if g.exact_text == "سایر توضیحات")
    assert heading_role(unknown, next_in_list=True) is None
    c, _ = evaluate(source, raw)
    assert score(ad, source, c)["rows"][-1]["role"] == "unknown_preserved"


def test_holdout_retains_actual_residuals(record):
    h = record["holdout"]
    r = h["summary"]
    assert r["v7"]["roles"]["exact_role"] == 13
    assert r["candidate"]["roles"] == {
        "exact_role": 16,
        "unknown_overinterpreted": 1,
        "different_role": 2,
        "unknown_preserved": 1,
    }
    assert r["candidate"]["duties_exact"] == r["candidate"]["duty_denominator"] == 6
    assert r["candidate"]["coverage"] == {"full": 20}
    assert r["dom_first"]["roles"]["unknown_preserved"] == 2
    assert r["dom_first"]["strengths"]["negative_preserved"] == 2
    assert r["candidate"]["strengths"]["negative_preserved"] == 1
    assert {d["anchor"] for d in h["differences"]} == {"fa-systems-03", "fa-data-04", "en-ops-03"}


def test_no_new_eligibility_or_experience(record):
    for group in ("exposed", "holdout", "controls"):
        for case in record[group]["cases"]:
            before, after = (case["engines"][name] for name in ("v7", "candidate"))
            assert before["graph_signature"] == after["graph_signature"]
            assert len(before["alternative_groups"]) == len(after["alternative_groups"])
            assert all(h["employer_prior_experience_required"] is None for h in after["work_hints"])
            assert after["offsets_verified"]
    assert len(load_fixture()["ads"]) == 6


def test_unqualified_relation_rebind_holds_entire_repair(monkeypatch):
    from dataclasses import replace

    from jobhunter.source_item_candidate_b2 import AlternativePathCandidate

    ad = next(a for a in load_fixture()["ads"] if a["id"] == "fa-security")
    source, raw = make_source(ad, 1)
    prior, _ = run_engine("v7", source, raw)
    merged = next(i for i in prior.items if "حضور در شیفت" in i.anchor.exact_text)
    mutant = replace(
        prior,
        alternatives=(
            *prior.alternatives,
            AlternativePathCandidate(
                (merged.anchor.anchor_id,),
                "synthetic_unknown_scope",
                "any_of_unresolved_option_boundaries",
            ),
        ),
    )
    monkeypatch.setattr(
        "p16_segmentation_candidate_v1.interpret_original_source_candidate_v7",
        lambda *args, **kwargs: mutant,
    )
    result, trace = evaluate(source, raw)
    assert result == mutant
    assert trace["status"] == "held"
    assert trace["reason"] == "unqualified alternative remap"
    assert trace["changed_groups"] == []
