"""Loopback-only catalog searches and explicit review of local results."""

from __future__ import annotations

import hmac
import json
import secrets
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import Field

from jobhunter.job_workflow import JobWorkflowStore
from jobhunter.saved_catalog_search import (
    ReviewedPosting,
    SavedCatalogSearch,
    SavedCatalogSearchStore,
)
from jobhunter.web.common import (
    TEMPLATES,
    loopback_request,
    redirect_with_notice,
    require_csrf,
    template_context,
)
from jobhunter.web.queries import CATALOG_RESULT_LIMIT, CatalogFilters, WebJobRow


class SaveSearchForm(CatalogFilters):
    name: str = Field(max_length=100)
    csrf_token: str


def register_saved_search_routes(
    app: FastAPI, database_path: Path, *, private_enabled: bool
) -> None:
    store = SavedCatalogSearchStore(database_path)
    workflow = JobWorkflowStore(database_path)
    review_key = secrets.token_bytes(32)

    def require_private(request: Request) -> None:
        if not private_enabled:
            raise HTTPException(404, "Saved searches are disabled in network mode.")
        if not loopback_request(request):
            raise HTTPException(403, "Saved searches are available on loopback only.")

    def get_search(search_id: int) -> SavedCatalogSearch:
        search = store.get(search_id) if 1 <= search_id <= 2**63 - 1 else None
        if search is None:
            raise HTTPException(404, "Saved search not found.")
        return search

    def current_rows(request: Request, filters: dict[str, str]) -> tuple[WebJobRow, ...]:
        return request.app.state.web_repository.list_jobs(
            **CatalogFilters.model_validate(filters).query_arguments(),
            limit=CATALOG_RESULT_LIMIT + 1,
        )

    def review_snapshot(rows: tuple[WebJobRow, ...]) -> tuple[ReviewedPosting, ...]:
        return tuple(sorted(
            (ReviewedPosting(row.source_job_id, row.title, row.detail_version_id) for row in rows),
            key=lambda item: item.job_id,
        ))

    def review_token(search_id: int, revision: int, snapshot: tuple[ReviewedPosting, ...]) -> str:
        # Bind the button to the identities and source revisions the page actually showed.
        items = [(row.job_id, row.title, row.version_id) for row in snapshot]
        payload = json.dumps((search_id, revision, items)).encode()
        return hmac.digest(review_key, payload, "sha256").hex()

    @app.get("/saved-searches", response_class=HTMLResponse)
    def saved_searches(request: Request):
        require_private(request)
        return TEMPLATES.TemplateResponse(
            request=request,
            name="job_saved_searches.html",
            context=template_context(request, page="jobs", searches=store.list()),
        )

    @app.post("/saved-searches")
    def save_search(request: Request, form: Annotated[SaveSearchForm, Form()]):
        require_private(request)
        require_csrf(request, form.csrf_token)
        name = form.name.strip()
        if not name:
            raise HTTPException(422, "Enter a name for the saved search.")
        filters = CatalogFilters.model_validate(form.model_dump()).for_catalog()
        search_id = store.save(name, filters.model_dump(exclude_defaults=True))
        return RedirectResponse(f"/saved-searches/{search_id}", status_code=303)

    @app.get("/saved-searches/{search_id}", response_class=HTMLResponse)
    def saved_search(request: Request, search_id: int, notice: str = ""):
        require_private(request)
        search = get_search(search_id)
        rows = current_rows(request, search.filters)
        overflow = len(rows) > CATALOG_RESULT_LIMIT
        rows = rows[:CATALOG_RESULT_LIMIT]
        previous = {row.job_id: row for row in search.reviewed}
        snapshot = review_snapshot(rows)
        changed = []
        new = []
        unchanged = []
        stopped = []
        if search.reviewed_at is not None and not overflow:
            current_ids = {row.job_id for row in snapshot}
            stopped = [row for row in search.reviewed if row.job_id not in current_ids]
            for row in rows:
                old = previous.get(row.source_job_id)
                if old is None:
                    new.append(row)
                elif old.version_id != row.detail_version_id:
                    changed.append(row)
                else:
                    unchanged.append(row)
        return TEMPLATES.TemplateResponse(
            request=request,
            name="job_saved_search.html",
            context=template_context(
                request, page="jobs", search=search, rows=rows, previous=previous,
                new=new, changed=changed, stopped=stopped, unchanged=unchanged,
                catalog_url="/jobs?" + urlencode(search.filters), notice=notice,
                overflow=overflow, result_limit=CATALOG_RESULT_LIMIT,
                token=None if overflow else review_token(search.id, search.revision, snapshot),
            ),
        )

    @app.post("/saved-searches/{search_id}/review")
    def mark_reviewed(
        request: Request,
        search_id: int,
        csrf_token: Annotated[str, Form()],
        token: Annotated[str, Form(pattern=r"^[0-9a-f]{64}$")],
    ):
        require_private(request)
        require_csrf(request, csrf_token)
        search = get_search(search_id)
        rows = current_rows(request, search.filters)
        if len(rows) > CATALOG_RESULT_LIMIT:
            raise HTTPException(409, "Narrow this search before marking its results reviewed.")
        snapshot = review_snapshot(rows)
        expected = review_token(search.id, search.revision, snapshot)
        target = f"/saved-searches/{search_id}"
        if not hmac.compare_digest(token, expected) or not store.mark_reviewed(search, snapshot):
            return redirect_with_notice(target, "Results or review changed. Review again.")
        return redirect_with_notice(target, "Current results marked reviewed.")

    @app.get("/saved-searches/{search_id}/source-change", response_class=HTMLResponse)
    def saved_search_source_change(
        request: Request,
        search_id: int,
        job: Annotated[str, Query(min_length=1)],
        review: Annotated[int, Query(ge=1)],
        current: Annotated[int | None, Query(ge=1, le=2**63 - 1)] = None,
    ):
        require_private(request)
        search = get_search(search_id)
        if search.revision != review:
            return redirect_with_notice(
                f"/saved-searches/{search_id}",
                "Your review baseline changed. Open the comparison again."
            )
        pinned = next((item for item in search.reviewed if item.job_id == job), None)
        if pinned is None or pinned.version_id is None:
            raise HTTPException(404, "No reviewed source revision for this posting.")
        previous, latest = workflow.retained_posting_sources(job, pinned.version_id, current)
        return TEMPLATES.TemplateResponse(
            request=request,
            name="job_saved_search_source_change.html",
            context=template_context(
                request, page="jobs", search=search, pinned=pinned,
                current=current, previous=previous, latest=latest,
            ),
        )
