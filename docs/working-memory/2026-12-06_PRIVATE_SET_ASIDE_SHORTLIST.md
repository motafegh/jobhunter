# Private set-aside shortlist

Open a saved posting and choose **Set aside**. Go to **Shortlist → Set-aside
postings** to reopen its details or choose **Bring back**. The posting stays
saved throughout. Its dates remain visible on its checklist, deadline and
activity pages while it is outside active planning.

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
