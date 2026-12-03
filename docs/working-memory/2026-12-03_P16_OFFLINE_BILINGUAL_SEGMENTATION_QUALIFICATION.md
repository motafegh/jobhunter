# P1.6 — offline bilingual segmentation and section-scope qualification

**Status:** development-only milestone verified; not production or semantic acceptance. Base `5670350c525d78d0b1363469ce14ee4719c5cc8e`; exact-head [CI 47188103921](https://github.com/motafegh/jobhunter/actions/runs/47188103921) independently verified green. Successor to [offline interpretation diagnostics](2026-12-03_P16_OFFLINE_JOB_AD_INTERPRETATION_QUALITY.md). Live E3 HOLD, master 28/45; no changes to 47-cell freeze.

## Causal trace, not just correlation

- In exposed fa-platform, standalone `شرایط کاری` is unrecognized by v4 heading role, v5 extra heading grammar and v7 full-heading match. v4 assigns both title and hybrid condition inherited duty labels; v7 keeps them. Flat v3 recognizes the condition; this is a DOM-section regression, not missing source text.
- In fa-security, v4 does not recognize `شرایط و ساعت کاری`, but v5 extra and v7 full-heading grammar both recognize it. v3 produces an existing exact certificate/equivalent-knowledge graph; v4 explicitly returns the earlier representation when such a graph exists (observed v4 items equal v3). One inherited duty span covers two duties, the conditions title and attendance requirement. Later overlays work on existing item starts and retain inherited duties. The minimum-experience bullet is divided between the preceding certificate's required anchor and an unresolved remainder. These are boundaries lost through graph-preserving fallback, not missing actual words.
- Independent control with recognized `شرایط و ساعت کاری` and separate DOM bullets: actual inherited night attendance label remains work_duty when passed through v7's existing _item_for_explicit_section with correct arrangement role. Equivalent heading variants and genuine EDR-analysis duty next to night attendance distinguish heading grammar from correction policy. Heading-only comparator does not improve the exposed 34 exact roles.
- A real unknown HTML title after a mandatory section can leak inherited requiredness. The candidate withholds unsupported heading-derived required labels after that boundary; this is not a general unknown-text classifier.

## Sealed fixtures and scope

Existing six fabricated exposed ads / 38 assertions unchanged. Separate [holdout](../../tests/fixtures/p16_segmentation/holdout.json) (four ads, 2 English/2 Persian, 20 assertions; 18 role-comparable and 2 unknown) [author record](../../tests/fixtures/p16_segmentation/author_holdout.py) includes distinct support, data, database and research patterns, duty inside conditions, subsequent qualification transition, explicit negation and uncertain context. Committed before candidate tuning at `5a987226dffa5a65469a1d12c2bc6c7c8c7b484b`; SHA-256 `111dc49304ca6646868c48c474687908b58e5c3c93f790b0bb7530c25639d994`. Candidate and replay committed before first holdout run at `6b202750abc2c1cb18a763ceac0d40d1b9d6ab66`. No candidate tuning after holdout observed. Author knew the task, so this is not blinded independent human review, representative sampling or a formal unseen generalization claim.

Factorized development controls: 20 fabricated variants / 62 assertions, four heading contexts with native Persian, Arabic Yeh, Arabic Kaf and both substitutions (some substitutions are identity where a letter is absent), separate ZWNJ/space/joined mandatory headings, and an unknown-heading boundary. Four additional letter variants exercise explicit credential and minimum negation. Each source span uses unchanged characters and UTF-8 bytes. These correlated controls are not independent ads or a pooled accuracy denominator.

## Isolated development candidate v1

`tests/p16_segmentation_candidate_v1.py` extends recognition using full-title aliases and normalized lookup only. Separates heading scope from explicit whole-clause correction: attendance/working mode vs action verbs, and bounded explicit minimum-experience wording in a qualification section. Does not infer experience from duties, create new eligibility rules, or use reference labels. Recognized headings are scope, not obligations. Unknown title interrupts inherited requiredness. Negative/preferred and compound cues restrict positive minimum promotion; unsupported forms retain prior candidate status and may still need semantic correction.

Only affected connected components of original items/DOM groups are rebuilt; unchanged items retained. Exact source version, char and UTF-8 offsets verified. Preserve existing alternatives/signals or decline ambiguous remap. For the existing certificate graph, both exact old leaves must fit within one required new qualification; compare original graph signature (leaf identities, scopes, labels, root structure/nodes), no new graph. The original source and existing graph leaves are not rewritten. Recompute work hints only on candidate duties and retain unknown employer prior-experience policy. If remap or integrity fails, return original candidate with held diagnostic; tested with injected unresolved group spanning split items. This is a conservative development fixture, not a fully general semantic or graph-reconciliation design.

## Executed comparison

| Engine | Exposed exact roles /38 | Control exact roles /61 classifiable | Holdout exact roles /18 |
| --- | ---: | ---: | ---: |
| v3 flat | 14 | 17 | 6 |
| v4 DOM | 29 | 45 | 12 |
| v6 overlay | 30 | 45 | 13 |
| v7 current opt-in | 34 | 45 | 13 |
| New heading grammar + old v7 overlay | 34 | 45 | 13 |
| DOM-first with corrected grammar + existing v4/v7 classification | 34 | 45 | 15 |
| Development candidate v1 | 36 | 61 | 16 |

DOM-first is a stronger classification-only comparator, reconstructs exact groups and uses old classifier plus new heading grammar; deliberately omits alternative/signal claims, not a graph-preserving replacement. All engines cover all reviewed assertions (38/62/20) and all emitted anchor offsets verify. Existing incumbent graph preserved by candidate, unlike classification-only comparator. In exposed set, exact duties 10/10 remain, cross-role spans 3 -> 0, incomplete required strength 1 -> 0, two explicit conditions corrected. In controls genuine duties 28/32 -> 32/32, unknown 0/1 -> 1/1; all six negative assertions preserved. Separate additional four letter-variant tests preserve both negated forms. Holdout genuine duties 3/6 -> 6/6; exact roles 13 -> 16, unknown preserved 1/2 unchanged. No measured per-assertion loss relative to v7 on these reviewed dimensions; no claim beyond fixtures.

Residuals: exposed en-platform-04 behavioral category mismatch and en-ambiguous-03 compatible broader qualification unchanged. Holdout fa-data-05 ambiguous context retains work arrangement; en-ops-04 explicit minimum and en-ops-05 negated degree retain work arrangement even under recognized Must Have. Both are incumbent errors retained, not new regressions. DOM-first preserves 2/2 unknown and 2/2 negative assertions vs candidate 1/2 each on holdout, and has more complete strength labels; it misses three genuine duties on the holdout and drops the existing graph candidate on the exposed set. Neither approach dominates all dimensions. The candidate deliberately not tuned after holdout; these findings are now exposed. No new employer eligibility or accepted interpretation.

## Verification and next action

Reproduce full seven-engine exact output: `.venv/bin/python tests/p16_segmentation_replay.py`. Two independent CLI executions byte-identical; [verification receipt](2026-12-03_p16_readiness/SAFE_OFFLINE_BILINGUAL_SEGMENTATION_QUALIFICATION.json) retains summaries, per-assertion baseline/candidate roles/strength/coverage/char and UTF-8 offsets, candidate hashes for all engines, exact replay hash and commands. 33 focused passed (0.99s); broader synthetic source/semantic structural regression 239 passed, 51 deselected (2.27s), strict warnings. Exclusion filter also deselects one new exposed-comparison test already passed in focused suite. Ruff, format, dependency and diff checks passed. Full suite intentionally not run to avoid retained real candidate records/unrelated work. No frozen evaluator execution; static public freeze/receipt bytes and five sealed implementation hashes match. No private source/model/SDK/LM Studio, production, admission or comparative runs.

Next useful offline step is a deliberately bounded section-transition investigation of the residual English and Persian cases, including whether DOM-first classification can recover unsupported inherited labels without sacrificing duties, negation, graph scope or ambiguity. Treat this holdout as exposed thereafter and require separately authored new controls before any generalization claim. Consider mocked-model semantic evidence tests instead of indefinitely expanding grammar. No deployed path change or B5/B6 promotion; live E3 remains on hold.

**Successor:** [Offline evidence scope and mocked semantic reconciliation](2026-12-03_P16_OFFLINE_EVIDENCE_SCOPE_MOCK_RECONCILIATION.md) bounds residual section-transition repair and tests authored semantic review around A2 reconciliation. No deployed path change.
