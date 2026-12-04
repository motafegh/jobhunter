# Offline populated-installation upgrade and snapshot recovery — 2026-12-04

**PASS — bounded reporting-revision upgrade and recovery from a preserved prior snapshot.** Prior source `3c48515deee183306b3f2b4b166ff2361262be39`, upgrade target exact published main `9b5d437dd237254f54652367dcaaef9e71d0130f`. Both packages identify as jobhunter-local 0.1.0; the Git revision, not the package version alone, distinguishes them. [Sanitized machine-readable evidence](2026-12-04_p16_readiness/SAFE_WSL_POPULATED_UPGRADE_RECOVERY.json) retains package versions, CLI/status strings, HTTP observations, every public/file fingerprint, all table row fingerprints and schema-object identities. Distinct from the earlier fresh install and same-version transitions. This is not authorization to update a real installation. No production changes, live E3 HOLD, master 28/45, independent review/adoption open, frozen evaluator untouched.

## Revision and isolation

Verified remote main before setup; the exact reporting-version diff changes CLI status/show labels and bounded inventory count, report presentation, template context and read labels, existing tests and documentation. No storage/schema producer, admission or export implementation difference in this pair. Do not extrapolate to migrations across older schemas.

Two separate disposable WSL checkout/home/venv roots beneath a single owned /tmp parent, umask 077; sanitized environment, isolated Git config, no terminal prompting. Each clone used `git clone --filter=blob:none --no-checkout --depth 2 --single-branch --branch main https://github.com/motafegh/jobhunter.git checkout`, verified initial HEAD equals target, initialized non-cone sparse checkout, materialized src, build metadata, README/LICENSE/AGENTS, selected safe tests/setup docs, and detached the requested exact SHA. No corpus/data checkout and no user's checkout or private state accessed. Each `python3.12 -m venv ../venv`, `../venv/bin/python -m pip install --no-input --timeout 15 --retries 1 -e '.[dev]'`, `python -m pip check`, `python -m pip list --format=json`. Both installs exit 0, combined parallel wall 99.53s, same 60 exact name/version pairs (editable checkout locations differ intentionally). Ubuntu 24.04 WSL2 / Linux 6.18.58.1-microsoft-standard-WSL2, Python 3.12.3, SQLite 3.45.1, Git 2.43.0, pip 24.0, JobHunter 0.1.0. Normal repository dependency constraints, not a lockfile; only setup repository/package network. Initial driver equality assertion included editable paths and stopped before seeding, corrected to compare name/version pairs.

Separate scratch runtime parents for old, upgrade, recovery and decoy. Old installed `jobhunter init --path <scratch>/local.toml`, then explicit absolute data/evidence/DB paths, translation_enabled true solely for stored reads, auto translation false, explicit fictional model identifiers, bound non-listening owned loopback endpoint. No init or --force on populated copies. No credential material. All actual installed child entrypoints use selected checkout/venv and HOME, no ambient JOBHUNTER overrides. Python audit guard permits socket.connect/getaddrinfo only owned UI port (getaddrinfo also None); parent HTTP GET only, proxy disabled. Six allowed events total, no denied event, no model request or source acquisition; not an OS-level egress sandbox.

## Prior-version populated fixture and historical controls

Using old installed Python, reuse exact prior tests/test_public_corpus.py _seed_source/_seed_full_chain via runpy/inspect.getsource and local temporary identity/path substitutions, retaining real deterministic projection integrity, versioned analysis validators, persistence and supported storage/review interfaces. Authored qualification-only Persian/English payloads, correct empty responsibilities, no model or human review. Fixture acceptance status is seeded; Capability remains an opaque storage sentinel. Source detail hash labels are fixture placeholders, file/row fingerprints are real. Source evidence references are nonexistent scratch-relative fabricated paths (no raw source files); separate evidence-directory and unrelated text canaries are not provenance evidence.

- fa01 source 1, translation 1 (translation-model), accepted English v28/v5 ID 1, original v9/v4 ID 2, Capability 1. Configured current-compatible.
- fa02 source 2, translation 2 (other-translation-model), accepted English v30/v5 ID 3, original ID 4, Capability 2. Valid stored chain under a nonselected translation model, not configured-current.
- fa03 source 3, translation 3, accepted English v30/v5 ID 5, original ID 6, Capability 3; old writer JobHunterStore.record_job_detail records new parsed source ID 4 using existing fixture revision wording/fields. Prior chain is historical, not current. No direct SQL mutation.
- fa04 independent decoy seeded through the same old writer, own config/DB/explicit export. No reads of decoy after its baseline except final byte hashes.

Prior installed ordinary reads, report, explicit export/verify and loopback GETs complete before taking snapshot. The old first jobs list has 30 schema objects, 35 pages, schema cookie 21; later old readers initialize additional empty tables/indexes to 63 objects/62 pages/cookie 46. This happens in the prior version before snapshot, not an upgrade migration. Old stored source and derivative evidence remains intact.

## Consistent snapshot and recovery mechanics

1. Stop the prior app by SIGINT, wait for exit 0, verify owned listener absence via ss; all CLI commands exited and fixture writes complete. No concurrent writers in this scratch rehearsal.
2. Copy the scratch config, evidence-directory canary, unrelated file and explicit public export into a new snapshot parent. Use SQLite backup API, not a raw copy of the active main DB:
   ```python
   from contextlib import closing
   import sqlite3
   with closing(sqlite3.connect(old_db.as_uri() + "?mode=ro", uri=True)) as src:
       with closing(sqlite3.connect(snapshot_db)) as dst:
           src.backup(dst)
   ```
   Here old_db and snapshot_db are distinct, absolute owned scratch paths; destination did not exist. Explicit connection close matters. Verified destination self-contained, no WAL/SHM companions, integrity_check ok, foreign_key_check empty. The old runtime at snapshot had a 0-byte WAL and 32768-byte SHM; this observation does not justify ignoring WAL in other databases. Backup handles committed WAL state, but nonempty-WAL/concurrent writer stress was not exercised. Do not use immutable reads on a live or WAL-dependent DB; used mode=ro&immutable=1 solely on the closed sidecar-free snapshot for verification.
3. Seal the 16 snapshot files by path, size and SHA-256. Snapshot has preserved prior config (references prior scratch paths); create separate byte-exact full copies and verify all copied bytes BEFORE rebasing the three absolute scratch data/evidence/database path settings. No model selection or database row rewrite. New runtime opens one copy using ordinary installed jobs list and app startup, not special migration tooling.
4. Recovery creates another byte-exact copy of the untouched snapshot, rebase only the same three path settings, open with prior installed venv. Never open upgraded state with the old application as a downgrade. Verify archive unchanged after both opens and regression runs, prior scratch runtime and decoy unchanged. Snapshot and all copies destroyed after evidence capture.

## Observed database and file preservation

| Observation | Prior completed runtime | Sealed backup | New first read / final | Prior recovery first read / final |
| --- | --- | --- | --- | --- |
| Schema objects | 63 | 63 | 63 / 63 | 63 / 63 |
| Tables including sqlite_sequence | 24 | 24 | 24 | 24 |
| Full table rows including sequence | 24 | 24 | 24 | 24 |
| Source detail / translation / analysis / capability rows | 4 / 3 / 6 / 3 | same | same | same |
| user_version / application_id | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| schema_version cookie | 46 | 1 | 1 / 1 | 1 / 1 |
| page size / count / freelist | 4096 / 62 / 0 | same | same | same |
| SQLite header read/write format | 2 / 2 | 2 / 2 | 2 / 2 | 2 / 2 |
| journal_mode query | wal | delete (immutable connection view) | wal / wal | wal / wal |

Schema cookie change is produced by SQLite backup into a new destination, not a DDL or application migration. The immutable snapshot's journal_mode observation is connection-specific; header WAL format 2/2 unchanged and ordinary opens report wal. All sqlite_schema definitions and every table's full-row fingerprints match prior completed runtime, snapshot, new initial/final and recovery initial/final. Schema SHA-256 190f7c93fe6f838f05f27aec46ce3ed25a898f8b9440da9c05e9fda3b69f271e. Integrity and FK checks pass at every inspected state. Row hashes include stored review notes, request/raw fixture protocol, historical evidence paths and dispositions without publishing those contents.

Prior main file 253952 bytes SHA-256 c94cda608b1f93e2ba40321fd31f46512052bf52667542d35d6d002421d3df3e unchanged across backup and subsequent rehearsal; snapshot 253952 bytes SHA-256 c164831fb9f153ac7f45613473069fcae28b2b8e41fb548400ac70a77aa89138. New and recovered main DB bytes equal snapshot before initial read, immediately after installed jobs list and final inspection. Only final runtime file inventory additions relative to pre-open copies: 0-byte WAL and 32768-byte SHM (may be created by app or verification connections; not attributed solely to app). Config after rebase and both local canaries unchanged. All 16 archive files, 18 prior runtime files after backup including sidecars and all 10 decoy files byte-identical through final checks. Decoy had no sidecars at its baseline; no claim it did. Prior and new tracked checkouts clean.

## Actual installed read and public projection comparison

Per stage (old, new, prior recovery): `jobhunter --config <selected-copy-config> jobs list`, `translations status`, `translations show fa01|fa02|fa03` individually, `jobs review-analysis <id> status` for all three, `report`; explicit `jobhunter-corpus --config <selected-copy-config> export|verify|status --output-dir <same-copy-explicit-export>`. On new/recovery verify existing old export before re-export; verify never changes bytes. App `jobhunter-app --config <selected-copy-config> --host 127.0.0.1 --port <owned-unused-port> --no-browser`; actual ss confirms owned PID/loopback, GET /, /jobs, /report, four translation/analysis available/missing filters, all three detail and capability pages. 13 GETs each, 39 total, 200; no POST/browser JS/screenshots. Three graceful app shutdowns, exit 0, listener absent.

| Surface | Prior | New | Prior recovered |
| --- | --- | --- | --- |
| Parsed / known | 3 / 3 | same | same |
| Dashboard inventory | English v2 current 2; English analysis current 2 | Stored English v2 2; Stored accepted English 2 | old labels |
| Catalog available / missing filters | fa01, fa02 / fa03 | same | same |
| Translation status | current artifacts 2, without 1 | sampled stored artifacts 2, without 1; explicit not configured readiness | old wording |
| Raw translation show exits fa01/fa02/fa03 | 0 / 0 / 1 | same | same |
| Configured review exits fa01/fa02/fa03 | 0 / 2 / 2 | same | same |
| Current accepted fa01 artifact | ID 1 v28/v5 | same ID/contract/disposition | same |
| Configured report projection/accepted/capability | 1 / 1 / 1; fa02, fa03 missing | same; explicit configured scope | same old report |
| fa02 detail | missing English, original ready | missing for configuration, stored-v2 notice, original ready | old badges |
| fa03 detail | missing English and original | configured missing; no misleading stored-v2 notice | old badges |
| Capability fa01/fa02/fa03 | Current / Stale dependency / Not built | same | same |
| Public source/projection/English/original/capability | 3 / 2 / 2 / 2 / 2 | same | same |
| Verify/export/status | exit 0 | existing verify 0, re-export/verify/status 0 | same |

All 12 public files match across old, upgrade, recovery, manifest SHA-256 396d0ed4033a36e60852f92e7c4186174e1dfd30548ee0769ca91dd46077efb7. fa02 remains exportable without configured readiness; fa03 exports only revised source, four old derivatives retained in SQLite but not exported. Fabricated private marker and canary excluded. Old/recovery exact CLI outputs for read commands and HTTP statuses, badges, metrics and filter membership equal; not claim full HTML response bytes (e.g. session tokens). No automatic public-corpus or tracked corpus output; no default DB. New read surface displays intended changes and preserves selection, no regeneration or acceptance rewrite.

## Regressions, cleanup, limits

Existing selected offline tests executed separately on both installed versions with sanitized env, Python audit hook (no connect/getaddrinfo events), scratch pytest temp; prior 31 passed in 3.07s, new 33 passed in 4.21s; both exit 0, warnings as errors:

```bash
python -m pytest -q -W error --basetemp ../pytest-scratch \
  tests/test_public_corpus.py tests/test_public_corpus_cli.py \
  tests/test_translation_v2_migration.py::test_v1_artifact_stays_historical_and_v2_is_required \
  tests/test_analysis_current.py tests/test_phase1_report.py tests/test_web_corpus_health.py \
  tests/test_storage.py::test_job_upsert_is_repeat_safe \
  tests/test_storage.py::test_non_latin_title_or_company_text_never_controls_logical_job_identity
```

Combined regression shell returned 1 only because final blanket directory check found empty ignored old checkout/data/evidence created by tests; both pytest commands succeeded. Follow-up verified no default database or corpus, no files in that directory, both tracked clean, snapshot/prior/decoy/new/recovered fingerprints unchanged after tests. No new test or production change justified. Existing setup guide lacked consistent snapshot/recovery guidance; add narrow documentation based on observed backup/sidecar effects. No full suite/CI execution; docs-only [skip ci] avoids excluded full suite, no CI controls changed. All three owned server processes exited 0; port 36329 absent. Entire owned scratch parent (two checkouts/venvs/cache, databases and sidecars, configs, snapshot, copied exports, drivers/logs and pytest state) removed, root absence verified. Raw temporary files not retained; hashes in receipt.

This qualifies exact reporting revision pair against a fully initialized fabricated populated prior runtime, not arbitrary historical schema migrations, interrupted writers/crash recovery, nonempty WAL stress, concurrent backup, live installation paths/credentials/raw evidence relocation, semantic validation or generation. No real installation, original checkout, real records/corpus, external source acquisition, model/SDK calls, live E3, frozen evaluator, independent-review material, release or tag. Actual update of any live checkout or runtime requires separate explicit authorization and its own verified backup/recovery plan.
