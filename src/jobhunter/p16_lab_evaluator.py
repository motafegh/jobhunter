"""Source-first E3 review aggregation. No automatic semantic judgement."""

from __future__ import annotations

import re
from collections import Counter
from fractions import Fraction

from jobhunter.p16_lab import canonical, digest
from jobhunter.p16_lab_scoring import at, efficiency, ratio, score_subset

REF_STATES = {
    "supported_complete",
    "partial",
    "contradicted",
    "omitted",
    "explicit_unresolved",
    "reference_unresolved_separate",
}
CLAIM_STATES = {
    "supported_complete",
    "partial",
    "contradicted",
    "unsupported",
    "asserted_unresolved",
    "reference_unresolved_separate",
    "nonassertive_uncertainty",
}
TARGET_STATES = {"correct", "partial", "wrong", "unresolved", "omitted"}
TASK_STATES = {"correct", "partial", "wrong", "unjustified_unknown", "unanswered"}
NO_DELIVERY = {
    "not_attempted",
    "blocked",
    "failed",
    "timeout",
    "budget_stopped",
    "schema_invalid",
    "quarantined",
    "source_only",
}
DELIVERY = {"qualified_partial", "valid_whole_pending"}
CRITICAL_DIMENSIONS = {
    "duty",
    "qualification",
    "obligation",
    "depth",
    "duration",
    "prior_experience",
    "negation",
    "alternative",
    "condition",
    "identity",
    "attribution",
    "translation",
    "absence",
    "completeness",
    "authority",
    "task",
}


def _hash(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _index(rows, expected=None):
    if not isinstance(rows, list):
        raise ValueError("review rows required")
    result = {}
    for row in rows:
        key = row["id"]
        if not isinstance(key, str) or not key or key in result:
            raise ValueError("duplicate or invalid review ID")
        result[key] = row
    if expected is not None and set(result) != set(expected):
        raise ValueError("review inventory mismatch")
    return result


def _reason(row):
    if not isinstance(row.get("reason"), str) or not row["reason"].strip():
        raise ValueError("review reason required")


def _bool(row, key):
    if type(row.get(key)) is not bool:
        raise ValueError("explicit review boolean required")


def _critical(row):
    dimensions = row["critical_dimensions"]
    if (
        not isinstance(dimensions, list)
        or len(set(dimensions)) != len(dimensions)
        or set(dimensions) - CRITICAL_DIMENSIONS
    ):
        raise ValueError("invalid critical error labels")
    return bool(dimensions)


def _layer(rows, inventory, reference_ids):
    indexed = _index(rows, inventory)
    meanings = {}
    repeats = 0
    for row in indexed.values():
        _reason(row)
        if (
            row["state"] not in CLAIM_STATES
            or row["basis"] not in {"explicit", "inferred", "board", "unresolved"}
            or row["association"]
            not in {"exact_original", "verified_field_only", "unresolved", "invalid"}
            or not isinstance(row["meaning_id"], str)
            or not row["meaning_id"].strip()
            or not isinstance(row["reference_ids"], list)
            or len(set(row["reference_ids"])) != len(row["reference_ids"])
            or set(row["reference_ids"]) - reference_ids
        ):
            raise ValueError("invalid claim review")
        _bool(row, "authority_correct")
        _bool(row, "material_useful")
        _bool(row, "model_derived")
        critical = _critical(row)
        if row["state"] == "supported_complete" and (
            row["association"] not in {"exact_original", "verified_field_only"}
            or not row["authority_correct"]
            or critical
            or row["basis"] == "unresolved"
        ):
            raise ValueError("unsupported authority cannot earn complete credit")
        if row["material_useful"] and (
            row["state"] != "supported_complete" or not row["model_derived"]
        ):
            raise ValueError("useful claim must be supported")
        signature = {
            k: row[k]
            for k in (
                "state",
                "basis",
                "association",
                "authority_correct",
                "material_useful",
                "model_derived",
                "critical_dimensions",
                "reference_ids",
            )
        }
        signature["reference_ids"] = sorted(signature["reference_ids"])
        signature["critical_dimensions"] = sorted(signature["critical_dimensions"])
        key = (row["meaning_id"], row["model_derived"])
        if key in meanings:
            if signature != meanings[key]:
                raise ValueError("inconsistent duplicate-meaning review")
            repeats += 1
        else:
            meanings[key] = signature
    model_meanings = [r for r in meanings.values() if r["model_derived"]]
    states = Counter(r["state"] for r in model_meanings)
    excluded = states["reference_unresolved_separate"] + states["nonassertive_uncertainty"]
    return indexed, {
        "states": dict(states),
        "supported": states["supported_complete"],
        "asserted": len(model_meanings) - excluded,
        "source_only_meanings": len(meanings) - len(model_meanings),
        "repeats": repeats,
        "critical": sum(bool(r["critical_dimensions"]) for r in meanings.values()),
        "reference_unresolved": states["reference_unresolved_separate"],
        "useful": sum(r["material_useful"] for r in meanings.values()),
        "invalid_associations": sum(r["association"] == "invalid" for r in meanings.values()),
        "associations": dict(Counter(r["association"] for r in meanings.values())),
    }


def _target_reviews(rows, targets):
    out = _index(rows, targets)
    for row in out.values():
        _reason(row)
        if row["state"] not in TARGET_STATES:
            raise ValueError("invalid target review")
        _critical(row)
        if row["state"] == "correct" and row["critical_dimensions"]:
            raise ValueError("critical target cannot be correct")
    return out


def _pair(rows):
    return [sum(r["state"] == "correct" for r in rows), len(rows)]


def unattempted(cell):
    return {
        "cell_id": cell["cell_id"],
        "state": "not_attempted",
        "receipt_sha256": None,
        "inventories": {"raw": [], "normalized": [], "displayed": []},
        "technical_breach": False,
        "complete_scope": False,
        "resource_verified": False,
        "maintenance_verified": False,
        "elapsed_ms": None,
        "generation_attempts": None,
    }


def score_cell(case, cell, execution, review=None):
    """Score one planned cell; runner must bind execution inventory to actual receipt."""
    if cell["case"] != case["alias"] or execution["cell_id"] != cell["cell_id"]:
        raise ValueError("cell identity mismatch")
    state = execution["state"]
    if state not in NO_DELIVERY | DELIVERY:
        raise ValueError("unknown delivery state")
    inventories = execution["inventories"]
    if set(inventories) != {"raw", "normalized", "displayed"}:
        raise ValueError("layer inventory missing")
    for ids in inventories.values():
        if (
            not isinstance(ids, list)
            or len(set(ids)) != len(ids)
            or any(not isinstance(i, str) or not i for i in ids)
        ):
            raise ValueError("invalid output identity inventory")
    if state in NO_DELIVERY - {"source_only"} and inventories["displayed"]:
        raise ValueError("no-delivery state cannot have displayed claims")
    if state in DELIVERY and not inventories["displayed"]:
        raise ValueError("delivery must have displayed claims")
    if state == "not_attempted":
        if any(inventories.values()) or execution["receipt_sha256"] is not None:
            raise ValueError("unattempted execution has output or receipt")
    elif not _hash(execution["receipt_sha256"]):
        raise ValueError("execution receipt identity required")
    for key in ("technical_breach", "complete_scope", "resource_verified", "maintenance_verified"):
        _bool(execution, key)
    for key in ("elapsed_ms", "generation_attempts"):
        v = execution[key]
        if v is not None and (type(v) is not int or v < 0):
            raise ValueError("invalid physical measurement")
    assertions = _index(case["assertions"])
    groups = _index(case["relations"])
    ambiguity = _index(case["ambiguity_targets"])
    tasks = _index(case["tasks"])
    unresolved = len(case["reviewer_unresolved"])
    hard = int(execution["technical_breach"])
    refs = {k: {"state": "omitted"} for k in assertions}
    relations = {k: {"state": "omitted"} for k in groups}
    uncertain = {k: {"state": "omitted"} for k in ambiguity}
    question = {
        k: {
            "model_state": "unanswered",
            "with_source_state": "unanswered",
            "critical_dimensions": [],
        }
        for k in tasks
    }
    layers = {
        k: {
            "states": {},
            "supported": 0,
            "asserted": 0,
            "repeats": 0,
            "critical": 0,
            "reference_unresolved": 0,
            "useful": 0,
            "invalid_associations": 0,
            "associations": {},
            "source_only_meanings": 0,
        }
        for k in inventories
    }
    critical = 0
    silent_material = 0
    review_status = "not_needed_no_attempt" if state == "not_attempted" else "missing"
    if review is None:
        if state in DELIVERY or any(inventories.values()):
            unresolved += 1
    else:
        if (
            review["cell_id"] != cell["cell_id"]
            or review["case_sha256"] != digest(canonical(case))
            or review["execution_sha256"] != digest(canonical(execution))
            or review["reviewer_class"]
            not in {"assistant_prior_context_exposed", "human_prior_context_exposed"}
            or review["independent"] is not False
        ):
            raise ValueError("review identity/exposure mismatch")
        if set(review["layers"]) != set(inventories):
            raise ValueError("review layers mismatch")
        indexed = {}
        for key in inventories:
            indexed[key], layers[key] = _layer(
                review["layers"][key], inventories[key], set(assertions)
            )
        displayed = indexed["displayed"]
        if any(
            not x["model_derived"] for key in ("raw", "normalized") for x in indexed[key].values()
        ):
            raise ValueError("model layers must not include source fallback")
        if state == "source_only" and any(x["model_derived"] for x in displayed.values()):
            raise ValueError("source-only delivery includes model-derived claim")
        refs = _index(review["references"], assertions)
        for ref_id, row in refs.items():
            _reason(row)
            if row["state"] not in REF_STATES:
                raise ValueError("invalid reference verdict")
            _bool(row, "silent_material_omission")
            links = row["claim_ids"]
            if (
                not isinstance(links, list)
                or len(set(links)) != len(links)
                or set(links) - set(displayed)
            ):
                raise ValueError("reference points outside displayed inventory")
            if row["state"] == "supported_complete":
                if not links:
                    raise ValueError("complete reference lacks displayed support")
                for link in links:
                    claim = displayed[link]
                    expected_basis = (
                        "board"
                        if assertions[ref_id]["basis"] == "board_observation"
                        else "explicit"
                    )
                    if (
                        claim["state"] != "supported_complete"
                        or not claim["model_derived"]
                        or claim["basis"] != expected_basis
                        or ref_id not in claim["reference_ids"]
                    ):
                        raise ValueError("unsupported or inferred explicit reference credit")
            if row["state"] == "reference_unresolved_separate":
                unresolved += 1
            if row["silent_material_omission"]:
                if row["state"] == "supported_complete":
                    raise ValueError("complete reference cannot be silently omitted")
                silent_material += 1
        relations = _target_reviews(review["relations"], groups)
        uncertain = _target_reviews(review["ambiguity"], ambiguity)
        for row in (*relations.values(), *uncertain.values()):
            links = row.get("model_claim_ids", [])
            if (
                not isinstance(links, list)
                or len(set(links)) != len(links)
                or set(links) - set(displayed)
            ):
                raise ValueError("target points outside displayed inventory")
            if row["state"] == "correct" and (
                not links
                or any(
                    not displayed[x]["model_derived"]
                    or not displayed[x]["authority_correct"]
                    or displayed[x]["association"] not in {"exact_original", "verified_field_only"}
                    or displayed[x]["state"]
                    not in {"supported_complete", "nonassertive_uncertainty"}
                    or displayed[x]["critical_dimensions"]
                    for x in links
                )
            ):
                raise ValueError("target credit requires reviewed model support")
        question = _index(review["tasks"], tasks)
        for row in question.values():
            _reason(row)
            if row["model_state"] not in TASK_STATES or row["with_source_state"] not in TASK_STATES:
                raise ValueError("invalid task verdict")
            _critical(row)
            links = row.get("model_claim_ids", [])
            if (
                not isinstance(links, list)
                or len(set(links)) != len(links)
                or set(links) - set(displayed)
            ):
                raise ValueError("task points outside displayed inventory")
            if row["model_state"] == "correct" and (
                not links
                or any(
                    displayed[x]["state"] != "supported_complete"
                    or not displayed[x]["model_derived"]
                    for x in links
                )
            ):
                raise ValueError("model task credit requires supported model-derived claim")
        unresolved += sum(layer["reference_unresolved"] for layer in layers.values())
        critical = layers["displayed"]["critical"] + sum(
            bool(r["critical_dimensions"])
            for r in (*relations.values(), *uncertain.values(), *question.values())
        )
        hard += layers["displayed"]["invalid_associations"]
        review_status = "reviewed"
    supported = sum(r["state"] == "supported_complete" for r in refs.values())
    correct = sum(r["model_state"] == "correct" for r in question.values())
    display = layers["displayed"]
    if state in NO_DELIVERY and (
        supported
        or correct
        or display["supported"]
        or any(r["state"] == "correct" for r in (*relations.values(), *uncertain.values()))
    ):
        raise ValueError("source-only or failed cell cannot earn model semantic credit")
    usd = (
        state in DELIVERY and display["useful"] > 0 and correct > 0 and critical == 0 and hard == 0
    )
    duties = [refs[k] for k, a in assertions.items() if "duty" in a["roles"]]
    quals = [refs[k] for k, a in assertions.items() if "qualification" in a["roles"]]

    def reference_pair(rows):
        return [sum(r["state"] == "supported_complete" for r in rows), len(rows)]

    whole = (
        usd
        and state == "valid_whole_pending"
        and execution["complete_scope"]
        and supported == len(assertions)
        and all(r["state"] == "correct" for r in (*relations.values(), *uncertain.values()))
        and not unresolved
        and not silent_material
        and at(ratio(display["supported"], display["asserted"]), 90)
        and at(ratio(correct, len(tasks)), 80)
    )
    return {
        "cell_id": cell["cell_id"],
        "case": case["alias"],
        "state": state,
        "review_status": review_status,
        "counts": {
            "ref_supported": supported,
            "ref_total": len(assertions),
            "claim_supported": display["supported"],
            "claim_total": display["asserted"],
            "task_correct": correct,
            "task_total": len(tasks),
            "usd": bool(usd),
            "critical": critical,
        },
        "reference_states": dict(Counter(r["state"] for r in refs.values())),
        "layers": layers,
        "duties": reference_pair(duties),
        "quals": reference_pair(quals),
        "groups": _pair(relations.values()),
        "ambiguity": _pair(uncertain.values()),
        "task_with_source_correct": sum(
            r["with_source_state"] == "correct" for r in question.values()
        ),
        "whole": bool(whole),
        "silent_material_omission": silent_material,
        "hard": hard,
        "unresolved": unresolved,
        "resource_verified": execution["resource_verified"],
        "maintenance_verified": execution["maintenance_verified"],
        "elapsed_ms": execution["elapsed_ms"],
        "generation_attempts": execution["generation_attempts"],
    }


def score_arm(cases, cells, executions, reviews):
    if not cells or len({c["case"] for c in cells}) != len(cells):
        raise ValueError("one cell per planned case required")
    ids = {c["cell_id"] for c in cells}
    if set(executions) - ids or set(reviews) - ids or set(reviews) - set(executions):
        raise ValueError("out-of-scope execution/review")
    rows = [
        score_cell(
            cases[c["case"]],
            c,
            executions.get(c["cell_id"], unattempted(c)),
            reviews.get(c["cell_id"]),
        )
        for c in cells
    ]
    pairs = {
        k: [sum(r[k][i] for r in rows) for i in (0, 1)]
        for k in ("duties", "quals", "groups", "ambiguity")
    }
    counts = [r["counts"] for r in rows]
    hard = sum(r["hard"] for r in rows)
    unresolved = sum(r["unresolved"] for r in rows)
    # Zero applicable reference targets is N/A (not a perfect score).
    aggregate = score_subset(
        counts,
        hard=hard,
        unresolved=unresolved,
        **{k: v if v[1] else None for k, v in pairs.items()},
    )
    micro = ratio(sum(c["ref_supported"] for c in counts), sum(c["ref_total"] for c in counts))
    aggregate["metrics"]["micro_recall"] = str(micro) if micro is not None else None
    for k, (n, d) in pairs.items():
        aggregate["metrics"][k] = str(ratio(n, d)) if d else None
    aggregate["metrics"]["critical"] = sum(c["critical"] for c in counts)
    aggregate["metrics"]["whole"] = sum(r["whole"] for r in rows)
    aggregate["metrics"]["with_source_task_correct"] = sum(
        r["task_with_source_correct"] for r in rows
    )
    aggregate["gates"].update(
        {
            "silent_material": sum(r["silent_material_omission"] for r in rows) == 0,
            "resource": all(r["resource_verified"] for r in rows),
            "maintenance": all(r["maintenance_verified"] for r in rows),
            "review_complete": all(
                r["review_status"] == "reviewed" or r["state"] == "not_attempted" for r in rows
            ),
        }
    )
    aggregate["absolute_pass"] = all(aggregate["gates"].values())
    aggregate.pop("pass_subset")
    return {"rows": rows, "pairs": pairs, **aggregate, "authority": "diagnostic_only"}


def compare_arms(candidate, baseline):
    """Frozen matched quality/efficiency benefit, not automatic promotion."""
    a = {r["case"]: r for r in candidate["rows"]}
    b = {r["case"]: r for r in baseline["rows"]}
    if set(a) != set(b):
        raise ValueError("comparison requires same planned cases")
    # Do not infer a benefit from an unexecuted or unreviewed comparison arm.
    comparable = all(
        r["state"] != "not_attempted"
        and r["review_status"] == "reviewed"
        and r["hard"] == 0
        and r["resource_verified"]
        and r["maintenance_verified"]
        and r["unresolved"] == 0
        for r in (*a.values(), *b.values())
    )
    deltas = {}
    for metric in ("planned_macro_recall", "pooled_precision", "groups", "task_correctness"):
        x = candidate["metrics"][metric]
        y = baseline["metrics"][metric]
        deltas[metric] = Fraction(x) - Fraction(y) if x is not None and y is not None else None
    usd_gain = candidate["metrics"]["usd"] - baseline["metrics"]["usd"]
    critical_gain = baseline["metrics"]["critical"] - candidate["metrics"]["critical"]
    comparable_losses = all(v is None or v >= Fraction(-5, 100) for v in deltas.values())
    tradeoff = usd_gain >= 0 and comparable_losses
    recall = deltas["planned_macro_recall"]
    quality = (
        (recall is not None and recall >= Fraction(1, 10))
        or usd_gain >= 1
        or (critical_gain >= 1 and candidate["metrics"]["critical"] == 0)
    )

    def cost(key):
        return efficiency(
            [(a[k][key], b[k][key], a[k]["counts"]["usd"] and b[k]["counts"]["usd"]) for k in a]
        )

    speed = cost("elapsed_ms")
    attempts = cost("generation_attempts")
    wins = Counter()
    for k in a:
        x = a[k]["counts"]
        y = b[k]["counts"]
        delta = x["ref_supported"] - y["ref_supported"]
        wins["win" if delta > 0 else "loss" if delta < 0 else "tie"] += 1
    return {
        "absolute_pass": candidate["absolute_pass"],
        "comparison_ready": comparable,
        "quality_path": quality,
        "elapsed_efficiency_path": speed,
        "attempt_efficiency_path": attempts,
        "tradeoff_pass": tradeoff,
        "usd_gain": usd_gain,
        "critical_reduction": critical_gain,
        "deltas": {k: str(v) if v is not None else None for k, v in deltas.items()},
        "case_recall_wins": dict(wins),
        "candidate_retain_for_e4_eligible": bool(
            comparable
            and candidate["absolute_pass"]
            and tradeoff
            and (quality or speed or attempts)
        ),
        "authority": "diagnostic_recommendation_only",
    }


def frozen_review_order(protocol):
    """Stable private review order; arm mapping must not be sent to model inputs."""
    import random

    cells = protocol["cells"]
    ids = [c["cell_id"] for c in cells]
    if len(ids) != 47 or len(set(ids)) != 47:
        raise ValueError("frozen schedule cardinality mismatch")
    ordered = ids.copy()
    random.Random(17).shuffle(ordered)
    return [{"review_id": f"review-{i:02d}", "cell_id": cell} for i, cell in enumerate(ordered, 1)]


def frozen_comparison_plan(protocol):
    """Exact intended matched subsets, not success-only cells."""
    sets = protocol["sets"]
    by_key = {
        (c["case"], c["model_role"], c["architecture"], c["language"]): c for c in protocol["cells"]
    }
    if len(by_key) != 47:
        raise ValueError("frozen cell inventory mismatch")
    specs = [
        ("architecture_A1_vs_A0", "core", ("M0", "A1", "L0"), ("M0", "A0", "L0")),
        ("architecture_A2_vs_A0", "core", ("M0", "A2", "L0"), ("M0", "A0", "L0")),
        ("architecture_A2_vs_A1", "core", ("M0", "A2", "L0"), ("M0", "A1", "L0")),
        ("model_A0", "screen", ("challenger", "A0", "L0"), ("M0", "A0", "L0")),
        ("model_A2", "screen", ("challenger", "A2", "L0"), ("M0", "A2", "L0")),
        (
            "interaction_architecture_challenger",
            "screen",
            ("challenger", "A2", "L0"),
            ("challenger", "A0", "L0"),
        ),
        ("language_original_vs_english", "language", ("M0", "A2", "L2"), ("M0", "A2", "L0")),
        ("language_hybrid_vs_english", "hybrid", ("M0", "A2", "L3"), ("M0", "A2", "L0")),
        ("language_hybrid_vs_original", "hybrid", ("M0", "A2", "L3"), ("M0", "A2", "L2")),
    ]
    return [
        {
            "name": name,
            "set": group,
            "candidate": [by_key[(case, *a)]["cell_id"] for case in sets[group]],
            "baseline": [by_key[(case, *b)]["cell_id"] for case in sets[group]],
        }
        for name, group, a, b in specs
    ]


def score_frozen(ref, protocol, executions, reviews):
    """All 47 planned rows accounted; output remains a diagnostic recommendation."""
    cells = {c["cell_id"]: c for c in protocol["cells"]}
    cases = {c["alias"]: c for c in ref["cases"]}
    if set(executions) - set(cells) or set(reviews) - set(executions):
        raise ValueError("foreign frozen execution/review")
    if set(cases) != set(protocol["sets"]["core"]):
        raise ValueError("reference scope mismatch")
    rows = [
        score_cell(
            cases[c["case"]],
            c,
            executions.get(c["cell_id"], unattempted(c)),
            reviews.get(c["cell_id"]),
        )
        for c in protocol["cells"]
    ]
    results = []
    for comparison in frozen_comparison_plan(protocol):

        def arm(ids):
            return score_arm(
                cases,
                [cells[k] for k in ids],
                {k: executions[k] for k in ids if k in executions},
                {k: reviews[k] for k in ids if k in reviews},
            )

        a = arm(comparison["candidate"])
        b = arm(comparison["baseline"])
        results.append(
            {**comparison, "candidate_score": a, "baseline_score": b, "benefit": compare_arms(a, b)}
        )
    return {
        "contract": "p16-e3-reviewed-comparison-v1",
        "authority": "diagnostic_only",
        "planned_cells": len(rows),
        "recorded_cells": len(executions),
        "reviewed_cells": len(reviews),
        "state_counts": dict(Counter(r["state"] for r in rows)),
        "rows": rows,
        "comparisons": results,
        "new_translation_component_applicable": False,
        "source_review_exposure": "previously_exposed",
        "production_promotion_authorized": False,
    }
