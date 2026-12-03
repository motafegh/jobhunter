"""Offline fabricated comparison; not the frozen evaluator or a model runner."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from p16_interpretation_quality import load_fixture, make_source, sha
from p16_mock_semantic_review import execute
from p16_scope_candidate_v2 import evaluate_v2
from p16_scope_candidate_v3 import evaluate_v3
from p16_segmentation_replay import controls, fabricate, holdout, run_engine, score, verify_fixture

HOLDOUT = Path(__file__).resolve().parent / "fixtures/p16_scope/holdout.json"
HOLDOUT_SHA = "4e1c017d386e8478c1286b580e5e4d8ca92e661b26712f0b4d70a0a97eaca317"
MODES = ("conflicts", "partial", "relation_partial", "complete", "broken", "unknown")
ENGINES = ("v4", "v6", "v7", "candidate", "dom_first", "v2", "v3")
CONFIRMATION = HOLDOUT.with_name("confirmation.json")
CONFIRMATION_SHA = "0ace101817c0bb8a0c0d37a64071cf390a35e0bb50278eee20d9b8e043b39319"


def sealed():
    raw = HOLDOUT.read_bytes()
    if sha(raw) != HOLDOUT_SHA:
        raise ValueError("holdout changed")
    result = json.loads(raw)["ads"]
    assert len(result) == 4 and sum(len(a["anchors"]) for a in result) == 20
    return result


def confirmation():
    raw = CONFIRMATION.read_bytes()
    if sha(raw) != CONFIRMATION_SHA:
        raise ValueError("confirmation seal changed")
    result = json.loads(raw)["ads"]
    assert len(result) == 4 and sum(len(a["anchors"]) for a in result) == 16
    return result


def paired():
    for heading in (
        "Working Conditions",
        "Required Qualifications",
        "Must Have",
        "Further details",
        "About the role",
    ):
        yield fabricate(
            "pair-" + heading,
            "en",
            [
                ("Working Conditions", [("Night shifts are required", "arrangement", "na")]),
                (
                    heading,
                    [
                        (
                            "At least three years of database experience",
                            "qualification",
                            "unresolved"
                            if heading in {"Further details", "About the role"}
                            else "required",
                        ),
                        ("A degree is not required", "qualification", "nonrequired"),
                        ("Respond to production incidents", "duty", "na"),
                    ],
                ),
                ("Responsibilities", [("Monitor databases", "duty", "na")]),
            ],
        )
    # The Persian context fallback is a different mechanism, not a translation
    # of the English pair. A recognized v4 context heading is ignored by v7.
    yield fabricate(
        "pair-fa-context",
        "fa",
        [
            ("شرایط و ساعت کاری", [("حضور در شیفت شب الزامی است", "arrangement", "na")]),
            ("درباره موقعیت", [("نوع ابزار پس از گفتگو مشخص می‌شود", "unknown", "unresolved")]),
            ("وظایف اصلی", [("بررسی API", "duty", "na")]),
        ],
    )


def comparison(ads):
    records = []
    for ordinal, ad in enumerate(ads, 1):
        verify_fixture(ad)
        source, raw = make_source(ad, ordinal)
        results = {}
        for engine in ENGINES:
            if engine in {"v2", "v3"}:
                candidate, trace = (evaluate_v2 if engine == "v2" else evaluate_v3)(source, raw)
            else:
                candidate, trace = run_engine(engine, source, raw)
            results[engine] = {**score(ad, source, candidate), "trace": trace}
        records.append({"id": ad["id"], "source": ad, "engines": results})
    summary = {}
    differences = []
    for engine in ENGINES:
        rows = [r for ad in records for r in ad["engines"][engine]["rows"]]
        summary[engine] = {
            "roles": dict(Counter(r["role"] for r in rows)),
            "strengths": dict(Counter(r["strength"] for r in rows)),
            "coverage": dict(Counter(r["coverage"] for r in rows)),
            "duties_exact": sum(r["kind"] == "duty" and r["role"] == "exact_role" for r in rows),
            "duty_denominator": sum(r["kind"] == "duty" for r in rows),
            "cross_role": sum(r["cross_role"] for r in rows),
            "graphs": sum(len(a["engines"][engine]["graph_signature"]) for a in records),
        }
    for ad in records:
        before, after = (ad["engines"][e] for e in ("candidate", "v3"))
        for old, new in zip(before["rows"], after["rows"], strict=True):
            for key in ("role", "strength", "coverage", "cross_role"):
                if old[key] != new[key]:
                    differences.append(
                        {
                            "anchor": new["anchor_id"],
                            "dimension": key,
                            "before": old[key],
                            "after": new[key],
                        }
                    )
    return {"summary": summary, "differences": differences, "cases": records}


def mocks():
    rows = []
    for language in ("en", "fa"):
        for mode in MODES:
            packet, _, scope, raw, record, review, diagnostic = execute(language, mode)
            rows.append(
                {
                    "language": language,
                    "mode": mode,
                    "packet": packet,
                    "scope": scope,
                    "mock_response": json.loads(raw),
                    "raw_sha256": record["raw_sha256"],
                    "baseline": record,
                    "authored_review": review,
                    "development": diagnostic,
                }
            )
    return rows


def replay():
    return {
        "contract": "p16-offline-scope-reconciliation-v1",
        "scope": "fabricated_development_only",
        "holdout_sha256": HOLDOUT_SHA,
        "exposed": comparison(load_fixture()["ads"]),
        "previous_holdout": comparison(holdout()),
        "orthography": comparison(list(controls())),
        "paired": comparison(list(paired())),
        "new_holdout": comparison(sealed()),
        "confirmation_sha256": CONFIRMATION_SHA,
        "confirmation": comparison(confirmation()),
        "selected_candidate": "v3",
        "rejected_trial": "v2",
        "mocks": mocks(),
        "employer_confirmation": False,
        "actual_experiment_cells": 0,
        "model_requests": 0,
    }


if __name__ == "__main__":
    print(json.dumps(replay(), sort_keys=True, ensure_ascii=False, indent=2))
