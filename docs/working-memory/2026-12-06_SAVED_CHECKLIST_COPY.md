# Copy private checklist items between saved jobs

Open the destination checklist and choose **Copy items from a saved job**.
Select the source job, open its preview, and check the titles to reuse.
**Copy selected items** adds new open tasks using the destination’s latest
retained source as their creation context. The source checklist and both
posting notes stay as they were. Copy carries no completion, source history,
or source-review acknowledgment into the new tasks.

A preview becomes stale if relevant source or destination context changes.
The copy checks the preview, task selection and destination capacity within
one write transaction. Submitting a previously accepted preview again is
refused even if its copied tasks have since been removed.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_saved_checklist_copy_bilingual_demo
```

The test selects two bilingual titles from a fabricated saved posting and
omits a third. One selected title starts as a completed, source-reviewed task.
Both resulting tasks are open and use the destination’s own retained revision.
The test refuses an earlier preview after a destination source change, an
accepted preview submitted twice, and an accepted preview resubmitted after
its copies are removed. It also checks the older workflow schema, source task
edits, invalid selections, and the loopback boundary.
