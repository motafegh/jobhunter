"""Opt-in loopback-only requirement evidence review."""
from __future__ import annotations

import sqlite3
from typing import Annotated, Literal
from urllib.parse import quote, urlencode

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from jobhunter.config import Settings
from jobhunter.personal_evidence import PersonalEvidenceStore
from jobhunter.requirement_review import (
    RequirementEvidenceStore,
    RequirementReviewConflict,
    select_passage,
)
from jobhunter.web.common import TEMPLATES, loopback_request, require_csrf, template_context


def register_requirement_review_routes(app: FastAPI, settings: Settings, *, enabled: bool) -> None:
    store = RequirementEvidenceStore(settings.database_path)
    ledger = PersonalEvidenceStore(settings.database_path)

    def private(request: Request) -> None:
        if not enabled:
            raise HTTPException(404, "Requirement evidence review is disabled in network mode.")
        if not loopback_request(request):
            raise HTTPException(403, "Requirement evidence review is available on loopback only.")

    def url(job: str, version: int = 0, anchor: str = "") -> str:
        path = f"/jobs/{quote(job, safe='')}/requirement-evidence"
        return path + ("?" + urlencode({"source_version": version, "anchor": anchor})
                       if version and anchor else "")

    @app.get("/jobs/{source_job_id}/requirement-evidence", response_class=HTMLResponse)
    def requirement_evidence(
        request: Request,
        source_job_id: str,
        source_version: Annotated[int, Query(ge=0, le=2**63-1)] = 0,
        anchor: Annotated[str, Query(max_length=64)] = "",
    ):
        private(request)
        try:
            links = store.links(source_job_id)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except sqlite3.Error as exc:
            raise HTTPException(409, "Private review history unavailable.") from exc
        item = None
        error = ""
        if source_version or anchor:
            try:
                item = select_passage(settings.database_path, source_job_id, source_version, anchor)
            except ValueError as exc:
                error = str(exc)
        selected = [link for link in links if link["source_version_id"] == source_version
                    and link["anchor_id"] == anchor]
        active = next((link for link in selected if link["unlinked_at"] is None), None)
        options = ()
        if item and not active:
            try:
                options = tuple(r for r in ledger.list_current() if r.status != "withdrawn")
            except sqlite3.Error:
                error = "Personal evidence unavailable."
        return TEMPLATES.TemplateResponse(
            request=request, name="job_requirement_evidence.html",
            context=template_context(
                request, page="jobs", job=source_job_id, item=item, error=error,
                links=links, active=active, options=options,
                last_id=selected[0]["id"] if selected else 0,
            ),
        )

    @app.post("/jobs/{source_job_id}/requirement-evidence")
    def change_requirement_evidence(
        request: Request,
        source_job_id: str,
        csrf_token: Annotated[str, Form()],
        action: Annotated[Literal["link", "unlink"], Form()],
        source_version: Annotated[int, Form(ge=0, le=2**63-1)] = 0,
        anchor: Annotated[str, Form(max_length=64)] = "",
        last_id: Annotated[int, Form(ge=0, le=2**63-1)] = 0,
        selected: Annotated[str, Form(max_length=36)] = "",
        link_id: Annotated[int, Form(ge=0, le=2**63-1)] = 0,
    ):
        private(request)
        require_csrf(request, csrf_token)
        try:
            if action == "link":
                store.link(source_job_id, source_version, anchor, selected, last_id)
            else:
                store.unlink(source_job_id, link_id)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except RequirementReviewConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except sqlite3.Error as exc:
            raise HTTPException(409, "Private requirement review could not be saved.") from exc
        return RedirectResponse(url(source_job_id, source_version, anchor), status_code=303)
