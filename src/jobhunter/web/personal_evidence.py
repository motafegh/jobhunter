"""Loopback-only manual personal evidence routes; no operation manager or export hook."""

from __future__ import annotations

import ipaddress
from typing import Annotated, Literal

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from jobhunter.config import Settings
from jobhunter.personal_evidence import (
    EVIDENCE_TYPES,
    EvidenceDescription,
    PersonalEvidenceConflict,
    PersonalEvidenceHistoryError,
    PersonalEvidenceStore,
)
from jobhunter.web.common import TEMPLATES, require_csrf, template_context


def _loopback(value: str | None) -> bool:
    try:
        return value is not None and ipaddress.ip_address(value).is_loopback
    except ValueError:
        return False


def register_personal_evidence_routes(app: FastAPI, settings: Settings, *, enabled: bool) -> None:
    app.state.personal_evidence_enabled = enabled
    store = PersonalEvidenceStore(settings.database_path)

    def private(request: Request) -> None:
        if not enabled:
            raise HTTPException(404, "Personal evidence is disabled in network mode.")
        host = request.url.hostname
        if (
            not request.client
            or not _loopback(request.client.host)
            or not (host == "localhost" or _loopback(host))
        ):
            raise HTTPException(403, "Personal evidence is available on loopback only.")

    def render(request: Request, *, error: str = "", status_code: int = 200):
        return TEMPLATES.TemplateResponse(
            request=request,
            name="personal_evidence.html",
            status_code=status_code,
            context=template_context(
                request,
                page="personal_evidence",
                records=store.list_current(),
                evidence_types=EVIDENCE_TYPES,
                error=error,
            ),
        )

    @app.get("/personal-evidence", response_class=HTMLResponse)
    def personal_evidence(request: Request):
        private(request)
        return render(request)

    @app.post("/personal-evidence/history", response_class=HTMLResponse)
    def history(
        request: Request,
        csrf_token: Annotated[str, Form()],
        claim_id: Annotated[str, Form()],
    ):
        # POST is a read operation here, to keep even the record ID out of the URL.
        private(request)
        require_csrf(request, csrf_token)
        error = ""
        status_code = 200
        records = ()
        try:
            records = store.history(claim_id)
        except LookupError:
            error, status_code = "Personal evidence record not found.", 404
        except PersonalEvidenceHistoryError:
            error, status_code = (
                "History unavailable: revision lineage could not be validated.",
                409,
            )
        return TEMPLATES.TemplateResponse(
            request=request,
            name="personal_evidence_history.html",
            status_code=status_code,
            context=template_context(
                request,
                page="personal_evidence",
                history=records,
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
