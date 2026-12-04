# Local shortlist — product increment, 2026-12-04

**Delivered:** manually save a discovered posting for later from the existing Jobs catalog or job detail; reopen the Shortlist navigation item; remove a mark without sending or applying. Tested against exact published base `ebde1e94ddbd12607dd3affad7b4c2bf79b18c7c` plus the eight changed implementation/test blobs. [Observed HTTP lifecycle, export and row fingerprints, versions and validation](2026-12-04_p16_readiness/SAFE_LOCAL_SHORTLIST_WORKFLOW.json).

## Short demonstration

1. Open Jobs in the local browser application. Use **Save for later** beside a posting (or on its job detail). The browser returns to the catalog or detail.
2. Select **Shortlist** in the sidebar (the existing `/jobs?triage=review_later` filter). Search and existing catalog filters still work. Only locally marked postings appear. The shortlist view omits Quick Add; the existing bulk workflow controls are retained as separate deliberate actions.
3. Reopen a saved detail. The mark is independent of whether source detail, translation or accepted analysis is available. It survives application restart and recording a new source revision.
4. Choose **Remove from shortlist** on the row/detail. Removing from the shortlist returns to the filtered shortlist; if it is empty, the view offers browse-local-jobs and clear-filters links.

No separate preference registry, new table, application tracker or semantic gate. This is the existing exclusive Review later triage state, keyed by stable local Jobinja posting ID resolved to job_postings.id in job_user_workflow. Saving intentionally selects that triage state (including from Interested); removal resets Review later to Unreviewed, **not** to the previous triage state. Existing notes are preserved. Other triage selections can remove a mark. Repeated shortcut saves/removes are no-ops including timestamp; a stale removal cannot overwrite another triage state. General existing triage/bulk semantics remain unchanged. Marking is local-only; changing existing triage can affect its pre-existing local acquisition priority semantics, not employer evidence.

The shared JobWorkflowStore.set_shortlisted uses a transaction with BEGIN IMMEDIATE and closes its connection; only the existing workflow row is updated. The POST /jobs/{source_job_id}/shortlist action uses the existing local form CSRF protection, typed save/remove actions and fixed internal redirect views; unknown job is 404. No acquisition/analysis operation manager, export hook, application submission or contact. No public corpus implementation change. Catalog row forms are separate from bulk form; checkboxes retain association by form ID. Small existing stylesheet additions wrap detail controls and size row actions. No browser JS dependency for the shortcut.

## Executed product proof

Disposable WSL checkout of exact base (blob-filtered shallow clone, detached sparse source/selected safe tests and docs, no committed corpus), separate venv, sanitized environment and explicit scratch data/evidence/DB paths. Ubuntu 24.04 WSL2 / Linux 6.18.58.1-microsoft-standard-WSL2, Python 3.12.3, SQLite 3.45.1, Git 2.43.0. Installed `python -m pip install -e '.[dev]'` with normal repository constraints, pip check passed, exact 60 package versions in receipt. No user's checkout, actual runtime or real source content accessed. Setup repository/package network only.

Reused existing conformant fabricated public corpus fixture writers: runtime A fa01 Persian and en02 native English; runtime B independent fa01, separate DB parent/config/output. Authored analysis and seeded accepted dispositions are not generated or independently reviewed; Capability remains the existing storage sentinel. Source revision via existing _revise_source / JobHunterStore.record_job_detail, not SQL mutation. Runtime A starts with fa01 Interested and private note, runtime B is sealed after its own explicit export/verify and quiescence. Python child audit hook allows only owned UI loopback socket endpoint, explicit fictional model identifiers with a bound non-listening endpoint; not an OS-level network sandbox.

Actual installed `jobhunter init --path <scratch config>`, `jobhunter-corpus --config <scratch config> export|verify --output-dir <same runtime explicit-export>`, and `jobhunter-app --config <A config> --host 127.0.0.1 --port 34349 --no-browser`. Three distinct server starts, verified owned PID/loopback listener and graceful SIGINT exit 0. No application submission, employer contact, acquisition or generation commands. Driver sends real HTML form GET/POST requests to the running app with its actual CSRF token; does not execute browser JS or take screenshots. 20 HTTP interactions: 11 GETs 200; six valid POSTs 303; invalid token 403, unknown job 404, invalid send action 422. Regression additionally rejects an unapproved redirect view.

Observed sequence:
- Empty shortlist; catalog lists fa01 and en02.
- Catalog save fa01; detail shows removal action and existing accepted English; repeated save preserves whole workflow state.
- Save en02 from detail; shortlist contains both; remove en02 from shortlist, fa01 remains.
- Restart service, new CSRF token, fa01 still marked. Record source revision, restart again, revised source is visible, prior configured derivatives absent, original mark/note still intact.
- Remove fa01, repeated remove leaves exact workflow state unchanged, shortlist returns to empty.
- Source/translation/analysis/Capability row fingerprints and posting rows unchanged by save/remove; the separate recorded source revision adds the new detail row and leaves historical semantic rows unchanged. Stored accepted status is not changed by triage. The configured report includes local triage changes but unchanged evidence fields.
- 11 public files byte-identical across marking/removal before source revision; verify and explicit re-export succeed, no automatic export. Revision invalidates old export, explicit re-export removes four stale fa01 derivative files; seven files remain, all five en02 files unchanged. Private note and review_later marker absent from tested public JSON. All nine independent runtime B files byte-identical after baseline, including its DB/config/canary/export inventory. SQLite integrity and foreign-key checks pass on A. No automatic application or operation manager entries in integrated tests.

## Validation

Final warnings-as-errors **43 passed in 7.05s**, no regression socket connect/getaddrinfo events, changed-file Ruff checks, test format and git diff --check pass. Existing test_web_app.py includes discovered-only posting shortcut, test_public_corpus.py adds the integrated fabricated lifecycle/CSRF/restart/revision/decoy regression. Prior outdated report-heading assertion updated to existing configured-readiness wording (not a product reporting change). First run also incorrectly compared full report rows including intended triage changes, corrected to compare evidence separately. A decoy byte assertion initially saw delayed SQLite fixture connection cleanup (main file/WAL/SHM inventory changed as unreachable connections closed); collect unreachable connections before sealing baseline and at final comparison, then complete file comparison passes. No live data or direct manufacture of the lifecycle.

```bash
python -m pytest -q -W error --basetemp ../pytest-sealed \
  tests/test_public_corpus.py tests/test_web_app.py \
  tests/test_web_corpus_health.py tests/test_phase1_report.py \
  tests/test_public_corpus_cli.py tests/test_storage.py
```

All three app shutdowns verified, owned port absent. Disposable root and test state removed, exact tested Git blobs transferred and verified. No full-suite or CI result claimed; scoped publication uses [skip ci] so excluded normal full suite is not launched. Workflow controls unchanged.

## Interrupted wheel task (not completed or restarted)

Before redirection the earlier non-editable wheel investigation had established no equivalent proof in inspected onboarding/PR8 documentation; built exactly one local wheel from the same base. `jobhunter_local-0.1.0-py3-none-any.whl`, 782725 bytes, SHA-256 `9f496e10459ccd316c26c74ea38087220b50cbfbfeff6bcd630ed9db1312140e`; build inputs setuptools 84.2.1, wheel 0.48.0, packaging 26.4, pip 24.0, Python 3.12.3. Inspected archive CRC/RECORD, six console scripts and exact source parity of 265 package files (236 Python, 23 templates, two CSS, one JS, one SVG, one webmanifest, one TOML; 271 archive entries total). Installed 52 package versions without editable paths/PYTHONPATH from the local wheel, pip check passed; source checkout removed (untracked build directory was generated by build, tracked files unchanged). Installed import and direct_url archive hash confirmed. Driver reached all six help commands, ordinary init/plan/list, seeded fabricated read/report/export, actual loopback GETs including static byte checks, graceful shutdown, and repeat export identity checks. **Final read-only SQLite integrity inspection raised sqlite3.DatabaseError: database disk image is malformed** at qualify.py line 152, rows() line 48, after the repeat export. Final preservation and decoy assertions and result record were not reached. Cause unresolved; neither full wheel/runtime integrity nor packaging qualification claimed. No rerun or repair attempted after redirection. Wheel driver SHA-256 b50b61d9a24cf1bf2c7cf763d5c8d022146f008fa331e356567e15f874eac40d, failure log 4bc369b7cab9753e0d4cb8c0aae8b7960a3d5ce20da69c8624d04eb4b8d4e2ef, inspection JSON 589bd5f0ff650951dae58d87fac176ff2b212c2565ce65600d9b41752eaf8c82; raw temporary files not retained. Wheel listener 37503 absent, whole wheel scratch root removed along with wheel. No published artifact or release.

## Boundaries

This increment implements manual local shortlist usability, not application management, a matching/recommendation system, or autonomous pursuit. No source acquisition, contact/application, private preference export, live model/E3, frozen evaluator, independent-review package, production installation or release. No broader concurrent write, browser layout/JS, arbitrary historical data or wheel qualification claim. Master 28/45 and semantic gates unchanged; independent review/adoption open, live E3 HOLD.
