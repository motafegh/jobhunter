# Daily review of task evidence links

The private dashboard shows counts of checklist tasks affected by correction
or withdrawal. Withdrawal takes precedence when a record was corrected and
then withdrawn. **Review affected task links** opens a local view with the
task and its pinned and current revision numbers. **Compare evidence
revisions** opens the existing ledger comparison for those exact revisions.

For corrected evidence, choose the current revision and then select **Move
link to selected revision**. For withdrawn evidence, choose **Unlink
withdrawn evidence**. Either action preserves the task’s completion and
source context. The dashboard carries no evidence text or record IDs. The
review list is derived from existing task links and ledger revisions.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_daily_task_evidence_review_demo
```

The demo compares **متن ساختگی قدیمی · Original sample** with
**متن اصلاحی ساختگی · Corrected sample**. When the newer revision is
reviewed in the ledger, the old form is refused. The completed task moves
only after a fresh form explicitly selects the current revision. A second,
withdrawn record can be unlinked while the ledger history and open task
remain intact. The test verifies both dashboard counts, private access,
and that repeated submissions leave the task links intact.
