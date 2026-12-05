# Private ledger revision comparison

Open **Personal evidence**, choose a record, and select **View revision
history**. If the record has at least two revisions, make both selections
and choose **Compare revisions**. The earlier revision appears on the left,
even if it was selected second. Both columns show the recorded wording and
review state, and changed fields carry a **Changed** label. Comparison is a
read-only view. It adds no review event or saved state.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_revision_history_read_only
```

| Revision pair | Description | Review state |
| --- | --- | --- |
| 2 and 3 | The English claim and Persian supporting text change. Revision 3 says `اصلاح`. | User-reviewed → Self-reported |
| 3 and 4 | The wording is identical in both columns. | Self-reported → Withdrawn |

The test exercises the same history form route as the browser and verifies
that incomplete, repeated, and unavailable selections cannot produce a
comparison. A damaged history is refused before comparison. The check
preserves the original ledger rows and the isolated public corpus files.
