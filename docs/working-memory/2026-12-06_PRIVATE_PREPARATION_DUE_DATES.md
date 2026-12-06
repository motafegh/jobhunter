# Private preparation due dates

Choose a **Private due date** when adding a checklist task, or open that
task’s date controls later. Leave the field blank and save to clear it.
Date changes preserve the task’s completion, evidence link and source
context. Employer deadlines stay in the posting’s source evidence.

**Preparation due dates** on the local dashboard counts saved postings
with open dated tasks. Follow a card to the corresponding Shortlist
filter. The host’s local calendar day defines the boundaries.

| Filter | Open task due date |
| --- | --- |
| Overdue | Before today |
| Due today | Exactly today |
| Upcoming | After today |

Undated and completed tasks are outside the three filters. A posting
can appear in more than one category. Copying a checklist title leaves
the new item undated.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_task_due_date_boundaries_demo
```

With the local day set to 2027-01-01, the demo checks open tasks due on
2026-12-31, 2027-01-01 and 2027-01-02. It then clears the upcoming date and
advances the calendar a day to confirm that the January 1 task is now
overdue. The demo also covers an older undated checklist, an undated task
on a posting with a captured employer deadline, stale date edits, and
private access.
