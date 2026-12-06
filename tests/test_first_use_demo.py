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

        def quick_add(term):
            response = submit("/actions/quick-add", value=term, pages=1, detail_limit=2)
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

        assert submit("/actions/quick-add", value="real job", pages=1, detail_limit=2
                      ).status_code == 422
        assert submit("/actions/sync").status_code == 404
        quick_add("demo python")
        jobs = client.get("/jobs").text
        assert "Python Reporting Associate" in jobs and "کارشناس خودکارسازی پایتون" in jobs

        ordinary_compare = client.get("/compare").text
        assert 'href="/jobs?triage=review_later">Compare saved postings offline' in ordinary_compare
        for job in ("demo-en", "demo-fa"):
            assert submit(f"/jobs/{job}/shortlist", shortlist_action="save").status_code == 303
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
        quick_add("demo python update")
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
