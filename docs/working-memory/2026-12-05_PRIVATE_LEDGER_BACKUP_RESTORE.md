# Private ledger backup and validate-first restore — 2026-12-05

Base: `365556c6dbed1235f5291ab466e534092ed7bd76`. Owner-authorized bounded
extension of the existing [read-only diagnostic](2026-12-04_PERSONAL_EVIDENCE_HISTORY_RECOVERY_VALIDATION.md).
No repeat of the previous history/UI qualification. FR-15/19, R3 and the
architecture privacy boundary remain controlling.

## User workflow

Stop the application and all other writers. Work only with a closed,
self-contained SQLite file without WAL/SHM/journal sidecars. Choose a private,
non-synced directory outside the repository for the backup, and a separate
existing empty private directory for recovery. Do not use the primary profile
directory. The following commands illustrate **fabricated/offline** paths:

```bash
python -m jobhunter.personal_evidence_recovery /private/closed-source.sqlite3 --closed-snapshot --backup-to /private/backups/ledger.sqlite3
python -m jobhunter.personal_evidence_recovery /private/backups/ledger.sqlite3 --closed-snapshot
python -m jobhunter.personal_evidence_recovery /private/backups/ledger.sqlite3 --closed-snapshot --restore-into /private/empty-recovered-profile
```

The middle command is a read-only preview of integrity/lineage, checksum and
counts. Restore independently validates before writing, even if preview was
skipped. It creates only `jobhunter.sqlite3` in the selected directory; it does
not create directories or switch the application's active configuration.

To inspect the restored ledger in JobHunter, use an explicitly separate local
configuration whose absolute `database_path` is the restored file and whose
`data_dir` and `evidence_dir` are separate from the original runtime. Check
`JOBHUNTER_*` overrides before launching. Normal schema initialization creates
empty job-side tables; it does not import jobs, notes, settings or the corpus.
No model or acquisition operation is required.

The backup includes all stored revisions at capture, including withdrawn
history. Neither review nor restoration establishes independent truth;
withdrawal is not erasure. The plain SQLite backup has a checksum and provides no encryption or authentication. It
does not include referenced artifacts. Keep private directory permissions,
especially on Windows (inherited ACLs), and retain independent source evidence.
Never commit, share or sync these files. No existing profile is rewritable
through this operation. Recovery is not a full-profile backup/restore.

## Encrypted backups

Install the optional extra in the JobHunter environment.

```bash
python -m pip install '.[encrypted-backup]'
```

Use the same closed-source and empty-destination workflow with an explicit
`--encrypted` flag. The command prompts in a non-echoing terminal and asks
for confirmation when creating a backup. Keep the passphrase separately
from the backup. Recovery requires it.

```bash
python -m jobhunter.personal_evidence_recovery /private/closed-source.sqlite3 --closed-snapshot --encrypted --backup-to /private/backups/ledger.sqlite3.enc
python -m jobhunter.personal_evidence_recovery /private/backups/ledger.sqlite3.enc --closed-snapshot --encrypted
python -m jobhunter.personal_evidence_recovery /private/backups/ledger.sqlite3.enc --closed-snapshot --encrypted --restore-into /private/empty-recovered-profile
```

The versioned envelope uses AES-256-GCM and scrypt (`N=2^17, r=8, p=1`),
with a fresh random salt and nonce per backup. Recovery authenticates the
entire envelope before passing the in-memory payload to SQLite and applying
the same schema, integrity, manifest and lineage checks. The output stage
for creating a backup contains ciphertext. The original source and the
restored profile's SQLite file are plaintext. This workflow requires Python
SQLite serialization support. Backup creation and preview can use memory
for the whole ledger and the scrypt operation. Operating-system swap and
process dumps are outside the backup file's protection.

A fabricated bilingual round trip checks exact four-revision lineage,
including correction and withdrawal. Refusal cases cover incorrect
passphrases, changed or truncated envelopes, authenticated invalid SQLite,
wrong modes, absent optional dependency, missing non-echoing terminal and
occupied destinations. The POSIX terminal test runs the installed module
from outside the checkout and checks that input is not echoed.

## Architecture and refusal boundaries

The existing recovery module's internal read-only inspection returns the exact
validated ordered ledger rows as well as the existing counts. It uses the same
closed-file bound, SQLite integrity/FK checks, canonical table shape and
`validate_history` authority. The v1 backup adds one manifest table with a
SHA-256 checksum of canonical ordered row tuples. Restore additionally requires
the supported ledger-only schema object inventory and checksum; random bytes,
unsupported versions, invalid histories and valid-looking changed rows are
refused. The checksum detects accidental row changes, not malicious rewriting
of the checksum. No backup schema/DDL is executed against a destination.

Both writers initialize the existing ledger schema in a newly allocated local
staged SQLite file, insert the exact historical values (including IDs, dates,
timestamps and statuses), validate the staged result and publish by exclusive
hard link. Existing paths/sidecars, nonempty profiles and a late target-file
collision are refused, with no overwrite or merge. The private stage is removed
on handled failure. POSIX staging files are created with owner-only permissions;
the local filesystem must support hard links. Sources are opened immutable and
read-only, not via an ordinary writable store. The caller's closed/quiescent
source and destination confirmation is a prerequisite, not an active-writer
detector; no arbitrary concurrent directory mutation or power-loss durability
guarantee. A process crash could leave a private staging file. No schema changes
to the application ledger, no browser recovery endpoint or generic backup path.

## Reproducible evidence

Installed editable package in a disposable Linux checkout/venv; tests invoke
the installed Python module from a scratch directory. One fabricated bilingual
round trip: two records, six revisions, one withdrawn. The four-revision
history is recorded → reviewed → corrected → withdrawn; the second record
remains user-reviewed. Exact histories (IDs, timestamps, text, statuses, events)
match after restore and ordinary fresh-store initialization. Source and backup
bytes are unchanged. An unrelated fabricated source table/marker is absent
from the backup/restored database. No public files changed.

Nine focused cases cover CLI backup/inspection/restore, malformed SQLite,
broken lineage, valid-looking changed rows, unknown backup version, extra
schema, nonempty destinations (including a preexisting restored database),
same-path and repeated backup refusal, missing confirmation, arbitrary
full-profile input, late file collision, sidecar, symlink and missing-directory
refusals. Refusals preserve source/backup/destination bytes and leave an empty
destination empty where applicable.

```bash
python -m pytest -q -W error tests/test_personal_evidence_backup.py tests/test_personal_evidence.py tests/test_storage.py tests/test_public_corpus.py tests/test_job_workflow.py tests/test_web_app.py tests/test_web_corpus_health.py
```

69 selected tests passed (11.83s); Ruff and diff checks passed. No real records,
primary checkout/runtime, live E3/model calls, acquisition, sharing or
applications. No production installation, scoring, matching or semantic
promotion. Live E3 HOLD and independent adoption/review remain open; Phase 3
assessment and broader recovery remain unpromoted. Hosted CI is separate.
