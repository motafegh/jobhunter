"""Source-first diagnostic reference validation. Hashes do not certify meaning."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from jobhunter.p16_lab import ROOT, canonical, checked_path, digest, load_requirements
from jobhunter.p16_lab_a2_context import packet_for_case
from jobhunter.p16_lab_inputs import bind_case

REFERENCE = (
    "data/local-acceptance/p16-runtime-qualification/source-reference-reviewed-20261130.json"
)
DRAFT = "data/local-acceptance/p16-runtime-qualification/source-reference-draft-20261130.json"
FREEZE = "docs/working-memory/2026-11-27_p16_e2_freeze/E3_REQUIREMENTS_FREEZE.json"
REFERENCE_CONTRACT = "p16-e3-reference-author-reviewed-v1"


def validate_case(case, packet):
    if case["source"] != packet["source"] or case["packet_sha256"] != packet["packet_sha256"]:
        raise ValueError("reference source identity mismatch")
    known = {u["handle"]: u for u in packet["units"]}
    description = {u["handle"] for u in packet["units"] if u["kind"] == "description_group"}
    seen = set()
    inventory = set()

    def check(u):
        if known.get(u["handle"]) != u:
            raise ValueError("foreign, stale or altered evidence")
        return u["handle"]

    for key in ("assertions", "relations", "ambiguity_targets", "tasks"):
        for row in case[key]:
            if (
                not row["id"].startswith(case["alias"] + "-")
                or row["id"] in seen
                or not row["evidence"]
            ):
                raise ValueError("invalid or duplicate reference ID")
            seen.add(row["id"])
            handles = {check(u) for u in row["evidence"]}
            if len(handles) != len(row["evidence"]):
                raise ValueError("duplicate evidence in reference")
            if key == "assertions":
                if (
                    row["state"] != "definite"
                    or not row["meaning"].strip()
                    or not row["roles"]
                    or not row["inclusion_rationale"]
                    or not row["scope"]
                    or not row["obligation"]
                    or not row["severity"]
                ):
                    raise ValueError("incomplete definite reference")
                if row["basis"] == "board_observation":
                    if (
                        row["roles"] != ["board"]
                        or row["obligation"] != "board_metadata_only"
                        or handles & description
                    ):
                        raise ValueError("board authority mismatch")
                elif row["basis"] != "explicit_original" or not handles & description:
                    raise ValueError("original assertion has no original prose")
                inventory.update(handles & description)
            elif key == "tasks":
                if (
                    row["state"] != "reviewed_source_first"
                    or not row["question"].strip()
                    or not row["answer_key"].strip()
                    or row["whole_source_check"] is not True
                ):
                    raise ValueError("unreviewed task")
            else:
                expected = "definite" if key == "relations" else "expected_qualified_response"
                if (
                    row["state"] != expected
                    or not row["meaning"].strip()
                    or not row["review_reason"]
                ):
                    raise ValueError("invalid relation/ambiguity target")
    for key in ("headings", "context"):
        for u in case[key]:
            handle = check(u)
            if handle not in description or handle in inventory:
                raise ValueError("duplicate or non-description context classification")
            inventory.add(handle)
    if inventory != description:
        raise ValueError("description inventory incomplete")
    if case["metadata_inventory"] != [u for u in packet["units"] if u["kind"] == "source_field"]:
        raise ValueError("metadata inventory mismatch")
    if not 5 <= len(case["tasks"]) <= 7:
        raise ValueError("task count outside rubric")
    if not isinstance(case["reviewer_unresolved"], list):
        raise ValueError("missing adjudication inventory")
    return {
        "alias": case["alias"],
        "case_sha256": digest(canonical(case)),
        "packet_sha256": packet["packet_sha256"],
        "description_groups": len(description),
        "assertions": len(case["assertions"]),
        "roles": dict(Counter(role for a in case["assertions"] for role in a["roles"])),
        "relations": len(case["relations"]),
        "ambiguity_targets": len(case["ambiguity_targets"]),
        "tasks": len(case["tasks"]),
        "metadata_units": len(case["metadata_inventory"]),
        "reviewer_unresolved": len(case["reviewer_unresolved"]),
    }


def load_reference(root: Path = ROOT, relative: str = REFERENCE, *, expected_sha256: str):
    """Reconstruct exact frozen originals and verify private reviewed reference digest."""
    freeze, protocol = load_requirements(root)
    path = checked_path(root, relative)
    raw = path.read_bytes()
    if digest(raw) != expected_sha256:
        raise ValueError("unsealed reference revision")
    ref = json.loads(raw)
    if (
        ref["contract"] != REFERENCE_CONTRACT
        or ref["authority"] != "exposed_source_first_diagnostic_reference"
        or ref["reviewer_class"] != "assistant_prior_context_exposed"
        or ref["independent"] is not False
        or ref["fresh_comparative_outputs_opened"] is not False
        or ref["requirements_sha256"] != digest(checked_path(root, FREEZE).read_bytes())
        or ref["predecessor_sha256"] != digest(checked_path(root, DRAFT).read_bytes())
    ):
        raise ValueError("reference lineage/authority invalid")
    planned = [c for c in protocol["cases"] if c["use"] == "comparative"]
    if [c["alias"] for c in ref["cases"]] != [c["alias"] for c in planned]:
        raise ValueError("reference cohort drift")
    rows = []
    for case, spec in zip(ref["cases"], planned, strict=True):
        if case["exposure"] != spec["exposure"]:
            raise ValueError("exposure mismatch")
        packet = packet_for_case(bind_case(case["alias"], root), "L2")
        rows.append(validate_case(case, packet))
    if digest(path.read_bytes()) != expected_sha256:
        raise ValueError("reference changed during validation")
    return ref, {
        "reference_sha256": expected_sha256,
        "predecessor_sha256": ref["predecessor_sha256"],
        "reviewer_class": ref["reviewer_class"],
        "independent": False,
        "authority": ref["authority"],
        "cases": rows,
        "totals": {
            k: sum(r[k] for r in rows)
            for k in (
                "description_groups",
                "assertions",
                "relations",
                "ambiguity_targets",
                "tasks",
                "metadata_units",
                "reviewer_unresolved",
            )
        },
        "rubric_sha256": freeze["design_inputs_sha256"][
            "docs/working-memory/2026-11-26_p16_e2/EVALUATION_RUBRIC_DRAFT.json"
        ],
    }


INHERITED_REVIEW = (
    "data/local-acceptance/p16-runtime-qualification/inherited-v2-fidelity-review-20261130.json"
)


def verify_inherited_review(ref, reference_sha256, *, expected_sha256, root=ROOT):
    """Check original/material IDs and whole frozen English field identity."""
    _, protocol = load_requirements(root)
    path = checked_path(root, INHERITED_REVIEW)
    raw = path.read_bytes()
    if digest(raw) != expected_sha256:
        raise ValueError("unsealed inherited review")
    review = json.loads(raw)
    if (
        review["contract"] != "p16-e3-inherited-v2-fidelity-review-v1"
        or review["reference_sha256"] != reference_sha256
        or review["independent"] is not False
        or review["reviewer_class"] != "assistant_prior_context_exposed"
        or review["new_translation_generated"] is not False
        or review["exact_translated_child_alignment_claimed"] is not False
    ):
        raise ValueError("inherited review identity/authority mismatch")
    if [r["alias"] for r in review["cases"]] != protocol["sets"]["language"]:
        raise ValueError("language subset mismatch")
    cases = {c["alias"]: c for c in ref["cases"]}
    rows = []
    for row in review["cases"]:
        c = cases[row["alias"]]
        b = bind_case(row["alias"], root)
        if (
            row["case_sha256"] != digest(canonical(c))
            or row["projection_id"] != b.projection.id
            or row["projection_sha256"] != b.projection.translation_sha256
        ):
            raise ValueError("stale inherited review")
        by_id = {a["id"]: a for a in c["assertions"]}
        if len(row["references"]) != len(by_id) or {a["id"] for a in row["references"]} != set(
            by_id
        ):
            raise ValueError("translation review inventory incomplete")
        for a in row["references"]:
            if (
                a["state"]
                not in {"preserved_complete", "partial", "changed", "uncertain", "omitted"}
                or not a["reason"].strip()
                or type(a["critical_inherited_change"]) is not bool
                or (a["critical_inherited_change"] and a["state"] == "preserved_complete")
            ):
                raise ValueError("invalid translation verdict")
            fields = sorted(
                {u["reference"].get("field", "description") for u in by_id[a["id"]]["evidence"]}
            )
            expected = [
                {
                    "field": f,
                    "value_sha256": digest(canonical(b.projection.fields[f])),
                    "association": "native_exact_description"
                    if f == "description" and b.source.fields[f] == b.projection.fields[f]
                    else "field_only",
                }
                for f in fields
            ]
            if a["projection_fields"] != expected:
                raise ValueError("translation review field identity mismatch")
        rows.append(
            {
                "alias": row["alias"],
                "projection_sha256": row["projection_sha256"],
                "states": dict(Counter(a["state"] for a in row["references"])),
                "critical_inherited_changes": sum(
                    a["critical_inherited_change"] for a in row["references"]
                ),
            }
        )
    if digest(path.read_bytes()) != expected_sha256:
        raise ValueError("inherited review changed")
    totals = Counter()
    for row in rows:
        totals.update(row["states"])
    return {
        "review_sha256": expected_sha256,
        "reference_sha256": reference_sha256,
        "rows": rows,
        "states": dict(totals),
        "total": sum(totals.values()),
        "critical_inherited_changes": sum(r["critical_inherited_changes"] for r in rows),
        "new_translation_component_applicable": False,
        "authority": "exposed_source_first_inherited_translation_review",
    }
