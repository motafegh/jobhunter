# Local opportunity review checklist — 2026-12-04

**Delivered and bounded offline validation passed.** Base `abfe7ffa619589cb0c8cdcf18c3a28bbdf6075d5`. [Machine-readable installed demonstration](2026-12-04_p16_readiness/SAFE_LOCAL_REVIEW_CHECKLIST.json). Manual local preparation reminders only; not reviewed personal capability evidence, automated preparation, an application tracker, semantic review, or employer contact.

## User journey

1. Open a saved posting in the existing Shortlist; choose **Review checklist** on the detail page. The panel is available even for a discovered-only posting.
2. Enter a task or question (1–500 trimmed characters) and choose **Add task**. Open/done counts and a creation-ordered list reflect the stored state.
3. Expand **Edit task**, save changes, or choose **Mark done** / **Reopen**. Completion means the user finished a reminder, not that any employer criterion is satisfied.
4. Expand **Remove task**, explicitly check the permanent removal confirmation, then submit. Deleting the final item returns to the empty state. Back to shortlist is a local link.

Text controls have explicit labels, direction auto, individually named task action buttons, native keyboard-operable disclosures and a separate removal form. The actual loopback HTML includes these controls; visual rendering/keyboard/screen-reader compliance was not independently measured.

## Storage and authority

Existing JobWorkflowStore owns the additive `job_user_review_tasks` table/index, FK to stable job_postings.id and optional FK to the source version present when a task was created. No parallel application tracker and no destructive change to job_user_workflow or its free-text note. Additive initialization also closes the workflow schema connection explicitly. The source-version marker is context only, not a citation or a claim. A revision notice compares immutable creation context to the latest stored source version (including the transition from no version); editing, completing, reopening and source revision do not rebind the original context. This is not a transactional snapshot of the employer's current posting or a reviewed personal profile.

Checklist available on any known local posting, including shortlisted ones; removing a shortlist mark does not remove tasks, and management remains accessible on the posting. This deliberate choice preserves independence from exclusive triage. No automatic task creation. Stable task identity uses AUTOINCREMENT; 100 tasks per posting maximum and 500 characters per item, checked on writes. Mutations serialized in SQLite BEGIN IMMEDIATE and scoped to posting and task revision, with idempotent no-change edits/status actions at current revision and 409 for stale revisions. Add is intentional creation, not deduplicated by wording. Explicit confirmation required for permanent logical deletion; no secure-erasure or undo promise. Unknown posting/task/cross-posting ID 404, invalid action/input/confirmation 422, CSRF failure 403. Fixed local 303 redirects to detail #review-checklist. No operation manager, model, export or application call. No public corpus implementation or semantic gate changes.

## Executed product proof

Exact pinned main in a separate disposable sparse WSL checkout, no corpus materialized, sanitized HOME/env and isolated venv. Installed repository dev constraints with scratch-only previously qualified opentelemetry-api==1.45.3; pip check passed. Python 3.12.3, SQLite 3.45.1, Ubuntu 24.04 WSL2 / Linux 6.18.58.1-microsoft-standard-WSL2, Git 2.43.0; exact 60 package versions in receipt. No host dependency or configuration changes. First lint found a one-character-overlong docstring; shortened, final lint/tests pass.

Reused existing conformant fabricated public corpus / shortlist fixtures: fa01 Persian, en02 native English, new03 discovery-only; runtime B independent fa01 with its own local reminder, DB/config/canary/output. Authored validated fixture artifacts and seeded dispositions are not generated or independently reviewed; Capability fixture is an opaque downstream sentinel. Installed jobhunter init per scratch runtime, existing explicit scratch export/verify solely to establish prior bytes, no new export feature or refresh after source revision. Separate runtime parents and output directories. Python audit guard allows only owned UI endpoint; configured fictional model identities and bound non-listening model endpoint, no model or external request. Not OS-level egress isolation.

Actual `jobhunter-app --config <A scratch config> --host 127.0.0.1 --port 36633 --no-browser` twice, owned PID/listener confirmed, graceful SIGINT exit 0. Driver uses real local GETs and CSRF-protected form POSTs. 22 interactions: 9 GETs 200, 7 valid POSTs 303, 6 rejected POSTs (403, two 422, 404, two 409). Observed:

- Shortlist links to both postings; empty checklist and labelled bilingual form rendered.
- Add Persian reminder, check escaped HTML, add independent English question, cross-posting task mutation rejected.
- Edit, reject stale status request, mark done, repeat done without change, reject removal without confirmation.
- Verify existing public export while tasks exist, all 12 files unchanged and private text absent. No automatic export. Evidence/workflow full-row fingerprints and priority results unchanged.
- Stop service, record source revision via existing _revise_source / storage writer, restart with new CSRF token. Task persists done with creation version 1, current stored version 3, task revision 3. Revised Persian description and missing configured English analysis visible; explicit source-changed reminder displayed.
- Reopen, reject stale confirmed deletion, explicitly confirm and remove at current revision. Empty state returns; English question remains. No non-task row changes due to task actions; historical semantic artifacts retained after separate source revision. Old export verify exits 1 after revision because source changed, bytes still unchanged, no refresh.
- Independent runtime B nine files byte-identical after baseline, including private task in its DB. Integrity and FK checks pass. No contact, acquisition, application, or processing operation.

## Validation

Final 59 selected tests pass in 12.27s, warnings-as-errors, no regression socket events. Changed-Python Ruff, selected format and git diff --check pass. Earlier 59 passed before docstring-only lint correction; final suite executed on exact published implementation bytes. Tests extend existing workflow and public corpus files, including unshortlisting without removing tasks, no-source context, invalid NUL/unknown task, CSRF, empty/long text, cross-posting IDs, stale edits, safe removal, mixed-language escaping, restart/revision and evidence/export isolation. No new standalone harness committed.

```bash
python -m pytest -q -W error --basetemp ../pytest-final \
  tests/test_public_corpus.py tests/test_job_workflow.py tests/test_job_comparison.py \
  tests/test_web_app.py tests/test_web_corpus_health.py tests/test_phase1_report.py \
  tests/test_public_corpus_cli.py tests/test_storage.py
```

Both listeners stopped, disposable root including checkout, venv/cache, databases and sidecars, scratch exports, guards/logs and tests removed; absence verified. Raw scratch driver/log hashes in receipt, no private task text or actual user data published. No full-suite or GitHub CI run claimed; scoped publication uses [skip ci] without changing CI controls to avoid running out-of-scope tests. This is not qualification of arbitrary concurrent workloads, visual accessibility, secure deletion, or backup of irreplaceable personal evidence. No actual user checkout/runtime, real records/corpus, external source acquisition, employer contact/applications, live E3/models, frozen evaluator, independent-review package, release or transition of semantic gates. Wheel investigation remains out of scope. Master 28/45 and live E3 HOLD; independent review/adoption open.
