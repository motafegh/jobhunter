"""Read-only evidence seal for exposed references, evaluator and private delivery."""

from __future__ import annotations

import json
from collections import Counter

from jobhunter.p16_lab import ROOT, canonical, checked_path, digest, file_digest, load_requirements
from jobhunter.p16_lab_a2_aggregate import aggregate_candidate_view
from jobhunter.p16_lab_evaluator import frozen_review_order, score_frozen
from jobhunter.p16_lab_inputs import bind_cell
from jobhunter.p16_lab_reference import load_reference, verify_inherited_review

REFERENCE_SHA = "ddf66687d1b46229212fa746be00a0b57220e0ebe71894d5f712814f6dd5ffed"
INHERITED_SHA = "11b2ebd51749eb8ad5b44d0862a5e7eeb4d13db57c6830a6ca8c23d47cb800d9"


def verify(root=ROOT):
    _, protocol = load_requirements(root)
    ref, reference = load_reference(root, expected_sha256=REFERENCE_SHA)
    inherited = verify_inherited_review(
        ref, REFERENCE_SHA, expected_sha256=INHERITED_SHA, root=root
    )
    empty = score_frozen(ref, protocol, {}, {})
    assert empty["state_counts"] == {"not_attempted": 47}
    assert empty["recorded_cells"] == empty["reviewed_cells"] == 0
    mask = frozen_review_order(protocol)
    assert len({x["cell_id"] for x in mask}) == 47
    assert mask == frozen_review_order(protocol)
    rows = []
    for cell in protocol["cells"]:
        if cell["architecture"] != "A2":
            continue
        spec, bound = bind_cell(cell["cell_id"], root)
        assert spec == cell
        run_id = f"e31b-20261129-schedule-final-{cell['ordinal']:02d}"
        path = checked_path(root, f"data/local-acceptance/p16-evolution-e3/{run_id}")

        def read(name, path=path):
            return json.loads(checked_path(path, name).read_bytes())

        manifest = read("a2-manifest.json")
        for entry in manifest["files"]:
            assert file_digest(checked_path(path, entry["name"])) == entry["sha256"]
        assert manifest["actual_experiment_cell"] is False
        requests = read("a2-plan.json")["requests"]
        if (path / "a2-repair-plan.json").exists():
            requests.append(read("a2-repair-plan.json")["request"])
        records, raw = [], []
        for n in range(1, manifest["recorded"] + 1):
            prefix = f"a2-{n:02d}"
            records.append(read(prefix + "-candidate.json"))
            file = checked_path(path, prefix + "-assistant.bin")
            raw.append(file.read_bytes() if file.exists() else None)
        view = aggregate_candidate_view(
            read("a2-packet.json"),
            bound,
            records,
            requests,
            raw,
            read("a2-aggregate.json"),
            run_id=run_id,
            repair=manifest["repair"],
        )
        assert view["source"] == read("a2-original.json")
        assert view["authority"] == "candidate_only"
        assert not view["whole_candidate_established"] and not view["absence_established"]
        assert view["eligibility_summary"] is None
        assert len(view["proposals"]) == manifest["visible_proposals"]
        rows.append(
            {
                "cell_id": cell["cell_id"],
                "delivery": view["delivery"],
                "visible_proposals": len(view["proposals"]),
                "view_sha256": digest(canonical(view)),
                "aggregate_sha256": view["aggregate_sha256"],
            }
        )
    assert len(rows) == 24
    return {
        "authority": "exposed_reference_and_offline_implementation_only",
        "reference": reference,
        "inherited_review": inherited,
        "empty_evaluation_sha256": digest(canonical(empty)),
        "planned_cells": 47,
        "actual_experiment_cells_executed": 0,
        "comparisons": [
            {"name": c["name"], "planned_pairs": len(c["candidate"])} for c in empty["comparisons"]
        ],
        "review_order_sha256": digest(canonical(mask)),
        "delivery_counts": dict(Counter(r["delivery"] for r in rows)),
        "views": rows,
        "implementation_sha256": {
            name: file_digest(root / "src/jobhunter" / name)
            for name in (
                "p16_lab_reference.py",
                "p16_lab_evaluator.py",
                "p16_lab_scoring.py",
                "p16_lab_a2_aggregate.py",
                "p16_lab_context_admission.py",
            )
        },
        "live_execution_authorized": False,
        "new_model_requests": 0,
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, sort_keys=True))
