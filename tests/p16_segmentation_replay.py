"""Reproducible development comparisons over fabricated source only."""

from __future__ import annotations

import html
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from p16_interpretation_quality import (
    canonical,
    covers,
    load_fixture,
    make_source,
    overlap,
    sha,
    span,
    strength_report,
)
from p16_segmentation_candidate_v1 import evaluate, graph_signature

from jobhunter.source_eligibility_candidate_b2 import build_candidate_eligibility_logic
from jobhunter.source_item_candidate_b2 import verify_b2_candidate
from jobhunter.source_item_candidate_b2_v3 import (
    build_candidate_eligibility_logic_v3,
    interpret_original_source_candidate_v3,
)
from jobhunter.source_item_candidate_b2_v4_dom import (
    _is_heading,
    exact_dom_groups,
    interpret_original_source_candidate_v4,
)
from jobhunter.source_item_candidate_b2_v5_dom import _role_heading
from jobhunter.source_item_candidate_b2_v6_dom import interpret_original_source_candidate_v6
from jobhunter.source_item_candidate_b2_v7_dom import (
    _full_heading,
    _item_for_explicit_section,
    interpret_original_source_candidate_v7,
)
from jobhunter.source_span_identity import verify_original_source_anchor

HOLDOUT = Path(__file__).resolve().parent / "fixtures/p16_segmentation/holdout.json"
HOLDOUT_SHA = "111dc49304ca6646868c48c474687908b58e5c3c93f790b0bb7530c25639d994"
ENGINES = ("v3", "v4", "v6", "v7", "heading_only", "dom_first", "candidate")
ROLE = {
    "duty": "work_duty",
    "arrangement": "work_arrangement",
    "qualification": "candidate_qualification",
    "behavior": "behavioral_expectation",
}


def holdout():
    raw = HOLDOUT.read_bytes()
    if sha(raw) != HOLDOUT_SHA:
        raise ValueError("holdout seal drift")
    rows = json.loads(raw)["ads"]
    if len(rows) != 4 or sum(len(a["anchors"]) for a in rows) != 20:
        raise ValueError("holdout denominator drift")
    return rows


def controls():
    """Factorized orthography and heading/content controls, not holdout."""
    for heading in ("شرایط کاری", "شرایط همکاری", "شرایط و ساعت کاری", "مسئولیت‌های اصلی"):
        for variant in ("persian", "arabic_yeh", "arabic_kaf", "both"):
            conv = {
                "persian": {},
                "arabic_yeh": {"ی": "ي"},
                "arabic_kaf": {"ک": "ك"},
                "both": {"ی": "ي", "ک": "ك"},
            }[variant]
            tr = str.maketrans(conv)
            yield fabricate(
                "control-"
                + str(
                    ("شرایط کاری", "شرایط همکاری", "شرایط و ساعت کاری", "مسئولیت‌های اصلی").index(
                        heading
                    )
                )
                + "-"
                + variant,
                "fa",
                [
                    ("وظایف اصلی", [("بررسی API", "duty", "na")]),
                    (
                        heading.translate(tr),
                        [
                            ("حضور در شیفت شب الزامی است".translate(tr), "arrangement", "na"),
                            ("تحلیل هشدارهای EDR در شیفت شب".translate(tr), "duty", "na"),
                        ],
                    ),
                ],
            )
    for variant, heading in (
        ("zwnj", "مهارت‌های ضروری"),
        ("space", "مهارت های ضروری"),
        ("joined", "مهارتهای ضروری"),
    ):
        yield fabricate(
            "control-" + variant,
            "fa",
            [
                (
                    heading,
                    [
                        ("تسلط بر Python", "qualification", "required"),
                        ("داشتن مدرک دانشگاهی الزامی نیست", "qualification", "nonrequired"),
                        ("حداقل دو سال سابقه در امنیت", "qualification", "required"),
                        ("حداقل دو سال سابقه الزامی نیست", "qualification", "nonrequired"),
                    ],
                ),
            ],
        )
    # No semantic promotion across the boundary of an unrecognized HTML heading.
    yield fabricate(
        "control-unknown-heading",
        "fa",
        [
            ("مهارت‌های ضروری", [("تسلط بر Python", "qualification", "required")]),
            ("سایر توضیحات", [("موضوع فعالیت بعداً مشخص می‌شود", "unknown", "unresolved")]),
        ],
    )


def fabricate(name, lang, sections):
    markup = "".join(
        "<h3>"
        + html.escape(h)
        + "</h3><ul>"
        + "".join("<li>" + html.escape(q) + "</li>" for q, _, _ in rows)
        + "</ul>"
        for h, rows in sections
    )
    text = " ".join(s for h, rows in sections for s in [h, *[r[0] for r in rows]])
    anchors = []
    cursor = 0
    for heading, rows in sections:
        cursor += len(heading) + 1
        for quote, kind, strength in rows:
            lo, hi = cursor, cursor + len(quote)
            assert text[lo:hi] == quote
            anchors.append(
                {
                    "anchor_id": f"{name}-{len(anchors) + 1:02d}",
                    "original_description_start": lo,
                    "original_description_end": hi,
                    "utf8_start": len(text[:lo].encode()),
                    "utf8_end": len(text[:hi].encode()),
                    "original_quote": quote,
                    "quote_sha256": sha(quote.encode()),
                    "kind": kind,
                    "strength": strength,
                    "rationale": "Factorized authored heading/wording control.",
                }
            )
            cursor = hi + 1
    return {
        "id": name,
        "language": lang,
        "description": text,
        "markup": markup,
        "description_sha256": sha(text.encode()),
        "anchors": anchors,
    }


def verify_fixture(ad):
    text = ad["description"]
    assert sha(text.encode()) == ad["description_sha256"]
    prev = 0
    ids = set()
    for a in ad["anchors"]:
        lo, hi = span(a)
        assert prev <= lo < hi <= len(text)
        assert text[lo:hi] == a["original_quote"]
        assert sha(text[lo:hi].encode()) == a["quote_sha256"]
        assert a["utf8_start"] == len(text[:lo].encode())
        assert a["utf8_end"] == len(text[:hi].encode())
        assert text.encode()[a["utf8_start"] : a["utf8_end"]] == a["original_quote"].encode()
        assert a["anchor_id"] not in ids
        ids.add(a["anchor_id"])
        prev = hi


def score(ad, source, candidate):
    verify_b2_candidate(candidate, source)
    text = ad["description"]
    for i in candidate.items:
        a = i.anchor
        verify_original_source_anchor(a, source)
        assert text[a.char_start : a.char_end] == a.exact_text
        assert text.encode()[a.utf8_start : a.utf8_end] == a.exact_text.encode()
    rows = []
    for a in ad["anchors"]:
        lo, hi = span(a)
        items = [i for i in candidate.items if overlap(i, lo, hi)]
        covered = covers(text, items, lo, hi)
        roles = {i.category for i in items}
        role_state = "uncovered"
        if covered:
            if a["kind"] == "unknown":
                role_state = (
                    "unknown_preserved"
                    if roles <= {"context", "unresolved"}
                    and all(i.employer_strength in {"not_applicable", "unresolved"} for i in items)
                    else "unknown_overinterpreted"
                )
            elif roles == {ROLE[a["kind"]]}:
                role_state = "exact_role"
            elif (
                a["kind"] == "behavior"
                and roles == {"candidate_qualification"}
                and all(i.employer_strength != "required" for i in items)
            ):
                role_state = "compatible_broad_qualification"
            else:
                role_state = "different_role"
        strength = (
            "unknown_preserved"
            if role_state == "unknown_preserved"
            else "unknown_overinterpreted"
            if a["kind"] == "unknown"
            else strength_report(a, items, covered)
        )
        shared = [
            x["anchor_id"]
            for x in ad["anchors"]
            if x != a and any(overlap(i, *span(x)) for i in items)
        ]
        rows.append(
            {
                "anchor_id": a["anchor_id"],
                "kind": a["kind"],
                "coverage": "full" if covered else "incomplete",
                "role": role_state,
                "strength": strength,
                "shared": shared,
                "cross_role": any(
                    x["anchor_id"] in shared and x["kind"] != a["kind"] for x in ad["anchors"]
                ),
                "items": [asdict(i) for i in items],
            }
        )
    graphs = build_candidate_eligibility_logic(source, candidate)
    return {
        "rows": rows,
        "items": [asdict(i) for i in candidate.items],
        "graph_signature": graph_signature(graphs),
        "alternative_groups": [asdict(a) for a in candidate.alternatives],
        "work_hints": [asdict(h) for h in candidate.work_capability_links],
        "candidate_sha256": sha(canonical(asdict(candidate))),
        "offsets_verified": True,
    }


def run_engine(name, source, raw):
    if name == "v3":
        return interpret_original_source_candidate_v3(source), {}
    if name in {"v4", "v6", "v7"}:
        fn = {
            "v4": interpret_original_source_candidate_v4,
            "v6": interpret_original_source_candidate_v6,
            "v7": interpret_original_source_candidate_v7,
        }[name]
        return fn(source, raw_job_page=raw, expected_html_sha256=sha(raw)), {}
    return evaluate(source, raw, mode=name)


def compare(ads):
    records = []
    for ordinal, ad in enumerate(ads, 1):
        verify_fixture(ad)
        source, raw = make_source(ad, ordinal)
        results = {}
        for name in ENGINES:
            c, trace = run_engine(name, source, raw)
            results[name] = {**score(ad, source, c), "trace": trace}
        records.append({"id": ad["id"], "language": ad["language"], "engines": results})
    summary = {}
    for name in ENGINES:
        rows = [r for ad in records for r in ad["engines"][name]["rows"]]
        summary[name] = {
            "coverage": dict(Counter(r["coverage"] for r in rows)),
            "roles": dict(Counter(r["role"] for r in rows)),
            "strengths": dict(Counter(r["strength"] for r in rows)),
            "duties_exact": sum(r["kind"] == "duty" and r["role"] == "exact_role" for r in rows),
            "duty_denominator": sum(r["kind"] == "duty" for r in rows),
            "cross_role": sum(r["cross_role"] for r in rows),
            "graphs": sum(len(a["engines"][name]["graph_signature"]) for a in records),
            "verified_offsets": all(a["engines"][name]["offsets_verified"] for a in records),
        }
    differences = []
    for ad in records:
        before = ad["engines"]["v7"]["rows"]
        after = ad["engines"]["candidate"]["rows"]
        for a, b in zip(before, after, strict=True):
            for field in ("coverage", "role", "strength", "cross_role"):
                if a[field] != b[field]:
                    differences.append(
                        {
                            "anchor": a["anchor_id"],
                            "dimension": field,
                            "before": a[field],
                            "after": b[field],
                        }
                    )
    return {"summary": summary, "differences": differences, "cases": records}


def diagnosis():
    """Observe actual branching and isolated inherited category retention."""
    result = []
    for ad in load_fixture()["ads"]:
        if ad["id"] not in {"fa-platform", "fa-security"}:
            continue
        source, raw = make_source(ad, 1)
        groups = exact_dom_groups(source, raw_job_page=raw, expected_html_sha256=sha(raw))
        headings = []
        for n, g in enumerate(groups):
            if not g.in_html_heading:
                continue
            next_in_list = n + 1 < len(groups) and groups[n + 1].in_list
            headings.append(
                {
                    "text": g.exact_text,
                    "v4": _is_heading(g, next_in_list=next_in_list),
                    "v5_extra": _role_heading(g.exact_text),
                    "v7": _full_heading(g, next_in_list=next_in_list),
                }
            )
        v3 = interpret_original_source_candidate_v3(source)
        v4 = interpret_original_source_candidate_v4(source, raw_job_page=raw)
        v7 = interpret_original_source_candidate_v7(source, raw_job_page=raw)
        result.append(
            {
                "id": ad["id"],
                "headings": headings,
                "v4_items_equal_v3": v4.items == v3.items,
                "v3_graphs": [
                    g.graph_id for g in build_candidate_eligibility_logic_v3(source, v3).graphs
                ],
                "v7_items": [asdict(i) for i in v7.items],
            }
        )
    # Recognized heading and actual separate DOM items; test the existing
    # classifier on the inherited duty directly, independent of heading parser.
    ad = next(a for a in controls() if a["id"] == "control-2-persian")
    source, raw = make_source(ad, 1)
    c = interpret_original_source_candidate_v7(source, raw_job_page=raw)
    items = [i for i in c.items if "حضور در شیفت" in i.anchor.exact_text]
    isolated = []
    for i in items:
        refined = _item_for_explicit_section(i, "work_arrangement", "شرایط و ساعت کاری")
        isolated.append(
            {"source": i.anchor.exact_text, "before": i.category, "after": refined.category}
        )
    return {"exposed": result, "recognized_heading_retention": isolated}


def replay():
    return {
        "contract": "p16-segmentation-development-v1",
        "scope": "synthetic_only_no_deployed_changes",
        "holdout_sha256": HOLDOUT_SHA,
        "diagnosis": diagnosis(),
        "exposed": compare(load_fixture()["ads"]),
        "controls": compare(list(controls())),
        "holdout": compare(holdout()),
        "eligibility_established": False,
        "actual_experiment_cells": 0,
        "model_requests": 0,
    }


if __name__ == "__main__":
    print(json.dumps(replay(), ensure_ascii=False, sort_keys=True, indent=2))
