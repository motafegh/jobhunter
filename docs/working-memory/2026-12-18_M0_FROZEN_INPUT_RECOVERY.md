# M0 — Frozen input recovery and integrated product plan

Date: 2026-12-18. Base `fc97e20d65b99abda43a0e3dc116e053d7294d79`.
The [failed exact CI run](https://github.com/motafegh/jobhunter/actions/runs/48779617335)
halted at test collection (`tests/test_p16_lab_scoring.py`, `ValueError: design input mismatch`).
The prior [green run](https://github.com/motafegh/jobhunter/actions/runs/48298629555) covered
`f004dd0`. Primary WSL main was clean at `1bf52251b0f7a5acba10290f8a4769de52133afa`,
49 commits behind published main; no primary checkout edits were made during diagnosis.

A disposable WSL checkout of exact published main reproduced the sole mismatch by SHA-256:
DOC.3 component profiles. The code at `p16_lab.load_requirements` rejects any altered
design input. Restored that file byte-for-byte from f004dd0 (blob
`069a78ea358a575c04043d35c4fc4263e5dec946`), preserved the updated source-brief profile
in [living documentation](../SOURCE_BRIEF_COMPONENT_PROFILE.md), and linked current
navigation. No frozen requirements, validation, runtime, corpus or test code changed.
All 11 design-input hashes match; actual load_requirements succeeds with the original 47-cell schedule.

Focused execution using existing dependency environment but explicit isolated checkout source:
```sh
PYTHONPATH="$PWD/src" ~/projects/jobhunter/.venv/bin/python -m pytest -q -W error \
  tests/test_p16_lab_scoring.py tests/test_web_job_requirements.py \
  tests/test_source_brief_cli.py tests/test_first_use_demo.py
```
40 passed; Ruff passed, git diff --check passed.
Initial disposable system-site-packages virtualenv pip check reported ambient Cleo/rapidfuzz
dependency (outside JobHunter); removed ambient system-site visibility in this disposable
environment only and restarted dependency/full validation. Exact CI and full-suite results are
still pending in this commit; do not infer M0 exit or local alignment yet.

[Integrated execution plan](../INTEGRATED_CAREER_INTELLIGENCE_EXECUTION_PLAN.md) records
the owner-approved M0–M6 sequence and gates. M1 source/ledger/task trace started read-only:
source_brief returns exact source version, semantic and HTML digests, original anchor and
text hashes; GET /jobs/{id}/requirements is opt-in and strictly read-only.
JobWorkflowStore owns task creation, source and ledger revision links, and private shortlist
state; PersonalEvidenceStore owns revision lineage. Do not overload task completion with
qualification assessment or change the default preview. M1 implementation follows the green baseline.
No live E3, model, source acquisition, private runtime, or promotion changes.
