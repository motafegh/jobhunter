# P1.6 — semantic-evidence composition: reduced proof and integration blocker

**Status: PARTIAL, full milestone not closed.** Base `1bf52251b0f7a5acba10290f8a4769de52133afa`; exact push [CI 47209611158](https://github.com/motafegh/jobhunter/actions/runs/47209611158) independently verified green. Both WSL and Windows Desktop Commander devices were offline; isolated execution environment could not resolve github.com for git clone. GitHub connector read/write worked. No access to local checkout, no full repository regressions or lint; no selected executable integration repair. Do not mark the master plan complete: 28/45; live E3 HOLD.

## Source-first expectations and exact baseline

[Sealed fixture](../../tests/fixtures/p16_composition/expectations.json), commit `87326a155c47042f116aa9103e46504b5ee1adb3` before probe implementation, four fabricated source families and nine scenarios. Includes AND(OR(a,b),c), OR(AND(a,b),c), missing option, missing relation review, wrong operator, independently stated duty/option, shifted Persian credential negation in English projection, retained Go preference, missing original context, trainee/lead scoped board conflict. Expectations authored before implementation by same assistant, not independent human/blinded review. No phrase-rule expansion.

Exact incumbent report in `tests/p16_mock_semantic_review.py` (base blob `7f5366ae454742cb3dd710970f97219447d4eefa`) calls actual A2 candidate_view then checks review identity, authored direct requirements, board-only claims, flattened leaf evidence intersections and propagates group hold to all leaves. Its original 5894-byte report function extracted and independently fingerprinted (Git blob `5392401a5a32ab1f80ba1ccb03aac4d30334e040`), matched local bytes exactly. The report function itself was executed, **but candidate_view was substituted with an explicit fabricated-record equality verifier**. Actual A2 build_packet, reconcile_response, candidate_view, projection binding, structural holds and native schema integration not executed. These are controlled synthetic records of the expected shape, not actual A2 outputs.

## Reduced probe and observations

[Archived probe](../../tests/fixtures/p16_composition/reduced_probe.py.txt) is evidence-only, not an installed module or automatically collected test. It checks exact review packet/scope/raw/revision and unit/claim/relation hashes, separates direct citations, contextual evidence, counterevidence, and reviewed group membership/operator; does not merge original and translation. Same-packet context outside scope remains visible but cannot discharge a dependency. Old/stale revision or response and actual changed logical scope reject. The group depends on its member claims/groups; independently stated leaf descriptions do not automatically depend on group closure. A group-dependent route summary has an explicit reviewed dependency. A reviewed connective need not directly repeat all leaf citations. Missing or changed review holds affected group and dependent summary, not independent statements. Preserve original incumbent delivery holds; never reinterpret an independent option as sufficient standalone eligibility. Unsupported shape (aliases, unnamed groups or directed relation) is outside the probe. No semantic truth or review authentication established.

| Case | Old report | Reduced probe |
| --- | --- | --- |
| Valid connective-only, both nesting shapes | 2/5 claims visible; both groups held | 5/5 candidate-only, both groups candidate-only |
| Wrong option citation, both shapes | 2/5 visible including dependent summary | 3/5 independent candidates; bad option + summary + both groups held |
| Missing relation review or wrong operator | 2/5 visible including dependent summary | 4/5 independent candidates; summary and groups held |
| Shifted translation | 3/5 visible | same three; contradiction and unsupported requirement held |
| Missing original context | old review rejected | 2/5 independent candidates, 2 held, 1 structurally quarantined in mock |
| Scoped board conflict | 3/4 visible | same three; universal claim held |

Six identity/dependency controls rejected (changed synthetic revision, response, scope, unit hash, relation hash, cycle). Additional targeted tests assert original projection association remains field-only, evidence roles distinct, retained original source, raw claim identity, and pre-existing structural hold not released. This is report-level contract behavior with authored semantic judgments, not proof of actual A2 or model quality. Scope/revision controls do not establish employer source currentness or automatic cross-revision corroboration. Human review still needed for translation meaning, obligation/negation, scope, counterevidence, relation completeness and whether a member truly stands independently.

## Reproduction and exact evidence

Copy the archived source and fixture to a temporary directory, copy the exact original repository file as report_excerpt.py (the loader extracts/checks the function) and execute only the archived reduced probe and focused tests:

```sh
tmp=$(mktemp -d)
cp tests/fixtures/p16_composition/expectations.json "$tmp/"
cp tests/fixtures/p16_composition/reduced_probe.py.txt "$tmp/reduced_probe.py"
cp tests/fixtures/p16_composition/test_final_probe.py.txt "$tmp/test_final_probe.py"
git show 1bf52251b0f7a5acba10290f8a4769de52133afa:tests/p16_mock_semantic_review.py > "$tmp/report_excerpt.py"
cd "$tmp"
python reduced_probe.py report_excerpt.py > replay.json
sha256sum replay.json
python -m pytest -q -W error test_final_probe.py
```

Actual isolated Python 3.13.5: 18 focused tests passed in 0.44s; three standalone CLI replays byte-identical (SHA-256 `a504b316e2854188cdeca63330469af92384bdac01c1bf9d27e0003f503f1d15`, 10628 bytes). [Receipt](2026-12-03_p16_readiness/SAFE_OFFLINE_SEMANTIC_COMPOSITION_REDUCED_PROOF.json) records normalized dispositions and source fingerprints. Archive deliberately kept as text, not enabled by repository test collection. No repository-wide lint/test run, no local/remote checkout synchronization claim. No candidate records, real source acquisition, inference, SDK/LM Studio, frozen evaluator execution, comparative cells or runtime/production changes.

**Next useful step (blocked):** restore authorized WSL checkout, check current main without overwriting local work, replay the archive, then port only demonstrated composition behavior to an isolated development test that constructs fabricated original/L3 projections with the actual A2 packet/reconciliation seam. Test aliases, missing relation refs and directed dependencies, structural holds, exact source revision and translated field binding; run targeted and broader selected synthetic regression with prior fixture regressions, lint and publish actual qualified closure if supported. Do not claim this reduced proof closes the requested milestone or restart phrase rules. Live E3 remains on hold.

**Successor (2026-12-04):** [Actual A2 integration closure](2026-12-04_P16_OFFLINE_SEMANTIC_COMPOSITION_INTEGRATION.md) resolves the integration blocker via existing selected CI, not WSL. The reduced proof remains historical and unpromoted.
