"""Read models used by the local JobHunter web interface."""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from jobhunter.analysis_current import ENGLISH_ANALYSIS_SCHEMA_VERSION, ENGLISH_PROMPT_VERSION
from jobhunter.analysis_store import AnalysisStore
from jobhunter.job_detail_observations import JobDetailObservationStore
from jobhunter.job_workflow import (
    REVIEW_TASK_SUMMARY_BATCH_SIZE,
    JobWorkflowStore,
    ReviewTaskSummary,
    task_review_date,
)
from jobhunter.storage import JobHunterStore
from jobhunter.translation.projection import TRANSLATION_SCHEMA_VERSION
from jobhunter.translation_store import TranslationStore

CATALOG_RESULT_LIMIT = 500


class CatalogFilters(BaseModel):
    q: str = ""
    source_q: str = Field(default="", max_length=160)
    detail: Literal["all", "available", "missing"] = "all"
    translation: Literal["all", "available", "missing"] = "all"
    lifecycle: Literal["all", "active", "possibly_unavailable", "expired", "removed"] = "all"
    triage: Literal[
        "all", "unreviewed", "interested", "review_later", "not_relevant", "reviewed"
    ] = "all"
    analysis: Literal["all", "available", "missing"] = "all"
    preparation: Literal["all", "open", "changed", "open_changed"] = "all"
    evidence: Literal["all", "missing"] = "all"
    due: Literal["all", "overdue", "today", "upcoming"] = "all"

    def for_catalog(self) -> CatalogFilters:
        if self.triage == "review_later":
            return self
        return self.model_copy(update={"preparation": "all", "evidence": "all", "due": "all"})

    def query_arguments(self) -> dict[str, str]:
        fields = self.model_dump()
        fields["query"] = fields.pop("q")
        fields["source_query"] = fields.pop("source_q")
        return fields


@dataclass(frozen=True, slots=True)
class DashboardStats:
    discovered_jobs: int
    detailed_jobs: int
    parsed_jobs: int
    translated_jobs: int
    analyzed_jobs: int
    missing_details: int
    missing_translations: int
    missing_analyses: int
    detail_checks: int
    acquisition_runs: int


@dataclass(frozen=True, slots=True)
class SourceDescriptionMatch:
    before: str
    matched: str
    after: str
    clipped_start: bool
    clipped_end: bool

    @classmethod
    def from_match(cls, description: str, match: re.Match[str]) -> SourceDescriptionMatch:
        start, end = match.span()
        excerpt_start = max(0, start - 96)
        excerpt_end = min(len(description), end + 96)
        return cls(
            description[excerpt_start:start],
            description[start:end],
            description[end:excerpt_end],
            clipped_start=excerpt_start > 0,
            clipped_end=excerpt_end < len(description),
        )


@dataclass(frozen=True, slots=True)
class WebJobRow:
    source_job_id: str
    title: str
    company: str
    company_slug: str
    location: str
    employment_type: str
    source_language: str
    lifecycle_state: str
    triage_state: str
    detail_status: str
    semantic_versions: int
    translated: bool
    analyzed: bool
    discovery_matches: int
    last_seen_at: str
    latest_detail_at: str | None
    latest_check_at: str | None
    preparation: ReviewTaskSummary | None = None
    set_aside: bool = False
    has_source_description: bool = False
    source_description_match: SourceDescriptionMatch | None = None
    detail_version_id: int | None = None

    @property
    def stored_evidence_gap(self) -> bool:
        """Latest-source inventory only; not configured dependency admission."""
        return self.detail_status != "parsed" or not self.translated or not self.analyzed


@dataclass(frozen=True, slots=True)
class DailyReview:
    """One bounded shortlist slice, with overlapping posting counts."""

    saved_jobs: int
    open_jobs: int
    changed_jobs: int
    evidence_gap_jobs: int
    unknown_preparation_jobs: int
    may_be_truncated: bool
    task_today: date
    overdue_jobs: int
    due_today_jobs: int
    upcoming_jobs: int


@dataclass(frozen=True, slots=True)
class RecentRun:
    id: int
    started_at: str
    completed_at: str | None
    status: str
    searches_attempted: int
    pages_fetched: int
    jobs_discovered: int
    new_jobs: int
    known_jobs: int
    failures: int


def _humanize_company_slug(value: str) -> str:
    words = value.replace("_", "-").split("-")
    return " ".join(word[:1].upper() + word[1:] for word in words if word) or value


def clean_source_description_query(query: str) -> str:
    """Fold Persian spacing and letter variants while keeping literal query spelling."""
    return " ".join(query.translate(_SOURCE_QUERY_CHARACTERS).split())


_SOURCE_QUERY_CHARACTERS = str.maketrans({"ي": "ی", "ك": "ک", "\u200c": " ", "\u200f": None})


def _source_description_pattern(query: str) -> re.Pattern[str] | None:
    phrase = clean_source_description_query(query)
    if not phrase:
        return None
    # Match the raw field so the excerpt preserves the employer’s spelling and punctuation.
    equivalents = {"ی": "[یي]", "ک": "[کك]", " ": r"[\s\u200c\u200f]++"}
    pattern = r"\u200f*+".join(equivalents.get(char, re.escape(char)) for char in phrase)
    return re.compile(pattern, re.IGNORECASE)


class WebRepository:
    """Focused read-only queries for browser views."""

    def __init__(
        self,
        database_path: Path,
        *,
        translation_schema_version: str = TRANSLATION_SCHEMA_VERSION,
        analysis_model: str | None = None,
        analysis_prompt_version: str = ENGLISH_PROMPT_VERSION,
        analysis_schema_version: str = ENGLISH_ANALYSIS_SCHEMA_VERSION,
    ) -> None:
        self._database_path = database_path
        self._translation_schema_version = translation_schema_version
        self._analysis_model = analysis_model
        self._analysis_prompt_version = analysis_prompt_version
        self._analysis_schema_version = analysis_schema_version

    def _initialize(self) -> None:
        JobHunterStore(self._database_path).initialize()
        JobDetailObservationStore(self._database_path).initialize()
        TranslationStore(self._database_path).initialize()
        JobWorkflowStore(self._database_path).initialize()
        AnalysisStore(self._database_path).initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def dashboard_stats(self) -> DashboardStats:
        self._initialize()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM job_postings WHERE source = 'jobinja') AS discovered_jobs,
                    (
                        SELECT COUNT(*) FROM job_postings AS p
                        WHERE p.source = 'jobinja'
                          AND EXISTS (
                              SELECT 1 FROM job_detail_versions AS v WHERE v.job_posting_id = p.id
                          )
                    ) AS detailed_jobs,
                    (
                        SELECT COUNT(*) FROM job_postings AS p
                        JOIN job_detail_versions AS v ON v.id = (
                            SELECT MAX(v2.id) FROM job_detail_versions AS v2
                            WHERE v2.job_posting_id = p.id
                        )
                        WHERE p.source = 'jobinja' AND v.parse_status = 'parsed'
                    ) AS parsed_jobs,
                    (
                        SELECT COUNT(*) FROM job_postings AS p
                        JOIN job_detail_versions AS v ON v.id = (
                            SELECT MAX(v2.id) FROM job_detail_versions AS v2
                            WHERE v2.job_posting_id = p.id
                        )
                        WHERE p.source = 'jobinja' AND v.parse_status = 'parsed'
                          AND EXISTS (
                              SELECT 1 FROM job_translation_artifacts AS a
                              WHERE a.job_detail_version_id = v.id
                                AND a.target_language = 'en'
                                AND a.translation_schema_version = ?
                          )
                    ) AS translated_jobs,
                    (
                        SELECT COUNT(*) FROM job_postings AS p
                        JOIN job_detail_versions AS v ON v.id = (
                            SELECT MAX(v2.id) FROM job_detail_versions AS v2
                            WHERE v2.job_posting_id = p.id
                        )
                        WHERE p.source = 'jobinja'
                          AND EXISTS (
                              SELECT 1 FROM job_analysis_artifacts AS a
                              WHERE a.job_detail_version_id = v.id
                                AND (a.prompt_version = ?
                                     OR (CASE ?
                           WHEN 'job-analysis-english-v21'
                           THEN a.prompt_version = 'job-analysis-english-v20'
                           WHEN 'job-analysis-english-v23'
                           THEN a.prompt_version IN (
                               'job-analysis-english-v20',
                               'job-analysis-english-v21')
                           WHEN 'job-analysis-english-v30'
                           THEN a.prompt_version IN (
                               'job-analysis-english-v20', 'job-analysis-english-v21',
                               'job-analysis-english-v23', 'job-analysis-english-v28')
                           ELSE 0 END
                                         AND a.schema_version = 'job-analysis-v5'
                                         AND a.semantic_review_status = 'accepted'))
                                AND a.schema_version = ?
                                AND (? IS NULL OR a.model = ? OR ? = 'job-analysis-english-v30')
                                AND a.semantic_review_status = 'accepted'
                          )
                    ) AS analyzed_jobs,
                    (SELECT COUNT(*) FROM job_detail_fetch_observations) AS detail_checks,
                    (SELECT COUNT(*) FROM acquisition_runs) AS acquisition_runs
                """,
                (
                    self._translation_schema_version,
                    self._analysis_prompt_version,
                    self._analysis_prompt_version,
                    self._analysis_schema_version,
                    self._analysis_model,
                    self._analysis_model,
                    self._analysis_prompt_version,
                ),
            ).fetchone()
        discovered = int(row["discovered_jobs"])
        detailed = int(row["detailed_jobs"])
        parsed = int(row["parsed_jobs"])
        translated = int(row["translated_jobs"])
        analyzed = int(row["analyzed_jobs"])
        return DashboardStats(
            discovered_jobs=discovered,
            detailed_jobs=detailed,
            parsed_jobs=parsed,
            translated_jobs=translated,
            analyzed_jobs=analyzed,
            missing_details=max(discovered - detailed, 0),
            missing_translations=max(parsed - translated, 0),
            missing_analyses=max(translated - analyzed, 0),
            detail_checks=int(row["detail_checks"]),
            acquisition_runs=int(row["acquisition_runs"]),
        )

    def list_jobs(
        self,
        *,
        query: str = "",
        source_query: str = "",
        detail: str = "all",
        translation: str = "all",
        lifecycle: str = "all",
        triage: str = "all",
        analysis: str = "all",
        preparation: str = "all",
        evidence: str = "all",
        due: str = "all",
        task_today: date | None = None,
        set_aside: bool = False,
        limit: int = CATALOG_RESULT_LIMIT,
    ) -> tuple[WebJobRow, ...]:
        if detail not in {"all", "available", "missing"}:
            raise ValueError("detail must be all, available, or missing")
        if translation not in {"all", "available", "missing"}:
            raise ValueError("translation must be all, available, or missing")
        if analysis not in {"all", "available", "missing"}:
            raise ValueError("analysis must be all, available, or missing")
        triage_states = {
            "all",
            "unreviewed",
            "interested",
            "review_later",
            "not_relevant",
            "reviewed",
        }
        if triage not in triage_states:
            raise ValueError("unsupported triage filter")
        if preparation not in {"all", "open", "changed", "open_changed"}:
            raise ValueError("unsupported preparation filter")
        if evidence not in {"all", "missing"}:
            raise ValueError("unsupported evidence filter")
        if due not in {"all", "overdue", "today", "upcoming"}:
            raise ValueError("unsupported due date filter")
        # Daily review predicates are scoped to the active shortlist.
        if triage != "review_later" or set_aside:
            preparation = "all"
            evidence = "all"
            due = "all"
        # A saved-search review reads one extra row to detect incomplete results.
        if not 1 <= limit <= CATALOG_RESULT_LIMIT + 1:
            raise ValueError("Unsupported catalog result limit")

        self._initialize()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    p.id AS posting_id, p.source_job_id, p.company_slug, p.title_observed,
                    p.lifecycle_state, p.last_seen_at,
                    COALESCE(w.triage_state, 'unreviewed') AS triage_state,
                    COALESCE(w.set_aside, 0) AS set_aside,
                    v.id AS detail_version_id, v.fetched_at AS latest_detail_at,
                    v.parse_status, v.fields_json,
                    (
                        SELECT COUNT(DISTINCT COALESCE(v3.semantic_sha256, v3.content_sha256))
                        FROM job_detail_versions AS v3 WHERE v3.job_posting_id = p.id
                    ) AS semantic_versions,
                    (
                        SELECT MAX(o.checked_at) FROM job_detail_fetch_observations AS o
                        WHERE o.job_posting_id = p.id
                    ) AS latest_check_at,
                    (
                        SELECT COUNT(DISTINCT d.search_name) FROM job_discoveries AS d
                        WHERE d.job_posting_id = p.id
                    ) AS discovery_matches,
                    EXISTS (
                        SELECT 1 FROM job_translation_artifacts AS a
                        WHERE a.job_detail_version_id = v.id
                          AND a.target_language = 'en'
                          AND a.translation_schema_version = ?
                    ) AS translated,
                    EXISTS (
                        SELECT 1 FROM job_analysis_artifacts AS aa
                        WHERE aa.job_detail_version_id = v.id
                          AND (aa.prompt_version = ?
                               OR (CASE ?
                           WHEN 'job-analysis-english-v21'
                           THEN aa.prompt_version = 'job-analysis-english-v20'
                           WHEN 'job-analysis-english-v23'
                           THEN aa.prompt_version IN (
                               'job-analysis-english-v20',
                               'job-analysis-english-v21')
                           WHEN 'job-analysis-english-v30'
                           THEN aa.prompt_version IN (
                               'job-analysis-english-v20', 'job-analysis-english-v21',
                               'job-analysis-english-v23', 'job-analysis-english-v28')
                           ELSE 0 END
                                   AND aa.schema_version = 'job-analysis-v5'
                                   AND aa.semantic_review_status = 'accepted'))
                          AND aa.schema_version = ?
                          AND (? IS NULL OR aa.model = ? OR ? = 'job-analysis-english-v30')
                          AND aa.semantic_review_status = 'accepted'
                    ) AS analyzed
                FROM job_postings AS p
                LEFT JOIN job_user_workflow AS w ON w.job_posting_id = p.id
                LEFT JOIN job_detail_versions AS v ON v.id = (
                    SELECT MAX(v2.id) FROM job_detail_versions AS v2
                    WHERE v2.job_posting_id = p.id
                )
                WHERE p.source = 'jobinja'
                ORDER BY p.last_seen_at DESC, p.id DESC
                """,
                (
                    self._translation_schema_version,
                    self._analysis_prompt_version,
                    self._analysis_prompt_version,
                    self._analysis_schema_version,
                    self._analysis_model,
                    self._analysis_model,
                    self._analysis_prompt_version,
                ),
            ).fetchall()

        needle = " ".join(query.casefold().split())
        source_pattern = _source_description_pattern(source_query)
        result: list[WebJobRow] = []
        for row in rows:
            fields: dict[str, Any] = {}
            if row["fields_json"]:
                fields = json.loads(str(row["fields_json"]))
            has_detail = row["detail_version_id"] is not None
            translated = bool(row["translated"])
            analyzed = bool(row["analyzed"])
            lifecycle_state = str(row["lifecycle_state"])
            triage_state = str(row["triage_state"])
            if detail == "available" and not has_detail:
                continue
            if detail == "missing" and has_detail:
                continue
            if translation == "available" and not translated:
                continue
            if translation == "missing" and translated:
                continue
            if analysis == "available" and not analyzed:
                continue
            if analysis == "missing" and analyzed:
                continue
            if lifecycle != "all" and lifecycle_state != lifecycle:
                continue
            if triage != "all" and triage_state != triage:
                continue
            if triage == "review_later" and bool(row["set_aside"]) != set_aside:
                continue

            title = str(fields.get("title") or row["title_observed"] or "Title unavailable")
            raw_company = str(fields.get("company") or "").strip()
            company_slug = str(row["company_slug"])
            company = raw_company or _humanize_company_slug(company_slug)
            location = str(fields.get("location") or "—")
            employment_type = str(fields.get("employment_type") or "—")
            source_language = str(fields.get("language") or "unknown")
            haystack = " ".join(
                (
                    str(row["source_job_id"]),
                    title,
                    company,
                    company_slug,
                    location,
                    employment_type,
                )
            ).casefold()
            if needle and needle not in haystack:
                continue

            description = fields.get("description")
            has_description = isinstance(description, str) and bool(description.strip())
            source_match = None
            if source_pattern is not None:
                if not has_description or (match := source_pattern.search(description)) is None:
                    continue
                source_match = SourceDescriptionMatch.from_match(description, match)

            job = WebJobRow(
                source_job_id=str(row["source_job_id"]),
                title=title,
                company=company,
                company_slug=company_slug,
                location=location,
                employment_type=employment_type,
                source_language=source_language,
                lifecycle_state=lifecycle_state,
                triage_state=triage_state,
                set_aside=bool(row["set_aside"]),
                has_source_description=has_description,
                source_description_match=source_match,
                detail_version_id=row["detail_version_id"],
                detail_status=str(row["parse_status"] or "missing"),
                semantic_versions=int(row["semantic_versions"] or 0),
                translated=translated,
                analyzed=analyzed,
                discovery_matches=int(row["discovery_matches"] or 0),
                last_seen_at=str(row["last_seen_at"]),
                latest_detail_at=(
                    str(row["latest_detail_at"]) if row["latest_detail_at"] is not None else None
                ),
                latest_check_at=(
                    str(row["latest_check_at"]) if row["latest_check_at"] is not None else None
                ),
            )
            if evidence == "missing" and not job.stored_evidence_gap:
                continue
            result.append(job)
            if preparation == "all" and due == "all" and len(result) >= limit:
                break
        if triage != "review_later" or set_aside:
            return tuple(result)

        workflow = JobWorkflowStore(self._database_path)
        prepared: list[WebJobRow] = []
        today = task_today or task_review_date()
        # Apply preparation predicates before the result cap, retaining catalog order.
        # The catalog's existing scan is unchanged; each task read is bounded.
        for offset in range(0, len(result), REVIEW_TASK_SUMMARY_BATCH_SIZE):
            batch = result[offset : offset + REVIEW_TASK_SUMMARY_BATCH_SIZE]
            summaries = workflow.review_task_summaries(
                tuple(row.source_job_id for row in batch), today=today
            )
            for row in batch:
                summary = summaries.get(row.source_job_id)
                if preparation != "all":
                    if summary is None:
                        continue
                    if preparation in {"open", "open_changed"} and not summary.open_count:
                        continue
                    if (
                        preparation in {"changed", "open_changed"}
                        and not summary.changed_context_count
                    ):
                        continue
                if due != "all" and (summary is None or not summary.due_count(due)):
                    continue
                prepared.append(replace(row, preparation=summary))
                if len(prepared) >= limit:
                    return tuple(prepared)
        return tuple(prepared)

    def daily_review(self) -> DailyReview:
        """Summarize the same bounded, ordered shortlist displayed to the user."""
        today = task_review_date()
        jobs = self.list_jobs(triage="review_later", task_today=today, limit=500)
        return DailyReview(
            saved_jobs=len(jobs),
            open_jobs=sum(j.preparation is not None and j.preparation.open_count > 0 for j in jobs),
            changed_jobs=sum(
                j.preparation is not None and j.preparation.changed_context_count > 0 for j in jobs
            ),
            evidence_gap_jobs=sum(j.stored_evidence_gap for j in jobs),
            unknown_preparation_jobs=sum(j.preparation is None for j in jobs),
            may_be_truncated=len(jobs) == 500,
            task_today=today,
            overdue_jobs=sum(bool(j.preparation and j.preparation.overdue_count) for j in jobs),
            due_today_jobs=sum(bool(j.preparation and j.preparation.due_today_count) for j in jobs),
            upcoming_jobs=sum(bool(j.preparation and j.preparation.upcoming_count) for j in jobs),
        )

    def recent_runs(self, *, limit: int = 8) -> tuple[RecentRun, ...]:
        if not 1 <= limit <= 50:
            raise ValueError("limit must be between 1 and 50")
        self._initialize()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, started_at, completed_at, status, searches_attempted,
                       pages_fetched, jobs_discovered, new_jobs, known_jobs, failures
                FROM acquisition_runs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return tuple(
            RecentRun(
                id=int(row["id"]),
                started_at=str(row["started_at"]),
                completed_at=(
                    str(row["completed_at"]) if row["completed_at"] is not None else None
                ),
                status=str(row["status"]),
                searches_attempted=int(row["searches_attempted"]),
                pages_fetched=int(row["pages_fetched"]),
                jobs_discovered=int(row["jobs_discovered"]),
                new_jobs=int(row["new_jobs"]),
                known_jobs=int(row["known_jobs"]),
                failures=int(row["failures"]),
            )
            for row in rows
        )
