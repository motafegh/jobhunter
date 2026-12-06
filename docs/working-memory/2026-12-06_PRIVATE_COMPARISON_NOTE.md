# Private saved comparison note

From **Shortlist**, explicitly select two or three saved jobs and open their
comparison. When all selections have a current parsed source, write a note
under **Private comparison note** and save it. Reopen the same selection
in any order to see that note again. The comparison labels which revisions
the note was saved against.

There is one note per exact job set. You can edit its wording while the
original source revisions are current. If a revision changes or disappears,
the original note remains tied to its saved revisions and appears read-only. Saving also checks for changes since the form was opened.
The note belongs to private local workflow state. It adds neither a
source revision nor a job or task status update.

## Fabricated bilingual demo

```bash
python -m pytest -q -W error tests/test_public_corpus.py::test_private_saved_comparison_note_demo
```

The demo saves a Persian and English note about two fabricated postings
and reopens it after reversing their selection order. An explicit edit
keeps the original source revisions. An earlier form is refused after the
note changes and again when a posting receives a new retained revision.
Removing one revision from the isolated fixture shows **Missing** while
the other posting shows **Changed**. The note text, job triage, and task
completion are preserved. The test also checks the loopback access boundary.
