# Private shortlist preparation overview — 2026-12-04

**Delivered; bounded offline validation passed.** Base `4f49fd66c8b8654055ab80e2945b93fe2fb045fa`. [Machine-readable installed demonstration](2026-12-04_p16_readiness/SAFE_SHORTLIST_PREPARATION_OVERVIEW.json). Extends the existing shortlist and local review checklist. No ranking, suitability, eligibility, personal readiness, or employer facts inferred from task completion.

## Use the feature

1. Open Shortlist (`/jobs?triage=review_later`). The Private preparation column shows open and done counts, a changed-context count when present, no tasks recorded when both counts are zero, and no stored source context when none exists. Missing summary data is displayed as unavailable rather than a false zero.
2. Select All task states, Has open tasks, Has changed task context, or Open + changed (same posting), then Filter. These combine with existing search, detail, translation, analysis and lifecycle filters. The combined preparation filter requires at least one open task and at least one changed-context task on the same posting, not necessarily the same task. Reset filters returns to the unfiltered shortlist, not all jobs; empty results have a recovery link.
3. Choose Review checklist to open the existing detail panel. Task text remains on the individual private detail page, not in the shortlist, query parameters or public projection. Changing the source does not complete, reopen, or rebind tasks. The comparison and bulk checkboxes remain separate; compare two or three visible saved postings in catalog order.

Changed context uses the existing ReviewTask semantics: the immutable creation source version differs from the latest stored detail version, including null-to-version on initial source recording. Both open and done tasks count. No stored source context is not a negative finding about the employer. It is not the same as stale semantic evidence; existing stored English and configured comparison admission remain independent. Filter only in Shortlist; leaving shortlist ignores preparation predicates and omits the private preparation column.

## Implementation and boundedness

JobWorkflowStore.review_task_summaries aggregates counts by posting in a single parameterized SELECT for at most 500 distinct IDs; duplicate IDs deduplicated, empty input no read, absent posting omitted as unknown. SQL does not select task text. Reuses existing posting/task index, latest stored version identity and null-safe comparison; no new schema, table, write path or exporter. WebRepository applies existing catalog predicates then task-summary batches before the 500-result cap; thus filtering does not lose a later matching posting merely because earlier jobs do not match preparation. Existing catalog scan/order remains unchanged. Each batch contains at most 500 IDs; default unfiltered shortlist summarizes only its bounded visible rows; a selective filter may scan multiple batches until the cap or end of the existing candidate list. No per-row task query. Separate existing catalog and aggregate connections do not establish an atomic snapshot across concurrent mutations. No large-corpus latency claim.

## Actual installed demonstration

Isolated WSL2 checkout of exact published base, sparse source/safe tests/docs only, separate venv, sanitized environment, absolute scratch config/data/evidence/DB paths and separate runtime parents. Normal editable dev dependency install plus scratch-only previously qualified opentelemetry-api==1.45.3, pip check passed. Python 3.12.3, SQLite 3.45.1, Ubuntu 24.04 WSL2 / Linux 6.18.58.1-microsoft-standard-WSL2, Git 2.43.0; exact 60 package versions recorded. No repository dependency changes. No actual user checkout/runtime, real corpus, wheel investigation or model invocation.

Existing fabricated conformant source/accepted-artifact fixture helpers extended with manual task seeding: fa01 Persian, en02 native English, new03 discovery-only with zero tasks, other04 unlisted with an open task. Runtime B separate fabricated fa01 with private reminder, config/database/canary/output. Fixture-seeded dispositions are not generated or independently reviewed; Capability fixture is an opaque downstream sentinel. Existing explicit scratch export/verify only to establish bytes, no new export feature or refresh after source revision.

Actual installed jobhunter init per runtime, jobhunter-corpus --config <scratch config> export/verify --output-dir <same runtime explicit-export> for baseline, jobhunter-app --config <A scratch config> --host 127.0.0.1 --port 36723 --no-browser twice. Verified owned PID/listener; graceful SIGINT exit 0. Python child audit hook allows only owned UI endpoint, explicit fictional model identifiers with bound non-listening endpoint. No denied events, not OS-level egress isolation.

| Saved posting (catalog order) | Initial open/done/changed | After Persian source revision and restart |
| --- | --- | --- |
| new03 (no stored source context) | 0 / 0 / 0 | 0 / 0 / 0 |
| en02 | 0 / 1 / 0 | 0 / 1 / 0 |
| fa01 | 1 / 1 / 0 | 1 / 1 / 2 |

17 real GET requests: 16 HTTP 200, invalid preparation parameter HTTP 422. No POST. Initial open filter only fa01; changed filter empty; combination with search and stored analysis available retains fa01; open + missing source empty. All jobs view ignores preparation and includes unlisted other04 without private column. Direct detail link shows actual private checklist. Reset restores original three saved IDs and comparison selection controls. Existing comparison shows four accepted claims before revision.

Stop service, record source revision via existing _revise_source / storage writer, restart. Counts unchanged, both fa01 tasks have changed context, old English evidence no longer stored for latest source. Changed and open+changed plus analysis missing select fa01; changed plus analysis available empty. Revised detail displays source change and missing configured analysis; reset and comparison retain stable order, independent en02 three claims, no fa01 stale claims. This is separate from task completion state.

Full task, triage, source and semantic row fingerprints equal before/after each read journey; separate source revision adds a new detail version and retains historical artifact rows. Priority results unchanged. All 13 explicit scratch public files byte-identical throughout; existing verify succeeds while tasks exist and exits 1 after source revision because the old export is stale, no refresh. Private reminder markers absent from public JSON and overview, no task text in URL. Independent runtime B nine files byte-identical. SQLite integrity and FK checks pass. No acquisition, model, employer or application operation.

## Validation

61 selected tests passed in 11.03s, warnings-as-errors, no regression socket events. Changed-Python Ruff, selected format and git diff --check pass. Existing test_job_workflow adds actual aggregate query tracing (one SELECT for multiple known/unknown IDs, no task_text), deduplication/bound rejection, zero versus absent summary and discovery-to-first-source context transition. Existing test_public_corpus extends integrated shortlist/restart/filters/compare/decoy proof, forces two-item batches to exercise a second batch without creating 501 jobs; tests before-result-cap behavior with limit 1. No standalone permanent harness.

```bash
python -m pytest -q -W error --basetemp ../pytest-first \
  tests/test_public_corpus.py tests/test_job_workflow.py tests/test_job_comparison.py \
  tests/test_web_app.py tests/test_web_corpus_health.py tests/test_phase1_report.py \
  tests/test_public_corpus_cli.py tests/test_storage.py
```

Actual loopback server starts/shutdowns 2/2; owned port absent. Disposable root including checkout, venv/cache, databases and sidecars, scratch exports, guards/logs and tests removed; absence verified. Raw temporary driver/log hashes retained in receipt; not published. No visual browser/JS, screen-reader, concurrent-read or large-corpus performance claim. Full suite and GitHub CI not executed; scoped publication uses [skip ci] without modifying CI controls. No production installation, new export, real records, source acquisition, employer contact/application, live E3/models, frozen evaluator, independent-review package, release or transition of semantic gates. Master 28/45 and live E3 HOLD; independent review/adoption open. Earlier wheel error remains out of scope.
