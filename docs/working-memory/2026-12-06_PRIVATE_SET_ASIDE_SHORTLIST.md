# Private set-aside shortlist

Open a saved posting and choose **Set aside**. Go to **Shortlist → Set-aside
postings** to reopen its details or choose **Bring back**. The posting stays
saved throughout. Its dates remain visible on its checklist, deadline and
activity pages while it is outside active planning. Next to **Bring back**,
the list shows the saved employer date and the status of its retained source.
**Recheck deadline source** opens the existing deadline page when the source
changed or is missing. Rows without a saved date say so.

JobHunter stores one planning flag on the existing local workflow row.
Existing saved postings start on the active shortlist. The flag is
independent of employer availability and triage. If you explicitly remove a
posting from Shortlist or change its triage away from Review later, saving it
again puts it on the active shortlist. The date views can read older
profiles before the flag is added.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_set_aside_round_trip_demo
```

The test opens two fabricated saved jobs in the local web app. It sets
aside the Persian posting and checks that the English posting stays in
planning. The Persian posting’s preparation due date, employer deadline
and corrected activity remain on the posting while they are absent from
active planning. A fabricated source edit appears while it is set aside.
After **Bring back**, the dates return to the weekly view, the deadline
shows **Changed source · Recheck** against its original source revision,
and the checklist rows and full activity history are still intact.

To check the inline deadlines with fabricated Persian and English postings:

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_set_aside_deadline_context_demo
```

The test shows a changed source, a current source and a posting without a
recorded date. It then removes the fabricated English posting’s pinned
revision to verify the **Missing source** label and the recheck link.
The recorded dates stay outside active planning.
