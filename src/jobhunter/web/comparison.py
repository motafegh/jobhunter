"""Read-only browser comparison over the same current SQLite evidence owners."""

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse

from jobhunter.config import Settings
from jobhunter.job_comparison import JobComparison, build_job_comparison, claim_anchor
from jobhunter.job_workflow import JobWorkflowStore
from jobhunter.web.common import TEMPLATES, template_context
from jobhunter.web.intelligence_navigation import request_origin


def register_comparison_routes(app: FastAPI, settings: Settings) -> None:
    @app.get("/compare", response_class=HTMLResponse, name="job_comparison")
    def compare_jobs(request: Request):
        job_ids = tuple(request.query_params.getlist("job"))
        query = request.query_params.get("q", "")
        from_shortlist = request.query_params.get("from_shortlist") == "1"
        origin_job = request.query_params.get("origin_job", "")
        has_origin = any(key in request.query_params for key in ("from_snapshot", "from_report"))
        if has_origin and not origin_job and not from_shortlist:
            raise HTTPException(400, "Market context requires the originating job")
        origin = (
            request_origin(settings, origin_job, request)
            if origin_job and not from_shortlist else None
        )
        try:
            if from_shortlist:
                if origin_job or has_origin or query:
                    raise ValueError("Choose saved jobs without Market context or a filter.")
                if not 2 <= len(job_ids) <= 3 or len(set(job_ids)) != len(job_ids):
                    raise ValueError("Select two or three distinct saved jobs.")
                workflow = JobWorkflowStore(settings.database_path)
                if any(workflow.get_state(job).triage_state != "review_later" for job in job_ids):
                    raise ValueError("A selected job is no longer in the local shortlist.")
            comparison = build_job_comparison(settings, job_ids, query, offline=from_shortlist)
        except (LookupError, ValueError) as exc:
            status = 404 if isinstance(exc, LookupError) else 422
            if not from_shortlist:
                raise HTTPException(status, str(exc)) from exc
            return TEMPLATES.TemplateResponse(
                request=request,
                name="job_comparison.html",
                status_code=status,
                context=template_context(
                    request, page="compare", comparison=JobComparison((), (), {}, ""),
                    claim_anchor=claim_anchor, selected_ids=[], origin=None,
                    origin_job="", from_shortlist=True, selection_error=str(exc),
                ),
            )
        return TEMPLATES.TemplateResponse(
            request=request,
            name="job_comparison.html",
            context=template_context(
                request, page="compare", comparison=comparison, claim_anchor=claim_anchor,
                selected_ids=[job.option.source_job_id for job in comparison.jobs],
                origin=origin, origin_job=origin_job, from_shortlist=from_shortlist,
            ),
        )
