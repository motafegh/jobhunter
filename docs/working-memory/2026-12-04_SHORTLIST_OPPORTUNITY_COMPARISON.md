# Shortlist opportunity comparison — 2026-12-04

**Delivered and bounded offline verification passed.** Base `41e8a17363e4e8ae414b1833ea7caca664dbe130`. Extends the existing P2.3A factual comparison and local Review later shortlist; does not reopen semantic admission or create an application workflow. [Machine-readable installed demonstration](2026-12-04_p16_readiness/SAFE_SHORTLIST_OPPORTUNITY_COMPARISON.json).

## Use the feature

1. Open Shortlist (`/jobs?triage=review_later`). The independent Compare column has transient checkboxes, not the existing bulk-operation checkboxes.
2. Select two or three distinct saved jobs; choose **Compare selected jobs**. The GET form submits `/compare?from_shortlist=1&job=...&job=...` in visible catalog order. No preference write, operation or export hook. Clear selection resets the form. Back to shortlist / Choose again links return to an unselected catalog.
3. Read the original-source panel (original title, description, recorded location/employment/salary/experience/education fields, local lifecycle and version count) separately from accepted English analysis. Required, preferred and other/unspecified claims have separate headings. Duties retain source-backed evidence drilldowns; unknown fields are explicitly not recorded. Original text uses dir=auto, language attribute for Persian/English, and opens automatically when current claims are unavailable. Existing responsive columns stack on narrow viewports.
4. A changed source can still appear in the selection, but its previous claims are not admitted as current. Discovery-only jobs remain selectable with an explicit no-current-parsed-source notice. No eligibility or personal match, ranking or inferred work conditions.

The same existing job_comparison builder, canonical registry review reader, current translation dependency checks, optional Capability grouping, comparison route/template and JobWorkflowStore are used. Shortlist mode validates two or three distinct IDs and membership in existing Review later state, rejects Market-origin/wording-filter mixing, and returns a recoverable HTML error (422 or 404) rather than silently dropping a job. General comparison remains available with its existing one-to-three selection and wording search. Selected-only claim display uses the existing per-job reader filter, with its underlying 5,000-artifact bounded read unchanged; not a new unbounded or snapshot-consistent query. No explicit LM Studio translation model means offline mode uses a request-local settings copy with translation provider disabled, preserving native-English evidence and withholding unavailable translated evidence rather than attempting discovery. No config write. Google without required key similarly withholds; only the missing explicit LM Studio identity and native control were exercised.

## Installed demonstration

Exact main pinned in isolated WSL2 scratch clone, sparse source/safe tests/docs, separate virtual environment, explicit fabricated runtime parents A and B. Python 3.12.3, SQLite 3.45.1, Ubuntu 24.04 WSL2, Git 2.43.0. Installed repository dev constraints using `pip install -e '.[dev]'`; initial opentelemetry-api 1.46.0 deprecation warning stopped warnings-as-errors collection, so scratch-only installed prior qualified 1.45.3 and pip check passed. No dependency declaration change; 60 resolved package versions recorded. Initial edit command quoting error wrote nothing; formatting errors corrected. No wheel investigation restarted.

Existing conformant public-corpus fixture helpers seeded fa01 (Persian, one required claim), en02 (native English, source sentences about required Python knowledge, preferred SQL knowledge, and building Python services; Berlin/full-time fields; actual v9/v30 typed/persistence/evidence checks), and discovery-only new03. All three explicitly marked Review later in fixture with a private note. Native variant is optional; existing fixture behavior unchanged. Runtime B separate fabricated fa01 and config/output. Capability fixture is an opaque downstream sentinel, not model generation. Fixture-seeded accepted dispositions are not independent review. Explicit scratch export/verify only to establish prior bytes using existing exporter; comparison performs no export, and no refresh after source revision.

Installed commands: `jobhunter init --path <scratch config>` per runtime; `jobhunter-corpus --config <scratch config> export|verify --output-dir <same runtime explicit-export>` for baseline only; `jobhunter-app --config <A config> --host 127.0.0.1 --port 36179 --no-browser` twice, owned PID/listener checked, graceful SIGINT exit 0. Existing fixture source writer records revision between server runs. Python child audit hook permits only owned loopback endpoint; explicit fictional model identifiers and bound non-listening model endpoint, no denied events, not OS-level egress isolation.

Actual GET flow from catalog form control order:

| View | Order | Accepted claim counts |
| --- | --- | --- |
| Shortlist catalog | new03, en02, fa01 | n/a |
| Two selected | en02, fa01 | 3, 1 |
| Three selected | new03, en02, fa01 | 0, 3, 1 |
| After fa01 source revision | en02, fa01 | 3, 0 |

All six valid GETs returned 200, four invalid selection GETs returned 422 (empty, single, duplicate, four jobs), unknown ID 404. Recovery links and no comparison columns for errors. Pair shows original Persian description, accepted native duty/preference/required claims, work conditions and missing fields. Revised Persian description and stale-evidence notice present; independent native claims unchanged. No POST, model, acquisition or employer operations. Evidence and workflow full-row fingerprints identical before/after each comparison, local priority results equal, source revision adds a new detail version separately and old derived rows retained. All 12 baseline public files byte-identical throughout; existing verify after revision exits 1 because source changed, no refresh. All nine unrelated runtime B files byte-identical; private note absent from tested public JSON. SQLite integrity/FK checks pass. No browser JS execution, screenshot or measured accessibility/user time claim.

## Validation

Final 55 tests pass in 9.01s, warnings-as-errors; no regression socket connect/getaddrinfo events, Ruff on changed Python, test format and git diff --check pass. Earlier successful iterations: 54 then 55; exact final files retested after evidence assertion and language annotation refinements. Existing comparison tests include accepted-only fallback, literal search, mapping, capability overlay, stale/pending/rejected and escaped content; new integrated fixture tests two/three, invalid selection, no-longer-marked job, read-only row/exports and separate-runtime checks, revised evidence and no automatic model discovery. No new harness or registry committed.

```bash
python -m pytest -q -W error --basetemp ../pytest-publish \
  tests/test_public_corpus.py tests/test_job_comparison.py tests/test_web_app.py \
  tests/test_web_corpus_health.py tests/test_phase1_report.py \
  tests/test_public_corpus_cli.py tests/test_storage.py
```

Actual installed 11 GETs across two app starts, both shutdowns passed, port absent; disposable checkout, venv/cache, databases/sidecars, scratch exports, guards/logs/tests removed; root absence verified. Raw temporary driver/log hashes in receipt, no raw files retained. No full-suite or CI result claimed; scoped publication [skip ci] without modifying CI controls. No actual user installation, runtime, records/corpus, new export feature, live source/model/E3, frozen evaluator, independent-review, semantic gate, release or application/contact changes. Existing master 28/45 and live E3 HOLD; independent review/adoption open.
