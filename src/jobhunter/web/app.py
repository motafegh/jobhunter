"""Local FastAPI application for operating JobHunter without memorizing CLI commands."""

from __future__ import annotations

import re
import secrets
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote, urlencode

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from jobhunter.analysis_current import (
    ENGLISH_ANALYSIS_SCHEMA_VERSION,
    ENGLISH_PROMPT_VERSION,
    ORIGINAL_ANALYSIS_SCHEMA_VERSION,
    ORIGINAL_PROMPT_VERSION,
    JobAnalysisService,
    build_job_analysis_service,
    format_analysis_batch_summary,
)
from jobhunter.analysis_store import AnalysisStore
from jobhunter.config import Settings
from jobhunter.evidence import EvidenceStore
from jobhunter.job_audit import JobDetailAuditor, format_job_audit
from jobhunter.job_catalog import JobCatalog
from jobhunter.job_detail_observations import JobDetailObservationStore
from jobhunter.job_workflow import (
    EvidenceLinkReview,
    JobWorkflowStore,
    ReviewTaskConflict,
    employer_deadline_token,
)
from jobhunter.jobinja_batch import JobinjaBatchFetchService, format_batch_fetch_summary
from jobhunter.jobinja_detail_service import JobinjaDetailService
from jobhunter.jobinja_discovery import (
    DiscoverySearch,
    JobinjaDiscoveryService,
    format_discovery_summary,
)
from jobhunter.jobinja_sync import JobinjaSyncService, JobinjaSyncSummary
from jobhunter.lifecycle import LifecycleStore
from jobhunter.market_insights import MarketInsights
from jobhunter.personal_evidence import PersonalEvidenceStore
from jobhunter.phase1_report import build_phase1_report_service
from jobhunter.phase1_run import (
    build_phase1_run_service,
    format_phase1_run_summary,
)
from jobhunter.phase1_run import configured_searches as configured_phase1_searches
from jobhunter.sources import JobinjaClient
from jobhunter.storage import JobHunterStore
from jobhunter.translation.projection import TRANSLATION_SCHEMA_VERSION
from jobhunter.translation_export import export_english_corpus
from jobhunter.translation_service import (
    TranslationService,
    build_translation_service,
    format_translation_batch_summary,
)
from jobhunter.translation_store import TranslationStore
from jobhunter.web.common import loopback_request
from jobhunter.web.intelligence_navigation import job_origin, overview_intelligence
from jobhunter.web.operations import (
    OperationBusyError,
    WebOperationLink,
    WebOperationManager,
    WebOperationResult,
)
from jobhunter.web.personal_evidence import daily_evidence_review
from jobhunter.web.presentation import format_web_sync_summary
from jobhunter.web.queries import CatalogFilters, WebRepository, clean_source_description_query
from jobhunter.web.quick_add import parse_quick_add_input
from jobhunter.web.saved_searches import register_saved_search_routes

_WEB_DIR = Path(__file__).resolve().parent
_TEMPLATES = Jinja2Templates(directory=str(_WEB_DIR / "templates"))


def _jobinja_client(settings: Settings) -> JobinjaClient:
    return JobinjaClient(
        user_agent=settings.jobinja_user_agent,
        timeout_seconds=settings.jobinja_request_timeout_seconds,
        max_retries=settings.jobinja_max_retries,
    )


def _observation_store(settings: Settings) -> JobDetailObservationStore:
    return JobDetailObservationStore(settings.database_path)


def _detail_service(
    settings: Settings, *, client: JobinjaClient | None = None
) -> JobinjaDetailService:
    return JobinjaDetailService(
        client=client if client is not None else _jobinja_client(settings),
        evidence_store=EvidenceStore(settings.evidence_dir),
        store=JobHunterStore(settings.database_path),
        observation_store=_observation_store(settings),
        lifecycle_store=LifecycleStore(settings.database_path),
    )


def _batch_service(
    settings: Settings, *, client: JobinjaClient | None = None
) -> JobinjaBatchFetchService:
    return JobinjaBatchFetchService(
        detail_service=_detail_service(settings, client=client),
        request_delay_seconds=settings.jobinja_request_delay_seconds,
    )


def _discovery_service(
    settings: Settings, *, request_budget: int, client: JobinjaClient | None = None
) -> JobinjaDiscoveryService:
    return JobinjaDiscoveryService(
        client=client if client is not None else _jobinja_client(settings),
        evidence_store=EvidenceStore(settings.evidence_dir),
        store=JobHunterStore(settings.database_path),
        request_delay_seconds=settings.jobinja_request_delay_seconds,
        request_budget=request_budget,
    )


def _translation_service(settings: Settings) -> TranslationService:
    return build_translation_service(settings)


def _analysis_service(settings: Settings) -> JobAnalysisService:
    return build_job_analysis_service(settings)


def _market_insights(settings: Settings) -> MarketInsights:
    return MarketInsights(
        settings.database_path,
        analysis_model=settings.effective_analysis_lm_studio_model(),
        analysis_prompt_version=ENGLISH_PROMPT_VERSION,
        analysis_schema_version=ENGLISH_ANALYSIS_SCHEMA_VERSION,
        translation_service=_translation_service(settings),
    )


def _configured_searches(settings: Settings, *, limit: int) -> list[DiscoverySearch]:
    searches = [
        DiscoverySearch(name=item.name, url=item.url, max_pages=item.max_pages)
        for item in settings.jobinja_searches
        if item.enabled
    ]
    searches.extend(
        DiscoverySearch(name=item.name, url=item.url, max_pages=item.max_pages)
        for item in settings.expanded_keyword_searches()
    )
    unique_by_url: dict[str, DiscoverySearch] = {}
    for search in searches:
        unique_by_url.setdefault(search.url, search)
    return list(unique_by_url.values())[:limit]


def _csrf(request: Request, submitted: str) -> None:
    if not secrets.compare_digest(submitted, request.app.state.csrf_token):
        raise HTTPException(status_code=403, detail="Invalid local form token")


def _safe_return_to(value: str) -> str:
    value = value.strip()
    if value.startswith("/") and not value.startswith("//"):
        return value
    return ""


def _return_label(return_to: str) -> str:
    if return_to == "/":
        return "Back to overview"
    if return_to.startswith("/jobs/"):
        return "Back to job"
    if return_to.startswith("/jobs"):
        return "Back to jobs"
    if return_to.startswith("/market"):
        return "Back to market"
    return "Back"


def _operation_redirect(
    operation_id: str,
    *,
    return_to: str = "",
    auto_return: bool = False,
) -> RedirectResponse:
    params: dict[str, str] = {}
    safe_return = _safe_return_to(return_to)
    if safe_return:
        params["return_to"] = safe_return
    if auto_return:
        params["auto_return"] = "1"
    query = f"?{urlencode(params)}" if params else ""
    return RedirectResponse(url=f"/operations/{operation_id}{query}", status_code=303)


def _start_operation(
    request: Request,
    name: str,
    action,
    *,
    return_to: str = "",
    auto_return: bool = False,
) -> RedirectResponse:
    try:
        operation = request.app.state.operations.start(name, action)
    except OperationBusyError as exc:
        return RedirectResponse(url=f"/?notice={str(exc)}", status_code=303)
    return _operation_redirect(
        operation.id,
        return_to=return_to,
        auto_return=auto_return,
    )


def _operation_result(
    summary: str,
    *,
    has_failures: bool,
    links: tuple[WebOperationLink, ...] = (),
) -> WebOperationResult:
    return WebOperationResult(
        summary=summary,
        status="completed_with_failures" if has_failures else "completed",
        links=links,
    )


def _job_links(job_ids: tuple[str, ...]) -> tuple[WebOperationLink, ...]:
    return tuple(
        WebOperationLink(label=f"Open job {job_id}", url=f"/jobs/{job_id}")
        for job_id in dict.fromkeys(job_ids)
    )


def _template_context(request: Request, **extra):
    context = {
        "request": request,
        "csrf_token": request.app.state.csrf_token,
        "active_operation": request.app.state.operations.active(),
    }
    context.update(extra)
    return context


def _validate_sync_inputs(
    *,
    search_limit: int,
    request_budget: int,
    missing_limit: int,
    refresh_limit: int,
    refresh_after_hours: float,
) -> None:
    if not 1 <= search_limit <= 500 or not 1 <= request_budget <= 500:
        raise HTTPException(status_code=400, detail="search limits must be 1-500")
    if not 0 <= missing_limit <= 50 or not 0 <= refresh_limit <= 50:
        raise HTTPException(status_code=400, detail="detail limits must be 0-50")
    if missing_limit + refresh_limit > 50:
        raise HTTPException(status_code=400, detail="combined detail limit may not exceed 50")
    if refresh_after_hours <= 0:
        raise HTTPException(status_code=400, detail="refresh age must be positive")


def _run_sync(
    settings: Settings,
    *,
    search_limit: int,
    request_budget: int,
    missing_limit: int,
    refresh_limit: int,
    refresh_after_hours: float,
) -> JobinjaSyncSummary:
    return JobinjaSyncService(
        discovery_service=_discovery_service(settings, request_budget=request_budget),
        batch_service=_batch_service(settings),
        catalog=JobCatalog(settings.database_path),
        observations=_observation_store(settings),
        auditor=JobDetailAuditor(settings.database_path),
    ).run(
        _configured_searches(settings, limit=search_limit),
        missing_limit=missing_limit,
        refresh_limit=refresh_limit,
        refresh_after_hours=refresh_after_hours,
    )


def _successful_detail_ids(summary: JobinjaSyncSummary) -> tuple[str, ...]:
    if summary.detail_fetch is None:
        return ()
    return tuple(item.source_job_id for item in summary.detail_fetch.results)


def _translation_output(
    settings: Settings,
    job_ids: tuple[str, ...],
    *,
    requested: bool,
) -> str:
    if not requested or not job_ids:
        return ""
    summary = _translation_service(settings).run(source_job_ids=job_ids)
    return "\n\n" + format_translation_batch_summary(summary)


def _complete_processing_result(
    settings: Settings,
    job_ids: tuple[str, ...],
    *,
    requested: bool,
) -> WebOperationResult:
    if not requested:
        return WebOperationResult(
            summary=(
                "Complete processing\n"
                "Skipped intentionally: English projection and analysis were not requested."
            )
        )
    if not job_ids:
        return WebOperationResult(
            summary=(
                "Complete processing\n"
                "Skipped intentionally: no successfully fetched jobs were eligible."
            )
        )
    if not settings.translation_enabled:
        return WebOperationResult(
            summary=(
                "Complete processing\n"
                "Skipped intentionally: translation is disabled in configuration."
            ),
            status="completed_with_failures",
        )

    translation = _translation_service(settings).run(source_job_ids=job_ids)
    sections = [format_translation_batch_summary(translation)]
    has_failures = bool(translation.failures)
    ready_ids = tuple(result.source_job_id for result in translation.results)
    if not ready_ids:
        sections.append(
            "English analysis\n"
            "Skipped intentionally: no requested jobs produced a current English projection."
        )
        return _operation_result("\n\n".join(sections), has_failures=has_failures)
    if not settings.effective_analysis_lm_studio_model():
        sections.append(
            "English analysis\n"
            "Skipped intentionally: no analysis model is configured."
        )
        return _operation_result("\n\n".join(sections), has_failures=True)

    analysis = _analysis_service(settings).run_english(
        ready_ids,
        limit=min(len(ready_ids), settings.analysis_batch_limit, 20),
    )
    sections.append(format_analysis_batch_summary(analysis))
    has_failures = has_failures or bool(analysis.failures)
    return _operation_result("\n\n".join(sections), has_failures=has_failures)


def _full_workflow_output(
    settings: Settings,
    *,
    search_limit: int,
    request_budget: int,
    missing_limit: int,
    refresh_limit: int,
    refresh_after_hours: float,
    translation_limit: int,
    analysis_limit: int,
) -> WebOperationResult:
    searches = configured_phase1_searches(settings, limit=search_limit)
    if not searches:
        raise ValueError("No enabled Jobinja searches are configured for the complete run")
    summary = build_phase1_run_service(
        settings,
        request_budget=request_budget,
    ).run(
        searches,
        missing_limit=missing_limit,
        refresh_limit=refresh_limit,
        refresh_after_hours=refresh_after_hours,
        translation_limit=translation_limit,
        analysis_limit=analysis_limit,
    )
    return WebOperationResult(
        summary=format_phase1_run_summary(summary),
        status=summary.status,
        links=(
            WebOperationLink(label="Open Phase-1 report", url="/report"),
            WebOperationLink(label="Open Market", url="/market"),
        ),
    )


def create_app(
    settings: Settings,
    *,
    operations: WebOperationManager | None = None,
    source_change_enabled: bool = True,
    quick_add_client: JobinjaClient | None = None,
) -> FastAPI:
    """Build the local browser application around an already validated Settings object."""

    app = FastAPI(title="JobHunter", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.operations = operations or WebOperationManager()
    app.state.csrf_token = secrets.token_urlsafe(32)
    app.state.web_repository = WebRepository(
        settings.database_path,
        analysis_model=settings.effective_analysis_lm_studio_model(),
    )
    personal_evidence = PersonalEvidenceStore(settings.database_path)
    checklist_copy_key = secrets.token_bytes(32)
    deadline_key = secrets.token_bytes(32)
    app.mount("/static", StaticFiles(directory=str(_WEB_DIR / "static")), name="static")
    register_saved_search_routes(app, settings.database_path, private_enabled=source_change_enabled)
    from jobhunter.web.requirement_review import register_requirement_review_routes

    register_requirement_review_routes(app, settings, enabled=source_change_enabled)

    @app.middleware("http")
    async def local_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
        return response

    def task_evidence_enabled(request: Request) -> bool:
        return (
            source_change_enabled
            and getattr(request.app.state, "personal_evidence_enabled", False)
            and loopback_request(request)
        )

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request, notice: str = ""):
        repository: WebRepository = request.app.state.web_repository
        priorities = JobWorkflowStore(settings.database_path).prioritized_missing_job_ids(limit=5)
        missing_rows = {
            row.source_job_id: row
            for row in repository.list_jobs(detail="missing", limit=500)
        }
        task_evidence_counts = None
        if task_evidence_enabled(request):
            changes = JobWorkflowStore(settings.database_path).review_task_evidence_changes(
                include_task_text=False
            )
            task_evidence_counts = {
                "corrected": sum(change.change == "corrected" for change in changes),
                "withdrawn": sum(change.change == "withdrawn" for change in changes),
            }
        priority_preview = tuple(
            {"priority": item, "job": missing_rows.get(item.source_job_id)}
            for item in priorities
        )
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="dashboard.html",
            context=_template_context(
                request,
                page="dashboard",
                notice=notice,
                stats=repository.dashboard_stats(),
                daily_review=repository.daily_review(),
                task_dates_enabled=source_change_enabled and loopback_request(request),
                evidence_review=daily_evidence_review(request, personal_evidence),
                task_evidence_counts=task_evidence_counts,
                intelligence=overview_intelligence(settings),
                priority_preview=priority_preview,
                recent_runs=repository.recent_runs(limit=6),
                recent_operations=request.app.state.operations.recent()[:6],
                settings=settings,
            ),
        )

    @app.get("/jobs", response_class=HTMLResponse)
    def jobs(request: Request, filters: Annotated[CatalogFilters, Query()]):
        repository: WebRepository = request.app.state.web_repository
        private_enabled = source_change_enabled and loopback_request(request)
        if filters.due != "all":
            require_private_checklist(request, "Task due dates")
        filters = filters.for_catalog()
        rows = repository.list_jobs(**filters.query_arguments())
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="jobs.html",
            context=_template_context(
                request,
                page="shortlist" if filters.triage == "review_later" else "jobs",
                saved_comparisons_enabled=private_enabled,
                saved_search_filters=filters.model_dump(exclude_defaults=True),
                jobs=rows,
                source_search_active=bool(clean_source_description_query(filters.source_q)),
                task_dates_enabled=private_enabled,
                translation_enabled=settings.translation_enabled,
                **filters.model_dump(),
            ),
        )

    @app.get("/shortlist/set-aside", response_class=HTMLResponse)
    def set_aside_shortlist(request: Request):
        require_private_checklist(request, "Set-aside shortlist")
        repository: WebRepository = request.app.state.web_repository
        jobs = repository.list_jobs(triage="review_later", set_aside=True)
        workflow = JobWorkflowStore(settings.database_path)
        deadlines = workflow.list_set_aside_employer_deadlines() if jobs else ()
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_set_aside.html",
            context=_template_context(
                request,
                page="shortlist",
                jobs=jobs,
                deadlines={item.job_id: item for item in deadlines},
            ),
        )

    @app.get("/report", response_class=HTMLResponse)
    def phase1_report(request: Request):
        report = build_phase1_report_service(settings).build()
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="phase1_report.html",
            context=_template_context(
                request,
                page="report",
                report=report,
            ),
        )

    @app.get("/jobs/{source_job_id}", response_class=HTMLResponse)
    def job_detail(
        request: Request,
        source_job_id: str,
        from_snapshot: int | None = None,
        from_report: int | None = None,
        from_finding: str = "",
    ):
        store = JobHunterStore(settings.database_path)
        store.initialize()
        posting = store.get_job(source_job_id)
        if posting is None:
            raise HTTPException(status_code=404, detail="Job not found in the local catalog")
        detail = store.get_latest_job_detail(source_job_id)
        translation_service = _translation_service(settings)
        translation = translation_service.current_artifact(source_job_id)
        latest_any_translation = TranslationStore(settings.database_path).latest_artifact(
            source_job_id
        )
        legacy_translation = (
            latest_any_translation
            if latest_any_translation is not None
            and latest_any_translation.translation_schema_version != TRANSLATION_SCHEMA_VERSION
            else None
        )
        model = settings.effective_analysis_lm_studio_model()
        analysis_store = AnalysisStore(settings.database_path)
        english_analysis_artifact = None
        if translation is not None and model is not None:
            english_analysis_artifact = analysis_store.find_artifact(
                job_detail_version_id=translation.job_detail_version_id,
                translation_artifact_id=translation.id,
                require_translation_dependency=True,
                model=model,
                prompt_version=ENGLISH_PROMPT_VERSION,
                schema_version=ENGLISH_ANALYSIS_SCHEMA_VERSION,
            )
        original_analysis_artifact = analysis_store.latest_current(
            source_job_id,
            model=model,
            prompt_version=ORIGINAL_PROMPT_VERSION,
            schema_version=ORIGINAL_ANALYSIS_SCHEMA_VERSION,
        )
        workflow_store = JobWorkflowStore(settings.database_path)
        review_tasks = workflow_store.list_review_tasks(source_job_id)
        evidence_links_enabled = task_evidence_enabled(request)
        linked_evidence = (
            personal_evidence.linked_revision_states(
                {task.evidence_link for task in review_tasks if task.evidence_link is not None}
            )
            if evidence_links_enabled else {}
        )
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_detail.html",
            context=_template_context(
                request,
                page="jobs",
                source_job_id=source_job_id,
                origin=job_origin(
                    settings,
                    source_job_id,
                    snapshot_id=from_snapshot,
                    report_id=from_report,
                    finding=from_finding,
                ),
                posting=posting,
                detail=detail,
                translation=translation,
                legacy_translation=legacy_translation,
                stored_translation=latest_any_translation,
                english_analysis_artifact=english_analysis_artifact,
                original_analysis_artifact=original_analysis_artifact,
                workflow=workflow_store.get_state(source_job_id),
                review_tasks=review_tasks,
                task_dates_enabled=source_change_enabled and loopback_request(request),
                evidence_links_enabled=evidence_links_enabled,
                linked_evidence=linked_evidence,
                source_change_enabled=source_change_enabled and loopback_request(request),
                observations=_observation_store(settings).list_for_job(source_job_id, limit=20),
                lifecycle_events=LifecycleStore(settings.database_path).list_for_job(
                    source_job_id, limit=20
                ),
                search_provenance=_market_insights(settings).job_search_provenance(
                    source_job_id
                ),
                audit=JobDetailAuditor(settings.database_path).audit(
                    source_job_ids=(source_job_id,), limit=1
                ),
                translation_enabled=settings.translation_enabled,
                analysis_model=model,
            ),
        )

    @app.get("/jobs/{source_job_id}/requirements", response_class=HTMLResponse)
    def job_requirements(
        request: Request,
        source_job_id: str,
        source_version: Annotated[int, Query(ge=0)],
    ):
        # A separate GET avoids the ordinary detail page's store initialization
        # and analysis/translation read services. Do not initialize any stores here.
        require_private_checklist(request, "Review job requirements")
        from jobhunter.requirement_review import RequirementEvidenceStore
        from jobhunter.source_brief_cli import source_brief

        brief = None
        error = None
        try:
            brief = source_brief(
                settings.database_path,
                source_job_id,
                all_evidence=True,
                expected_source_version=source_version,
            )
        except ValueError as exc:
            # Expose only known, actionable source failures, not internal paths
            # or exception details from untrusted retained markup.
            message = str(exc)
            if message == "Retained source revision changed; reopen the brief before reviewing":
                error = (
                    "This link refers to a stale source revision. "
                    "Return to the job and reopen the preview."
                )
            elif message == "No currently parsed source exists for this job ID":
                error = (
                    "No currently parsed source is retained for this job. "
                    "An older revision is not substituted."
                )
            elif message == "Retained original HTML is unavailable for this source revision":
                error = "The retained original HTML is missing or unreadable for this revision."
            elif message == "Original source HTML integrity mismatch":
                error = "The retained original HTML does not match its stored hash."
            elif message in (
                "Missing frozen original description",
                "B2v4 DOM candidate requires original JobPosting HTML description",
            ):
                error = "No verifiable original description is retained for this revision."
            else:
                error = "The retained source could not be verified against its stored description."
        except sqlite3.Error:
            error = "The local source database could not be read. No preview was generated."
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_requirements.html",
            context=_template_context(
                request,
                page="jobs",
                source_job_id=source_job_id,
                brief=brief,
                error=error,
                saved_for_review=RequirementEvidenceStore(settings.database_path).is_saved(source_job_id),
            ),
        )

    def require_private_checklist(request: Request, feature: str) -> None:
        if not source_change_enabled:
            raise HTTPException(404, f"{feature} is disabled in network mode.")
        if not loopback_request(request):
            raise HTTPException(403, f"{feature} is available on loopback only.")

    def local_calendar_week() -> tuple[date, date]:
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        return monday, monday + timedelta(days=6)

    @app.get("/weekly-planning", response_class=HTMLResponse)
    def weekly_planning(request: Request):
        require_private_checklist(request, "Weekly planning")
        monday, sunday = local_calendar_week()
        start, end = monday.isoformat(), sunday.isoformat()
        workflow = JobWorkflowStore(settings.database_path)
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_weekly_planning.html",
            context=_template_context(
                request,
                page="dashboard",
                start=start,
                end=end,
                preparation=workflow.saved_preparation_due_dates(monday, sunday),
                deadlines=tuple(
                    item for item in workflow.list_employer_deadlines()
                    if item.date is not None and start <= item.date <= end
                ),
                activity=workflow.saved_posting_activity(start, end),
            ),
        )

    @app.get("/saved-activity", response_class=HTMLResponse)
    def saved_posting_activity(request: Request, start: str = "", end: str = ""):
        require_private_checklist(request, "Saved posting activity")
        if not start and not end:
            monday, sunday = local_calendar_week()
            start, end = monday.isoformat(), sunday.isoformat()
        error = ""
        entries = ()
        try:
            entries = JobWorkflowStore(settings.database_path).saved_posting_activity(start, end)
        except ValueError as exc:
            error = str(exc)
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_saved_activity.html",
            status_code=422 if error else 200,
            context=_template_context(
                request, page="shortlist", start=start, end=end, entries=entries, error=error
            ),
        )

    @app.get("/jobs/{source_job_id}/activity", response_class=HTMLResponse)
    def posting_activity(request: Request, source_job_id: str):
        require_private_checklist(request, "Posting activity")
        try:
            workflow = JobWorkflowStore(settings.database_path)
            activity = workflow.posting_activity(source_job_id)
            state = workflow.get_state(source_job_id)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_posting_activity.html",
            context=_template_context(
                request, page="shortlist", source_job_id=source_job_id,
                activity=activity, set_aside=state.set_aside,
            ),
        )

    @app.post("/jobs/{source_job_id}/activity")
    def record_posting_activity(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
        activity_date: Annotated[str, Form(max_length=10)],
        text: Annotated[str, Form(max_length=500)],
        corrects_id: Annotated[int | None, Form(ge=1)] = None,
    ):
        require_private_checklist(request, "Posting activity")
        _csrf(request, csrf_token)
        try:
            entry_id = JobWorkflowStore(settings.database_path).record_posting_activity(
                source_job_id, activity_date, text, corrects_id=corrects_id
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ReviewTaskConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return RedirectResponse(
            f"/jobs/{quote(source_job_id, safe='')}/activity#activity-{entry_id}", status_code=303
        )

    @app.get("/employer-deadlines", response_class=HTMLResponse)
    def employer_deadlines(request: Request):
        require_private_checklist(request, "Employer deadlines")
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_employer_deadlines.html",
            context=_template_context(
                request,
                page="shortlist",
                deadlines=JobWorkflowStore(settings.database_path).list_employer_deadlines(),
            ),
        )

    @app.get("/jobs/{source_job_id}/employer-deadline", response_class=HTMLResponse)
    def edit_employer_deadline(request: Request, source_job_id: str):
        require_private_checklist(request, "Employer deadlines")
        workflow = JobWorkflowStore(settings.database_path)
        try:
            state = workflow.get_state(source_job_id)
        except LookupError as exc:
            raise HTTPException(404, "Saved posting not found.") from exc
        if state.triage_state != "review_later":
            raise HTTPException(404, "Saved posting not found.")
        store = JobHunterStore(settings.database_path)
        detail = store.get_latest_job_detail(source_job_id)
        deadline = workflow.get_employer_deadline(source_job_id)
        revision = deadline.revision if deadline is not None else 0
        token = None
        if detail is not None and detail.parse_status == "parsed" and detail.version_id is not None:
            token = employer_deadline_token(
                deadline_key,
                source_job_id,
                revision,
                (detail.version_id, detail.content_sha256, detail.semantic_sha256),
            )
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_employer_deadline.html",
            context=_template_context(
                request,
                page="shortlist",
                source_job_id=source_job_id,
                detail=detail,
                deadline=deadline,
                set_aside=state.set_aside,
                revision=revision,
                deadline_token=token,
            ),
        )

    @app.post("/jobs/{source_job_id}/employer-deadline")
    def save_employer_deadline(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
        revision: Annotated[int, Form(ge=0)],
        action: Annotated[Literal["save", "clear"], Form()],
        deadline_date: Annotated[str, Form(max_length=10)] = "",
        token: Annotated[str, Form(max_length=64)] = "",
    ):
        require_private_checklist(request, "Employer deadlines")
        _csrf(request, csrf_token)
        try:
            JobWorkflowStore(settings.database_path).set_employer_deadline(
                source_job_id, deadline_date if action == "save" else None,
                revision=revision, token=token, key=deadline_key,
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ReviewTaskConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return RedirectResponse(
            f"/jobs/{quote(source_job_id, safe='')}/employer-deadline", status_code=303
        )

    def require_source_change(request: Request, task_id: int) -> None:
        require_private_checklist(request, "Checklist source comparison")
        if not 1 <= task_id <= 2**63 - 1:
            raise HTTPException(404, "Saved posting checklist task not found.")

    @app.get(
        "/jobs/{source_job_id}/review-tasks/{task_id}/source-change", response_class=HTMLResponse
    )
    def review_task_source_change(request: Request, source_job_id: str, task_id: int):
        require_source_change(request, task_id)
        try:
            context = JobWorkflowStore(settings.database_path).review_task_source_context(
                source_job_id, task_id
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_source_change.html",
            context=_template_context(
                request,
                page="jobs",
                source_job_id=source_job_id,
                task_id=task_id,
                source=context,
            ),
        )

    @app.post("/jobs/{source_job_id}/review-tasks/{task_id}/source-change")
    def acknowledge_review_task_source(
        request: Request,
        source_job_id: str,
        task_id: int,
        csrf_token: Annotated[str, Form()],
        revision: Annotated[int, Form(ge=1)],
        source_version_id: Annotated[int, Form(ge=1)],
    ):
        require_source_change(request, task_id)
        _csrf(request, csrf_token)
        try:
            JobWorkflowStore(settings.database_path).review_task_against_source(
                source_job_id, task_id, revision, source_version_id
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ReviewTaskConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return RedirectResponse(
            url=f"/jobs/{quote(source_job_id, safe='')}#review-task-{task_id}", status_code=303
        )

    @app.get("/jobs/{source_job_id}/review-tasks/copy", response_class=HTMLResponse)
    def preview_checklist_copy(request: Request, source_job_id: str, from_job: str = ""):
        require_private_checklist(request, "Checklist copy")
        store = JobWorkflowStore(settings.database_path)
        try:
            if from_job:
                preview = store.preview_checklist_copy(
                    source_job_id, from_job, key=checklist_copy_key
                )
                destination, choices = preview.destination, ()
            else:
                destination, choices = store.checklist_copy_sources(source_job_id)
                preview = None
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_checklist_copy.html",
            context=_template_context(
                request,
                page="jobs",
                destination=destination,
                choices=choices,
                preview=preview,
            ),
        )

    @app.post("/jobs/{source_job_id}/review-tasks/copy")
    def copy_checklist_tasks(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
        from_job: Annotated[str, Form()],
        token: Annotated[str, Form(pattern=r"^[0-9a-f]{64}$")],
        task: Annotated[list[int], Form(max_length=100)],
    ):
        require_private_checklist(request, "Checklist copy")
        _csrf(request, csrf_token)
        try:
            JobWorkflowStore(settings.database_path).copy_checklist_tasks(
                source_job_id, from_job, task, token=token, key=checklist_copy_key
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ReviewTaskConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return RedirectResponse(
            url=f"/jobs/{quote(source_job_id, safe='')}#review-checklist", status_code=303
        )

    def require_task_evidence(request: Request, task_id: int) -> None:
        require_private_checklist(request, "Checklist evidence links")
        if not getattr(request.app.state, "personal_evidence_enabled", False):
            raise HTTPException(404, "Personal evidence is disabled.")
        if not 1 <= task_id <= 2**63 - 1:
            raise HTTPException(404, "Review task not found.")

    @app.get(
        "/jobs/{source_job_id}/review-tasks/{task_id}/evidence", response_class=HTMLResponse
    )
    def choose_task_evidence(request: Request, source_job_id: str, task_id: int):
        require_task_evidence(request, task_id)
        try:
            tasks = JobWorkflowStore(settings.database_path).list_review_tasks(source_job_id)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        task = next((task for task in tasks if task.id == task_id), None)
        if task is None:
            raise HTTPException(404, "Review task not found for this posting.")
        if task.evidence_link is not None:
            raise HTTPException(409, "Unlink the existing evidence first.")
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_task_evidence.html",
            context=_template_context(
                request,
                page="jobs",
                source_job_id=source_job_id,
                task=task,
                options=[r for r in personal_evidence.list_current() if r.status != "withdrawn"],
            ),
        )

    @app.post("/jobs/{source_job_id}/review-tasks/{task_id}/evidence")
    def set_task_evidence(
        request: Request,
        source_job_id: str,
        task_id: int,
        csrf_token: Annotated[str, Form()],
        revision: Annotated[int, Form(ge=1)],
        action: Annotated[Literal["link", "unlink"], Form()],
        selected: Annotated[str, Form(max_length=36)] = "",
    ):
        require_task_evidence(request, task_id)
        _csrf(request, csrf_token)
        evidence = None
        if action == "link":
            match = re.fullmatch(r"([0-9a-f]{32}):([1-9][0-9]{0,2})", selected)
            if match is None:
                raise HTTPException(422, "Choose an existing evidence record.")
            evidence = (match[1], int(match[2]))
        try:
            JobWorkflowStore(settings.database_path).set_review_task_evidence(
                source_job_id, task_id, revision, evidence
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ReviewTaskConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        return RedirectResponse(
            url=f"/jobs/{quote(source_job_id, safe='')}#review-task-{task_id}", status_code=303
        )

    @app.get("/task-evidence-review", response_class=HTMLResponse)
    def task_evidence_review(request: Request):
        require_private_checklist(request, "Task evidence review")
        if not task_evidence_enabled(request):
            raise HTTPException(404, "Personal evidence is disabled.")
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="job_task_evidence_review.html",
            context=_template_context(
                request,
                page="dashboard",
                changes=JobWorkflowStore(settings.database_path).review_task_evidence_changes(),
            ),
        )

    @app.post("/jobs/{source_job_id}/review-tasks/{task_id}/evidence/review")
    def review_task_evidence_link(
        request: Request,
        source_job_id: str,
        task_id: int,
        csrf_token: Annotated[str, Form()],
        revision: Annotated[int, Form(ge=1)],
        pinned_revision: Annotated[int, Form(ge=1)],
        current_revision: Annotated[int, Form(ge=1)],
        action: Annotated[Literal["move", "unlink"], Form()],
        selected_revision: Annotated[int | None, Form(ge=1)] = None,
    ):
        require_task_evidence(request, task_id)
        _csrf(request, csrf_token)
        if action == "move" and selected_revision is None:
            raise HTTPException(422, "Select the current corrected revision.")
        review = EvidenceLinkReview(
            pinned_revision, current_revision, selected_revision if action == "move" else None
        )
        try:
            JobWorkflowStore(settings.database_path).set_review_task_evidence(
                source_job_id, task_id, revision, None, review=review
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ReviewTaskConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        return RedirectResponse("/task-evidence-review", status_code=303)

    @app.get("/searches", response_class=HTMLResponse)
    def searches(request: Request):
        catalog = settings.search_catalog()
        configured = _configured_searches(
            settings,
            limit=settings.jobinja_max_expanded_searches,
        )
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="searches.html",
            context=_template_context(
                request,
                page="searches",
                catalog=catalog,
                configured_searches=configured,
                effectiveness=_market_insights(settings).search_effectiveness(limit=200),
                settings=settings,
            ),
        )

    @app.get("/market", response_class=HTMLResponse)
    def market(request: Request):
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="market.html",
            context=_template_context(
                request,
                page="market",
                market=_market_insights(settings).market_summary(),
            ),
        )

    @app.get("/operations", response_class=HTMLResponse)
    def operations_page(request: Request):
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="operations.html",
            context=_template_context(
                request,
                page="operations",
                operations=request.app.state.operations.recent(),
                settings=settings,
            ),
        )

    @app.get("/operations/{operation_id}", response_class=HTMLResponse)
    def operation_detail(
        request: Request,
        operation_id: str,
        return_to: str = "",
        auto_return: str = "",
    ):
        operation = request.app.state.operations.get(operation_id)
        if operation is None:
            raise HTTPException(status_code=404, detail="Operation not found")
        safe_return = _safe_return_to(return_to)
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="operation_detail.html",
            context=_template_context(
                request,
                page="operations",
                operation=operation,
                return_to=safe_return,
                return_label=_return_label(safe_return),
                auto_return=auto_return == "1" and bool(safe_return),
            ),
        )

    @app.get("/api/operations/{operation_id}", response_class=JSONResponse)
    def operation_status(request: Request, operation_id: str):
        operation = request.app.state.operations.get(operation_id)
        if operation is None:
            raise HTTPException(status_code=404, detail="Operation not found")
        return operation.to_dict()

    @app.get("/system", response_class=HTMLResponse)
    def system_page(request: Request):
        report = build_phase1_report_service(settings).build()
        return _TEMPLATES.TemplateResponse(
            request=request,
            name="system.html",
            context=_template_context(
                request,
                page="system",
                settings=settings,
                parsed_versions=report.current_parsed_jobs,
                english_artifacts=report.current_english_projections,
                analysis_artifacts=report.accepted_english_analyses,
                translation_schema=TRANSLATION_SCHEMA_VERSION,
            ),
        )

    @app.post("/actions/sync")
    def start_sync(
        request: Request,
        csrf_token: Annotated[str, Form()],
        search_limit: Annotated[int, Form()],
        request_budget: Annotated[int, Form()],
        missing_limit: Annotated[int, Form()],
        refresh_limit: Annotated[int, Form()],
        refresh_after_hours: Annotated[float, Form()],
    ):
        _csrf(request, csrf_token)
        _validate_sync_inputs(
            search_limit=search_limit,
            request_budget=request_budget,
            missing_limit=missing_limit,
            refresh_limit=refresh_limit,
            refresh_after_hours=refresh_after_hours,
        )

        def action() -> WebOperationResult:
            summary = _run_sync(
                settings,
                search_limit=search_limit,
                request_budget=request_budget,
                missing_limit=missing_limit,
                refresh_limit=refresh_limit,
                refresh_after_hours=refresh_after_hours,
            )
            return _operation_result(
                format_web_sync_summary(summary),
                has_failures=not summary.succeeded,
            )

        return _start_operation(
            request,
            "Jobinja source sync",
            action,
            return_to="/",
        )

    @app.post("/actions/full-workflow")
    def start_full_workflow(
        request: Request,
        csrf_token: Annotated[str, Form()],
        search_limit: Annotated[int, Form()],
        request_budget: Annotated[int, Form()],
        missing_limit: Annotated[int, Form()],
        refresh_limit: Annotated[int, Form()],
        refresh_after_hours: Annotated[float, Form()],
        translation_limit: Annotated[int, Form()],
        analysis_limit: Annotated[int, Form()],
    ):
        _csrf(request, csrf_token)
        _validate_sync_inputs(
            search_limit=search_limit,
            request_budget=request_budget,
            missing_limit=missing_limit,
            refresh_limit=refresh_limit,
            refresh_after_hours=refresh_after_hours,
        )
        if not 1 <= translation_limit <= 50:
            raise HTTPException(status_code=400, detail="translation limit must be 1-50")
        if not 1 <= analysis_limit <= 20:
            raise HTTPException(status_code=400, detail="analysis limit must be 1-20")

        return _start_operation(
            request,
            "Complete market update",
            lambda: _full_workflow_output(
                settings,
                search_limit=search_limit,
                request_budget=request_budget,
                missing_limit=missing_limit,
                refresh_limit=refresh_limit,
                refresh_after_hours=refresh_after_hours,
                translation_limit=translation_limit,
                analysis_limit=analysis_limit,
            ),
            return_to="/",
        )

    @app.post("/actions/fetch-missing")
    def start_fetch_missing(
        request: Request,
        csrf_token: Annotated[str, Form()],
        limit: Annotated[int, Form()],
    ):
        _csrf(request, csrf_token)
        if not 1 <= limit <= 50:
            raise HTTPException(status_code=400, detail="missing-detail limit must be 1-50")

        def action() -> str | WebOperationResult:
            priorities = JobWorkflowStore(settings.database_path).prioritized_missing_job_ids(
                limit=limit
            )
            job_ids = tuple(item.source_job_id for item in priorities)
            if not job_ids:
                return (
                    "Priority detail backlog\n"
                    "No eligible discovered jobs need a detail-page fetch."
                )
            summary = _batch_service(settings).run(job_ids)
            lines = [
                "Priority detail backlog",
                f"Selected: {len(job_ids)}",
                "No market-search pages were requested for this operation.",
                "Priority is deterministic discovery evidence, not a career-fit score.",
                "",
            ]
            lines.extend(
                f"- {item.source_job_id}: priority {item.score}, "
                f"{item.distinct_searches} searches / {item.distinct_packs} packs"
                for item in priorities
            )
            lines.extend(["", format_batch_fetch_summary(summary)])
            return _operation_result(
                "\n".join(lines),
                has_failures=bool(summary.failures),
            )

        return _start_operation(
            request,
            "Fetch priority details",
            action,
            return_to="/",
        )

    @app.post("/actions/quick-add")
    def start_quick_add(
        request: Request,
        csrf_token: Annotated[str, Form()],
        value: Annotated[str, Form()],
        pages: Annotated[int, Form()],
        detail_limit: Annotated[int, Form()],
        translate_after: Annotated[bool, Form()] = False,
    ):
        _csrf(request, csrf_token)
        if not 1 <= pages <= 3:
            raise HTTPException(status_code=400, detail="Quick Add pages must be 1-3")
        if not 0 <= detail_limit <= 20:
            raise HTTPException(status_code=400, detail="Quick Add detail limit must be 0-20")
        if translate_after and not settings.translation_enabled:
            raise HTTPException(status_code=400, detail="Translation is disabled")
        try:
            target = parse_quick_add_input(value)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        def action() -> WebOperationResult:
            if target.kind == "job":
                assert target.job is not None
                store = JobHunterStore(settings.database_path)
                store.initialize()
                upserted = store.upsert_job(job=target.job, observed_at=datetime.now(UTC))
                detail_summary = _batch_service(settings, client=quick_add_client).run(
                    (target.job.source_job_id,)
                )
                successful_ids = tuple(item.source_job_id for item in detail_summary.results)
                state = "new local job" if upserted.is_new else "already known locally"
                output = "\n".join(
                    [
                        "Quick Add — direct Jobinja job",
                        f"Jobinja reference: {target.job.source_job_id}",
                        f"Catalog state: {state}",
                        "",
                        format_batch_fetch_summary(detail_summary),
                    ]
                )
                processing = _complete_processing_result(
                    settings,
                    successful_ids,
                    requested=translate_after,
                )
                return _operation_result(
                    output + "\n\n" + processing.summary,
                    has_failures=(
                        bool(detail_summary.failures)
                        or processing.status == "completed_with_failures"
                    ),
                    links=(
                        WebOperationLink(label="Open Phase-1 report", url="/report"),
                        *_job_links((target.job.source_job_id,)),
                    ),
                )

            assert target.search_url is not None
            discovery = _discovery_service(
                settings, request_budget=pages, client=quick_add_client
            ).run(
                (
                    DiscoverySearch(
                        name=target.search_name(),
                        url=target.search_url,
                        max_pages=pages,
                    ),
                )
            )
            selected_ids = discovery.discovered_job_ids[:detail_limit]
            output = "\n".join(
                [
                    f"Quick Add — {target.kind}",
                    f"Input: {target.display_value}",
                    "",
                    format_discovery_summary(discovery),
                ]
            )
            if not selected_ids:
                processing = _complete_processing_result(
                    settings,
                    (),
                    requested=translate_after,
                )
                return _operation_result(
                    output + "\n\nNo detail pages selected.\n\n" + processing.summary,
                    has_failures=bool(discovery.failures),
                    links=(
                        WebOperationLink(label="Open Phase-1 report", url="/report"),
                    ),
                )
            detail_summary = _batch_service(settings, client=quick_add_client).run(selected_ids)
            successful_ids = tuple(item.source_job_id for item in detail_summary.results)
            output += "\n\n" + format_batch_fetch_summary(detail_summary)
            processing = _complete_processing_result(
                settings,
                successful_ids,
                requested=translate_after,
            )
            return _operation_result(
                output + "\n\n" + processing.summary,
                has_failures=(
                    bool(discovery.failures)
                    or bool(detail_summary.failures)
                    or processing.status == "completed_with_failures"
                ),
                links=(
                    WebOperationLink(label="Open Phase-1 report", url="/report"),
                    *_job_links(successful_ids),
                ),
            )

        label = (
            target.display_value
            if len(target.display_value) <= 54
            else target.display_value[:51] + "..."
        )
        return _start_operation(
            request,
            f"Quick Add: {label}",
            action,
            return_to="/jobs",
        )

    @app.post("/actions/audit")
    def start_audit(request: Request, csrf_token: Annotated[str, Form()]):
        _csrf(request, csrf_token)
        return _start_operation(
            request,
            "Parser audit",
            lambda: format_job_audit(JobDetailAuditor(settings.database_path).audit(limit=500)),
            return_to="/",
        )

    @app.post("/actions/translate-missing")
    def start_translate_missing(
        request: Request,
        csrf_token: Annotated[str, Form()],
        limit: Annotated[int, Form()],
    ):
        _csrf(request, csrf_token)
        if not settings.translation_enabled:
            raise HTTPException(status_code=400, detail="Translation is disabled")
        if not 1 <= limit <= 50:
            raise HTTPException(status_code=400, detail="translation limit must be 1-50")

        def action() -> WebOperationResult:
            summary = _translation_service(settings).run(missing=True, limit=limit)
            return _operation_result(
                format_translation_batch_summary(summary),
                has_failures=bool(summary.failures),
            )

        return _start_operation(
            request,
            "Repair / translate English corpus",
            action,
            return_to="/",
        )

    @app.post("/actions/analyze-ready")
    def start_analyze_ready(
        request: Request,
        csrf_token: Annotated[str, Form()],
        limit: Annotated[int, Form()],
    ):
        _csrf(request, csrf_token)
        if not 1 <= limit <= 20:
            raise HTTPException(status_code=400, detail="analysis limit must be 1-20")

        def action() -> str | WebOperationResult:
            rows = request.app.state.web_repository.list_jobs(
                detail="available",
                translation="available",
                analysis="missing",
                limit=500,
            )
            job_ids = tuple(
                row.source_job_id
                for row in rows
                if row.triage_state != "not_relevant"
            )
            if not job_ids:
                return (
                    "English-projection evidence-backed job analysis\n"
                    "No eligible current jobs need English analysis."
                )
            summary = _analysis_service(settings).run_english(job_ids, limit=limit)
            return _operation_result(
                format_analysis_batch_summary(summary),
                has_failures=bool(summary.failures),
            )

        return _start_operation(
            request,
            "Analyze English-ready jobs",
            action,
            return_to="/",
        )

    @app.post("/actions/export")
    def start_export(request: Request, csrf_token: Annotated[str, Form()]):
        _csrf(request, csrf_token)

        def action() -> str:
            result = export_english_corpus(
                TranslationStore(settings.database_path),
                output_path=settings.data_dir / "exports/job_english_corpus.jsonl",
                limit=5000,
            )
            return (
                f"English corpus exported: {result.records} records\n"
                f"Path: {result.path}"
            )

        return _start_operation(
            request,
            "Export hardened English corpus",
            action,
            return_to="/",
        )

    @app.post("/actions/jobs-bulk")
    def jobs_bulk(
        request: Request,
        csrf_token: Annotated[str, Form()],
        bulk_action: Annotated[str, Form()],
        source_job_ids: Annotated[list[str], Form()],
    ):
        _csrf(request, csrf_token)
        job_ids = tuple(dict.fromkeys(item.strip() for item in source_job_ids if item.strip()))
        if not job_ids:
            raise HTTPException(status_code=400, detail="Select at least one job")
        if len(job_ids) > 50:
            raise HTTPException(status_code=400, detail="Select at most 50 jobs per bulk action")
        workflow_states = {
            "interested",
            "review_later",
            "not_relevant",
            "reviewed",
            "unreviewed",
        }
        if bulk_action in workflow_states:
            changed = JobWorkflowStore(settings.database_path).set_state(
                job_ids,
                triage_state=bulk_action,
            )
            return RedirectResponse(
                url=f"/jobs?notice=Updated+{changed}+jobs",
                status_code=303,
            )

        def action() -> WebOperationResult:
            if bulk_action == "fetch":
                summary = _batch_service(settings).run(job_ids)
                return _operation_result(
                    format_batch_fetch_summary(summary),
                    has_failures=bool(summary.failures),
                )
            if bulk_action == "translate":
                summary = _translation_service(settings).run(source_job_ids=job_ids)
                return _operation_result(
                    format_translation_batch_summary(summary),
                    has_failures=bool(summary.failures),
                )
            if bulk_action == "analyze_english":
                summary = _analysis_service(settings).run_english(
                    job_ids,
                    limit=min(len(job_ids), 20),
                )
                return _operation_result(
                    format_analysis_batch_summary(summary),
                    has_failures=bool(summary.failures),
                )
            if bulk_action == "analyze_original":
                summary = _analysis_service(settings).run_original(
                    job_ids,
                    limit=min(len(job_ids), 20),
                )
                return _operation_result(
                    format_analysis_batch_summary(summary),
                    has_failures=bool(summary.failures),
                )
            raise ValueError(f"Unsupported bulk action: {bulk_action}")

        if bulk_action not in {"fetch", "translate", "analyze_english", "analyze_original"}:
            raise HTTPException(status_code=400, detail="Unsupported bulk action")
        return _start_operation(
            request,
            f"Bulk {bulk_action.replace('_', ' ')}: {len(job_ids)} jobs",
            action,
            return_to="/jobs",
        )

    @app.post("/jobs/{source_job_id}/review-tasks")
    def add_review_task(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
        task_text: Annotated[str, Form(max_length=500)],
        due_date: Annotated[str, Form(max_length=10)] = "",
    ):
        if due_date:
            require_private_checklist(request, "Task due dates")
        _csrf(request, csrf_token)
        try:
            JobWorkflowStore(settings.database_path).add_review_task(
                source_job_id, task_text, due_date=due_date
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return RedirectResponse(
            url=f"/jobs/{quote(source_job_id, safe='')}#review-checklist", status_code=303
        )

    @app.post("/jobs/{source_job_id}/review-tasks/{task_id}")
    def update_review_task(
        request: Request,
        source_job_id: str,
        task_id: int,
        csrf_token: Annotated[str, Form()],
        revision: Annotated[int, Form(ge=1)],
        task_action: Annotated[Literal["edit", "done", "reopen", "remove", "due_date"], Form()],
        task_text: Annotated[str, Form(max_length=500)] = "",
        confirm_remove: Annotated[bool, Form()] = False,
        due_date: Annotated[str, Form(max_length=10)] = "",
    ):
        if task_action == "due_date":
            require_private_checklist(request, "Task due dates")
        _csrf(request, csrf_token)
        try:
            JobWorkflowStore(settings.database_path).update_review_task(
                source_job_id, task_id, revision, action=task_action, text=task_text,
                confirm_remove=confirm_remove, due_date=due_date,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ReviewTaskConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return RedirectResponse(
            url=f"/jobs/{quote(source_job_id, safe='')}#review-checklist", status_code=303
        )

    @app.post("/jobs/{source_job_id}/shortlist-planning")
    def set_job_shortlist_planning(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
        planning_action: Annotated[Literal["set_aside", "bring_back"], Form()],
    ):
        require_private_checklist(request, "Shortlist planning")
        _csrf(request, csrf_token)
        try:
            JobWorkflowStore(settings.database_path).set_shortlist_aside(
                source_job_id, set_aside=planning_action == "set_aside"
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ReviewTaskConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        return RedirectResponse(
            f"/jobs/{quote(source_job_id, safe='')}#shortlist-planning", status_code=303
        )

    @app.post("/jobs/{source_job_id}/shortlist")
    def set_job_shortlist(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
        shortlist_action: Annotated[Literal["save", "remove"], Form()],
        return_view: Annotated[Literal["catalog", "shortlist", "detail"], Form()] = "detail",
    ):
        _csrf(request, csrf_token)
        try:
            JobWorkflowStore(settings.database_path).set_shortlisted(
                source_job_id, shortlisted=shortlist_action == "save"
            )
        except LookupError as exc:
            raise HTTPException(
                status_code=404, detail="Job not found in the local catalog"
            ) from exc
        # Fixed local targets: no operation manager, export hook, or arbitrary redirect.
        target = {
            "catalog": "/jobs",
            "shortlist": "/jobs?triage=review_later",
            "detail": f"/jobs/{quote(source_job_id, safe='')}",
        }[return_view]
        return RedirectResponse(url=target, status_code=303)

    @app.post("/jobs/{source_job_id}/triage")
    def set_job_triage(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
        triage_state: Annotated[str, Form()],
    ):
        _csrf(request, csrf_token)
        JobWorkflowStore(settings.database_path).set_state(
            (source_job_id,),
            triage_state=triage_state,
        )
        return RedirectResponse(url=f"/jobs/{source_job_id}", status_code=303)

    @app.post("/jobs/{source_job_id}/fetch")
    def start_job_fetch(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
        return_to: Annotated[str, Form()] = "",
    ):
        _csrf(request, csrf_token)
        target = _safe_return_to(return_to) or f"/jobs/{source_job_id}"

        def action() -> WebOperationResult:
            summary = _batch_service(settings).run((source_job_id,))
            return _operation_result(
                format_batch_fetch_summary(summary),
                has_failures=bool(summary.failures),
            )

        return _start_operation(
            request,
            f"Fetch {source_job_id}",
            action,
            return_to=target,
            auto_return=True,
        )

    @app.post("/jobs/{source_job_id}/translate")
    def start_job_translation(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
    ):
        _csrf(request, csrf_token)
        if not settings.translation_enabled:
            raise HTTPException(status_code=400, detail="Translation is disabled")

        def action() -> WebOperationResult:
            summary = _translation_service(settings).run(source_job_ids=(source_job_id,))
            return _operation_result(
                format_translation_batch_summary(summary),
                has_failures=bool(summary.failures),
            )

        return _start_operation(
            request,
            f"Repair English: {source_job_id}",
            action,
            return_to=f"/jobs/{source_job_id}",
            auto_return=True,
        )

    @app.post("/jobs/{source_job_id}/analyze-english")
    def start_job_english_analysis(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
    ):
        _csrf(request, csrf_token)

        def action() -> WebOperationResult:
            summary = _analysis_service(settings).run_english((source_job_id,), limit=1)
            return _operation_result(
                format_analysis_batch_summary(summary),
                has_failures=bool(summary.failures),
            )

        return _start_operation(
            request,
            f"Analyze English: {source_job_id}",
            action,
            return_to=f"/jobs/{source_job_id}",
            auto_return=True,
        )

    @app.post("/jobs/{source_job_id}/analyze-original")
    def start_job_original_analysis(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
    ):
        _csrf(request, csrf_token)

        def action() -> WebOperationResult:
            summary = _analysis_service(settings).run_original((source_job_id,), limit=1)
            return _operation_result(
                format_analysis_batch_summary(summary),
                has_failures=bool(summary.failures),
            )

        return _start_operation(
            request,
            f"Analyze Original: {source_job_id}",
            action,
            return_to=f"/jobs/{source_job_id}",
            auto_return=True,
        )

    @app.post("/jobs/{source_job_id}/review-analysis")
    def review_job_english_analysis(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
        disposition: Annotated[str, Form()],
        reason: Annotated[str, Form()],
    ):
        _csrf(request, csrf_token)
        if disposition not in {"accepted", "rejected"}:
            raise HTTPException(status_code=400, detail="Unsupported review disposition")

        def action() -> WebOperationResult:
            translation = _translation_service(settings).current_artifact(source_job_id)
            if translation is None:
                raise ValueError("No configured current English projection exists")
            result = AnalysisStore(settings.database_path).review_current(
                source_job_id,
                model=settings.effective_analysis_lm_studio_model(),
                prompt_version=ENGLISH_PROMPT_VERSION,
                schema_version=ENGLISH_ANALYSIS_SCHEMA_VERSION,
                disposition=disposition,
                reviewed_at=datetime.now(UTC),
                note=reason,
                translation_artifact_id=translation.id,
                require_translation_dependency=True,
            )
            return WebOperationResult(
                summary=(
                    f"English P1.6 semantic review: {source_job_id}\n"
                    f"Outcome: {result.outcome}\n"
                    f"Artifact: {result.artifact_id}\n"
                    f"Disposition: {result.disposition}"
                ),
                status="completed",
                links=(
                    WebOperationLink(label="Open Phase-1 report", url="/report"),
                    *_job_links((source_job_id,)),
                ),
            )

        return _start_operation(
            request,
            f"Review English analysis: {source_job_id}",
            action,
            return_to=f"/jobs/{source_job_id}",
            auto_return=True,
        )

    return app
