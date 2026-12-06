# Private weekly planning

Open **Daily opportunity review → Weekly planning** for the current local
week, Monday through Sunday. The view reads existing entries for saved
postings and keeps their dates in separate sections.

| Section | Date shown | Link destination |
| --- | --- | --- |
| Personal preparation due dates | Date entered on an open checklist task | The checklist task |
| Employer-stated deadlines | Date transcribed from a retained posting | The employer deadline editor |
| User-entered activity | Activity date of the latest version | The posting’s activity history |

Changed or missing source context stays visible alongside recorded employer
deadlines. Each section links to its full view for dates outside this week.
Corrections are made from the existing detail pages.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_weekly_planning_demo
```

With the local day set to January 1, the demo shows a bilingual preparation
task due December 28, two employer deadlines with changed and missing
source context, and a corrected bilingual activity update dated January 3.
It checks that the original activity date stays in the posting history,
out-of-week and completed tasks are excluded, and the empty view and private
access rules work without initializing storage.
