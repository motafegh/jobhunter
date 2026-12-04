# Offline read-surface currentness qualification — 2026-12-04

**PASS — explicit separate read scopes, bounded reporting corrections, no admission or export changes.** Exact production source base `3c48515deee183306b3f2b4b166ff2361262be39`. Extends [offline artifact compatibility](2026-12-04_WSL_OFFLINE_ARTIFACT_COMPATIBILITY.md). [Machine-readable before/after evidence](2026-12-04_p16_readiness/SAFE_WSL_READ_SURFACE_CURRENTNESS.json) contains observed display strings, selection and lineage matrices, all public file SHA-256 values, historical row hashes, exact dependency inventory and final changed Git blobs. Master 28/45, live E3 HOLD, independent review/adoption open, frozen evaluator untouched.

## Authority and user-facing contract

The README accepted-English compatibility statement requires exact source/translation dependencies, and product specification §§6.6–6.7 and 7 separate runtime/history authority (SQLite/raw evidence), public projection and browser outputs. The existing Phase-1 report explicitly promises configured current counts, action queues and artifact lineages. Other read surfaces already have different selectors; the prior dashboard/list language incorrectly represented stored inventory as a dependency-ready pipeline. Do not equate historical acceptance, source/schema-current presence, configured readiness, or exported presence.

| Surface / implementation | Actual authority and scope | Supported user action |
| --- | --- | --- |
| Dashboard, WebRepository.dashboard_stats | Counts latest parsed source with any v2 English artifact; separately latest-source accepted compatible English prompt/schema/model rule (v30 compatibility permits historical accepted prompts/models). Does not join exact projection or resolve configured translation identity; counts are not necessarily nested. | Inspect stored coverage; use Phase-1 report for configured work queues. |
| Job catalog, WebRepository.list_jobs | Latest detail version existence of v2 translation and accepted compatible English analysis independently; available/missing are inventory predicates, applied before 500-row display limit. Translation predicate does not additionally require parsed status. Detail available is existing stored detail, not proof of complete parse. | Find stored artifacts and jobs missing them; open details or report before deciding processing actions. |
| Job detail, web.app + TranslationService.current_artifact | Latest successfully parsed source; exact effective provider/model/schema, then exact dependent analysis; compatible accepted historical English identity remains visible. Pending is distinct. Original language is source-dependent independently of translation. Capability resolves exact accepted dependency. | Inspect configured evidence, review accepted/pending analysis, restore a matching provider/model or deliberately create needed projection; source revision needs fresh derived artifacts. |
| CLI translations status/show | TranslationStore.latest_source_versions/list_latest_artifacts/latest_artifact: stored artifacts on latest parsed version, any provider/model/schema; status sample capped at 5,000; show selects latest stored artifact for job, not arbitrary historical version or configured readiness. | Inspect coverage and immutable stored identity. Use report or per-job review status for configured readiness. |
| CLI jobs review-analysis <id> status | Requires configured current projection and exact matching analysis dependency, otherwise exit 2. Status only, not a review decision. | Check eligible artifact and existing review disposition. |
| Phase-1 CLI report / browser /report /system | Phase1ReportService.build uses configured translation identity then exact translation-dependent analysis, pending/accepted separation and exact accepted capability dependency. Up to 5,000 current parsed jobs; Market summary separately applies its configured accepted sample. | Work queues and exact lineage; translation_missing means no configured match, not necessarily absent storage. |
| jobhunter-corpus export/verify/status | _build_jobs selects latest source-current stored English artifact, excludes it if schema not v2; English accepted artifact must reference selected projection; capability must reference selected analysis/projection; original separate. Analysis/capability model selection comes from config; translation provider/model selection is not part of this public projection selector. status reads manifest alone; verify compares selected SQLite public values, not semantic or configured readiness. | Remote inspection/versioned public projection; refresh only when export-selected state changes. Never use as runtime authority. |

Do not add expensive provider resolution to inventory queries, alter filters or conflate counts. The old dashboard subtraction translated-minus-analyzed is not an exact dependency work backlog and is no longer presented as one. Existing repository fields remain for compatibility (no SQL change). The CLI status did independently cap parsed and stored-artifact queries and subtract totals as if the same cohort; now it intersects exact detail version IDs within the sampled parsed cohort. Because both lists are in posting-ID order, every artifact for a sampled source is within the artifact cap. A one-row-cap regression uses actual storage queries (first parsed job lacks projection, later native job has one) to demonstrate why the intersection is needed. No 5,001-row or concurrency stress qualification.

## Narrow changes

Dashboard: label stored English v2 and stored accepted English; independent inventory counts instead of a processing ladder; remove misleading missing-analysis backlog display, relabel browse stored analyses and link configured Phase-1 queues. Catalog: relabel existing filters/columns/badges as stored/not stored; explicit scope and link to report. Same filter parameters and row membership. Job detail: missing-for-configuration badge/notice distinguishes existing v2 storage from lack of configured projection; expose already fetched stored identity, no extra query. Notice does not assert a mismatch when provider identity cannot be resolved. CLI translation status/show and help explicitly identify inventory/raw stored inspection; status cohort fix as above. Phase-1 CLI/browser explains configured readiness, bounded sample and translation-missing meaning; no queue/count selection change. No changes to analysis/translation admission, source writing, export implementation, model/runtime behavior or workflow controls. Only read presentation, one read count, template context and existing regression fixture/test code.

## Isolated installed lifecycle

Fresh disposable WSL checkout of exact published main; blob-filtered shallow clone, detached sparse checkout of src, metadata, selected safe tests/docs only, no corpus or data checkout. New HOME, umask 077, isolated Git config, Python 3.12 venv, normal dependency constraints (not a lockfile). Ubuntu 24.04 WSL2 kernel 6.18.58.1-microsoft-standard-WSL2, Python 3.12.3, SQLite 3.45.1, Git 2.43.0, JobHunter 0.1.0, pip 24.0; 60 package versions recorded. `python -m pip install --no-input --timeout 15 --retries 1 -e '.[dev]'` exit 0, clone/setup/install 64.78s; pip check passed. Only repository/dependency setup network. No user's checkout or private state accessed.

Reuse conformant existing tests/test_public_corpus.py seed via actual projection/analysis validators and supported storage/review interfaces, add native-English en02 variant (Python Knowledge Reviewer; same fabricated qualification-only meaning, distinct identity/source hash label, source-identity/native-english projection). fa01 Persian qualification-only source, v2 LM Studio identity translation-model; source 1, projection 1, English 1, original 2, Capability 1. en02 source 2, projection 2, English 3, original 4, Capability 2. Native source requires no translation provider, so its independent chain remains configured-current under model switch. Explicit scratch config with isolated paths, translation_enabled true solely for stored reads, auto translation false, fictional concrete model IDs and bound non-listening endpoint. Accepted dispositions seeded for testing, not actual human or model review; Capability remains opaque storage sentinel. Source detail hash labels are fixtures, public file/row fingerprints real.

Each lifecycle uses new runtime parent/DB/config and explicit output dir; baseline exact production source with fixture extension, then three corrected read-surface runs (initial, formatter-cleaned, final notice wording). Four stages each: selected model, change only translation model to other-translation-model, restore original model, record source revision via JobHunterStore.record_job_detail on fa01 (new source ID 3, revised Persian title/description), no SQL mutation. Restart owned app for each config stage (loaded at startup), not live reconfiguration. All four lifecycles passed, identical per-stage lineage, filters, counts and public byte maps. Baseline 37.49s, final replay 38.38s; intermediate repeats retained hashes, no extra semantic probes. Final test-only addition exercises cap arithmetic; final installed replay uses exact published presentation and fixture bytes.

Installed commands per stage: `jobhunter --config <scratch config> jobs list`, `translations status`, `translations show fa01`, `translations show en02`, `jobs review-analysis fa01 status`, corresponding en02 status, `report`; explicit `jobhunter-corpus --config <scratch config> export|verify|status --output-dir <scratch export>`; verify existing before re-export at switch/restore/revision. `jobhunter-app --config <scratch config> --host 127.0.0.1 --port <owned-unused-port> --no-browser`, verify owned PID and loopback via ss. GET /, /jobs, /report, both job details/capability pages, /jobs?translation=available|missing, /jobs?analysis=available|missing and /jobs?translation=available&analysis=missing. All 12 GETs per stage, 192 total, 200; no POST/browser JS/screenshots. Child Python audit hook permits socket.connect/getaddrinfo only owned UI port (getaddrinfo also None); eight permitted events per run, no denied event, no regression socket events. Driver HTTP only owned loopback and no proxy, explicit model IDs; not OS-level egress isolation or no-model-discovery proof for other configurations.

## Observed matrix (same before and after except clarified wording)

| Surface | Selected | Switch only | Restore | Source revision after restore |
| --- | --- | --- | --- | --- |
| Known/parsed jobs | 2/2 | 2/2 | 2/2 | 2/2 |
| Dashboard stored v2/accepted English | 2/2 | 2/2 | 2/2 | 1/1 |
| Catalog available translation/analysis | both | both | both | en02 only |
| Catalog missing translation/analysis | none | none | none | fa01 only |
| Translation status stored count / no stored count | 2/0 | 2/0 | 2/0 | 1/1 |
| fa01 raw translation show exit | 0 | 0 | 0 | 1 |
| fa01 configured review exit | 0 accepted | 2 no configured projection | 0 same accepted artifact | 2 no configured projection |
| fa01 detail / original / capability | accepted / ready / Current | configured missing / ready / Stale dependency | accepted / ready / Current | configured missing / missing / Not built |
| en02 configured review/detail/capability | 0 / accepted / Current | same | same | same |
| Report configured projections/accepted/capabilities | 2/2/2 | 1/1/1 | 2/2/2 | 1/1/1 |
| Report translation missing | none | fa01 | none | fa01 |
| Report Market accepted sample | 2 | 1 | 2 | 1 |
| Export source/projection/English/original/capability counts | 2/2/2/2/2 | unchanged | unchanged | 2/1/1/1/1 |
| Existing export verify | n/a | 0 | 0 | 1 (six issues) |

New detail notice only on switch; absence on revision. Report queue correctly identifies both as configured translation missing; user can restore model for switch (not required to regenerate), but not recover current derivatives by restoring model after revision. All historical 10 source/derived rows preserve full-row SHA-256 within each run; only one new source row. Immutable projection/analysis/capability IDs recovered on restore; old source and derived artifacts retained. SQLite integrity and FK checks pass. No claim SQLite main file or sidecars byte-identical across read initialization.

All 11 public files byte-identical during switch/restore, across all four runs; verify exit 0, re-export exact same bytes. Source revision verify exit 1, manifest/source differs plus four stale target derivative files; no rewrite until explicit export. Re-export leaves 7 files, removes target projection/English/original/capability, preserves all five en02 files byte-for-byte; verify exit 0. Manifest SHA-256 b78630c4f0b1c60436c050173535ddf564e7526a6c634aec3ecdc895ee2302ad → 5088058c0f5883741d5fe5dc5a505cbd99653d671f99e1d8b17bde385aca2a9d. All tested public JSON exclude private fabricated protocol marker. Export selection and code unchanged; translation model-only invariant not claim for analysis/capability model switch.

## Validation and cleanup

Existing tests/test_public_corpus.py gains native fixture variant, shared revision helper, integrated four-stage regression and bounded cohort test. Final exact selected warnings-as-errors 51 passed in 4.83s, including earlier 19 fixture compatibility cases, existing dashboard health and status tests. Exact command (isolated environment, explicit pytest scratch and audit hook):

```bash
python -m pytest -q -W error --basetemp ../pytest-publish \
  tests/test_public_corpus.py tests/test_public_corpus_cli.py \
  tests/test_public_corpus_entrypoint.py tests/test_web_operation_public_corpus.py \
  tests/test_translation_projection.py \
  tests/test_translation_v2_migration.py::test_v1_artifact_stays_historical_and_v2_is_required \
  tests/test_analysis_current.py tests/test_capability_store.py tests/test_phase1_report.py \
  tests/test_storage.py::test_job_upsert_is_repeat_safe \
  tests/test_storage.py::test_non_latin_title_or_company_text_never_controls_logical_job_identity \
  tests/test_web_app.py::test_web_app_renders_primary_local_pages \
  tests/test_web_app.py::test_web_app_serves_packaged_static_assets \
  tests/test_web_app.py::test_web_app_exposes_distinct_english_and_original_analysis_routes \
  tests/test_web_app.py::test_web_app_unknown_job_is_real_404 \
  tests/test_web_corpus_health.py \
  tests/test_cli_batch.py::test_translation_status_defaults_to_local_lm_studio
```

Ruff check changed Python files, test-format check, git diff --check pass. Initial native adaptation unused local and status line E501 corrected; unrelated formatter changes removed (no repo-wide format claim). Final exact changed blobs verified on transfer. No full suite, CI execution or production deployment; test/read presentation/docs commit uses [skip ci] to avoid excluded full suite, no workflow changes. No real records, external source acquisition, model calls, live E3, frozen evaluator, independent-review material, release or tag. All 16 server processes SIGINT exit 0, four ports absent, four owned scratch runtime databases/sidecars/configs/exports and venv/cache/drivers/logs/tests removed; root absence verified. Raw temporary driver/log hashes retained but not raw files.

Bounded conclusion: the aggregate/configured distinction found in the prior milestone is now explicit, with strict existing selectors retained. No broader semantic or historical data validity, auto-provider discovery, large-corpus/concurrent read snapshot, browser automation, all possible identity combinations or full application qualification claimed. 
