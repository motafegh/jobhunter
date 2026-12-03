"""Fabricated mock A2 responses and development-only evidence review.

The incumbent validates association/structure, not entailment. This report
binds explicitly authored review judgments to one exact response. It neither
automates natural-language truth nor modifies the incumbent candidate view.
"""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace

from p16_segmentation_replay import fabricate
from test_p16_lab_a2_context import fixture

from jobhunter.jobinja_detail_service import _semantic_sha256
from jobhunter.p16_lab import canonical, digest
from jobhunter.p16_lab_a2_context import packet_for_case
from jobhunter.p16_lab_a2_semantic import candidate_view, reconcile_response, request_scope

BOARD_FIELDS = frozenset({"skills", "minimum_experience", "education"})
STANCES = frozenset({"candidate_consistent", "contradicted", "unsupported", "unresolved"})
CONTRACT = "p16-development-mock-review-v1"


def mock_case(language="en"):
    """Build raw source and response separately from source-first review notes."""
    if language == "en":
        title, duty, neg, skill, intro, option1, option2, unknown = (
            "Qualifications",
            "Maintain API services",
            "A degree is not required",
            "Go is useful but not required",
            "Either of the following is sufficient",
            "Security certificate",
            "Equivalent practical knowledge",
            "Final team assignment will be discussed",
        )
    else:
        title, duty, neg, skill, intro, option1, option2, unknown = (
            "شرایط احراز",
            "نگهداری سرویس‌های API",
            "داشتن مدرک دانشگاهی الزامی نیست",
            "آشنایی با Go مزیت است و الزامی نیست",
            "یکی از گزینه‌های زیر کافی است",
            "گواهینامه امنیت",
            "دانش عملی معادل",
            "تیم نهایی بعداً مشخص می‌شود",
        )
    ad = fabricate(
        "mock-" + language,
        language,
        [
            ("Responsibilities" if language == "en" else "وظایف اصلی", [(duty, "duty", "na")]),
            (
                title,
                [
                    (neg, "qualification", "nonrequired"),
                    (skill, "qualification", "nonrequired"),
                    (intro, "qualification", "unresolved"),
                    (option1, "qualification", "unresolved"),
                    (option2, "qualification", "unresolved"),
                ],
            ),
            (
                "About the role" if language == "en" else "درباره موقعیت",
                [(unknown, "unknown", "unresolved")],
            ),
        ],
    )
    base = fixture(native=language == "en")
    fields = {
        **base.source.fields,
        "description": ad["description"],
        "skills": ["Go"],
        "education": "University degree",
        "minimum_experience": "5 years",
        "language": language,
    }
    source = replace(
        base.source,
        source_job_id=ad["id"],
        fields=fields,
        source_language=language,
        semantic_sha256=_semantic_sha256(fields),
    )
    raw_html = (
        '<script type="application/ld+json">'
        + json.dumps({"@type": "JobPosting", "description": ad["markup"]}, ensure_ascii=False)
        + "</script>"
    ).encode()
    # L2 never consumes a projection; preserve no translation authority.
    bound = replace(base, source=source, raw_html=raw_html, original_html_sha256=digest(raw_html))
    packet = packet_for_case(bound, "L2")
    scope = request_scope(
        packet,
        bound,
        language="L2",
        run_id="fabricated-" + language,
        request_ordinal=1,
        handles=[u["handle"] for u in packet["units"]],
    )
    handles = {}
    for key, text in [
        ("duty", duty),
        ("negative", neg),
        ("skill", skill),
        ("intro", intro),
        ("one", option1),
        ("two", option2),
        ("unknown", unknown),
    ]:
        matches = [
            u["handle"]
            for u in packet["units"]
            if u["kind"] == "description_group" and u["value"] == text
        ]
        assert len(matches) == 1
        handles[key] = matches[0]
    for key in ("skills", "education", "minimum_experience"):
        matches = [u["handle"] for u in packet["units"] if u["reference"].get("field") == key]
        assert len(matches) == 1
        handles[key] = matches[0]
    return packet, bound, scope, handles


def proposals(h, mode):
    def claim(ref, meaning, keys, basis="explicit", **kw):
        return {
            "ref": ref,
            "meaning": meaning,
            "evidence": [h[k] for k in keys],
            "basis": basis,
            **kw,
        }

    safe = claim("duty", "Maintain API services", ["duty"], roles=["work"])
    if mode == "conflicts":
        return {
            "statements": [
                safe,
                claim("tag", "Go is required", ["skills"], strength="required"),
                claim(
                    "degree", "Degree is mandatory", ["education", "negative"], strength="required"
                ),
                claim("lost_negation", "Degree is mandatory", ["negative"], strength="required"),
                claim("mixed_skill", "Go is mandatory", ["skills", "skill"], strength="required"),
                claim(
                    "experience",
                    "Five years of paid API work required",
                    ["minimum_experience", "duty"],
                    strength="required",
                ),
                claim(
                    "metadata_only",
                    "Five years is mandatory",
                    ["minimum_experience"],
                    strength="required",
                ),
                claim(
                    "unknown",
                    "Team assignment is undecided",
                    ["unknown"],
                    basis="unresolved",
                    open_questions=["Which team?"],
                ),
                claim(
                    "unknown_overclaim",
                    "Assigned to security team",
                    ["unknown"],
                    strength="required",
                ),
            ],
            "open_questions": ["Does board minimum describe the actual role?"],
        }
    if mode in {"partial", "relation_partial", "complete", "broken"}:
        other = claim(
            "two", "Equivalent practical knowledge", ["one"] if mode == "partial" else ["two"]
        )
        return {
            "statements": [safe, claim("one", "Security certificate", ["one"]), other],
            "relations": [
                {
                    "ref": "route",
                    "type": "eligibility_any_of",
                    "members": ["one", "missing" if mode == "broken" else "two"],
                    "evidence": [
                        h[k]
                        for k in (
                            ["intro", "one"]
                            if mode in {"partial", "relation_partial"}
                            else ["intro", "one", "two"]
                        )
                    ],
                }
            ],
        }
    if mode == "unknown":
        return {
            "statements": [
                safe,
                claim("unknown", "Team assignment unresolved", ["unknown"], basis="unresolved"),
            ],
            "open_questions": ["Which team?"],
        }
    raise ValueError("unknown fixture mode")


def authored_review(h, mode):
    """Explicit source-first judgments, not derived from reconciled labels.

    Each entry specifies the relevant review context and the exact expected
    minimum claim evidence. Counterevidence is kept separate from citations.
    """

    def row(stance, relevant, required, reason):
        return {
            "stance": stance,
            "review_handles": [h[k] for k in relevant],
            "required_handles": [h[k] for k in required],
            "reason": reason,
        }

    notes = {"duty": row("candidate_consistent", ["duty"], ["duty"], "Assigned action only.")}
    if mode == "conflicts":
        notes.update(
            {
                "tag": row(
                    "contradicted",
                    ["skills", "skill"],
                    ["skill"],
                    "Board tag exists; description explicitly does not require Go.",
                ),
                "degree": row(
                    "contradicted",
                    ["education", "negative"],
                    ["negative"],
                    "Board education field and explicit description negation differ.",
                ),
                "lost_negation": row(
                    "contradicted",
                    ["negative"],
                    ["negative"],
                    "Claim reverses explicit nonrequirement.",
                ),
                "mixed_skill": row(
                    "contradicted",
                    ["skills", "skill"],
                    ["skill"],
                    "Adding board tag does not override negation.",
                ),
                "experience": row(
                    "unsupported",
                    ["minimum_experience", "duty"],
                    ["duty"],
                    "Board minimum and duty do not establish paid experience policy.",
                ),
                "metadata_only": row(
                    "unsupported",
                    ["minimum_experience"],
                    [],
                    "Board field observation only, no employer confirmation.",
                ),
                "unknown": row("unresolved", ["unknown"], ["unknown"], "Team unspecified."),
                "unknown_overclaim": row(
                    "unsupported", ["unknown"], ["unknown"], "Team assignment not yet specified."
                ),
            }
        )
    elif mode in {"partial", "relation_partial", "complete", "broken"}:
        notes["one"] = row("candidate_consistent", ["intro", "one"], ["one"], "Exact first option.")
        notes["two"] = row(
            "candidate_consistent", ["intro", "two"], ["two"], "Exact second option."
        )
    else:
        notes["unknown"] = row("unresolved", ["unknown"], ["unknown"], "Team unspecified.")
    return notes


def bind_review(packet, record, notes):
    """Bind authored review to the actual exact candidate revision and units."""
    units = {u["handle"]: u for u in packet["units"]}
    by_ref = {ref: c for c in record["claims"] for ref in c["local_refs"]}
    entries = []
    for ref, note in notes.items():
        c = by_ref[ref]
        entries.append(
            {
                "ref": ref,
                "claim_id": c["claim_id"],
                "content_sha256": c["content_sha256"],
                **deepcopy(note),
                "unit_sha256": {h: digest(canonical(units[h])) for h in note["review_handles"]},
            }
        )
    review = {
        "contract": CONTRACT,
        "packet_sha256": packet["packet_sha256"],
        "raw_sha256": record["raw_sha256"],
        "revision_sha256": record["revision_sha256"],
        "entries": entries,
        "authority": "authored_development_review_only",
    }
    return {**review, "review_sha256": digest(canonical(review))}


def report(packet, bound, scope, raw, record, review=None):
    """Read-only reviewed diagnostic; no semantic acceptance, no candidate edit."""
    original = candidate_view(packet, bound, scope, raw, record, execution="completed")
    units = {u["handle"]: u for u in packet["units"]}
    by_ref = {ref: c for c in record["claims"] for ref in c["local_refs"]}
    by_id = {c["claim_id"]: c for c in record["claims"]}
    entries = {}
    if review is not None:
        expected = {k: v for k, v in review.items() if k != "review_sha256"}
        if (
            review["review_sha256"] != digest(canonical(expected))
            or review["contract"] != CONTRACT
            or review["authority"] != "authored_development_review_only"
            or review["packet_sha256"] != packet["packet_sha256"]
            or review["raw_sha256"] != record["raw_sha256"]
            or review["revision_sha256"] != record["revision_sha256"]
        ):
            raise ValueError("review binding mismatch")
        for entry in review["entries"]:
            ref = entry["ref"]
            c = by_ref.get(ref)
            hs = entry["review_handles"]
            required = entry["required_handles"]
            if (
                ref in entries
                or c is None
                or c["claim_id"] != entry["claim_id"]
                or c["content_sha256"] != entry["content_sha256"]
                or entry["stance"] not in STANCES
                or not hs
                or len(set(hs)) != len(hs)
                or not set(hs) <= set(scope["handles"])
                or not set(required) <= set(hs)
                or entry["unit_sha256"] != {h: digest(canonical(units[h])) for h in hs}
                or not entry["reason"]
            ):
                raise ValueError("review entry mismatch")
            entries[ref] = entry
    rows = []
    blocked = set()
    for c in record["claims"]:
        evidence = c["content"]["evidence"]
        reasons = []
        if c["delivery"] != "unreviewed_proposal":
            reasons.append(c["delivery"])
        notes = [entries.get(ref) for ref in c["local_refs"]]
        for note in notes:
            if note is None:
                reasons.append("semantic_review_missing")
                continue
            if note["stance"] != "candidate_consistent":
                reasons.append(note["stance"])
            if not set(note["required_handles"]) <= set(evidence):
                reasons.append("reviewed_evidence_incomplete")
        if all(units[h]["reference"].get("field") in BOARD_FIELDS for h in evidence):
            reasons.append("board_observation_only")
        if reasons:
            blocked.add(c["claim_id"])
        rows.append(
            {
                "claim": deepcopy(c),
                "review": deepcopy(notes),
                "review_context": [
                    deepcopy(units[h])
                    for h in dict.fromkeys(
                        h for note in notes if note is not None for h in note["review_handles"]
                    )
                ],
                "evidence": [deepcopy(units[h]) for h in evidence],
                "reasons": list(dict.fromkeys(reasons)),
            }
        )
    # Diagnostic association check only: relation evidence need not duplicate
    # every leaf in general. Missing direct linkage is a review dependency,
    # never proof the employer's actual Boolean policy is false.
    relations = []
    for rel in record["relations"]:
        missing = [
            cid
            for cid in rel["claim_ids"]
            if not set(by_id[cid]["content"]["evidence"]) & set(rel["content"]["evidence"])
        ]
        reasons = []
        if missing:
            reasons.append("relation_leaf_association_review")
        if rel["consistency"] != "resolved_candidate":
            reasons.append("incumbent_unresolved_relation")
        if reasons and rel["content"].get("members") is not None:
            blocked.update(rel["claim_ids"])
        relations.append(
            {
                "relation": deepcopy(rel),
                "missing_direct_leaf_associations": missing,
                "reasons": reasons,
            }
        )
    changed = True
    while changed:
        before = set(blocked)
        for row in relations:
            rel = row["relation"]
            if rel["content"].get("members") is not None and set(rel["claim_ids"]) & blocked:
                blocked.update(rel["claim_ids"])
            elif (
                rel["content"].get("from") in by_ref
                and rel["content"].get("to") in by_ref
                and by_ref[rel["content"]["from"]]["claim_id"] in blocked
            ):
                blocked.add(by_ref[rel["content"]["to"]]["claim_id"])
        changed = before != blocked
    for row in rows:
        held = row["claim"]["claim_id"] in blocked
        if held and not row["reasons"]:
            row["reasons"].append("dependent_review_hold")
        row["disposition"] = "held_for_review" if held else "reviewed_candidate_only"
        row["employer_confirmation"] = False
    for row in relations:
        row["disposition"] = (
            "held_for_review"
            if row["reasons"] or set(row["relation"]["claim_ids"]) & blocked
            else "candidate_relation_only"
        )
    return {
        "contract": CONTRACT,
        "source": original["source"],
        "incumbent_view": original,
        "raw_sha256": digest(raw),
        "review_sha256": review["review_sha256"] if review else None,
        "claims": rows,
        "relations": relations,
        "quarantine": deepcopy(record["quarantine"]),
        "open_questions": deepcopy(record["open_questions"]),
        "eligibility_summary": None,
        "employer_confirmation": False,
        "absence_established": False,
        "authority": "development_diagnostic_only",
    }


def execute(language, mode):
    packet, bound, scope, h = mock_case(language)
    raw = canonical(proposals(h, mode))
    r = reconcile_response(packet, bound, scope, raw, execution="completed")
    review = bind_review(packet, r, authored_review(h, mode))
    diagnostic = report(packet, bound, scope, raw, r, review)
    return packet, bound, scope, raw, r, review, diagnostic
