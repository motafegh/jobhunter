# Private employer deadlines

Open a saved posting and choose **Employer deadline**. Read the captured
source and enter the employer-stated date. The record pins the displayed
source revision. The source fields remain visible as reference, and the
date input starts blank for a new record or when source context needs recheck.

**Shortlist → Employer deadlines** lists recorded dates separately from
private preparation due dates. A later source revision shows **Changed
source · Recheck**. An unavailable original revision shows **Missing
source · Recheck**. Both keep the previously recorded date until you
explicitly correct or clear it. A correction uses the displayed current
parsed source. Clearing also works when the original capture is missing.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_employer_deadline_demo
```

Record January 6 for **مهندس آزمایشی · Fabricated developer** and January 8
for **Fabricated reviewer · بازبین آزمایشی**. A newer capture moves the
stated date on the first posting to January 9. The list still shows January
6 and asks for recheck. Submitting the old form is refused. Re-entering
January 9 on the fresh form saves it against the newer revision. Removing
the second fabricated capture shows missing context and leaves its recorded
date available to clear. The checklist due date and completion stay intact.
