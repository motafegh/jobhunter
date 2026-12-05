# Saved checklist source recheck

On a saved posting, open **Compare source revisions** from a changed
checklist task. After inspecting the retained fields, choose **Mark reviewed
against source #…**. JobHunter records the source revision on the task and
returns to that task. The original source remains the comparison baseline
and the task keeps its existing open or done state. A newer retained revision
flags the task again and brings the posting back into the changed-context
Shortlist filter and dashboard count.

A task created before any source was retained shows the latest retained
fields alongside the missing-history notice. Source review is a private
acknowledgment of those displayed fields. It makes no claim about employer
requirements or task completion.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_saved_checklist_source_recheck_demo
```

| Step | Expected result |
| --- | --- |
| Review the second capture, `نسخهٔ دوم · Python support is hybrid.` | The changed-context flag clears. The task stays open and keeps its creation source. |
| Retain a third capture, `نسخهٔ سوم · Python support is on-site.` | The flag returns. Submitting the earlier form returns HTTP 409 and preserves the task. |
| Edit task completion while the third capture is displayed | The older task form returns HTTP 409. A fresh form can record the source review while preserving the separately chosen done state. |

The test exercises the existing task schema upgrade without assigning review
markers to older tasks. The form uses the app's local request and form-token
checks. The review marker is excluded from employer evidence and public exports.
