"""Verify private authored source reference draft, emitting hashes and counts only."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from jobhunter.p16_lab import ROOT, checked_path, digest, load_requirements
from jobhunter.p16_lab_a2_context import packet_for_case
from jobhunter.p16_lab_inputs import bind_case

DRAFT = "data/local-acceptance/p16-runtime-qualification/source-reference-draft-20261130.json"
FREEZE = "docs/working-memory/2026-11-27_p16_e2_freeze/E3_REQUIREMENTS_FREEZE.json"


def verify(root: Path = ROOT, relative: str = DRAFT) -> dict:
    freeze, protocol = load_requirements(root)
    path = checked_path(root, relative)
    raw = path.read_bytes()
    draft = json.loads(raw)
    if (
        draft["contract"] != "p16-e3-source-reference-draft-v1"
        or draft["authority"] != "private_reference_draft_pending_adjudication"
        or not draft["source_only_authoring"]
        or draft["fresh_model_outputs_opened"]
        or draft["requirements_sha256"] != digest(checked_path(root, FREEZE).read_bytes())
    ):
        raise ValueError("draft identity or authority mismatch")
    planned = [c for c in protocol["cases"] if c["use"] == "comparative"]
    if [c["alias"] for c in draft["cases"]] != [c["alias"] for c in planned]:
        raise ValueError("reference case set mismatch")
    rows = []
    for case, spec in zip(draft["cases"], planned, strict=True):
        packet = packet_for_case(bind_case(case["alias"], root), "L2")
        if (
            case["source"] != packet["source"]
            or case["packet_sha256"] != packet["packet_sha256"]
            or case["exposure"] != spec["exposure"]
        ):
            raise ValueError("stale reference")
        known = {u["handle"]: u for u in packet["units"]}
        description = {u["handle"] for u in packet["units"] if u["kind"] == "description_group"}
        observed = set()
        ids = set()

        def check_unit(u, *, description_only=False, known=known, description=description):
            if known.get(u["handle"]) != u or (description_only and u["handle"] not in description):
                raise ValueError("reference evidence mismatch")
            return u["handle"]

        for entry in case["assertions"]:
            if (
                entry["id"] in ids
                or not entry["meaning"].strip()
                or entry["status"] != "author_review_pending"
                or not entry["evidence"]
            ):
                raise ValueError("invalid draft assertion")
            ids.add(entry["id"])
            observed.update(check_unit(u, description_only=True) for u in entry["evidence"])
        for k in ("headings", "context"):
            observed.update(check_unit(u, description_only=True) for u in case[k])
        if observed != description:
            raise ValueError("incomplete description inventory")
        if case["metadata"] != [u for u in packet["units"] if u["kind"] == "source_field"]:
            raise ValueError("metadata mismatch")
        if not 5 <= len(case["tasks"]) <= 7:
            raise ValueError("task count outside frozen rubric")
        for task in case["tasks"]:
            if (
                task["id"] in ids
                or not task["question"].strip()
                or not task["answer_key"].strip()
                or not task["evidence"]
            ):
                raise ValueError("invalid task")
            ids.add(task["id"])
            for u in task["evidence"]:
                check_unit(u)
        rows.append(
            {
                "alias": case["alias"],
                "packet_sha256": case["packet_sha256"],
                "exposure": case["exposure"],
                "description_groups": len(description),
                "assertion_units": len(case["assertions"]),
                "assertion_kinds": dict(Counter(a["kind"] for a in case["assertions"])),
                "metadata_units": len(case["metadata"]),
                "tasks": len(case["tasks"]),
            }
        )
    if digest(path.read_bytes()) != digest(raw):
        raise ValueError("draft changed during verification")
    return {
        "authority": "private_draft_identity_only",
        "sha256": digest(raw),
        "cases": rows,
        "assertion_units": sum(r["assertion_units"] for r in rows),
        "tasks": sum(r["tasks"] for r in rows),
        "description_groups": sum(r["description_groups"] for r in rows),
        "metadata_units": sum(r["metadata_units"] for r in rows),
        "independent_adjudication_complete": False,
        "semantic_gold_sealed": False,
        "frozen_design_sha256": freeze["design_inputs_sha256"][
            FREEZE.replace(
                "2026-11-27_p16_e2_freeze/E3_REQUIREMENTS_FREEZE.json",
                "2026-11-26_p16_e2/EVALUATION_RUBRIC_DRAFT.json",
            )
        ],
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, sort_keys=True))
