"""Development-only composition over actual verified A2 records.

Authored review is a separate candidate diagnostic, not semantic acceptance.
Never release an incumbent structural hold or modify the raw candidate.
"""
from __future__ import annotations

from copy import deepcopy

from jobhunter.p16_lab import canonical, digest
from jobhunter.p16_lab_a2_semantic import candidate_view

CONTRACT = "p16-composition-review-v1"
STANCES = {"candidate_consistent", "contradicted", "unsupported", "unresolved"}
BOARD = {"skills", "education", "minimum_experience"}
CHANNELS = ("direct", "context", "counter")


def seal(value):
    return {**value, "review_sha256": digest(canonical(value))}


def binding(packet, scope, raw, record):
    return {
        "packet": packet["packet_sha256"],
        "scope": scope["scope_sha256"],
        "raw": digest(raw),
        "revision": record["revision_sha256"],
    }


def claim_refs(record):
    return {ref: c for c in record["claims"] for ref in c["local_refs"]}


def bind_review(packet, scope, raw, record, notes, relation_notes):
    """Bind authored judgments, not derived or automated semantic labels."""
    units = {u["handle"]: u for u in packet["units"]}
    claims = claim_refs(record)
    relations = {str(r["raw_index"]): r for r in record["relations"]}
    quarantined_claims = {q["ref"] for q in record["quarantine"] if q["kind"] == "statement"}
    quarantined_relations = {
        str(q["index"]) for q in record["quarantine"] if q["kind"] == "relation"
    }
    if set(notes) - set(claims) - quarantined_claims:
        raise ValueError("unknown authored claim")
    if set(relation_notes) - set(relations) - quarantined_relations:
        raise ValueError("unknown authored relation")

    def with_units(note):
        hs = {h for key in CHANNELS for h in note[key]}
        return {
            **deepcopy(note),
            "units": {h: digest(canonical(units[h])) for h in sorted(hs)},
        }

    entries = {
        ref: {
            **with_units(note),
            "claim_id": claims[ref]["claim_id"],
            "content_sha256": claims[ref]["content_sha256"],
        }
        for ref, note in notes.items()
        if ref in claims
    }
    groups = {
        idx: {**with_units(note), "relation_sha256": relations[idx]["relation_sha256"]}
        for idx, note in relation_notes.items()
        if idx in relations
    }
    return seal({
        "contract": CONTRACT,
        "binding": binding(packet, scope, raw, record),
        "claims": entries,
        "relations": groups,
    })


def compose(packet, bound, scope, raw, record, review):
    """Actual A2 verification first, then an explicitly authored review graph."""
    original = candidate_view(packet, bound, scope, raw, record, execution="completed")
    payload = {k: v for k, v in review.items() if k != "review_sha256"}
    if (
        review.get("review_sha256") != digest(canonical(payload))
        or review.get("contract") != CONTRACT
        or review.get("binding") != binding(packet, scope, raw, record)
    ):
        raise ValueError("review binding mismatch")
    units = {u["handle"]: u for u in packet["units"]}
    allowed = set(scope["handles"])
    by_ref = claim_refs(record)
    rels = {str(r["raw_index"]): r for r in record["relations"]}
    if not set(review["claims"]) <= set(by_ref) or not set(review["relations"]) <= set(rels):
        raise ValueError("unknown review identity")

    def claim_node(c):
        return "claim:" + c["claim_id"]

    def relation_node(index):
        return "relation:" + str(index)

    named = {
        **{ref: claim_node(c) for ref, c in by_ref.items()},
        **{
            r["local_ref"]: relation_node(i)
            for i, r in rels.items() if r["local_ref"] is not None
        },
    }

    def resolve(ref):
        return named.get(ref, "missing:" + ref)

    rows = {}
    deps = {}
    reasons = {}

    def evidence(node, obj, note):
        actual = obj["content"]["evidence"]
        row = {
            "direct_citations": [deepcopy(units[h]) for h in actual],
            "context": [],
            "counterevidence": [],
            "review": deepcopy(note),
        }
        if note is None:
            reasons[node].append("review_missing")
            return row
        hs = {h for key in CHANNELS for h in note[key]}
        if (
            note["stance"] not in STANCES
            or any(len(note[k]) != len(set(note[k])) for k in CHANNELS)
            or not hs <= set(units)
            or note["units"] != {h: digest(canonical(units[h])) for h in hs}
            or not note["reason"]
        ):
            raise ValueError("review unit mismatch")
        row["context"] = [deepcopy(units[h]) for h in note["context"]]
        row["counterevidence"] = [deepcopy(units[h]) for h in note["counter"]]
        row["review_outside_scope"] = sorted(hs - allowed)
        if not set(note["direct"]) <= set(actual):
            reasons[node].append("reviewed_direct_evidence_missing")
        if hs - allowed:
            reasons[node].append("review_context_outside_scope")
        if note["stance"] != "candidate_consistent":
            reasons[node].append(note["stance"])
        return row

    for c in record["claims"]:
        node = claim_node(c)
        reasons[node] = []
        deps[node] = []
        alias_rows = {}
        for ref in c["local_refs"]:
            note = review["claims"].get(ref)
            if note is not None:
                if (
                    note["claim_id"] != c["claim_id"]
                    or note["content_sha256"] != c["content_sha256"]
                ):
                    raise ValueError("review claim mismatch")
                for dependency in note["depends_on"]:
                    target = resolve(dependency)
                    if not target.startswith("relation:"):
                        reasons[node].append("missing_review_dependency")
                    deps[node].append(target)
            alias_rows[ref] = evidence(node, c, note)
        rows[node] = {"claim": deepcopy(c), "alias_reviews": alias_rows}
        if c["delivery"] != "unreviewed_proposal":
            reasons[node].append(c["delivery"])
        if all(units[h]["reference"].get("field") in BOARD for h in c["content"]["evidence"]):
            reasons[node].append("board_observation_only")

    directed = {}
    for idx, r in rels.items():
        node = relation_node(idx)
        reasons[node] = []
        deps[node] = []
        note = review["relations"].get(idx)
        if note is not None and note["relation_sha256"] != r["relation_sha256"]:
            raise ValueError("review relation mismatch")
        rows[node] = {"relation": deepcopy(r), **evidence(node, r, note)}
        content = r["content"]
        shape = {
            k: v for k, v in content.items()
            if k in {"type", "members", "from", "to", "scope"}
        }
        if note is not None and note["shape"] != shape:
            reasons[node].append("reviewed_relation_shape_differs")
        if r["consistency"] != "resolved_candidate":
            reasons[node].append("incumbent_unresolved_relation")
        if "members" in content:
            deps[node] = [resolve(ref) for ref in content["members"]]
        else:
            source, target = resolve(content["from"]), resolve(content["to"])
            deps[node] = [source]
            # The target assertion explicitly depends on the directed edge.
            # Do not impose that dependency in the reverse direction.
            if target not in deps:
                reasons[node].append("missing_directed_target")
            else:
                deps[target].append(node)
            directed[node] = target

    # A missing ref remains an unresolved dependency, not an empty/satisfied
    # option. Cycle rejection is a bounded diagnostic, not a repair of A2.
    def visit(node, trail, done):
        if node in trail:
            raise ValueError("cyclic review dependency")
        if node not in deps or node in done:
            return
        for child in deps[node]:
            visit(child, trail | {node}, done)
        done.add(node)

    done = set()
    for node in deps:
        visit(node, set(), done)
    blocked = {node for node, errors in reasons.items() if errors}
    while True:
        new = {
            node for node, children in deps.items()
            if any(child not in deps or child in blocked for child in children)
        } - blocked
        # A directed relation cannot be delivered if its target is unsupported.
        # Propagate that hold to claims relying on the relation, not its source.
        target_holds = {
            node for node, target in directed.items() if target in blocked
        } - blocked
        if not new and not target_holds:
            break
        for node in new:
            reasons[node].append("dependent_review_hold")
        for node in target_holds:
            reasons[node].append("directed_target_held")
        blocked |= new | target_holds

    for node, row in rows.items():
        row.update(
            reasons=list(dict.fromkeys(reasons[node])),
            dependencies=list(dict.fromkeys(deps[node])),
            disposition="held_for_review" if node in blocked else "candidate_only",
            employer_confirmation=False,
        )
    return {
        "contract": CONTRACT,
        "packet": deepcopy(packet),
        "incumbent_view": original,
        "raw_sha256": digest(raw),
        "review_sha256": review["review_sha256"],
        "claims": [rows[claim_node(c)] for c in record["claims"]],
        "relations": [rows[relation_node(i)] for i in rels],
        "quarantine": deepcopy(record["quarantine"]),
        "open_questions": deepcopy(record["open_questions"]),
        "eligibility_summary": None,
        "absence_established": False,
        "employer_confirmation": False,
        "authority": "development_diagnostic_only",
    }
