# Saved posting source comparison

Open a saved posting from the shortlist and find a task flagged for changed
source context. **Compare source revisions** shows differing captured fields
side by side. The earlier column uses the revision retained when the task was
created. The later column uses the latest retained revision of the same
posting. Capture dates and parser status and version help explain differences.

If the task predates the first retained source or its original revision is
unavailable, the view explains why it cannot compare. English projections and
semantic analyses remain separate on the posting page. **Back to checklist
task** returns to the original reminder.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_saved_posting_retained_source_change_demo
```

| Case | Expected view |
| --- | --- |
| Saved posting edited after task creation | The original Persian description appears beside the latest Persian and English wording, including “Python support is now hybrid.” An intermediate capture is skipped. |
| Task created before the first retained revision | The view reports missing previous history and shows the latest retained revision number without producing a comparison. |
| Recorded previous revision belongs to a different posting | The view reports that the previous revision is unavailable for this posting and shows no comparison. |

The demo checks the checklist link, the return link, separation from derived
artifacts, and logical database equality across reads. It also checks refusal
outside loopback and in network mode.
