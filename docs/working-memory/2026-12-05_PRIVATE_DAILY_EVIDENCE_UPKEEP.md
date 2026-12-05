# Private daily evidence upkeep

The local overview shows **Personal evidence upkeep** below **Daily opportunity
review**. It counts each ledger record once by its latest revision. Choose
**Open self-reported records**, **Open user-reviewed records**, or **Open
withdrawn records** to see that state in the existing Personal evidence page.
The dashboard panel displays counts and links. Evidence text appears only when
the user opens the ledger. Job counters continue to count saved postings.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_daily_evidence_upkeep_demo
```

| Ledger | Self-reported | User-reviewed | Withdrawn |
| --- | ---: | ---: | ---: |
| Empty | 0 | 0 | 0 |
| Fabricated English claims with Persian supporting text | 1 | 1 | 1 |

The demo checks the empty invitation to open the ledger, the three filtered
views, and unchanged job counts and ledger histories. A corrected record
counts as self-reported even though an earlier revision was user-reviewed.
The dashboard aggregates states without loading descriptions or initializing
the ledger. The panel is absent in network mode and for non-loopback requests.
