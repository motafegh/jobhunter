"""Browser comparison and private notes over retained SQLite evidence."""

import secrets
from typing import Annotated
from urllib.parse import urlencode

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from jobhunter.config import Settings
from jobhunter.job_comparison import JobComparison, build_job_comparison, claim_anchor
from jobhunter.job_workflow import (
    JobWorkflowStore,
    ReviewTaskConflict,
    comparison_note_token,
    comparison_selection_key,
)
from jobhunter.web.common import TEMPLATES, loopback_request, require_csrf, template_context
from jobhunter.web.intelligence_navigation import request_origin


def _comparison_url(job_ids: tuple[str, ...], **context: str | int) -> str:
    fields = [("from_shortlist", "1"), *(("job", job_id) for job_id in job_ids)]
    return "/compare?" + urlencode([*fields, *context.items()])


def register_comparison_routes(
    app: FastAPI, settings: Settings, *, private_notes_enabled: bool = True
) -> None:
    workflow = JobWorkflowStore(settings.database_path)
    note_key = secrets.token_bytes(32)

    def require_private_notes(request: Request) -> None:
        if not private_notes_enabled:
            raise HTTPException(404, "Private comparison notes are disabled in network mode.")
        if not loopback_request(request):
            raise HTTPException(403, "Private comparison notes are available on loopback only.")

    @app.get("/compare/saved", response_class=HTMLResponse)
    def saved_comparisons(request: Request):
        require_private_notes(request)
        return TEMPLATES.TemplateResponse(
            request=request,
            name="job_saved_comparisons.html",
            context=template_context(
                request,
                page="shortlist",
                entries=[
                    (entry, _comparison_url(tuple(job_id for job_id, _ in entry.jobs)))
                    for entry in workflow.list_comparison_notes()
                ],
            ),
        )

    @app.post("/compare/note")
    def save_note(
        request: Request,
        csrf_token: Annotated[str, Form()],
        job: Annotated[list[str], Form(min_length=2, max_length=3)],
        note: Annotated[str, Form(max_length=2000)],
        token: Annotated[str, Form(pattern=r"^[0-9a-f]{64}$")],
        new_revision: Annotated[bool, Form()] = False,
    ):
        require_private_notes(request)
        require_csrf(request, csrf_token)
        job_ids = tuple(job)
        try:
            workflow.save_comparison_note(
                job_ids, note, token=token, key=note_key, new_revision=new_revision
            )
        except ReviewTaskConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return RedirectResponse(
            f"{_comparison_url(job_ids)}#private-comparison-note", status_code=303
        )

    @app.get("/compare", response_class=HTMLResponse, name="job_comparison")
    def compare_jobs(
        request: Request,
        note_revision: Annotated[int | None, Query(ge=1)] = None,
        write_note_revision: bool = False,
    ):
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
        note_allowed = from_shortlist and private_notes_enabled and loopback_request(request)
        if (note_revision is not None or write_note_revision) and not note_allowed:
            require_private_notes(request)
            raise HTTPException(422, "Open the saved comparison first.")
        saved_note = None

        def note_navigation():
            return {
                "note_url": _comparison_url(job_ids),
                "note_revision_links": [
                    (revision, _comparison_url(job_ids, note_revision=revision))
                    for revision in saved_note.revisions if revision != saved_note.revision
                ] if saved_note else [],
            }

        try:
            if from_shortlist:
                if origin_job or has_origin or query:
                    raise ValueError("Choose saved jobs without Market context or a filter.")
                comparison_selection_key(job_ids)
                if note_allowed:
                    saved_note = workflow.get_comparison_note(job_ids, note_revision)
                    if saved_note is None and (note_revision is not None or write_note_revision):
                        raise LookupError("Saved comparison note not found.")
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
                    note_allowed=note_allowed and saved_note is not None, saved_note=saved_note,
                    note_token=None, writing_revision=False, can_write_revision=False,
                    **note_navigation(),
                ),
            )
        note_token = None
        sources = {
            job.option.source_job_id: (
                job.source_detail.version_id, job.source_detail.content_sha256,
                job.source_detail.semantic_sha256,
            )
            for job in comparison.jobs
            if job.source_detail is not None
            and job.source_detail.version_id is not None
            and job.source_detail.parse_status == "parsed"
        } if note_allowed else {}
        all_sources_available = len(sources) == len(job_ids)
        can_write_revision = bool(
            note_allowed and saved_note and saved_note.latest and all_sources_available
        )
        writing_revision = write_note_revision and can_write_revision
        can_save = saved_note is None or (saved_note.latest and saved_note.current)
        if note_allowed and all_sources_available and (writing_revision or can_save):
            note_token = comparison_note_token(
                note_key, sources, saved_note.revision if saved_note else 0,
                new_revision=writing_revision,
            )
        return TEMPLATES.TemplateResponse(
            request=request,
            name="job_comparison.html",
            context=template_context(
                request, page="compare", comparison=comparison, claim_anchor=claim_anchor,
                selected_ids=[job.option.source_job_id for job in comparison.jobs],
                origin=origin, origin_job=origin_job, from_shortlist=from_shortlist,
                note_allowed=note_allowed, saved_note=saved_note, note_token=note_token,
                writing_revision=writing_revision, can_write_revision=can_write_revision,
                proposed_sources=[(job_id, source[0]) for job_id, source in sources.items()],
                **note_navigation(),
            ),
        )
