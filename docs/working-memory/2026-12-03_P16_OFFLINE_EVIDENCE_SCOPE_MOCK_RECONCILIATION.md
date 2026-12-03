# P1.6 — offline evidence scope and mocked semantic reconciliation

**Status:** completed development-only qualification, no semantic acceptance or deployment. Base `f404eca495c3a5964f3b47fdb085f6bd41dc646a`; exact-head [CI 47197901344](https://github.com/motafegh/jobhunter/actions/runs/47197901344) independently verified green. Successor to [bilingual segmentation qualification](2026-12-03_P16_OFFLINE_BILINGUAL_SEGMENTATION_QUALIFICATION.md). Live E3 HOLD, master 28/45; no changes to 47-cell freeze.

## Paired diagnostic and narrow candidate selection

Five English heading cases reuse the exact same explicit minimum-experience and negated credential clauses, plus genuine duties and schedule. Under conditions, v4/v6 apply arrangement defaults; under Required Qualifications they preserve the minimum and negation. Under Must Have, v7 recognizes and updates heading but keeps the arrangement label (its existing explicit qualification override is limited to inherited duties). Unknown headings/context do not authorize a new mandatory minimum. Persian context is distinct: v4/v6 preserve exact context under درباره موقعیت, but v7 does not recognize that title and applies the earlier work-arrangement scope. This is demonstrated by the actual per-stage anchors, labels and headings in the paired replay, not inferred from aggregate scores.

Separately authored four-ad/20-assertion bilingual [holdout](../../tests/fixtures/p16_scope/holdout.json) sealed at `218cbe073672ba886403fc5c9c820d1b902171e4` before tuning; trial v2 committed at `2a43dd9821afb761687f6508d5c394ab472007e3` before running it. Trial corrected old residuals and one new holdout assertion but the stricter paired test found a loss on Further details duty (wrong role already; strength matched -> mismatch after clearing stale arrangement). Trial rejected. Fresh four-ad/16-assertion [confirmation](../../tests/fixtures/p16_scope/confirmation.json) committed at `0ce07de7f38466d4b12b64e040098bf276887f8c` before removing ambiguous-heading branch. Narrowed v3 frozen at `3cecb092b5b728e6bfe43d0c008c15101b003824` before running fresh confirmation. Both sets are assistant-authored with knowledge of the problem, not blinded or independent human-reviewed samples. The first is exposed after trial. No tuning after confirmation. Exact source character/UTF-8 offsets and source hashes retained; no rewriting evidence.

Selected `tests/p16_scope_candidate_v3.py`: only existing exact single DOM group, section-derived arrangement, no referenced signal/alternative. In recognized required section use the existing v7 broad qualification cue and DOM-first label with explicit positive/negative qualifier. No new phrase lexicon. For context require exact v6 and DOM-first context agreement under the new heading and stale inherited scope. Preserve all v1 anchors, work hints, graph signatures and alternative groups on replay. Unknown heading branch omitted. v2 file retained for reproduction only, never selected or deployed. Rebuild uses existing integrity fence and graph guard, not new eligibility rules.

| Set | Denominator (classifiable / unknown) | B2v7 exact | v1 exact | DOM-first exact | v3 exact | Unknown v1 -> v3 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Exposed | 38 / 0 | 34 | 36 | 34 | 36 | n/a |
| Prior holdout (now exposed) | 18 / 2 | 13 | 16 | 15 | 18 | 1/2 -> 2/2 |
| Orthography controls | 61 / 1 | 45 | 61 | 45 | 61 | 1/1 -> 1/1 |
| Paired diagnostics | 27 / 1 | 14 | 15 | 16 | 17 | 0/1 -> 1/1 |
| New holdout | 16 / 4 | 9 | 10 | 11 | 11 | 3/4 -> 3/4 |
| Fresh confirmation | 15 / 1 | 8 | 10 | 10 | 12 | 0/1 -> 1/1 |

All assertions covered, all original offsets verified; no measured per-assertion loss of correct role, strength, coverage, cross-role or genuine duty versus v1 across tested sets. Exact item anchors, work hints, alternative groups and graph signatures unchanged (including one graph in original exposed and one in new holdout). DOM-first comparator deliberately omits graph/signal claims and can lose duties; it preserves 4/4 unknowns on new holdout vs v3 3/4. Residuals include credentials outside reused cue, English conditions/ambiguous section cases, Persian graph-fallback duty and unknown context. Confirmation still has three wrong roles including ambiguous-boundary cases; v3 is not a general section classifier. Do not extend phrase list indefinitely or claim generalization.

## Mocked semantic reconciliation

`tests/p16_mock_semantic_review.py` constructs fabricated English/Persian L2 original packets with exact description DOM groups, board skills, education and minimum_experience fields. No provider, translation, stored record or network. Authored JSON mock responses go through actual `reconcile_response` and verified `candidate_view`. Incumbent deliberately validates structure/association rather than entailment. It correctly withholds skill-tag-only and unresolved proposals and rejects missing relation leaf structurally; it does not assert employer confirmation. Contradictions or unsupported claims may remain visible as explicitly unreviewed proposals, and a relation with partial option citations can be structurally resolved. This is the intended authority boundary, not evidence that production promotes these statements.

New development-only report binds independently authored semantic review notes to exact packet, raw response, revision, claim content/ID and reviewed source-unit hashes. Counterevidence/context separate from model citations; all source units, raw proposals (including held), original view, relations/quarantine and open questions remain accessible. Missing/stale/mismatched review holds or rejects; board observations never establish employer policy. Required evidence handle subset checked against review, not invented by model. Direct relation-leaf handle association is a conservative review flag, not a universal requirement that every valid relation duplicate its leaves. Holds propagate to grouped leaves/nested dependencies, independent duty preserved. Reviewed-candidate-only means authored test review consistency, no accepted facts or employer confirmation; relation candidate not eligibility summary. Digests do not authenticate review or establish truth. Human/independent semantic review remains necessary; no automatic contradiction detector claimed.

Six modes per language, twelve total:

| Mode (each language) | Incumbent visible proposals | Development reviewed candidate only | Disposition |
| --- | ---: | ---: | --- |
| Conflicts | 7 | 1 | Board education/skill contradict prose; negation reversal, unsupported paid experience, metadata-only claim and invented team withheld; genuine unknown retained |
| Partial option claim evidence | 3 | 1 | Structurally resolved group; authored required second option absent; group held |
| Partial relation association | 3 | 1 | Both leaves have evidence but relation lacks direct second leaf association; group held for review |
| Complete option association | 3 | 3 | Candidate-only leaves/relation, no eligibility authority |
| Broken dependency | 2 | 2 | Incumbent quarantines missing leaf relation; independent claim retained |
| Genuine unknown | 1 | 1 | Incumbent withholds unknown, review retains exact source and question |

These counts measure **review visibility/holds**, not accuracy gains or inference quality. In conflict mode seven incumbent-visible includes six unsupported/contradicted claims; both previously withheld claims remain in diagnostic. Missing review holds all, tampered bindings fail even if rehashed. No new employer obligation established, no absence conclusion. The mock annotations and responses are designed controls, not actual model outputs, independent blind adjudication or evidence of cross-language translation fidelity.

## Verification and next action

Reproduce: `.venv/bin/python tests/p16_scope_replay.py`; two independent CLI runs byte-identical. [Verification receipt](2026-12-03_p16_readiness/SAFE_OFFLINE_EVIDENCE_SCOPE_MOCK_RECONCILIATION.json) retains per-case hashes, scope dispositions, full mock responses/source packets and review bindings; full verbose replay reproducible on demand. 25 focused tests passed (2.44s), 264 broader selected synthetic tests passed / 51 deselected (3.96s), warnings as errors. Ruff, formatting, dependency and diff checks pass. The rejected trial test failure is retained, no final unresolved regression. Full suite intentionally not run; selection avoids private real records and unrelated E3. Static public freeze/receipt bytes, all five sealed evaluator implementation hashes and denominator 47 unchanged; frozen evaluator not executed. No source/candidate acquisitions, real inference, SDK/LM Studio, E3 comparative runs or deployed changes.

Next useful step: stop extending the deterministic language rules; evaluate whether an independently authored/mock-reviewed evidence contract can handle nested alternatives, cross-language source alignment and explicit uncertainty without overholding independent claims. Separate this from real model qualification and require a new independent source-first challenge before promotion. No new live E3 authority, no B5/B6 or production promotion.
