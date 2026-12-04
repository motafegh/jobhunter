# Private daily opportunity review — 2026-12-04

**Delivered; bounded offline validation passed.** Base `693c17d1354836e1f7d250ddcf8cb2ca66032276`. [Machine-readable installed demonstration](2026-12-04_p16_readiness/SAFE_DAILY_OPPORTUNITY_REVIEW.json). A coherent landing section in the existing dashboard, not another checklist increment or a new tracker.

## Use the feature

Open the existing dashboard at /. **Daily opportunity review** precedes the existing research hero, with four distinct, read-only destinations:

| Card | Meaning | Destination |
| --- | --- | --- |
| Saved opportunities | Local Review later postings | /jobs?triage=review_later |
| Open preparation | Saved postings with at least one open private task | /jobs?triage=review_later&preparation=open |
| Changed source context | Saved postings with any task whose creation source differs from latest stored version, including done tasks | /jobs?triage=review_later&preparation=changed |
| Missing latest-source evidence | Saved postings with no parsed latest source OR no stored English v2 OR no stored accepted compatible English analysis for latest source | /jobs?triage=review_later&evidence=missing |

These are overlapping counts of postings, not task totals or readiness scores. The evidence card deliberately reports latest-source **stored inventory gaps**, not exact configured currentness. Existing stored badges do not validate provider/model or projection dependency; the panel links separately to existing /report and job detail for configured admission. Missing or older evidence is not an employer fact, negative finding, eligibility or suitability assessment. Dashboard does not invoke that broader report on load. The new evidence filter is scoped to the shortlist and combines with existing preparation/search/source/analysis/lifecycle filters before result cap. Other catalog views ignore this filter. Reset and comparison behavior remain intact; links back to dashboard and direct checklist navigation. No task text in overview or URL. Empty shortlist, zero matching states, no stored source context and unavailable task summary are distinguished. No automation, write or export hook.

## Engineering boundary

Existing WebRepository.list_jobs(triage="review_later", limit=500) supplies the bounded dashboard slice; existing JobWorkflowStore.review_task_summaries supplies one aggregate batch (at most 500 distinct posting IDs). No extra per-row task query. WebJobRow.stored_evidence_gap is the shared predicate used in counts and destination filtering. Dashboard counts first 500 saved rows in existing catalog order; at that cap it explicitly warns counts may be truncated and filtered lists may find other matches. Existing catalog scan and independent database connections remain; no large-corpus latency or atomic concurrent snapshot claim. No new schema, tracker, ranking, model, exporter or semantic admission logic.

## Installed demonstration

Exact base in disposable sparse WSL checkout, source/selected safe tests/docs, no corpus materialized. Separate venv and sanitized HOME/environment. Normal editable dev dependency install plus scratch-only opentelemetry-api==1.45.3 (previously qualified), pip check passed. Python 3.12.3, SQLite 3.45.1, Ubuntu 24.04 WSL2 / Linux 6.18.58.1-microsoft-standard-WSL2, Git 2.43.0; 60 resolved package versions recorded. First edit script stopped before writing due to a quoting error, corrected. No repo dependency change.

Reused conformant fabricated preparation fixtures: fa01 Persian, en02 native English, new03 discovery-only with zero tasks, other04 unlisted with an open task. Runtime B separate fabricated fa01 with private reminder, config/database/canary/output. Third empty scratch runtime for actual empty dashboard. Authored fixture analysis and seeded accepted dispositions are not generated or independently reviewed; Capability fixture is an opaque downstream sentinel. Installed jobhunter init per runtime; existing explicit scratch export/verify only to establish prior bytes in A/B, no refresh after source revision. No new export behavior or real corpus. Explicit absolute paths and separate parents. Fictional configured model identities, bound non-listening model endpoint; Python child audit hook permits only owned loopback endpoint, not OS-level egress isolation.

Actual `jobhunter-app --config <scratch config> --host 127.0.0.1 --port 35149 --no-browser` three times, owned PID/listener verified; graceful SIGINT exit 0. Driver parses and follows actual rendered card hrefs. 21 GETs: 20 HTTP 200, invalid evidence parameter HTTP 422. No POST. Observed:

| Dashboard path | Before revision | After revision and restart |
| --- | --- | --- |
| Saved | 3 (new03, en02, fa01) | 3 (same order) |
| Open | 1 (fa01) | 1 (fa01) |
| Changed context | 0 (empty) | 1 (fa01) |
| Missing latest-source evidence | 1 (new03) | 2 (new03, fa01) |

Unlisted other04 remains outside all four paths. New03 shows zero tasks/no stored context. Initial open and missing-evidence intersection empty; after existing source writer records fa01 revision and restart, fa01 overlaps open, changed and evidence-gap views. Its counts remain 1 open/1 done, both tasks changed context; revised Persian detail and missing configured English analysis visible. Existing two-job comparison shows four accepted claims before revision, three afterward (only unrelated en02); old Persian evidence withheld. Combined filters, empty results and reset checked; actual empty installation shows four zeros and browse-local-jobs recovery. No task text on landing or shortlist. Existing detail remains private. Task, notes/triage, posting/source and semantic row fingerprints equal before/after each read journey; separately authorized fabricated source revision adds a new detail version and retains historical artifact rows. Priority results unchanged. All 13 prior scratch public files byte-identical; verify succeeds with tasks, exits 1 after the independent source revision (stale export), no refresh. All nine unrelated runtime B files unchanged. SQLite integrity/FK checks pass. No acquisition, model, application or employer operation.

## Validation

62 selected tests pass in 12.20s, warnings-as-errors, no regression socket events. Changed-Python Ruff, selected format and git diff --check pass. Existing integrated test asserts all card links/counts, one aggregate batch, combined filters before cap, invalid input, overlap, no tasks/empty, revision and comparison, model-only settings change does not turn stored counts into configured claims, and explicit unavailable-summary UI via injected missing read result (not a real DB fault). Existing report/currentness tests remain included. No permanent parallel harness.

```bash
python -m pytest -q -W error --basetemp ../pytest-first \
  tests/test_public_corpus.py tests/test_job_workflow.py tests/test_job_comparison.py \
  tests/test_web_app.py tests/test_web_corpus_health.py tests/test_phase1_report.py \
  tests/test_public_corpus_cli.py tests/test_storage.py
```

All three shutdowns and owned port absence verified. Disposable root, checkout/venv/cache, databases and sidecars, scratch exports, guards/logs/tests removed; root absence verified. Raw temporary driver/log hashes retained in receipt, no raw files published. No visual browser/JS, screen-reader, concurrent-read or large-corpus performance qualification. No full-suite or GitHub CI result claimed; scoped publication uses [skip ci] without changing CI controls. No real records, actual installation/checkout/runtime, source acquisition, new export feature, employer contact/application, live E3/models, frozen evaluator, semantic gate changes, release or independent-review packet work. Master 28/45 and live E3 HOLD, independent review/adoption open. Earlier wheel error remains out of scope.
