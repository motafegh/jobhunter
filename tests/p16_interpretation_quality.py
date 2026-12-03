"""Development-only diagnostic of fabricated original-language source assertions.

The reviewed fixture is the comparison oracle, never an input to B2 or a
candidate repair. No model, database, network, production or frozen E3 route.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

from jobhunter.source_eligibility_candidate_b2 import build_candidate_eligibility_logic
from jobhunter.source_gate_evaluation_v2 import assess_source_anchor
from jobhunter.source_item_candidate_b2 import (
    AlternativePathCandidate,
    WorkCapabilityCandidate,
    verify_b2_candidate,
)
from jobhunter.source_item_candidate_b2_v7_dom import interpret_original_source_candidate_v7
from jobhunter.source_span_identity import bind_original_source_span, verify_original_source_anchor
from jobhunter.translation_store import TranslationSourceVersion

FIXTURE = Path(__file__).resolve().parent / "fixtures/p16_interpretation/challenge.json"
FIXTURE_SHA = "eed2e15ebd6e126a050298f5bca35c5e01fefc69fd3e11732fdb958cf4216d38"
ROLES = {
    "qualification": "candidate_qualification",
    "duty": "work_duty",
    "behavior": "behavioral_expectation",
    "arrangement": "work_arrangement",
}
ILLUSTRATIVE = {"bonus_examples_or", "required_section_similar_options"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def load_fixture():
    raw = FIXTURE.read_bytes()
    if sha(raw) != FIXTURE_SHA:
        raise ValueError("development fixture changed")
    result = json.loads(raw)
    if len(result["ads"]) != 6 or sum(len(a["anchors"]) for a in result["ads"]) != 38:
        raise ValueError("development denominator changed")
    return result


def make_source(ad, ordinal):
    source = TranslationSourceVersion(
        source_job_id=ad["id"],
        job_detail_version_id=ordinal,
        semantic_sha256=ad["description_sha256"],
        source_language=ad["language"],
        fields={"description": ad["description"]},
    )
    raw = (
        '<html><head><script type="application/ld+json">'
        + json.dumps({"@type": "JobPosting", "description": ad["markup"]}, ensure_ascii=False)
        + "</script></head></html>"
    ).encode()
    return source, raw


def verify_review(ad):
    text = ad["description"]
    if sha(text.encode()) != ad["description_sha256"]:
        raise ValueError("review source hash mismatch")
    ids = set()
    previous = 0
    for a in ad["anchors"]:
        lo, hi = a["original_description_start"], a["original_description_end"]
        q = a["original_quote"]
        if (
            type(lo) is not int
            or type(hi) is not int
            or not previous <= lo < hi <= len(text)
            or text[lo:hi] != q
            or sha(q.encode()) != a["quote_sha256"]
            or a["utf8_start"] != len(text[:lo].encode())
            or a["utf8_end"] != len(text[:hi].encode())
            or text.encode()[a["utf8_start"] : a["utf8_end"]] != q.encode()
            or a["anchor_id"] in ids
            or a["kind"] not in ROLES
            or not a["rationale"]
        ):
            raise ValueError("review anchor identity mismatch")
        ids.add(a["anchor_id"])
        previous = hi
        options = a.get("option_spans", [])
        if bool(options) != (
            a["modality_source_first"] in {"explicit_required_either_or", "explicit_eligibility_or"}
        ):
            raise ValueError("review alternative scope mismatch")
        last = lo
        for opt in options:
            opt_start, opt_end = opt["start"], opt["end"]
            if (
                type(opt_start) is not int
                or type(opt_end) is not int
                or not last <= opt_start < opt_end <= hi
                or text[opt_start:opt_end] != opt["quote"]
                or sha(opt["quote"].encode()) != opt["sha256"]
            ):
                raise ValueError("review option identity mismatch")
            last = opt_end
        if options and len(options) < 2:
            raise ValueError("review alternative incomplete")


def parse_case(ad, ordinal):
    verify_review(ad)
    source, raw = make_source(ad, ordinal)
    candidate = interpret_original_source_candidate_v7(
        source, raw_job_page=raw, expected_html_sha256=sha(raw)
    )
    verify_b2_candidate(candidate, source)
    return source, candidate


def inventory_check(candidate, source):
    """Extra integrity fence for this disjoint B2 development inventory only."""
    verify_b2_candidate(candidate, source)
    items = sorted(candidate.items, key=lambda x: (x.anchor.char_start, x.anchor.char_end))
    if any(a.anchor.char_end > b.anchor.char_start for a, b in zip(items, items[1:], strict=False)):
        raise ValueError("overlapping source inventory")
    by_id = {i.anchor.anchor_id: i for i in items}
    for group in candidate.alternatives:
        refs = group.source_anchor_ids
        if not refs or len(refs) != len(set(refs)):
            raise ValueError("empty or duplicate alternative scope")
    for hint in candidate.work_capability_links:
        if by_id[hint.source_anchor_id].category != "work_duty":
            raise ValueError("work hint lacks duty anchor")
    return by_id


def span(a):
    return a["original_description_start"], a["original_description_end"]


def overlap(i, lo, hi):
    return i.anchor.char_start < hi and lo < i.anchor.char_end


def covers(text, items, lo, hi):
    """Every non-whitespace character must be covered; no mere intersection."""
    cursor = lo
    for i in sorted(items, key=lambda x: x.anchor.char_start):
        left, right = max(lo, i.anchor.char_start), min(hi, i.anchor.char_end)
        if right <= left:
            continue
        if left > cursor and text[cursor:left].strip():
            return False
        cursor = max(cursor, right)
    return cursor >= hi or not text[cursor:hi].strip()


def alternative_report(a, candidate, source, graphs, by_id):
    lo, hi = span(a)
    text = source.fields["description"]
    groups = [
        [by_id[ref] for ref in g.source_anchor_ids]
        for g in candidate.alternatives
        if any(overlap(by_id[ref], lo, hi) for ref in g.source_anchor_ids)
    ]
    linked = [
        g
        for g in graphs.graphs
        if any(ref in by_id and overlap(by_id[ref], lo, hi) for ref in g.basis_anchor_ids)
    ]
    modality = a["modality_source_first"]
    if "option_spans" not in a:
        if modality in ILLUSTRATIVE or modality == "ambiguous_or":
            return {
                "state": "unexpected_graph_review"
                if linked
                else (
                    "illustrative_not_eligibility"
                    if modality in ILLUSTRATIVE
                    else "ambiguous_visible"
                ),
                "scope_groups": len(groups),
                "linked_graphs": len(linked),
                "eligibility_established": False,
            }
        return None

    options = a["option_spans"]
    # One group must preserve all option spans, not a union of unrelated groups.
    full_groups = [
        group
        for group in groups
        if covers(text, group, lo, hi)
        and all(covers(text, group, o["start"], o["end"]) for o in options)
    ]
    exact_graph = False
    expected = {(o["start"], o["end"]) for o in options}
    for graph in linked:
        for leaf in graph.leaves:
            verify_original_source_anchor(leaf.anchor, source)
        nodes = {n["id"]: n for n in graph.nodes}
        if len(nodes) != len(graph.nodes):
            continue
        root = nodes.get(graph.root_id, {})
        children = root.get("children", [])
        if root.get("operator") != "any_of" or len(children) != len(expected):
            continue
        leaves = {leaf.anchor.anchor_id: leaf for leaf in graph.leaves}
        refs = [nodes.get(child, {}) for child in children]
        if (
            len(set(children)) != len(children)
            or set(nodes) != {graph.root_id, *children}
            or len(leaves) != len(graph.leaves)
            or len(leaves) != len(expected)
            or any(n.get("operator") != "item" or n.get("anchor_id") not in leaves for n in refs)
            or {n["anchor_id"] for n in refs} != set(leaves)
        ):
            continue
        observed = {
            (leaves[n["anchor_id"]].anchor.char_start, leaves[n["anchor_id"]].anchor.char_end)
            for n in refs
        }
        basis = [by_id[ref] for ref in graph.basis_anchor_ids if ref in by_id]
        if (
            observed == expected
            and len(basis) == len(graph.basis_anchor_ids)
            and covers(text, basis, lo, hi)
            and full_groups
        ):
            exact_graph = True
    state = (
        "exact_flat_or_graph_candidate_unreviewed"
        if exact_graph
        else "scope_present_graph_unresolved"
        if full_groups
        else "partial_scope"
        if groups
        else "missing_scope"
    )
    return {
        "state": state,
        "scope_groups": len(groups),
        "full_scope_groups": len(full_groups),
        "linked_graphs": len(linked),
        "expected_option_count": len(expected),
        "eligibility_established": False,
    }


def strength_report(a, items, covered):
    if not covered:
        return "coverage_unresolved"
    expected = a["strength"]
    strengths = {i.employer_strength for i in items}
    if expected == "contextual_behavior":
        return "behavior_heading_strength_review"
    if expected == "stated":
        return (
            "stated_or_broad"
            if strengths <= {"stated_expectation", "unresolved"}
            else "behavior_strength_review"
        )
    if expected == "nonrequired":
        if "required" in strengths:
            return "unsupported_required"
        return (
            "negative_preserved"
            if all(i.qualifier == "negative_explicit" for i in items)
            else "negative_not_preserved"
        )
    want = {
        "na": "not_applicable",
        "required": "required",
        "preferred": "preferred",
        "unresolved": "unresolved",
    }[expected]
    if strengths == {want}:
        return "matched"
    if want == "required":
        return "required_strength_incomplete"
    if "required" in strengths:
        return "unsupported_required"
    return "strength_mismatch"


def improved_report(ad, source, candidate):
    verify_review(ad)
    if source.source_job_id != ad["id"] or source.fields["description"] != ad["description"]:
        raise ValueError("review/candidate source mismatch")
    by_id = inventory_check(candidate, source)
    text = ad["description"]
    graphs = build_candidate_eligibility_logic(source, candidate)
    rows = []
    for a in ad["anchors"]:
        lo, hi = span(a)
        items = [i for i in candidate.items if overlap(i, lo, hi)]
        covered = covers(text, items, lo, hi)
        roles = {i.category for i in items}
        role_state = (
            "source_not_fully_covered"
            if not covered
            else "exact_role"
            if roles == {ROLES[a["kind"]]}
            else "compatible_broad_qualification"
            if a["kind"] == "behavior"
            and roles == {"candidate_qualification"}
            and all(i.employer_strength != "required" for i in items)
            else "different_role"
        )
        other_anchors = [
            other["anchor_id"]
            for other in ad["anchors"]
            if other["anchor_id"] != a["anchor_id"] and any(overlap(i, *span(other)) for i in items)
        ]
        rows.append(
            {
                "anchor_id": a["anchor_id"],
                "coverage": "full" if covered else "incomplete",
                "role_state": role_state,
                "strength_state": strength_report(a, items, covered),
                "candidate_items": [
                    {
                        "anchor_id": i.anchor.anchor_id,
                        "category": i.category,
                        "strength": i.employer_strength,
                        "qualifier": i.qualifier,
                        "start": i.anchor.char_start,
                        "end": i.anchor.char_end,
                    }
                    for i in items
                ],
                "shared_item_other_review_anchors": other_anchors,
                "cross_role_boundary": any(
                    other["anchor_id"] in other_anchors and other["kind"] != a["kind"]
                    for other in ad["anchors"]
                ),
                "alternative": alternative_report(a, candidate, source, graphs, by_id),
                "work_hints": [
                    {
                        "capability": h.capability,
                        "source_anchor_id": h.source_anchor_id,
                        "source_item_text": by_id[h.source_anchor_id].anchor.exact_text,
                        "association": (
                            "shared_or_broader_source_item_not_clause_specific"
                            if by_id[h.source_anchor_id].anchor.char_start < lo
                            or by_id[h.source_anchor_id].anchor.char_end > hi
                            else "source_item_only"
                        ),
                        "employer_prior_experience_required": h.employer_prior_experience_required,
                    }
                    for h in candidate.work_capability_links
                    if h.source_anchor_id in {i.anchor.anchor_id for i in items}
                ],
                "semantic_authority": "development_diagnostic_not_accepted_fact",
            }
        )
    # Keep unmatched parser items visible rather than silently dropping headings or surplus text.
    unmatched = [
        {"anchor_id": i.anchor.anchor_id, "text": i.anchor.exact_text, "category": i.category}
        for i in candidate.items
        if not any(overlap(i, *span(a)) for a in ad["anchors"])
    ]
    return {"rows": rows, "unmatched_items": unmatched, "eligibility_established": False}


def baseline_report(ad, candidate):
    text = ad["description"]
    rows = []
    for a in ad["anchors"]:
        r = assess_source_anchor(a, candidate, text)
        alt = None
        if "option_spans" in a or a["modality_source_first"] in ILLUSTRATIVE | {"ambiguous_or"}:
            alt = assess_source_anchor(dict(a, kind="alternative"), candidate, text)[
                "alternative_status"
            ]
        rows.append({**r, "alternative_status": alt})
    return rows


def fault_probes(fixture):
    """Prove concrete old/new validation differences with explicitly injected faults."""
    ad = fixture["ads"][0]
    source, candidate = parse_case(ad, 1)
    duty = next(i for i in candidate.items if i.category == "work_duty")
    qual = next(i for i in candidate.items if i.category == "candidate_qualification")
    nested = replace(
        qual,
        anchor=bind_original_source_span(
            source,
            char_start=duty.anchor.char_start + 1,
            char_end=duty.anchor.char_end - 1,
        ),
    )
    faults = [
        (
            "overlapping_conflicting_item",
            replace(candidate, items=(*candidate.items, nested)),
            "overlapping source inventory",
        ),
        (
            "empty_alternative",
            replace(
                candidate, alternatives=(AlternativePathCandidate((), "synthetic_fault", "any_of"),)
            ),
            "empty or duplicate alternative scope",
        ),
        (
            "duplicate_alternative_ref",
            replace(
                candidate,
                alternatives=(
                    AlternativePathCandidate(
                        (qual.anchor.anchor_id, qual.anchor.anchor_id), "synthetic_fault", "any_of"
                    ),
                ),
            ),
            "empty or duplicate alternative scope",
        ),
        (
            "work_hint_on_qualification",
            replace(
                candidate,
                work_capability_links=(
                    *candidate.work_capability_links,
                    WorkCapabilityCandidate(qual.anchor.anchor_id, "Python"),
                ),
            ),
            "work hint lacks duty anchor",
        ),
    ]
    rows = []
    for name, mutant, reason in faults:
        verify_b2_candidate(mutant, source)
        # Existing fence actually accepts the fabricated fault.
        try:
            improved_report(ad, source, mutant)
        except ValueError as exc:
            if str(exc) != reason:
                raise
        else:
            raise AssertionError("fault accepted")
        rows.append(
            {
                "fault": name,
                "baseline_integrity": "accepted",
                "development_integrity": "rejected",
                "reason": reason,
            }
        )
        if name == "overlapping_conflicting_item":
            anchor = next(a for a in ad["anchors"] if a["kind"] == "duty")
            old = assess_source_anchor(anchor, mutant, ad["description"])
            rows[-1]["baseline_role_state"] = old["role_state"]

    ad = fixture["ads"][1]
    source, candidate = parse_case(ad, 2)
    a = ad["anchors"][0]
    target = next(i for i in candidate.items if i.anchor.exact_text == a["original_quote"])
    cut = a["option_spans"][0]["end"]
    left = replace(
        target,
        anchor=bind_original_source_span(source, char_start=target.anchor.char_start, char_end=cut),
    )
    right = replace(
        target,
        anchor=bind_original_source_span(source, char_start=cut, char_end=target.anchor.char_end),
    )
    others = tuple(i for i in candidate.items if i != target)
    unrelated = tuple(
        g for g in candidate.alternatives if target.anchor.anchor_id not in g.source_anchor_ids
    )
    for name, groups in [
        ("partial_option_scope", ((left.anchor.anchor_id,),)),
        ("separate_groups_not_complete_or", ((left.anchor.anchor_id,), (right.anchor.anchor_id,))),
    ]:
        mutant = replace(
            candidate,
            items=(*others, left, right),
            alternatives=(
                *unrelated,
                *(AlternativePathCandidate(g, "synthetic_fault", "any_of") for g in groups),
            ),
        )
        verify_b2_candidate(mutant, source)
        old = assess_source_anchor(dict(a, kind="alternative"), mutant, ad["description"])
        new = improved_report(ad, source, mutant)["rows"][0]["alternative"]
        assert old["alternative_status"] == "source_scope_present_unreviewed"
        assert new["state"] == "partial_scope"
        rows.append(
            {
                "fault": name,
                "baseline_alternative": old["alternative_status"],
                "development_alternative": new["state"],
                "eligibility_established": False,
            }
        )
    return rows


def replay():
    fixture = load_fixture()
    cases = []
    for ordinal, ad in enumerate(fixture["ads"], 1):
        source, candidate = parse_case(ad, ordinal)
        before = baseline_report(ad, candidate)
        after = improved_report(ad, source, candidate)
        cases.append(
            {
                "id": ad["id"],
                "language": ad["language"],
                "candidate_sha256": sha(canonical(asdict(candidate))),
                "candidate_count": len(candidate.items),
                "before": before,
                "after": after,
            }
        )
    baseline = [r for c in cases for r in c["before"]]
    improved = [r for c in cases for r in c["after"]["rows"]]
    return {
        "scope": "fabricated_offline_development_only",
        "fixture_sha256": FIXTURE_SHA,
        "denominator": {"ads": len(cases), "assertions": len(baseline), "explicit_or": 4},
        "baseline": {
            "role_states": dict(Counter(r["role_state"] for r in baseline)),
            "coverage": dict(Counter(r["coverage"] for r in baseline)),
            "optional_or_negative_to_required": sum(
                r["optional_or_negative_to_required"] for r in baseline
            ),
            "alternative_status": dict(
                Counter(r["alternative_status"] for r in baseline if r["alternative_status"])
            ),
        },
        "development": {
            "role_states": dict(Counter(r["role_state"] for r in improved)),
            "coverage": dict(Counter(r["coverage"] for r in improved)),
            "strength_states": dict(Counter(r["strength_state"] for r in improved)),
            "alternative_states": dict(
                Counter(r["alternative"]["state"] for r in improved if r["alternative"])
            ),
            "cross_role_boundary_anchors": sum(r["cross_role_boundary"] for r in improved),
            "shared_item_review_anchors": sum(
                bool(r["shared_item_other_review_anchors"]) for r in improved
            ),
        },
        "cases": cases,
        "injected_faults": fault_probes(fixture),
        "candidate_interpretation_changed": False,
        "accepted_eligibility": False,
        "actual_experiment_cells": 0,
        "model_requests": 0,
    }


if __name__ == "__main__":
    print(json.dumps(replay(), sort_keys=True, ensure_ascii=False, indent=2))
