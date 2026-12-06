# Saved posting activity

Open **Shortlist → Saved posting activity** to see dated, user-entered
updates across currently saved postings. The default is the local calendar
week, Monday through Sunday. Filter by inclusive activity dates, or leave
one bound blank for an open-ended range. Rows show the activity date and
the UTC date the displayed version was recorded.

Each row reflects the latest version in its correction chain. Its posting
link opens the corresponding entry in the per-posting activity history,
where earlier versions remain available. Employer deadlines and preparation
tasks have their own views. JobHunter takes no action on these updates.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_saved_posting_activity_demo
```

With the local day set to January 1, the demo defaults to December 28
through January 3. A corrected Persian and English entry moves into the
week on December 28. Another correction moves out of the week to January 4
and appears when that date is selected. An English and Persian preparation
entry from a second saved posting appears on January 3. Earlier versions
stay in posting history. The demo also covers an empty range, invalid
dates, unsaved postings, and private access.
