"""Loopback-only manual personal evidence routes; no operation manager or export hook."""

from __future__ import annotations

import sqlite3
from typing import Annotated, Literal

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from jobhunter.config import Settings
from jobhunter.personal_evidence import (
    EVIDENCE_TYPES,
    EvidenceDescription,
    PersonalEvidenceConflict,
    PersonalEvidenceHistoryError,
    PersonalEvidenceRevision,
    PersonalEvidenceStore,
)
from jobhunter.search_registry import normalize_search_term
from jobhunter.web.common import TEMPLATES, loopback_request, require_csrf, template_context

_REVIEW_STATES = {
    "active": "Active records",
    "self_reported": "Self-reported",
    "user_reviewed": "User-reviewed",
    "withdrawn": "Withdrawn",
}
_QUERY_LIMIT = 160


def _matches_text(record: PersonalEvidenceRevision, normalized_query: str) -> bool:
    description = record.description
    return any(
        normalized_query in normalize_search_term(field)
        for field in (
            description.claim,
            description.evidence,
            description.reference,
            description.limitations,
            description.assistance,
        )
    )


def daily_evidence_review(
    request: Request, store: PersonalEvidenceStore
) -> tuple[tuple[str, str, int], ...] | None:
    if not getattr(request.app.state, "personal_evidence_enabled", False) or not loopback_request(
        request
    ):
        return None
    try:
        counts = store.current_state_counts()
    except (OSError, sqlite3.Error):
        return ()
    return tuple(
        (state, label, counts.get(state, 0))
        for state, label in _REVIEW_STATES.items()
        if state != "active"
    )


def register_personal_evidence_routes(app: FastAPI, settings: Settings, *, enabled: bool) -> None:
    app.state.personal_evidence_enabled = enabled
    store = PersonalEvidenceStore(settings.database_path)

    def private(request: Request) -> None:
        if not enabled:
            raise HTTPException(404, "Personal evidence is disabled in network mode.")
        if not loopback_request(request):
            raise HTTPException(403, "Personal evidence is available on loopback only.")

    def render(
        request: Request,
        *,
        query: str = "",
        state: str = "active",
        error: str = "",
        status_code: int = 200,
    ):
        current = store.list_current()
        normalized_query = normalize_search_term(query)
        records = tuple(
            record
            for record in current
            if (record.status != "withdrawn" if state == "active" else record.status == state)
            and (not normalized_query or _matches_text(record, normalized_query))
        )
        return TEMPLATES.TemplateResponse(
            request=request,
            name="personal_evidence.html",
            status_code=status_code,
            context=template_context(
                request,
                page="personal_evidence",
                records=records,
                has_records=bool(current),
                query=query,
                query_limit=_QUERY_LIMIT,
                state=state,
                review_states=_REVIEW_STATES,
                evidence_types=EVIDENCE_TYPES,
                error=error,
            ),
        )

    @app.get("/personal-evidence", response_class=HTMLResponse)
    def personal_evidence(request: Request, state: str = "active"):
        private(request)
        if state not in _REVIEW_STATES:
            return render(request, error="Choose a supported review state.", status_code=422)
        return render(request, state=state)

    @app.post("/personal-evidence/search", response_class=HTMLResponse)
    def search(
        request: Request,
        csrf_token: Annotated[str, Form()],
        query: Annotated[str, Form()] = "",
        state: Annotated[str, Form()] = "active",
    ):
        # The query may contain private text. Keep it in the form body.
        private(request)
        require_csrf(request, csrf_token)
        if state not in _REVIEW_STATES:
            return render(request, error="Choose a supported review state.", status_code=422)
        if len(query) > _QUERY_LIMIT or "\x00" in query:
            return render(
                request,
                state=state,
                error=f"Enter a search term of up to {_QUERY_LIMIT} characters.",
                status_code=422,
            )
        return render(request, query=query.strip(), state=state)

    @app.post("/personal-evidence/history", response_class=HTMLResponse)
    def history(
        request: Request,
        csrf_token: Annotated[str, Form()],
        claim_id: Annotated[str, Form()],
        compare_revisions: Annotated[bool, Form()] = False,
        first_revision: Annotated[str, Form()] = "",
        second_revision: Annotated[str, Form()] = "",
        linked_revision: Annotated[int | None, Form(ge=1)] = None,
        from_task_evidence_review: Annotated[bool, Form()] = False,
    ):
        # POST is a read operation here, to keep even the record ID out of the URL.
        private(request)
        require_csrf(request, csrf_token)
        error = ""
        status_code = 200
        records = ()
        comparison = ()
        try:
            records = store.history(claim_id)
        except LookupError:
            error, status_code = "Personal evidence record not found.", 404
        except PersonalEvidenceHistoryError:
            error, status_code = (
                "History unavailable: revision lineage could not be validated.",
                409,
            )
        if records and linked_revision is not None and not any(
            record.revision == linked_revision for record, _ in records
        ):
            records = ()
            error, status_code = "The linked revision is unavailable.", 404
        if records and compare_revisions:
            by_number = {str(record.revision): record for record, _ in records}
            first = by_number.get(first_revision)
            second = by_number.get(second_revision)
            if first is None or second is None or first.revision == second.revision:
                error, status_code = "Choose two different revisions of this record.", 422
            else:
                comparison = tuple(sorted((first, second), key=lambda record: record.revision))
        return TEMPLATES.TemplateResponse(
            request=request,
            name="personal_evidence_history.html",
            status_code=status_code,
            context=template_context(
                request,
                page="personal_evidence",
                history=records,
                linked_revision=linked_revision,
                from_task_evidence_review=from_task_evidence_review,
                comparison=comparison,
                first_revision=first_revision,
                second_revision=second_revision,
                review_states=_REVIEW_STATES,
                error=error,
            ),
        )

    @app.post("/personal-evidence/create")
    def create(
        request: Request,
        csrf_token: Annotated[str, Form()],
        claim: Annotated[str, Form()],
        evidence: Annotated[str, Form()],
        evidence_type: Annotated[str, Form()],
        limitations: Annotated[str, Form()],
        assistance: Annotated[str, Form()],
        reference: Annotated[str, Form()] = "",
        evidence_date: Annotated[str, Form()] = "",
    ):
        private(request)
        require_csrf(request, csrf_token)
        try:
            store.create(
                EvidenceDescription(
                    claim,
                    evidence,
                    evidence_type,
                    reference,
                    evidence_date,
                    limitations,
                    assistance,
                )
            )
        except ValueError as exc:
            return render(request, error=str(exc), status_code=422)
        return RedirectResponse("/personal-evidence", status_code=303)

    @app.post("/personal-evidence/change")
    def change(
        request: Request,
        csrf_token: Annotated[str, Form()],
        claim_id: Annotated[str, Form()],
        revision: Annotated[int, Form(ge=1)],
        action: Annotated[Literal["correct", "review", "withdraw"], Form()],
        confirmed: Annotated[bool, Form()] = False,
        claim: Annotated[str, Form()] = "",
        evidence: Annotated[str, Form()] = "",
        evidence_type: Annotated[str, Form()] = "",
        limitations: Annotated[str, Form()] = "",
        assistance: Annotated[str, Form()] = "",
        reference: Annotated[str, Form()] = "",
        evidence_date: Annotated[str, Form()] = "",
    ):
        private(request)
        require_csrf(request, csrf_token)
        description = (
            EvidenceDescription(
                claim,
                evidence,
                evidence_type,
                reference,
                evidence_date,
                limitations,
                assistance,
            )
            if action == "correct"
            else None
        )
        try:
            store.change(
                claim_id,
                revision,
                action=action,
                description=description,
                confirmed=confirmed,
            )
        except LookupError as exc:
            return render(request, error=str(exc), status_code=404)
        except PersonalEvidenceConflict as exc:
            return render(request, error=str(exc), status_code=409)
        except ValueError as exc:
            return render(request, error=str(exc), status_code=422)
        return RedirectResponse("/personal-evidence", status_code=303)
