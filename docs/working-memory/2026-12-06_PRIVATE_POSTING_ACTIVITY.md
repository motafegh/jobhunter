# Private posting activity

Open a saved posting and choose **Activity history**. Enter a date and
write your update. For example, enter “Prepared” or “Interview scheduled.”
These entries are written by you and stored locally. JobHunter takes no
action on them.

Choose **Correct this entry** to save an updated date or wording. The
original remains under **Earlier versions**. A stale correction is refused
when the entry already has a newer correction. Shortlist status, checklist
completion and employer deadlines stay in their existing views.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_posting_activity_history_demo
```

Record **آماده‌سازی انجام شد · Prepared** and **مصاحبه هماهنگ شد · Interview
scheduled** on one fabricated saved posting. Correct the second entry to
**زمان اصلاح شد · Interview rescheduled** with a new date. The original
date and wording remain readable. The demo also verifies stale correction
refusal, per-posting separation, local access, and unchanged triage, task
and deadline records.
