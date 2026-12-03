"""Development-only, versioned DOM repair; no deployed imports of this module.

Use normalized strings solely to recognize narrow source wording. All emitted
items bind the unchanged original description. No semantic oracle is consumed.
"""

from __future__ import annotations

import re
from dataclasses import replace

from jobhunter.source_eligibility_candidate_b2 import build_candidate_eligibility_logic
from jobhunter.source_item_candidate_b2 import (
    _TECH_CONCEPTS,
    SourceItemCandidate,
    WorkCapabilityCandidate,
    _concept_in,
    verify_b2_candidate,
)
from jobhunter.source_item_candidate_b2_v4_dom import _label_item, exact_dom_groups
from jobhunter.source_item_candidate_b2_v7_dom import (
    _full_heading,
    _item_for_explicit_section,
    interpret_original_source_candidate_v7,
)
from jobhunter.source_span_identity import bind_original_source_span

CONTRACT = "p16-segmentation-development-v1"

# Full heading aliases only. No normalized text is stored in evidence.
ALIASES = {
    "شرایط کاری": "work_arrangement",
    "شرایط همکاری": "work_arrangement",
    "شرایط و ساعت کاری": "work_arrangement",
    "ساعت کاری": "work_arrangement",
    "ساعات کاری": "work_arrangement",
    "شرایط احراز": "candidate_qualification",
    "مهارتهای ضروری": "required_qualification",
    "مهارت های ضروری": "required_qualification",
    "مهارتهای مورد نیاز": "candidate_qualification",
    "مهارت های مورد نیاز": "candidate_qualification",
    "مسئولیتهای اصلی": "work_duty",
    "مسئولیت های اصلی": "work_duty",
    "وظایف اصلی": "work_duty",
    "درباره موقعیت": "context",
}
_NEG = re.compile(r"(?:الزامی|ضروری|اجباری)\s+نیست|\bnot\s+(?:required|mandatory|necessary)\b")
_PREF = re.compile(r"مزیت|ترجیح|امتیاز|\b(?:preferred|optional|bonus)\b")
_MIN = re.compile(
    r"حداقل (?:[0-9۰-۹٠-٩]+|یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده) سال "
    r"(?:سابقه|تجربه)(?: (?:کاری|مرتبط))?(?: در [\w ]+)?(?: الزامی است)?"
)
_MIN_NEG = re.compile(
    r"حداقل (?:[0-9۰-۹٠-٩]+|یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده) سال "
    r"(?:سابقه|تجربه)(?: (?:کاری|مرتبط))?(?: در [\w ]+)? (?:الزامی|ضروری|اجباری) نیست"
)
_MODE = re.compile(
    r"(?:کار|همکاری) به صورت (?:هیبرید|حضوری|دورکاری|تمام وقت|پاره وقت)"
    r"(?: (?:الزامی است|الزامی نیست))?"
)
_SHIFT = re.compile(
    r"حضور در شیفت (?:شب|روز|عصر)(?: (?:الزامی است|الزامی نیست))?"
    r"|(?:night|day|evening) shifts? (?:are|is) (?:required|not required)"
)
_NEG_CREDENTIAL = re.compile(r"داشتن مدرک(?: دانشگاهی| مرتبط)? (?:الزامی|ضروری|اجباری) نیست")
_FAMILIAR = re.compile(r"(?:آشنایی با|تسلط بر) [a-z][a-z0-9+#. -]*")
_ACTION = re.compile(
    r"(?:(?:پایش|تحلیل|توسعه|مستندسازی|پشتیبانی از|رفع|بررسی|طراحی|پیاده سازی) .+"
    r"|(?:monitor|review|respond to|build|develop|design|investigate|document|maintain) .+)"
)


def fold(text):
    return " ".join(
        text.casefold().replace("ي", "ی").replace("ك", "ک").replace("\u200c", "").split()
    )


def heading_role(group, *, next_in_list):
    if group.in_list or len(group.exact_text) > 115:
        return None
    if not (group.in_html_heading or group.in_emphasis or next_in_list):
        return None
    value = fold(group.exact_text.strip(" \t\r\n:：?؟"))
    return ALIASES.get(value) or _full_heading(group, next_in_list=next_in_list)


def interval(item):
    return item.anchor.char_start, item.anchor.char_end


def intersects(a, b):
    return a[0] < b[1] and b[0] < a[1]


def group_span(group):
    return group.char_start, group.char_end


def sections(groups):
    role = heading = None
    result = []
    for idx, group in enumerate(groups):
        recognized = heading_role(
            group, next_in_list=idx + 1 < len(groups) and groups[idx + 1].in_list
        )
        if recognized is not None:
            role, heading = recognized, group.exact_text
            result.append((group, role, heading, True))
        elif group.in_html_heading and not group.in_list:
            # Unknown real headings break scope, not inherit preceding requirements.
            role, heading = None, group.exact_text
            result.append((group, role, heading, False))
        else:
            result.append((group, role, heading, False))
    return result


def make_item(source, group, heading, label):
    category, strength, basis, qualifier = label
    return SourceItemCandidate(
        anchor=bind_original_source_span(
            source, char_start=group.char_start, char_end=group.char_end
        ),
        category=category,
        employer_strength=strength,
        evidence_basis=basis,
        qualifier=qualifier,
        heading=heading,
    )


def label_tuple(item):
    return item.category, item.employer_strength, item.evidence_basis, item.qualifier


def explicit_repair(group, role):
    """Only whole, source-delimited phrases; no implication from work to experience."""
    if not group.in_list:
        return None
    text = fold(group.exact_text)
    if role in {"work_arrangement", "work_duty"} and (
        _MODE.fullmatch(text) or _SHIFT.fullmatch(text)
    ):
        return ("work_arrangement", "not_applicable", "explicit_original_wording", "not_applicable")
    if (
        role == "work_arrangement"
        and _ACTION.fullmatch(text)
        and not (_NEG.search(text) or _PREF.search(text))
    ):
        # Action wording overrides an employment-heading default; candidate only.
        return ("work_duty", "not_applicable", "explicit_original_wording", "not_applicable")
    if role not in {"candidate_qualification", "required_qualification"}:
        return None
    if _NEG.search(text):
        if _MIN_NEG.fullmatch(text) or _NEG_CREDENTIAL.fullmatch(text):
            return (
                "candidate_qualification",
                "unresolved",
                "explicit_original_wording",
                "negative_explicit",
            )
        return None
    if _PREF.search(text) or re.search(
        r"(?<!\w)(?:یا|و|or|and|نیست|نیازی|عدم|بدون|نه)(?!\w)|نمی", text
    ):
        return None
    if _MIN.fullmatch(text):
        return (
            "candidate_qualification",
            "required",
            "explicit_original_wording",
            "positive_explicit",
        )
    if role == "required_qualification" and _FAMILIAR.fullmatch(text):
        return (
            "candidate_qualification",
            "required",
            "original_section_context",
            "positive_explicit",
        )
    return None


def rebuild(prior, source, items, mapping, *, graph_scope=None):
    """Preserve old relations, or decline the candidate rather than guess scope."""
    by_id = {i.anchor.anchor_id: i for i in items}
    old_by_id = {i.anchor.anchor_id: i for i in prior.items}
    alternatives = []
    for alt in prior.alternatives:
        refs = []
        for ref in alt.source_anchor_ids:
            targets = mapping.get(ref, (ref,))
            if len(targets) != 1:
                selected = (graph_scope or {}).get((alt.kind, ref))
                if selected is None or selected not in targets:
                    raise ValueError("unqualified alternative remap")
                targets = (selected,)
            if len(mapping.get(ref, (ref,))) == 1 and targets[0] in by_id:
                previous = old_by_id[ref].anchor
                current = by_id[targets[0]].anchor
                if (
                    not current.char_start
                    <= previous.char_start
                    < previous.char_end
                    <= current.char_end
                ):
                    raise ValueError("unqualified narrowed alternative remap")
            refs.extend(targets)
        if not refs or len(refs) != len(set(refs)) or any(r not in by_id for r in refs):
            raise ValueError("lost alternative scope")
        alternatives.append(replace(alt, source_anchor_ids=tuple(refs)))
    signals = []
    for signal in prior.signals:
        ref = signal.source_anchor_id
        if ref is not None:
            targets = mapping.get(ref, (ref,))
            if len(targets) != 1 or targets[0] not in by_id:
                raise ValueError("unqualified signal remap")
            previous = old_by_id[ref].anchor
            current = by_id[targets[0]].anchor
            if (
                not current.char_start
                <= previous.char_start
                < previous.char_end
                <= current.char_end
            ):
                raise ValueError("unqualified narrowed signal remap")
            signal = replace(signal, source_anchor_id=targets[0])
        signals.append(signal)
    links = tuple(
        WorkCapabilityCandidate(source_anchor_id=i.anchor.anchor_id, capability=term)
        for i in items
        if i.category == "work_duty"
        for term in _TECH_CONCEPTS
        if _concept_in(i.anchor.exact_text, term)
    )
    candidate = replace(
        prior,
        items=tuple(items),
        alternatives=tuple(alternatives),
        signals=tuple(signals),
        work_capability_links=links,
    )
    verify_b2_candidate(candidate, source)
    return candidate


def graph_signature(logic):
    return sorted(
        (
            g.graph_id,
            tuple(sorted((leaf.anchor.anchor_id, leaf.scope, leaf.label) for leaf in g.leaves)),
            tuple(
                sorted(
                    (n["id"], n["operator"], tuple(n.get("children", ())), n.get("anchor_id", ""))
                    for n in g.nodes
                )
            ),
        )
        for g in logic.graphs
    )


def evaluate(source, raw, *, mode="candidate"):
    prior = interpret_original_source_candidate_v7(source, raw_job_page=raw)
    groups = exact_dom_groups(source, raw_job_page=raw)
    scoped = sections(groups)
    old = prior.items
    if mode == "heading_only":
        items = []
        for item in old:
            eligible = [
                (g, r, h)
                for g, r, h, marked in scoped
                if marked and g.char_end <= item.anchor.char_start
            ]
            if eligible:
                _, role, heading = eligible[-1]
                item = _item_for_explicit_section(item, role, heading)
            items.append(item)
        return rebuild(prior, source, items, {}), {"mode": mode}
    if mode == "dom_first":
        # Strong comparator: restore all DOM boundaries, apply incumbent v4
        # classifier with corrected heading recognition, without graph claims.
        items = []
        for group, role, heading, marked in scoped:
            if marked:
                continue
            base_role = {
                "required_qualification": "candidate_qualification",
                "preferred_qualification": "preferred",
            }.get(role, role or "unresolved")
            label = _label_item(group, base_role, heading)
            item = make_item(source, group, heading, label)
            if role in {"required_qualification", "preferred_qualification"}:
                item = _item_for_explicit_section(item, role, heading)
            items.append(item)
        # Comparator is classification-only, explicitly not a graph-preserving repair.
        stripped = replace(prior, alternatives=(), signals=())
        return rebuild(stripped, source, items, {}), {"mode": mode, "relations_omitted": True}
    if mode != "candidate":
        raise ValueError("unknown mode")

    # Trigger only where a narrow explicit whole-group interpretation changes
    # a label or requires reconstructing an original DOM boundary.
    targets = {}
    for idx, (g, role, heading, marked) in enumerate(scoped):
        if marked:
            if any(intersects(interval(i), group_span(g)) for i in old):
                targets[idx] = None  # recognized heading is scope, not an item
            continue
        label = explicit_repair(g, role)
        hits = [i for i in old if intersects(interval(i), group_span(g))]
        if (
            role is None
            and heading is not None
            and hits
            and all(
                i.evidence_basis == "original_section_context"
                and i.heading != heading
                and i.employer_strength == "required"
                for i in hits
            )
        ):
            # A real but unrecognized title terminates inherited mandatory
            # scope. Withhold the unsupported heading-derived assertion;
            # retain exact text and do not infer a replacement role.
            label = ("unresolved", "unresolved", "unresolved", "unresolved")
        if label and (
            len(hits) != 1
            or interval(hits[0]) != group_span(g)
            or label_tuple(hits[0])[:2] != label[:2]
            or hits[0].qualifier != label[3]
        ):
            targets[idx] = label
    selected = set(targets)
    affected = set()
    # Connected components of prior items and DOM groups: split whole
    # components, never silently leave half an inherited item behind.
    changed = True
    while changed:
        before = (len(selected), len(affected))
        for idx in selected:
            g = scoped[idx][0]
            affected.update(
                i.anchor.anchor_id for i in old if intersects(interval(i), group_span(g))
            )
        for idx, (g, _, _, _) in enumerate(scoped):
            if any(
                i.anchor.anchor_id in affected and intersects(interval(i), group_span(g))
                for i in old
            ):
                selected.add(idx)
        changed = before != (len(selected), len(affected))
    if not selected:
        return prior, {"mode": mode, "status": "unchanged", "changed_groups": []}

    retained = [i for i in old if i.anchor.anchor_id not in affected]
    new = []
    trace = []
    try:
        for idx in sorted(selected):
            group, role, heading, marked = scoped[idx]
            if marked:
                trace.append({"source": group.exact_text, "action": "remove_recognized_heading"})
                continue
            hits = [i for i in old if intersects(interval(i), group_span(group))]
            label = targets.get(idx)
            if label is None:
                if not hits or len({label_tuple(i) for i in hits}) != 1:
                    raise ValueError("unqualified inherited split")
                label = label_tuple(hits[0])
                # Only inherit existing labels, never classify a new obligation.
            item = make_item(source, group, heading, label)
            new.append(item)
            trace.append(
                {
                    "source": group.exact_text,
                    "action": "explicit_repair"
                    if idx in targets
                    else "retain_label_on_exact_group",
                    "category": item.category,
                    "strength": item.employer_strength,
                }
            )
        items = sorted(retained + new, key=interval)
        mapping = {
            i.anchor.anchor_id: tuple(
                j.anchor.anchor_id for j in new if intersects(interval(i), interval(j))
            )
            for i in old
            if i.anchor.anchor_id in affected
        }
        old_graphs = build_candidate_eligibility_logic(source, prior)
        graph_scope = {}
        # The existing certificate graph already identifies exact two leaves.
        # Rebind its basis only if BOTH leaves stay inside one new qualification
        # with the same mandatory strength. Do not construct an additional OR.
        for alt in prior.alternatives:
            if alt.kind != "certificate_or_equivalent_knowledge":
                continue
            for ref in alt.source_anchor_ids:
                if len(mapping.get(ref, (ref,))) <= 1:
                    continue
                graphs = [
                    g
                    for g in old_graphs.graphs
                    if ref in g.basis_anchor_ids
                    and g.graph_id == "candidate_certificate_or_knowledge"
                ]
                if len(graphs) != 1:
                    continue
                candidates = [
                    i
                    for i in new
                    if i.anchor.anchor_id in mapping[ref]
                    and i.category == "candidate_qualification"
                    and i.employer_strength == "required"
                    and all(
                        i.anchor.char_start <= leaf.anchor.char_start
                        and leaf.anchor.char_end <= i.anchor.char_end
                        for leaf in graphs[0].leaves
                    )
                ]
                if len(candidates) == 1:
                    graph_scope[(alt.kind, ref)] = candidates[0].anchor.anchor_id
        result = rebuild(prior, source, items, mapping, graph_scope=graph_scope)
        if graph_signature(build_candidate_eligibility_logic(source, result)) != graph_signature(
            old_graphs
        ):
            raise ValueError("existing graph signature changed")
        if any(
            a.anchor.char_end > b.anchor.char_start for a, b in zip(items, items[1:], strict=False)
        ):
            raise ValueError("overlapping repaired items")
        # No original meaningful text outside recognized headings may vanish.
        text = source.fields["description"]
        new_spans = [interval(i) for i in items] + [
            group_span(g) for g, _, _, marked in scoped if marked
        ]
        for i in old:
            for at in range(*interval(i)):
                if not text[at].isspace() and not any(a <= at < b for a, b in new_spans):
                    raise ValueError("source content lost")
    except ValueError as exc:
        return prior, {"mode": mode, "status": "held", "reason": str(exc), "changed_groups": []}
    return result, {"mode": mode, "status": "repaired", "changed_groups": trace}
