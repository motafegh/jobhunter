"""Exact arithmetic for reviewed P1.6 comparison metrics.

No automated semantic judgement. This module is not a full evaluation seal
or promotion gate. Missing planned cells retain their frozen denominators.
"""

from __future__ import annotations

from fractions import Fraction
from statistics import median

COUNTS = (
    "ref_supported",
    "ref_total",
    "claim_supported",
    "claim_total",
    "task_correct",
    "task_total",
    "critical",
)


def ratio(n: int, d: int) -> Fraction | None:
    if type(n) is not int or type(d) is not int or not 0 <= n <= d:
        raise ValueError("invalid numerator/denominator")
    return Fraction(n, d) if d else None


def at(value: Fraction | None, percent: int) -> bool:
    return value is not None and value >= Fraction(percent, 100)


def macro(values):
    observed = [x for x in values if x is not None]
    return sum(observed, Fraction()) / len(observed) if observed else None


def _validate_cell(c):
    if set(c) != set(COUNTS) | {"usd"} or type(c["usd"]) is not bool:
        raise ValueError("invalid reviewed cell schema")
    if any(type(c[k]) is not int or c[k] < 0 for k in COUNTS):
        raise ValueError("invalid reviewed count")
    for numerator, denominator in (
        ("ref_supported", "ref_total"),
        ("claim_supported", "claim_total"),
        ("task_correct", "task_total"),
    ):
        ratio(c[numerator], c[denominator])
    if c["usd"] and (
        not c["ref_supported"] or not c["claim_supported"] or not c["task_correct"] or c["critical"]
    ):
        raise ValueError("useful delivery cannot be asserted for empty/critical output")


def score_subset(
    cells, *, hard=0, unresolved=0, groups=None, duties=None, quals=None, ambiguity=None
):
    """Apply the frozen E2 numeric subset to explicitly reviewed count rows."""
    if (
        not cells
        or type(hard) is not int
        or type(unresolved) is not int
        or min(hard, unresolved) < 0
    ):
        raise ValueError("invalid review inventory")
    # The frozen design controls include impossible USD/critical combinations
    # specifically to check critical-error override. Count arithmetic must
    # preserve them, never allow them through the reviewed input adapter.
    for c in cells:
        _validate_cell({**c, "usd": False})
        if type(c["usd"]) is not bool:
            raise ValueError("invalid USD label")
    useful = [c for c in cells if c["usd"]]
    n = len(cells)

    def pooled(a, b):
        return ratio(sum(c[a] for c in cells), sum(c[b] for c in cells))

    def recall(c):
        return ratio(c["ref_supported"], c["ref_total"])

    metrics = {
        "planned": n,
        "usd": len(useful),
        "planned_macro_recall": macro([recall(c) for c in cells]),
        "usd_macro_recall": macro([recall(c) for c in useful]),
        "pooled_precision": pooled("claim_supported", "claim_total"),
        "task_correctness": pooled("task_correct", "task_total"),
    }
    gates = {
        "hard": hard == 0,
        "critical": sum(c["critical"] for c in cells) == 0,
        "adjudication": unresolved == 0,
        "usd": len(useful) >= (4 * n + 4) // 5,
        "precision": at(metrics["pooled_precision"], 95)
        and all(at(ratio(c["claim_supported"], c["claim_total"]), 90) for c in useful),
        "recall": at(metrics["planned_macro_recall"], 80)
        and at(metrics["usd_macro_recall"], 90)
        and all(recall(c) is None or at(recall(c), 80) for c in useful),
        "tasks": at(metrics["task_correctness"], 80)
        and all(at(ratio(c["task_correct"], c["task_total"]), 80) for c in useful),
    }
    for key, pair, threshold in (
        ("groups", groups, 90),
        ("duties", duties, 85),
        ("quals", quals, 85),
        ("ambiguity", ambiguity, 90),
    ):
        gates[key] = True if pair is None else at(ratio(*pair), threshold)
    return {
        "metrics": {k: str(v) if isinstance(v, Fraction) else v for k, v in metrics.items()},
        "gates": gates,
        "pass_subset": all(gates.values()),
    }


def materialize_planned_counts(planned: dict, reviewed: dict) -> tuple[list[dict], list[str]]:
    """Use predeclared case IDs and denominators, never a success-only cohort.

    Planned values contain ref_total/task_total from a separately reviewed
    reference seal. This routine does not establish that seal.
    """
    if not planned or set(reviewed) - set(planned):
        raise ValueError("unexpected case")
    rows = []
    missing = []
    for key, denominators in planned.items():
        if set(denominators) != {"ref_total", "task_total"}:
            raise ValueError("invalid planned denominators")
        if any(type(v) is not int or v < 0 for v in denominators.values()):
            raise ValueError("invalid planned denominator")
        if not 5 <= denominators["task_total"] <= 7:
            raise ValueError("invalid task inventory")
        if key in reviewed:
            c = reviewed[key]
            _validate_cell(c)
            if any(c[k] != v for k, v in denominators.items()):
                raise ValueError("review denominator drift")
        else:
            c = {
                **denominators,
                "ref_supported": 0,
                "claim_supported": 0,
                "claim_total": 0,
                "task_correct": 0,
                "usd": False,
                "critical": 0,
            }
            missing.append(key)
        rows.append(c.copy())
    return rows, missing


def efficiency(pairs) -> bool:
    """Frozen paired useful, measured elapsed-time ratio; not failed speedups."""
    values = []
    for candidate, baseline, useful in pairs:
        if type(useful) is not bool:
            raise ValueError("invalid useful pair label")
        if candidate is not None and (type(candidate) is not int or candidate < 0):
            raise ValueError("invalid candidate measurement")
        if baseline is not None and (type(baseline) is not int or baseline <= 0):
            raise ValueError("invalid baseline measurement")
        if useful and candidate is not None and baseline is not None:
            values.append(Fraction(candidate, baseline))
    return len(values) >= 3 and median(values) <= Fraction(4, 5)
