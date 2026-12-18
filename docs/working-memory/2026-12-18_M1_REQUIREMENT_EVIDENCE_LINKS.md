# M1 first increment: private requirement evidence links (2026-12-18)

## Basis and scope

M0 closed on `9750da134093c5d45c3c3c9d0013e4ca9ceaa81d`.
Exact CI run [50350240904](https://github.com/motafegh/jobhunter/actions/runs/50350240904)
passed both full standard and strict-warning steps; isolated WSL strict run
1,973 passed, 57 skipped. All 11 frozen inputs and 47 frozen cells retained.
Primary clean checkout fast-forwarded to the M0 commit, not a runtime upgrade.
M1 developed in a separate WSL checkout, with fabricated data only.
The [execution tracker](../INTEGRATED_CAREER_INTELLIGENCE_EXECUTION_PLAN.md)
is the controlling product-side checklist.

## Implemented M1.1–3

- Reuse the read-only verified source brief and exact original text, anchor digest,
  retained HTML hash, source version, heading and candidate group/strength.
  Board fields are not selectable as employer passages. Alternatives stay in source wording.
- A saved posting exposes an opt-in private review link for each duty or qualification.
  The selected active ledger revision is explicitly chosen, never inferred.
- Private additive SQLite table initialized only during a successful link action.
  The link pins the posting/source version/anchor/quote/digests and evidence ID/revision.
  A writer transaction guards shortlist state, current source, verified passage,
  current non-withdrawn ledger revision and observed link identity.
- One active association per posting/source/passage, with explicit unlink and retained
  history; one evidence record can be linked to different passages. Prior revisions
  remain pinned rather than silently replaced. Correction/withdrawal and different
  source revision are displayed. Historical same-revision ID is not a fresh source
  integrity assertion. No model, fit judgment, qualification promotion or new acquisition.
- GETs do not initialize stores. Loopback-only, network mode disabled, CSRF protected
  mutation and existing no-store response middleware. Public corpus projection unaffected.

## Validation

Isolated WSL venv, local Ruff and dependency check passed. Run:
```sh
python -m pytest -q -W error tests/test_requirement_review.py tests/test_web_job_requirements.py tests/test_source_brief_cli.py tests/test_first_use_demo.py tests/test_job_workflow.py tests/test_personal_evidence.py tests/test_public_corpus.py
```
77 passed in 70.09 s, including fabricated English/Persian source markup, original
alternative wording, actual runtime-app route wiring, exact links, read-only fingerprints,
duplicate/invalid/stale form refusals, unsaved refusal, non-loopback/network mode refusal,
ledger correction/withdrawal, unlink/history, app recreation, tampered original HTML,
new retained source revision/refusal, and byte-identical public export with no private
marker. No operations recorded. Full suite and exact publication CI are separate gates.

## How to use

Shortlist → saved posting → Review job requirements → Review evidence for this passage
→ select an existing active revision → Link selected revision. Open requirement link
history to inspect the pinned revision or unlink. If no qualifying evidence is present,
leave unresolved or independently add a ledger record. No link means no association,
not a diagnosed personal gap. History is accessible when the posting is shortlisted.

## Remaining milestone obligations

M1.4: reuse the existing checklist to explicitly create an editable task from an exact
passage, with source identity and stale/duplicate guards; do not make a parallel task
store. M1.5: complete relink, removed/restored shortlist, missing source and cross-profile
tests, and ensure backup/upgrade semantics are explicit. Existing ledger-only backup
does not include requirement links; do not advertise round-trip recovery of them.
M1.6: installed isolated loopback demonstration, schema/restore qualification, and full
exact CI for the complete milestone. One active evidence link per passage is an initial
design choice, not a settled requirement for later multi-evidence reasoning. No measured
user productivity improvement yet. M1 remains open; M2 entry not met.
Live E3 HOLD, B5/B6 remain open; unchanged frozen review inputs.
