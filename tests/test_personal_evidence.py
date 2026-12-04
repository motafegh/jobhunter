from dataclasses import replace
from pathlib import Path

import pytest

from jobhunter.personal_evidence import (
    EvidenceDescription,
    PersonalEvidenceConflict,
    PersonalEvidenceStore,
)


def test_manual_evidence_versions_and_review_invalidation(tmp_path: Path):
    path = tmp_path / "state.sqlite3"
    store = PersonalEvidenceStore(path)
    assert store.list_current() == ()
    description = EvidenceDescription(
        "I ran a bounded Python exercise",
        "تمرین پایتون با داده ساختگی",
        "practice",
        "Local synthetic exercise",
        "2026-08-16",
        "Not production experience",
        "AI assisted; my contribution was checking output",
    )
    key = store.create(description)
    (first,) = store.list_current()
    assert first.status == "self_reported" and first.description == description
    with pytest.raises(ValueError):
        store.change(key, 1, action="review")
    assert store.change(key, 1, action="review", confirmed=True)
    reopened = PersonalEvidenceStore(path)
    (reviewed,) = reopened.list_current()
    assert reviewed.revision == 2 and reviewed.status == "user_reviewed"
    assert reviewed.description == first.description
    assert not reopened.change(key, 2, action="correct", description=description)
    assert not reopened.change(key, 2, action="review", confirmed=True)
    corrected = replace(description, limitations="Only observed one synthetic example")
    assert reopened.change(key, 2, action="correct", description=corrected)
    (latest,) = reopened.list_current()
    assert latest.revision == 3 and latest.status == "self_reported"
    assert latest.description == corrected
    with pytest.raises(PersonalEvidenceConflict):
        reopened.change(key, 2, action="review", confirmed=True)
    with pytest.raises(ValueError):
        reopened.change(key, 3, action="withdraw")
    assert reopened.change(key, 3, action="withdraw", confirmed=True)
    (withdrawn,) = reopened.list_current()
    assert withdrawn.status == "withdrawn" and withdrawn.revision == 4
    with pytest.raises(PersonalEvidenceConflict):
        reopened.change(key, 4, action="review", confirmed=True)
    with pytest.raises(PersonalEvidenceConflict):
        reopened.change(key, 4, action="correct", description=description)
    assert not reopened.change(key, 4, action="withdraw", confirmed=True)
    with pytest.raises(LookupError):
        reopened.change("missing", 1, action="review", confirmed=True)


@pytest.mark.parametrize(
    "changes",
    [
        {"claim": " "},
        {"claim": "x" * 301},
        {"evidence": " "},
        {"evidence_type": "independently_verified"},
        {"evidence_date": "2026-02-31"},
        {"limitations": ""},
        {"assistance": "\x00"},
        {"reference": "x" * 301},
    ],
)
def test_manual_evidence_rejects_invalid_descriptions(tmp_path, changes):
    store = PersonalEvidenceStore(tmp_path / "state.sqlite3")
    description = EvidenceDescription(
        "Bounded claim",
        "Manual description",
        "self_report",
        "",
        "",
        "Unknown",
        "Unknown",
    )
    with pytest.raises(ValueError):
        store.create(replace(description, **changes))
    assert store.list_current() == ()
