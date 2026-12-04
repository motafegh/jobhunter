from datetime import UTC, datetime
from pathlib import Path

from jobhunter.job_workflow import JobWorkflowStore
from jobhunter.sources import DiscoveredJobLink
from jobhunter.storage import JobHunterStore


def _job(job_id: str, title: str) -> DiscoveredJobLink:
    return DiscoveredJobLink(
        source_job_id=job_id,
        company_slug="acme",
        canonical_url=f"https://jobinja.ir/companies/acme/jobs/{job_id}/example",
        observed_text=title,
    )


def test_job_triage_is_local_user_state(tmp_path: Path) -> None:
    database_path = tmp_path / "jobhunter.sqlite3"
    store = JobHunterStore(database_path)
    store.initialize()
    store.upsert_job(
        job=_job("a1", "AI Security Engineer"),
        observed_at=datetime(2026, 8, 1, tzinfo=UTC),
    )
    workflow = JobWorkflowStore(database_path)

    assert workflow.get_state("a1").triage_state == "unreviewed"
    assert workflow.set_state(("a1",), triage_state="interested") == 1
    assert workflow.get_state("a1").triage_state == "interested"


def test_priority_prefers_cross_pack_relevant_discovery_and_skips_not_relevant(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "jobhunter.sqlite3"
    store = JobHunterStore(database_path)
    store.initialize()
    observed_at = datetime(2026, 8, 1, tzinfo=UTC)
    run_id = store.start_run(source="jobinja", started_at=observed_at)

    a1 = store.upsert_job(job=_job("a1", "AI Security Engineer"), observed_at=observed_at)
    b1 = store.upsert_job(job=_job("b1", "General Developer"), observed_at=observed_at)
    c1 = store.upsert_job(job=_job("c1", "Python Developer"), observed_at=observed_at)

    store.record_discovery(
        run_id=run_id,
        job_posting_id=a1.job_posting_id,
        search_name="pack:ai-security :: AI Security [one]",
        page_number=1,
        discovered_at=observed_at,
    )
    store.record_discovery(
        run_id=run_id,
        job_posting_id=a1.job_posting_id,
        search_name="pack:defensive-security :: Security Engineer [two]",
        page_number=1,
        discovered_at=observed_at,
    )
    store.record_discovery(
        run_id=run_id,
        job_posting_id=b1.job_posting_id,
        search_name="pack:network-platform :: Linux [three]",
        page_number=1,
        discovered_at=observed_at,
    )
    store.record_discovery(
        run_id=run_id,
        job_posting_id=c1.job_posting_id,
        search_name="pack:python-data :: Python [four]",
        page_number=1,
        discovered_at=observed_at,
    )

    workflow = JobWorkflowStore(database_path)
    workflow.set_state(("c1",), triage_state="not_relevant")
    priorities = workflow.prioritized_missing_job_ids(limit=10)

    assert [item.source_job_id for item in priorities] == ["a1", "b1"]
    assert priorities[0].distinct_packs == 2
    assert priorities[0].score > priorities[1].score


def test_review_tasks_preserve_triage_notes_and_discovery_context(tmp_path: Path) -> None:
    import pytest

    db = tmp_path / "state.sqlite3"
    store = JobHunterStore(db)
    store.initialize()
    store.upsert_job(
        job=_job("a1", "AI Security Engineer"), observed_at=datetime(2026, 8, 1, tzinfo=UTC)
    )
    workflow = JobWorkflowStore(db)
    workflow.set_state(("a1",), triage_state="review_later", note="Keep this note")
    initial = workflow.get_state("a1")
    task = workflow.add_review_task("a1", "  Review API requirements  ")
    (reminder,) = workflow.list_review_tasks("a1")
    assert reminder.id == task and reminder.text == "Review API requirements"
    assert reminder.created_source_version_id is None and not reminder.source_changed
    assert workflow.get_state("a1") == initial
    assert workflow.set_shortlisted("a1", shortlisted=False)
    assert workflow.list_review_tasks("a1") == (reminder,)
    assert workflow.get_state("a1").note == initial.note
    with pytest.raises(ValueError):
        workflow.add_review_task("a1", "\x00")
    with pytest.raises(LookupError):
        workflow.update_review_task("a1", task + 1, 1, action="remove", confirm_remove=True)
    assert workflow.list_review_tasks("a1") == (reminder,)


def test_review_task_summaries_are_batched_and_distinguish_unknown(tmp_path, monkeypatch):
    import pytest

    from jobhunter.job_workflow import REVIEW_TASK_SUMMARY_BATCH_SIZE, ReviewTaskSummary

    db = tmp_path / "state.sqlite3"
    store = JobHunterStore(db)
    store.initialize()
    for job in ("a1", "b1"):
        store.upsert_job(job=_job(job, job), observed_at=datetime(2026, 8, 1, tzinfo=UTC))
    workflow = JobWorkflowStore(db)
    task = workflow.add_review_task("a1", "Private discovery reminder")
    workflow.update_review_task("a1", task, 1, action="done")
    original_connect = workflow._connect
    statements = []

    def traced_connect():
        conn = original_connect()
        conn.set_trace_callback(statements.append)
        return conn

    monkeypatch.setattr(workflow, "_connect", traced_connect)
    assert workflow.review_task_summaries(()) == {}
    summaries = workflow.review_task_summaries(("a1", "b1", "missing", "a1"))
    assert summaries == {
        "a1": ReviewTaskSummary(0, 1, 0, None),
        "b1": ReviewTaskSummary(0, 0, 0, None),
    }
    reads = [s for s in statements if s.lstrip().upper().startswith("SELECT")]
    assert len(reads) == 1
    assert "task_text" not in reads[0]
    with pytest.raises(ValueError):
        workflow.review_task_summaries(
            tuple(str(i) for i in range(REVIEW_TASK_SUMMARY_BATCH_SIZE + 1))
        )
    # An initial source arrives after the task was created, using the supported writer.
    posting = store.get_job("a1")
    store.record_job_detail(
        job_posting_id=posting.id,
        fetched_at=datetime(2026, 8, 2, tzinfo=UTC),
        requested_url=posting.canonical_url,
        final_url=posting.canonical_url,
        status_code=200,
        content_sha256="fabricated-a1",
        semantic_sha256="fabricated-semantic",
        evidence_path=tmp_path / "a1.html",
        metadata_path=tmp_path / "a1.json",
        parser_version="jobinja-detail-v2",
        parse_status="parsed",
        fields={"language": "en", "title": "Synthetic role"},
    )
    summary = workflow.review_task_summaries(("a1",))["a1"]
    assert summary == ReviewTaskSummary(0, 1, 1, 1)
    assert workflow.list_review_tasks("a1")[0].source_changed
