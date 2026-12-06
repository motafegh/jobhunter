# Saved comparison history

Open **Saved comparisons** from **Shortlist**, then select **Open saved
comparison**. The list identifies each saved job set without displaying
note text. The comparison shows the latest note and links to the retained
earlier note revisions.

Choose **Write new revision** to open a blank note form using the displayed
current sources. Saving preserves the earlier note and its original source
revisions. Older revisions show whether each pinned source is current,
changed, or missing. All selected jobs must still be saved and have a
current parsed source before writing a new revision. A stale form leaves
the note and its history intact.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_saved_comparison_history_demo
```

The demo reopens **یادداشت نخست · Fabricated Python comparison** directly
from the saved list. After a posting changes, an old revision form is
refused. A fresh form saves **بازبینی دوم · Fabricated hybrid work
comparison** against the new source. Reopening revision 1 still shows its
original text and pins, with a missing-context label if the fabricated
original capture is removed. Job triage and checklist completion stay the
same through the demo.
