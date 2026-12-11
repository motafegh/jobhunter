"""Start the first-use walkthrough with fabricated pages in a temporary profile."""

from __future__ import annotations

import json
import socket
from datetime import date, timedelta
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from jobhunter.config import Settings
from jobhunter.search_registry import build_jobinja_keyword_url
from jobhunter.sources import JobinjaClient
from jobhunter.web.app import create_app
from jobhunter.web.common import loopback_request
from jobhunter.web.comparison import register_comparison_routes

_SEARCH = "demo python"
_EDIT = "demo python update"
_REVIEW_EDIT = "demo search update"
_COMPANY = "Fable Workshop (fabricated)"
_EN_JOB = "/companies/fable-workshop/jobs/demo-en"
_FA_JOB = "/companies/fable-workshop/jobs/demo-fa"
_EXTRA_POSTINGS = {
    "demo-support": ("Support Associate", "Remote work is unavailable. Cover the service desk."),
    "demo-lab": ("Lab Coordinator", "Track equipment in the workshop."),
    "demo-analyst": ("تحلیلگر داده", "این شغل به‌صورت حضوری است. با پایتون گزارش تهیه کنید."),
    "demo-archive": ("دستیار بایگانی", None),
}
_JOB_PATHS = ("/jobs/demo-en", "/jobs/demo-fa", *(f"/jobs/{job}" for job in _EXTRA_POSTINGS))


def _posting(
    title: str, description: str | None, deadline: date | None = None,
    *, education: str | None = None,
) -> str:
    fields = {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": title,
        "description": description,
        "hiringOrganization": {"@type": "Organization", "name": _COMPANY},
    }
    if education is not None:
        fields["educationRequirements"] = education
    if deadline is not None:
        fields["validThrough"] = deadline.isoformat()
    return (
        '<!doctype html><meta charset="utf-8"><script type="application/ld+json">'
        f'{json.dumps(fields, ensure_ascii=False)}</script><h1>{escape(title)}</h1>'
    )


def _sample_transport(today: date) -> httpx.MockTransport:
    sunday = today + timedelta(days=6 - today.weekday())
    fa_duties = "<h2>شرح مسئولیت‌ها</h2><p>با پایتون گزارش‌های هفتگی تهیه کنید.</p>"
    fa_requirements = (
        "<h2>مهارت‌های مورد نیاز</h2><ul><li>تجربه یا آشنایی با pytest</li></ul>"
        "<h2>مزیت محسوب می‌شود</h2><ul><li>آشنایی با Docker</li></ul>"
        "<h2>مهارت‌های تخصصی</h2><ul><li>آشنایی با Git</li></ul>"
    )
    original = _posting(
        "کارشناس خودکارسازی پایتون",
        fa_duties + fa_requirements + "<h2>شرایط همکاری</h2><p>محل کار: کار به‌صورت حضوری است.</p>",
        sunday,
    )
    edited = _posting(
        "کارشناس خودکارسازی پایتون",
        fa_duties + fa_requirements
        + "<h2>شرایط همکاری</h2><p>محل کار: اکنون کار به‌صورت ترکیبی است.</p>",
        sunday + timedelta(days=7),
    )
    english = _posting(
        "Python Reporting Associate",
        "<h2>Responsibilities</h2><p>Maintain a small Python reporting pipeline.</p>"
        "<h2>Must Have</h2><ul><li>Experience with SQL.</li></ul>"
        "<h2>Nice to Have</h2><ul><li>Familiarity with Docker.</li></ul>"
        "<h2>Technical skills</h2><ul><li>Familiarity with Git.</li></ul>"
        "<h2>Education</h2><p>A degree is not required.</p>"
        "<h2>Working conditions</h2><p>Work location: The team works remotely.</p>",
        education="Bachelor's degree",
    )
    extras = {
        f"/companies/fable-workshop/jobs/{job}": _posting(title, description)
        for job, (title, description) in _EXTRA_POSTINGS.items()
    }
    review_edits = {
        "/companies/fable-workshop/jobs/demo-analyst": _posting(
            "تحلیلگر داده", "این شغل به‌صورت حضوری است. با ابزار صفحه‌گسترده گزارش تهیه کنید."
        ),
        "/companies/fable-workshop/jobs/demo-archive": _posting(
            "دستیار بایگانی", "برای فهرست‌کردن پرونده‌ها از پایتون استفاده کنید."
        ),
    }
    html_headers = {"Content-Type": "text/html; charset=utf-8"}
    source_edited = False

    def serve(request: httpx.Request) -> httpx.Response:
        nonlocal source_edited
        url = str(request.url)
        if url == build_jobinja_keyword_url(_SEARCH):
            paths = (_EN_JOB, _FA_JOB, *extras)
        elif url == build_jobinja_keyword_url(_EDIT):
            source_edited = True
            paths = (_FA_JOB,)
        elif url == build_jobinja_keyword_url(_REVIEW_EDIT):
            source_edited = True
            extras.update(review_edits)
            paths = (_FA_JOB, *review_edits)
        else:
            body = {
                **{f"https://jobinja.ir{path}": html for path, html in extras.items()},
                f"https://jobinja.ir{_EN_JOB}": english,
                f"https://jobinja.ir{_FA_JOB}": edited if source_edited else original,
            }.get(url)
            if body is None:
                return httpx.Response(404, text="Unknown fabricated page.")
            return httpx.Response(200, text=body, headers=html_headers)
        links = "".join(f'<a href="{path}">{path.rsplit("/", 1)[-1]}</a>' for path in paths)
        return httpx.Response(
            200, text=f"<!doctype html><html><body>{links}</body></html>", headers=html_headers
        )

    return httpx.MockTransport(serve)


def create_demo_app(profile: Path) -> FastAPI:
    """Use only the supplied empty directory, with no inherited configuration."""
    if not profile.is_dir() or any(profile.iterdir()):
        raise ValueError("The first-use demo needs an empty directory.")
    today = date.today()
    settings = Settings(data_dir=profile.resolve(), jobinja_request_delay_seconds=0)
    client = JobinjaClient(
        user_agent="JobHunter fabricated first-use demo",
        timeout_seconds=1,
        max_retries=0,
        transport=_sample_transport(today),
    )
    app = create_app(settings, quick_add_client=client)
    register_comparison_routes(app, settings)
    app.state.first_use_demo = (_SEARCH, _EDIT)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    read_paths = {
        "/", "/jobs", "/compare", "/compare/saved", "/weekly-planning",
        "/shortlist/set-aside", "/employer-deadlines", "/operations", "/saved-searches",
        *_JOB_PATHS, *(f"{job}/employer-deadline" for job in _JOB_PATHS),
        *(f"{job}/requirements" for job in _JOB_PATHS),
    }
    write_paths = {
        "/actions/quick-add", "/compare/note", "/saved-searches",
        *(f"{job}/{action}" for job in _JOB_PATHS for action in (
            "shortlist", "review-tasks", "employer-deadline", "shortlist-planning",
        )),
    }

    @app.middleware("http")
    async def allow_demo_routes(request: Request, call_next):
        path = request.url.path
        if not loopback_request(request):
            return PlainTextResponse("The demo runs on loopback only.", status_code=403)
        if request.method == "GET" and (
            path in read_paths or path.startswith((
                "/static/", "/operations/", "/api/operations/", "/saved-searches/",
            ))
        ):
            return await call_next(request)
        saved_search_review = path.startswith("/saved-searches/") and path.endswith("/review")
        if request.method == "POST" and (path in write_paths or saved_search_review):
            if path == "/actions/quick-add":
                await request.body()
                async with request.form() as form:
                    if (
                        form.get("value") not in (_SEARCH, _EDIT, _REVIEW_EDIT)
                        or form.get("pages") != "1"
                        or form.get("detail_limit") not in ("2", "6")
                    ):
                        return PlainTextResponse(
                            f'Use "{_SEARCH}", "{_EDIT}", or "{_REVIEW_EDIT}" with 1 page. '
                            "Use 6 details for the saved-search walkthrough.",
                            status_code=422,
                        )
                # The normal Quick Add handles validation, acquisition, and persistence.
            return await call_next(request)
        return PlainTextResponse("This action is outside the offline demo.", status_code=404)

    return app


def main() -> None:
    with TemporaryDirectory(prefix="jobhunter-first-use-") as directory, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        print(f"JobHunter offline demo: http://127.0.0.1:{port}/", flush=True)
        print("Press Ctrl+C to stop and discard the demo profile.", flush=True)
        server = uvicorn.Server(uvicorn.Config(
            create_demo_app(Path(directory)), host="127.0.0.1", port=port, access_log=False,
        ))
        server.run(sockets=[sock])


if __name__ == "__main__":
    main()
