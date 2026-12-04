# Private personal evidence history and recovery validation — 2026-12-04

**Delivered; bounded offline validation passed.** Base `6421273d3d2b548fc9b89f262e7cb3982ef18faf`. [Machine-readable installed demonstration](2026-12-04_p16_readiness/SAFE_PERSONAL_EVIDENCE_HISTORY_RECOVERY_VALIDATION.json). Owner-authorized fallback: read-only history and recovery validation, not a backup or restore product.

## Reconciled boundary

The privacy/backup proposal 13 is non-controlling. FR-19, Roadmap R3 and §11.6, and the previous manual ledger foundation require supported backup/recovery before irreplaceable personal evidence becomes central. The earlier WSL populated-upgrade rehearsal used the SQLite backup API on fabricated disposable data, not an approved user-facing backup mechanism. There is no supported personal restore interface to extend. Accordingly this milestone does not create, collect, download, export, restore, merge or replace any user's profile or offer a new backup surface. No destination profile is written. The existing replaceable-description warning remains. Personal assessment, matching and all semantic gates remain unchanged.

## User journey

Open Private profile → Personal evidence → **View revision history** on a record, including withdrawn records. The existing app-local CSRF and loopback/network-mode boundary is reused. A POST carries the private record identity in its body; it is a read operation, not a mutation. The fixed path contains no record identity or description. It returns an ordered, read-only view, with a back link and no edit/review/restore controls. All revisions use the existing escaped mixed-direction text presentation. History identifies the original recorded statement, explicit user review, correction, and withdrawal, distinguishes the latest revision from historical revisions, and states that user review is not independent verification. Corrected is a transition to self-reported, not a new assessed status. Withdrawal is inactive, not erasure.

The store uses a SQLite read-only connection and query_only; does not initialize schema or write records on the history path. Unknown records return 404, invalid lineage 409 without rendering their text; missing CSRF 403, direct GET of the history route 405, network mode disabled 404. Ordinary SQLite read-only access to the configured runtime is not an immutable snapshot or a guarantee of no transient SQLite sidecars.

## Recovery validation, no restore

The existing revision model and description validation are reused in validate_history. Require a single writer-shaped stable identity, consecutive revisions beginning with self-reported, normalized valid field values, UTC-aware timestamps, and a supported transition. Review must follow self-reported with exactly unchanged description. Correction changes at least one description field and returns to self-reported. Withdrawal retains the description and is terminal. Revision 100 is reserved for withdrawal. Revision order, not timestamp monotonicity, establishes sequence. No independent truth, identity of the human reviewer, signatures, or completeness guarantee.

The new installed-Python diagnostic only inspects an explicitly selected, separately prepared, closed, self-contained SQLite copy:

```bash
python -m jobhunter.personal_evidence_recovery /absolute/path/to/closed-scratch.sqlite3 --closed-snapshot
```

The operator must confirm the copy is separate and quiescent. No config discovery, file search, network, copying, destination argument, export, or restore. Missing/unconfirmed file, final-component symlink, sidecar (-wal/-shm/-journal, even empty), size over 512 MiB, incompatible table shape, integrity/FK or lineage failure are refused. Opens mode=ro&immutable=1 only under this explicit closed-copy precondition; query_only and trusted_schema=OFF. Validates SQLite integrity/FKs and bounded personal ledger (100 records, 100 revisions each), including expected column order, non-null and primary key shape. Exit 0 reports counts only; exit 2 reports a generic reason, not description text. Sidecar absence cannot prove quiescence or a complete snapshot; the operator's attestation is essential. No cryptographic authentication, missing-record detection, backup format compatibility, arbitrary database provenance, arbitrary corruption or recovery guarantee. Do not select a live DB. A PASS does not authorize restoring any profile.

## Installed demonstration

Exact base in disposable sparse WSL checkout, source/selected safe tests/docs; no real corpus or data materialized. Separate sanitized HOME/env and venv, normal editable dev dependency install plus scratch-only opentelemetry-api==1.45.3 (previously qualified), pip check passed. Python 3.12.3, SQLite 3.45.1, Ubuntu 24.04 WSL2 / Linux 6.18.58.1-microsoft-standard-WSL2, Git 2.43.0; 60 resolved package versions recorded. No repository dependency changes. First lint rejected two nested test context managers, corrected before final test run.

Reused conformant fabricated preparation fixtures in runtime A and separate runtime B with its own configured scratch database, canary and explicit public baseline. Existing exporter invoked only to establish scratch baseline before personal writes, then existing verify, no new export or refresh. No real records. Installed jobhunter init per runtime, absolute paths and separate parents. Fictional configured model identities, bound non-listening model endpoint; Python child audit hook permits only owned UI endpoint (not OS-level egress isolation).

Actual installed `jobhunter-app --config <A scratch config> --host 127.0.0.1 --port 35329 --no-browser` three times, third with --allow-network while still bound only to loopback. Owned PID/listener verified, graceful SIGINT exit 0. Seventeen HTTP checks: nine 200, four 303, one 403, two 404 and one 405. Four existing deliberate form writes create/review/correct/withdraw fabricated mixed-language content; history reads via POST, no history mutations. The ordered history renders:

| Revision | Event | Stored state |
| --- | --- | --- |
| 1 | Recorded | self_reported |
| 2 | Reviewed | user_reviewed |
| 3 | Corrected | self_reported |
| 4 | Withdrawn | withdrawn |

Actual history after restart preserves all four revisions, exact escaped descriptions, inactive withdrawal and historical-versus-current labels. Bad CSRF, unknown identity, direct GET and network mode refused. No text/identity in URL, no active review controls in history. Daily panel hash unchanged; all source-table row sets unchanged by history and all nonpersonal rows unchanged by deliberate personal writes. Priority, jobs and public selection preserved. Existing verify succeeds. All 13 scratch public files and nine unrelated runtime B files byte-identical; private marker absent from public JSON. Integrity/FK checks pass.

After stopping services, used the previously rehearsed SQLite backup API **only in the disposable test driver** to prepare a new standalone scratch file from A, then closed both connections and confirmed no sidecars. Not a product backup or restore; source is never used as a restore destination. Installed diagnostic invoked on seven inputs:

| Input | Exit | Observation |
| --- | --- | --- |
| Confirmed closed copy | 0 | records=1, revisions=4, withdrawn=1 |
| Without confirmation | 2 | refusal |
| Empty WAL sidecar | 2 | refusal |
| Separate copy missing revision 2 | 2 | lineage refusal |
| Separate copy with changed reviewed text | 2 | lineage refusal |
| Non-SQLite bytes | 2 | safe refusal |
| Missing file | 2 | refusal, no file created |

The two invalid-lineage copies were deliberately damaged by SQL in the scratch driver as negative controls only, not supported producer output. Validator left each inspected file/inventory unchanged, valid copy and source DB hashes unchanged after snapshot preparation. No restore was performed. Integrated HTTP test independently refuses an invalid history in a separately damaged fabricated DB with 409 and no record text. Snapshot and negative-copy fingerprints retained in receipt, no private text, copies or raw DB published.

## Validation

74 selected tests pass in 15.92s, warnings-as-errors, no regression socket events. Changed-Python Ruff and git diff --check pass. Tests extend existing personal evidence/public corpus coverage; lineage tests include invalid first state, gap, changed review, unsupported transition, missing file, symlink, all three sidecar types and no read-time initialization. Integrated history test covers order, correction/withdrawal, restart, refusal, private rendering and row/file preservation. No permanent parallel backup harness.

```bash
python -m pytest -q -W error --basetemp ../pytest-first \
  tests/test_personal_evidence.py tests/test_public_corpus.py tests/test_job_workflow.py \
  tests/test_job_comparison.py tests/test_web_app.py tests/test_web_corpus_health.py \
  tests/test_phase1_report.py tests/test_public_corpus_cli.py tests/test_storage.py
```

All three shutdowns and owned port absence verified. Disposable root, checkout/venv/cache, DBs/sidecars, scratch exports, snapshot copies, guards/logs/tests removed; root absence verified. Raw temporary driver/log hashes retained, no raw files published. AI-assisted implementation and validation. Full suite and GitHub CI not executed; scoped publication uses [skip ci] without modifying CI controls. No production installation or checkout access, real CV/records, new exports/downloads/sharing, account interaction, employer contact/application, acquisition, live E3/models, frozen evaluator, independent-review packets, release or transition of semantic gates. Master 28/45 and live E3 HOLD; independent review/adoption open. No qualification of arbitrary concurrent workloads, visual browser/JS/screen-reader behavior, actual backup/restore, snapshot authenticity or completeness.
