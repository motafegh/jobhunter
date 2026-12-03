"""Development-only section transition experiment, no deployed routes.

Reuse v1 and its DOM-first comparator. Do not expand phrase dictionaries.
Only exact single-group, section-derived arrangement labels are eligible.
"""

from __future__ import annotations

import re

from p16_segmentation_candidate_v1 import evaluate, graph_signature, interval, rebuild, sections

from jobhunter.source_eligibility_candidate_b2 import build_candidate_eligibility_logic
from jobhunter.source_item_candidate_b2_v4_dom import exact_dom_groups
from jobhunter.source_item_candidate_b2_v6_dom import interpret_original_source_candidate_v6
from jobhunter.source_item_candidate_b2_v7_dom import _EXECUTABLE_SKILL

# Reuse the broad qualification cue already present in v7's duty-transition
# guard, not a new list of case-specific phrases.
_QUALIFICATION_CUE = re.compile(
    r"\b(?:proficiency|knowledge|familiarity|experience|degree|skill)\b", re.I
)


def evaluate_v2(source, raw):
    prior, trace = evaluate(source, raw)
    if trace["status"] == "held":
        return prior, {"status": "held_v1", "changes": []}
    dom, _ = evaluate(source, raw, mode="dom_first")
    v6 = interpret_original_source_candidate_v6(source, raw_job_page=raw)
    groups = sections(exact_dom_groups(source, raw_job_page=raw))
    dom_by_span = {interval(i): i for i in dom.items}
    v6_by_span = {interval(i): i for i in v6.items}
    scope_by_span = {
        (g.char_start, g.char_end): (g, r, h) for g, r, h, marked in groups if not marked
    }
    changed = []
    items = []
    referenced = {ref for a in prior.alternatives for ref in a.source_anchor_ids}
    referenced.update(s.source_anchor_id for s in prior.signals if s.source_anchor_id is not None)
    for i in prior.items:
        sp = interval(i)
        other = dom_by_span.get(sp)
        earlier = v6_by_span.get(sp)
        group, role, heading = scope_by_span.get(sp, (None, None, None))
        selected = None
        reason = None
        if (
            i.category == "work_arrangement"
            and i.evidence_basis == "original_section_context"
            and i.anchor.anchor_id not in referenced
            and group is not None
            and group.in_list
            and other is not None
            and other.anchor == i.anchor
        ):
            # A recognized explicit required heading plus incumbent lexical
            # qualification cue, and fresh DOM classification agree. Do not
            # transfer a required label from an ambiguous/conditions heading.
            if (
                role == "required_qualification"
                and other.category == "candidate_qualification"
                and (
                    _EXECUTABLE_SKILL.match(i.anchor.exact_text)
                    or _QUALIFICATION_CUE.search(i.anchor.exact_text)
                )
                and other.qualifier in {"positive_explicit", "negative_explicit"}
            ):
                selected, reason = other, "explicit_qualification_transition"
            # Restore prior exact context only when fresh DOM and v6 agree;
            # v7 ignored a heading and changed the label using stale scope.
            elif (
                role == "context"
                and other.category == "context"
                and earlier is not None
                and earlier.anchor == i.anchor
                and earlier.category == "context"
                and earlier.heading == heading
                and i.heading != heading
            ):
                selected, reason = other, "restore_agreed_context_boundary"
            # An unknown structural heading supplies no positive new meaning.
            elif (
                role is None
                and heading is not None
                and i.heading != heading
                and other.category == "unresolved"
            ):
                selected, reason = other, "withhold_stale_section_label"
        if selected is not None:
            changed.append(
                {
                    "anchor_id": i.anchor.anchor_id,
                    "reason": reason,
                    "before": i.category,
                    "after": selected.category,
                    "strength_before": i.employer_strength,
                    "strength_after": selected.employer_strength,
                }
            )
        items.append(selected if selected is not None else i)
    if not changed:
        return prior, {"status": "unchanged", "changes": []}
    result = rebuild(prior, source, items, {})
    if graph_signature(build_candidate_eligibility_logic(source, result)) != graph_signature(
        build_candidate_eligibility_logic(source, prior)
    ):
        return prior, {"status": "held_graph_change", "changes": []}
    return result, {"status": "repaired", "changes": changed}
