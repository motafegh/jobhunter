# Private personal-evidence review

Open **Personal evidence**, enter an English or Persian phrase, and choose a
review state. A blank search shows every record in the selected state. Active
records include self-reported and user-reviewed entries. Choose **Withdrawn**
to browse withdrawn records and open their revision history. **Clear search**
returns to active records.

Search compares a literal substring against each current claim, supporting
description, reference, limitations and contribution field. The comparison
ignores English case and normalizes common Arabic/Persian Yeh and Kaf variants,
half-spaces and repeated whitespace. Stored and displayed text retain the
original spelling. Earlier text remains accessible from **View revision
history**.

The form sends search text in the body to the loopback-only browser service
using the existing form token. The results use the application's no-store
header. Search reads the existing ledger and adds no storage or backup data.

## Reproduce with fabricated entries

Run this demonstration in an isolated JobHunter checkout with the development
dependencies installed. The test creates three temporary records and drives the
same HTML routes as the browser.

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_evidence_review_bilingual_demo
```

| Search text | Review state | Expected result |
| --- | --- | --- |
| `PYTHON notebook` | Active records | One user-reviewed record titled Fabricated Python notebook |
| `كد نويسي` | User-reviewed | The same record, with its original Persian text `تمرینِ کد‌نویسی` |
| `نسخه تازه` | Self-reported | Fabricated packet notes, whose correction returned it to self-reported |
| `یادگیری` | Self-reported | No results because the text occurs only in a superseded revision |
| `retired` | Active records | No results |
| `retired` | Withdrawn | Fabricated retired notebook with its history action |

The demonstration checks HTML escaping, rejects invalid filters and form
tokens, and refuses search in network mode or from a non-loopback client.
The fabricated SQLite file is byte-identical after the searches.

The installed `jobhunter-app` also served the English, Persian, and withdrawal
cases over an actual loopback connection with a disposable configuration.
The database and configuration bytes were identical after search and history
reads. The focused run passed 78 tests, including ledger recovery, job workflow,
dashboard, and public-corpus checks.
