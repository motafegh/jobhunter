# Link private personal evidence to a checklist task

Open a preparation task and choose **Link personal evidence**. Select one
active ledger record, then choose **Link selected revision**. The task
retains that exact revision. **Open linked evidence** opens the ledger
history with a jump to the linked revision. The task reports later
corrections or withdrawal alongside the original link. Use **Unlink
evidence** to remove the reference before choosing another record.

Linking or unlinking leaves task completion, source context, and ledger
history intact. The linked reference belongs to the task. The workflow
uses the existing loopback and form-token checks.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_checklist_evidence_link_demo
```

The test pins revision 1 of **Fabricated Python notes · یادداشت پایتون**
to a completed preparation task. A later review alone does not display a
correction. Correction and subsequent withdrawal both appear on the task
with revision 1 still linked. Opening history reveals the original text
and later events. Unlinking removes the task reference while preserving
the task state and the complete ledger history. The test also checks the
older task schema, stale form submissions, and private access controls.
