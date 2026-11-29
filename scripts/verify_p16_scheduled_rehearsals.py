"""Run isolated adapter rehearsals for the exact frozen schedule, never live.

Requires private frozen inputs. Emits hashes/counts only; no source or completion
text leaves the private run directories. Stops on first unverified child.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter

from jobhunter.p16_lab import ROOT, checked_path, file_digest, load_requirements
from jobhunter.p16_lab_provider_worker import rehearse_provider


def verify(prefix, root=ROOT):
    _, protocol = load_requirements(root)
    rows = []
    for cell in protocol["cells"]:
        run_id = f"{prefix}-{cell['ordinal']:02d}"
        result = rehearse_provider(root, run_id, "scheduled:" + cell["cell_id"])
        if result["status"] != "child_completed":
            raise RuntimeError(f"unverified rehearsal: {cell['cell_id']}: {result['status']}")
        report = result["child"]
        path = checked_path(root, f"data/local-acceptance/p16-evolution-e3/{run_id}")
        binding = json.loads((path / "scheduled-binding.json").read_bytes())
        receipt = json.loads((path / "receipt.json").read_bytes())
        record = json.loads((path / "scheduled-result.json").read_bytes())
        assert report["denied_operations"] == receipt["actual_experiment_cells_executed"] == 0
        assert result["journal"]["sealed"] and not result["journal"]["outstanding_reservations"]
        rows.append(
            {
                "cell_id": cell["cell_id"],
                "architecture": cell["architecture"],
                "language": cell["language"],
                "role": binding["model_role"],
                "conditional": cell["conditional_interaction"],
                "fixture_kind": record["fixture_kind"],
                "stopped": report["stopped"],
                "error_type": report["error_type"],
                "generation": report["generation_reservations"],
                "control": report["control_reservations"],
                "a1_summary": report["a1_result"],
                "a2_summary": report["a2_result"],
                "binding_sha256": file_digest(path / "scheduled-binding.json"),
                "result_sha256": file_digest(path / "scheduled-result.json"),
                "receipt_sha256": file_digest(path / "receipt.json"),
                "journal_sha256": file_digest(path / "dispatch.jsonl"),
                "run_id": run_id,
            }
        )
        print(
            f"{cell['ordinal']:02d}/47 {cell['cell_id']}: verified, stopped={report['stopped']}",
            file=__import__("sys").stderr,
            flush=True,
        )
    assert len(rows) == 47
    return {
        "authority": "offline_adapter_rehearsal_only",
        "actual_experiment_cells_executed": 0,
        "actual_model_calls": 0,
        "rows": rows,
        "counts": dict(Counter(r["architecture"] for r in rows)),
        "completed": sum(not r["stopped"] for r in rows),
        "stopped": sum(r["stopped"] for r in rows),
        "generation": sum(r["generation"] for r in rows),
        "control": sum(r["control"] for r in rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("prefix")
    args = parser.parse_args()
    print(json.dumps(verify(args.prefix), indent=2, sort_keys=True))
