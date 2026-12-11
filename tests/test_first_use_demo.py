from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from jobhunter.first_use_demo import create_demo_app


def _field(html: str, name: str) -> str:
    field = re.search(fr'name="{re.escape(name)}" value="([^"]*)"', html)
    assert field is not None, name
    return field[1]


def _quick_add(client, csrf, term, detail_limit=2):
    response = client.post(
        "/actions/quick-add",
        data={"csrf_token": csrf, "value": term, "pages": 1, "detail_limit": detail_limit},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    path = urlsplit(response.headers["location"]).path
    until = monotonic() + 5
    while monotonic() < until:
        status = client.get("/api" + path).json()
        if status["status"] in {"completed", "completed_with_failures", "failed"}:
            assert status["status"] == "completed", status
            return
        sleep(0.01)
    raise AssertionError("Quick Add did not complete")


def test_fabricated_first_use_walkthrough(tmp_path: Path, monkeypatch):
    profile = tmp_path / "demo"
    profile.mkdir()
    own_profile = tmp_path / "personal.sqlite3"
    own_profile.write_text("untouched", encoding="utf-8")
    monkeypatch.setenv("JOBHUNTER_DATABASE_PATH", str(own_profile))
    app = create_demo_app(profile)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        jobs = client.get("/jobs").text
        assert "No jobs match" in jobs and "Offline demo · fabricated postings" in jobs
        csrf = _field(jobs, "csrf_token")

        def submit(path, **fields):
            return client.post(path, data={"csrf_token": csrf, **fields}, follow_redirects=False)

        assert submit("/actions/quick-add", value="real job", pages=1, detail_limit=2
                      ).status_code == 422
        assert submit("/actions/sync").status_code == 404
        _quick_add(client, csrf, "demo python", detail_limit=6)
        jobs = client.get("/jobs").text
        assert "Python Reporting Associate" in jobs and "کارشناس خودکارسازی پایتون" in jobs
        assert "6 matching jobs" in jobs
        assert "دستیار بایگانی" in jobs and "No stored original description" in jobs
        english = client.get("/jobs", params={"source_q": "remote"}).text
        assert "2 matching jobs" in english and "<mark>remote</mark>ly" in english
        assert "<mark>Remote</mark> work is unavailable." in english
        assert "Lab Coordinator" not in english and "دستیار بایگانی" not in english
        assert "No stored original descriptions match" in client.get(
            "/jobs", params={"source_q": "Fable Workshop"},
        ).text
        persian = client.get("/jobs", params={"source_q": "به صورت حضوري", "q": "تحلیلگر"}).text
        # The Arabic Yeh variant in the query highlights the original spelling, including ZWNJ.
        assert "1 matching jobs" in persian and "<mark>به‌صورت حضوری</mark>" in persian
        assert "تحلیلگر داده" in persian and "کارشناس خودکارسازی پایتون" not in persian
        assert "No stored original descriptions match" in client.get(
            "/jobs", params={"source_q": ".*"},
        ).text
        assert "6 matching jobs" in client.get("/jobs", params={"source_q": "  ‌ "}).text
        assert client.get("/jobs", params={"source_q": "x" * 161}).status_code == 422

        ordinary_compare = client.get("/compare").text
        assert 'href="/jobs?triage=review_later">Compare saved postings offline' in ordinary_compare
        for job in ("demo-en", "demo-fa"):
            assert submit(f"/jobs/{job}/shortlist", shortlist_action="save").status_code == 303
        # Follow the detail-page opt-in link; existing default analysis does
        # not render any candidate requirement groups.
        previews = {}
        for job in ("demo-en", "demo-fa"):
            detail = client.get(f"/jobs/{job}").text
            assert 'id="qualification_required"' not in detail
            link = re.search(
                r'href="([^"]+/requirements\?source_version=\d+)">Review job requirements',
                detail,
            )
            assert link is not None
            previews[job] = link[1]
            response = client.get(link[1])
            assert response.status_code == 200
            assert "Retained HTML verified" in response.text
            assert "Duties · 1" in response.text
            assert "Required qualifications · 1" in response.text
            assert "Preferred qualifications · 1" in response.text
            unclear = 2 if job == "demo-en" else 1
            assert f"Unclear / other qualifications · {unclear}" in response.text
            assert "not accepted analysis" in response.text
        en = client.get(previews["demo-en"]).text
        assert "Education needs a source check." in en
        assert "Bachelor&#39;s degree" in en and "A degree is not required." in en
        assert "Experience with SQL." in en and "Familiarity with Git." in en
        fa_preview = client.get(previews["demo-fa"]).text
        assert "تجربه یا آشنایی با pytest" in fa_preview
        assert "آشنایی با Docker" in fa_preview and "آشنایی با Git" in fa_preview
        assert "Alternative wording retained" in fa_preview
        shortlist = client.get("/jobs?triage=review_later").text
        assert 'form="shortlist-compare" name="job" value="demo-fa"' in shortlist
        compare = client.get("/compare?from_shortlist=1&job=demo-en&job=demo-fa").text
        assert "Maintain a small Python" in compare and "گزارش‌های هفتگی" in compare
        assert submit(
            "/compare/note", job=["demo-en", "demo-fa"], note="Compare work locations.",
            token=_field(compare, "token"),
        ).status_code == 303
        assert "Compare work locations." in client.get(
            "/compare?from_shortlist=1&job=demo-en&job=demo-fa"
        ).text

        fa = "/jobs/demo-fa"
        task = "Draft a reporting checklist"
        assert submit(f"{fa}/review-tasks", task_text=task, due_date=date.today().isoformat()
                      ).status_code == 303
        deadline = client.get(f"{fa}/employer-deadline").text
        match = re.search(r"Captured valid-through field · <bdi>(\d{4}-\d{2}-\d{2})", deadline)
        assert match is not None
        saved_date = match[1]
        assert submit(
            f"{fa}/employer-deadline", action="save", deadline_date=saved_date,
            revision=_field(deadline, "revision"), token=_field(deadline, "token"),
        ).status_code == 303
        week = client.get("/weekly-planning").text
        assert task in week and saved_date in week and f'href="{fa}/employer-deadline"' in week

        assert submit(f"{fa}/shortlist-planning", planning_action="set_aside").status_code == 303
        _quick_add(client, csrf, "demo python update")
        stale = client.get(previews["demo-fa"]).text
        assert "stale source revision" in stale
        assert "تجربه یا آشنایی با pytest" not in stale
        search = client.get("/jobs", params={"source_q": "تركيبي"}).text
        assert "1 matching jobs" in search and "<mark>ترکیبی</mark>" in search
        assert f'href="{fa}#original-job-description"' in search
        assert 'id="original-job-description"' in client.get(fa).text
        old_search = client.get("/jobs", params={"source_q": "حضوری", "q": "demo-fa"}).text
        assert "No stored original descriptions match" in old_search

        aside = client.get("/shortlist/set-aside").text
        assert f'Saved employer deadline <time datetime="{saved_date}"' in aside
        assert "Changed source" in aside and "Recheck deadline source" in aside
        assert "ترکیبی" in client.get(f"{fa}/employer-deadline").text
        week = client.get("/weekly-planning").text
        assert task not in week and f'href="{fa}/employer-deadline"' not in week
        assert submit(f"{fa}/shortlist-planning", planning_action="bring_back").status_code == 303
        week = client.get("/weekly-planning").text
        assert task in week and saved_date in week and "Changed source · Recheck" in week
    assert own_profile.read_text(encoding="utf-8") == "untouched"


def test_saved_search_reviews_two_local_catalog_snapshots(tmp_path: Path, monkeypatch):
    from jobhunter.web import saved_searches
    from jobhunter.web.app import create_app

    app = create_demo_app(tmp_path)
    local = ("127.0.0.1", 50000)
    base_url = "http://127.0.0.1"
    with TestClient(app, base_url=base_url, client=local) as client:
        csrf = _field(client.get("/jobs").text, "csrf_token")
        assert "No saved searches yet" in client.get("/saved-searches").text
        _quick_add(client, csrf, "demo python", detail_limit=6)
        catalog = client.get(
            "/jobs", params={"source_q": "پایتون", "translation": "missing"},
        ).text
        assert 'action="/saved-searches"' in catalog
        assert _field(catalog, "source_q") == "پایتون"
        new_search = client.post(
            "/saved-searches", follow_redirects=False,
            data={
                "csrf_token": csrf, "name": "گزارش با پایتون",
                "source_q": "پایتون", "translation": "missing",
            },
        )
        assert new_search.status_code == 303
        url = new_search.headers["location"]

        def review(html, form_csrf=csrf):
            return client.post(
                url + "/review", data={"csrf_token": form_csrf, "token": _field(html, "token")},
            )

        first = client.get(url).text
        assert "First review" in first and "2 current matches" in first
        assert "پایتون" in first and "تحلیلگر داده" in first
        assert "translation=missing" in first
        assert "Review pending" in client.get("/saved-searches").text
        assert review(first, "bad-token").status_code == 403
        before_edit = review(first).text
        assert "Current results marked reviewed." in before_edit
        assert "Still matching with the same source · 2" in before_edit

        _quick_add(client, csrf, "demo search update", detail_limit=6)
        rejected = review(before_edit).text
        assert "Results or review changed." in rejected
        for heading in ("New matches", "Stored source changed", "No longer in results"):
            assert f"{heading} · 1" in rejected
        change_page = client.get(url).text
        assert '<a href="/jobs/demo-archive">' in change_page
        assert '<a href="/jobs/demo-analyst">' in change_page
        assert "<mark>پایتون</mark>" in change_page
        changed_link = re.search(
            r'href="([^"]+/source-change\?job=demo-fa[^"]+)">Compare retained source',
            change_page,
        )
        assert changed_link is not None
        changed_link = changed_link[1].replace("&amp;", "&")
        changed = client.get(changed_link).text
        assert "Last reviewed · #" in changed and "Retained revision · #" in changed
        assert "ترکیبی" in changed and "حضوری" in changed
        left = client.get(url + "/source-change?job=demo-analyst&review=1").text
        assert "صفحه‌گسترده" in left and "با پایتون گزارش تهیه کنید" in left

        after_review = review(change_page).text
        assert "Current results marked reviewed." in after_review
        for heading in ("New matches", "Stored source changed", "No longer in results"):
            assert f"{heading} · 0" in after_review
        assert "Your review baseline changed" in client.get(changed_link).text
        assert "Results or review changed." in review(change_page).text

        monkeypatch.setattr(saved_searches, "CATALOG_RESULT_LIMIT", 1)
        over_limit = client.get(url).text
        assert "More than 1 results match" in over_limit
        assert "Mark reviewed" not in over_limit
        assert client.post(
            url + "/review", data={"csrf_token": csrf, "token": "a" * 64}
        ).status_code == 409
        monkeypatch.undo()

    restarted = create_app(app.state.settings)
    with TestClient(restarted, base_url=base_url, client=local) as client:
        assert "گزارش با پایتون" in client.get("/saved-searches").text
        assert "Still matching with the same source · 2" in client.get(url).text
    with TestClient(restarted, base_url=base_url, client=("198.51.100.10", 51000)) as client:
        assert client.get(url).status_code == 403
        assert "Save this search" not in client.get("/jobs").text
    network = create_app(app.state.settings, source_change_enabled=False)
    with TestClient(network, base_url=base_url, client=local) as client:
        assert client.get("/saved-searches").status_code == 404
