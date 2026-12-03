"""Actual A2 packet/reconciliation integration, fictional sources only."""
from __future__ import annotations

import html
import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest
from p16_composition_review import bind_review, compose, seal
from p16_mock_semantic_review import bind_review as old_bind
from p16_mock_semantic_review import report as old_report

from jobhunter.jobinja_detail_service import _semantic_sha256
from jobhunter.jobinja_details import _strip_html
from jobhunter.p16_lab import canonical, digest
from jobhunter.p16_lab_a2_context import packet_for_case
from jobhunter.p16_lab_a2_semantic import reconcile_response, request_scope
from jobhunter.p16_lab_inputs import BoundCase, projection_digest
from jobhunter.translation_store import TranslationArtifact, TranslationSourceVersion

FIXTURE = Path(__file__).parent / "fixtures/p16_composition/expectations.json"
FIXTURE_SHA = "a22e46115fc18f4d7c26b5b726863fbe1e5902dbc9373830e136356104dc4f7b"
DATA = json.loads(FIXTURE.read_bytes())


def setup(base, *, revision=1, excluded=()):
    markup = "<ul>" + "".join(
        "<li>" + html.escape(v) + "</li>" for v in base["original"].values()
    ) + "</ul>"
    raw_html = (
        '<script type="application/ld+json">'
        + json.dumps({"@type": "JobPosting", "description": markup}, ensure_ascii=False)
        + "</script>"
    ).encode()
    lang = "fa" if "projection" in base else "en"
    fields = {
        "description": _strip_html(markup),
        "title": "Fabricated role",
        "company_description": "Fictional employer",
        "language": lang,
        "parser_version": "jobinja-detail-v2",
        **base.get("board", {}),
    }
    if isinstance(fields.get("skills"), str):
        fields["skills"] = [fields["skills"]]
    source = TranslationSourceVersion("fabricated-composition", revision,
                                      _semantic_sha256(fields), lang, fields)
    english = {**fields, "description": base.get("projection", fields["description"])}
    projection = TranslationArtifact(
        revision, source.source_job_id, revision, source.semantic_sha256, lang, "en",
        "fabricated", "fabricated", "english-projection-v2", english,
        english["description"], {"description": "translated" if lang == "fa" else "native"},
        int(lang == "fa"), int(lang == "en"), "", "fixture",
    )
    projection = replace(projection, translation_sha256=projection_digest(projection))
    bound = BoundCase("F", "fabricated", "a" * 64, "b" * 64, source, projection,
                      digest(raw_html), raw_html)
    language = "L3" if lang == "fa" else "L2"
    packet = packet_for_case(bound, language)
    h = {}
    for name, value in base["original"].items():
        units = [
            u for u in packet["units"]
            if u["representation"] == "original" and u["kind"] == "description_group"
            and u["value"] == value
        ]
        assert len(units) == 1
        u = units[0]
        ref = u["reference"]
        assert fields["description"][ref["char_start"]:ref["char_end"]] == value
        assert fields["description"].encode()[ref["utf8_start"]:ref["utf8_end"]] == value.encode()
        h[name] = u["handle"]
    for field in base.get("board", {}):
        h[field] = next(
            u["handle"] for u in packet["units"]
            if u["representation"] == "original" and u["reference"].get("field") == field
        )
    if lang == "fa":
        unit = next(u for u in packet["units"] if u["kind"] == "description_field")
        assert unit["association"] == "verified_field_only_unaligned"
        assert unit["value"] == base["projection"]
        h["translation"] = unit["handle"]
    scope = request_scope(
        packet, bound, language=language, run_id="fabricated-composition",
        request_ordinal=1, handles=[
            u["handle"] for u in packet["units"] if u["handle"] not in {h[k] for k in excluded}
        ],
    )
    return packet, bound, scope, h


def authored(base, h):
    def handles(names):
        return [h[n] for n in names]

    statements = []
    notes = {}
    for ref, meaning in base["claim_meanings"].items():
        direct = handles(base["direct"][ref])
        statements.append({
            "ref": ref, "meaning": meaning, "evidence": direct, "basis": "explicit",
        })
        extra = base.get("review", {}).get(ref, {})
        notes[ref] = {
            "direct": direct, "context": handles(extra.get("context", [])),
            "counter": handles(extra.get("counter", [])),
            "stance": extra.get("stance", "candidate_consistent"),
            "depends_on": ["o"] if ref == "p" else [],
            "reason": base["rationale"],
        }
    relations = []
    reviews = {}
    for ref, rel in base.get("relations", {}).items():
        shape = {"type": rel["type"], "members": rel["members"]}
        direct = handles(rel["direct"])
        reviews[str(len(relations))] = {
            "shape": shape, "direct": direct, "context": [], "counter": [],
            "stance": "candidate_consistent", "reason": base["rationale"],
        }
        relations.append({"ref": ref, **shape, "evidence": direct})
    return statements, relations, notes, reviews


def apply(inputs, statements, relations, notes, reviews):
    packet, bound, scope, _ = inputs
    raw = canonical({"statements": statements, "relations": relations})
    record = reconcile_response(packet, bound, scope, raw, execution="completed")
    review = bind_review(packet, scope, raw, record, notes, reviews)
    result = compose(packet, bound, scope, raw, record, review)
    assert result["packet"] == packet
    assert result["quarantine"] == record["quarantine"]
    assert [r["claim"] for r in result["claims"]] == record["claims"]
    assert result["eligibility_summary"] is None and not result["employer_confirmation"]
    assert all(
        r["disposition"] == "held_for_review"
        for r in result["claims"] if r["claim"]["delivery"] != "unreviewed_proposal"
    )
    return raw, record, review, result


def sets(result):
    keep = {
        ref for row in result["claims"] if row["disposition"] == "candidate_only"
        for ref in row["claim"]["local_refs"]
    }
    hold = {
        ref for row in result["claims"] if row["disposition"] != "candidate_only"
        for ref in row["claim"]["local_refs"]
    } | {q["ref"] for q in result["quarantine"] if q["kind"] == "statement"}
    relkeep = {
        r["relation"]["local_ref"] for r in result["relations"]
        if r["disposition"] == "candidate_only"
    }
    relhold = {
        r["relation"]["local_ref"] for r in result["relations"]
        if r["disposition"] != "candidate_only"
    } | {q["ref"] for q in result["quarantine"] if q["kind"] == "relation"}
    return keep, hold, relkeep, relhold


def run_case(spec):
    base = DATA[spec["base"]]
    change = spec["change"]
    inputs = setup(base, excluded=("k",) if change == "omit_k_from_scope" else ())
    p, b, s, h = inputs
    claims, relations, notes, reviews = authored(base, h)
    if change == "b_cites_a":
        next(c for c in claims if c["ref"] == "b")["evidence"] = [h["a"]]
    elif change == "omit_inner_review":
        reviews.pop("0")
    elif change == "inner_operator_all_of":
        relations[0]["type"] = "all_of"
    raw, record, review, result = apply(inputs, claims, relations, notes, reviews)
    # Exact incumbent review on the SAME actual record, no synthetic adapter.
    admitted = {ref for c in record["claims"] for ref in c["local_refs"]}
    old_notes = {
        ref: {
            "stance": n["stance"],
            "review_handles": sorted(set(n["direct"] + n["context"] + n["counter"])),
            "required_handles": n["direct"], "reason": n["reason"],
        }
        for ref, n in notes.items() if ref in admitted
    }
    try:
        old = old_report(p, b, s, raw, record, old_bind(p, record, old_notes))
        before = {
            "keep": sorted(
                ref for c in old["claims"] if c["disposition"] == "reviewed_candidate_only"
                for ref in c["claim"]["local_refs"]
            ),
            "relations_hold": sorted(
                r["relation"]["local_ref"] for r in old["relations"]
                if r["disposition"] == "held_for_review"
            ),
        }
    except ValueError as exc:
        before = {"rejected": str(exc)}
    actual = sets(result)
    expected = tuple(
        set(spec[key]) for key in ("keep", "hold", "relations_keep", "relations_hold")
    )
    assert actual == expected, (spec["id"], actual)
    if change == "omit_k_from_scope":
        assert before == {"rejected": "review entry mismatch"}
    if spec["base"] in {"nested", "changed_shape"}:
        assert before == {"keep": ["d", "p"], "relations_hold": ["i", "o"]}
    if spec["base"] == "translation":
        rows = {r["claim"]["local_refs"][0]: r for r in result["claims"]}
        k = rows["k"]["alias_reviews"]["k"]
        assert k["direct_citations"][0]["association"] == "verified_field_only_unaligned"
        assert k["context"][0]["handle"] == h["k"]
        n = rows["n"]["alias_reviews"]["n"]
        assert [u["handle"] for u in n["counterevidence"]] == [h["translation"], h["education"]]
    return {
        "case": spec["id"], "before": before,
        "after": [sorted(x) for x in actual],
        "packet_sha256": p["packet_sha256"], "raw_sha256": digest(raw),
        "record_sha256": record["revision_sha256"], "review_sha256": review["review_sha256"],
    }


@pytest.mark.parametrize("spec", DATA["cases"], ids=lambda s: s["id"])
def test_sealed_cases(spec):
    assert digest(FIXTURE.read_bytes()) == FIXTURE_SHA
    assert run_case(spec) == run_case(spec)


def test_deterministic_replay():
    a = canonical([run_case(spec) for spec in DATA["cases"]])
    b = canonical([run_case(spec) for spec in DATA["cases"]])
    assert a == b
    print("COMPOSITION_REPLAY_SHA256", digest(a))
    print(a.decode())


@pytest.mark.parametrize(
    "mode", ["valid_alias", "alias_review_missing", "duplicate_alias", "missing_group", "unnamed"]
)
def test_actual_group_controls(mode):
    base = DATA["nested"]
    inputs = setup(base)
    claims, rels, notes, reviews = authored(base, inputs[-1])
    if mode in {"valid_alias", "alias_review_missing"}:
        claims.append({**claims[0], "ref": "alias"})
        if mode == "valid_alias":
            notes["alias"] = deepcopy(notes["a"])
        rels[0]["members"] = ["alias", "b"]
        reviews["0"]["shape"] = {"type": "eligibility_any_of", "members": ["alias", "b"]}
    elif mode == "duplicate_alias":
        claims.append({**claims[0], "ref": "alias"})
        notes["alias"] = deepcopy(notes["a"])
        rels[0]["members"] = ["a", "alias"]
    elif mode == "missing_group":
        rels[1]["members"] = ["absent", "c"]
    else:
        rels = [dict(rels[0])]
        rels[0].pop("ref")
        reviews.pop("1")
    _, record, _, out = apply(inputs, claims, rels, notes, reviews)
    keep, hold, rk, rh = sets(out)
    assert "d" in keep
    if mode == "valid_alias":
        assert any(c["local_refs"] == ["a", "alias"] for c in record["claims"])
        assert keep == {"a", "alias", "b", "c", "d", "p"} and rk == {"i", "o"}
    elif mode == "alias_review_missing":
        assert {"a", "alias", "p"} == hold and {"b", "c", "d"} == keep
        assert rh == {"i", "o"}
    elif mode == "duplicate_alias":
        assert any(q["reason"] == "duplicate_relation_leaf" for q in record["quarantine"])
        assert {"a", "alias", "p"} <= hold
    elif mode == "missing_group":
        assert any(q["reason"] == "missing_or_cyclic_dependency" for q in record["quarantine"])
        assert "p" in hold and "c" in hold and "a" in keep and "b" in keep
    else:
        assert None in rk and not rh and "p" in hold


@pytest.mark.parametrize("mode", ["review_source_hold", "review_edge_missing", "bad_edge"])
def test_actual_directed_holds(mode):
    base = DATA["nested"]
    inputs = setup(base)
    claims, _, notes, _ = authored(base, inputs[-1])
    h = inputs[-1]
    shape = {"type": "work_implies_capability", "from": "d", "to": "p"}
    # This is a deliberately unsupported proposed implication: independent
    # work exists, but it does not establish the full eligibility route.
    rels = [{"ref": "edge", **shape, "evidence": [h["d"]]}]
    reviews = {"0": {
        "shape": shape, "direct": [h["d"]], "context": [], "counter": [h["outer"]],
        "stance": "unsupported", "reason": "Work does not establish eligibility.",
    }}
    notes["p"]["depends_on"] = []
    if mode == "review_source_hold":
        notes["d"]["stance"] = "unresolved"
    elif mode == "review_edge_missing":
        reviews = {}
    else:
        rels[0]["evidence"] = ["g999"]
    _, record, _, out = apply(inputs, claims, rels, notes, reviews)
    keep, hold, _, rh = sets(out)
    assert {"a", "b", "c"} <= keep and "p" in hold and "edge" in rh
    if mode == "review_source_hold":
        assert "d" in hold
    else:
        assert "d" in keep
    if mode == "bad_edge":
        assert record["quarantine"]


@pytest.mark.parametrize("fault", ["revision", "scope", "response", "unit", "relation", "cycle"])
def test_actual_binding_controls(fault):
    base = DATA["nested"]
    p, b, s, h = setup(base)
    claims, relations, notes, reviews = authored(base, h)
    raw, record, review, _ = apply((p, b, s, h), claims, relations, notes, reviews)
    if fault == "revision":
        p, b, s, h = setup(base, revision=2)
        record = reconcile_response(p, b, s, raw, execution="completed")
    elif fault == "scope":
        p, b, s, h = setup(base, excluded=("d",))
        record = reconcile_response(p, b, s, raw, execution="completed")
    elif fault == "response":
        claims[0]["meaning"] = "A different proposal"
        raw = canonical({"statements": claims, "relations": relations})
        record = reconcile_response(p, b, s, raw, execution="completed")
    else:
        review = deepcopy(review)
        if fault == "unit":
            review["claims"]["a"]["units"][h["a"]] = "0" * 64
        elif fault == "relation":
            review["relations"]["0"]["relation_sha256"] = "0" * 64
        else:
            review["claims"]["a"]["depends_on"] = ["o"]
        review = seal({k: v for k, v in review.items() if k != "review_sha256"})
    with pytest.raises(ValueError):
        compose(p, b, s, raw, record, review)


@pytest.mark.parametrize("target_stance", ["candidate_consistent", "unsupported"])
def test_directed_target_hold_reaches_dependents_not_source(target_stance):
    base = DATA["nested"]
    inputs = setup(base)
    h = inputs[-1]
    # Explicit fixture judgment: the duty supports a work-derived ability
    # candidate, not an employer requirement or prior paid experience.
    claims = [
        {"ref": "work", "meaning": "Maintain API services", "evidence": [h["d"]],
         "basis": "explicit"},
        {"ref": "ability", "meaning": "Ability to maintain API services", "evidence": [h["d"]],
         "basis": "inferred"},
        {"ref": "summary", "meaning": "Work suggests API maintenance ability",
         "evidence": [h["d"]], "basis": "inferred"},
    ]
    def note(stance, depends):
        return {
            "direct": [h["d"]], "context": [], "counter": [],
            "stance": stance, "depends_on": depends,
            "reason": "Authored work-to-capability fixture judgment; not eligibility.",
        }
    notes = {
        "work": note("candidate_consistent", []),
        "ability": note(target_stance, []),
        "summary": note("candidate_consistent", ["link"]),
    }
    shape = {"type": "work_implies_capability", "from": "work", "to": "ability"}
    rels = [{"ref": "link", **shape, "evidence": [h["d"]]}]
    reviews = {"0": {
        "shape": shape, "direct": [h["d"]], "context": [], "counter": [],
        "stance": "candidate_consistent", "reason": "Authored relation association.",
    }}
    _, _, _, result = apply(inputs, claims, rels, notes, reviews)
    keep, hold, rk, rh = sets(result)
    if target_stance == "candidate_consistent":
        assert keep == {"work", "ability", "summary"} and not hold
        assert rk == {"link"} and not rh
    else:
        assert keep == {"work"} and hold == {"ability", "summary"}
        assert not rk and rh == {"link"}
