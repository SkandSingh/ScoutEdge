"""Bounded, restart-safe in-process processing for uploaded candidates.

The database remains the source of truth for progress.  Work is scheduled as
individual candidate tasks so one slow profile or LLM request cannot hold up an
entire role.  If the web process restarts, queued/in-progress candidates are
scheduled again during application startup; enrichment writes are idempotent.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import (
    CANDIDATE_PROCESSING_CONCURRENCY,
    ENABLE_LEETCODE,
    ENRICHMENT_CONCURRENCY,
    SCORING_CONCURRENCY,
)
from app.db import SessionLocal
from app.enrichment.codeforces_client import fetch_codeforces_enrichment
from app.enrichment.codewars_client import fetch_codewars_enrichment
from app.enrichment.github_client import extract_github_username, fetch_github_enrichment
from app.enrichment.leetcode_client import fetch_leetcode_enrichment
from app.enrichment.url_utils import extract_last_path_segment
from app.models import Assessment, Candidate, Enrichment, Role
from app.scoring.llm_client import score_candidate

logger = logging.getLogger(__name__)

EnrichmentFetcher = Callable[[str], dict]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _session_or_raise():
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL must be configured before processing candidates")
    return SessionLocal()


def _update_candidate_state(
    candidate_id: int,
    *,
    status: str,
    stage: str | None,
    error: str | None = None,
    started: bool = False,
    completed: bool = False,
) -> None:
    db = _session_or_raise()
    try:
        candidate = db.get(Candidate, candidate_id)
        if candidate is None:
            return
        candidate.processing_status = status
        candidate.processing_stage = stage
        candidate.processing_error = error
        if started and candidate.processing_started_at is None:
            candidate.processing_started_at = _utcnow()
        if completed:
            candidate.processing_completed_at = _utcnow()
        db.commit()
    finally:
        db.close()


def _candidate_enrichment_targets(candidate_id: int) -> list[tuple[str, str, EnrichmentFetcher]]:
    """Read a candidate's supported profile links without retaining a DB session."""
    db = _session_or_raise()
    try:
        candidate = db.scalar(
            select(Candidate)
            .options(selectinload(Candidate.links))
            .where(Candidate.id == candidate_id)
        )
        if candidate is None:
            return []

        # Pass resume text to GitHub only as a repository-selection hint. It
        # helps inspect explicitly linked projects such as ContextHub; project
        # claims still require public README/topic/dependency evidence.
        targets: list[tuple[str, Callable[[str], str | None], EnrichmentFetcher]] = [
            (
                "github",
                extract_github_username,
                lambda username: fetch_github_enrichment(username, resume_text=candidate.raw_text),
            ),
            ("codeforces", extract_last_path_segment, fetch_codeforces_enrichment),
            ("codewars", extract_last_path_segment, fetch_codewars_enrichment),
        ]
        if ENABLE_LEETCODE:
            targets.append(("leetcode", extract_last_path_segment, fetch_leetcode_enrichment))

        resolved: list[tuple[str, str, EnrichmentFetcher]] = []
        for platform, extract_username, fetcher in targets:
            link = next((item for item in candidate.links if item.platform == platform), None)
            if link is None:
                continue
            username = extract_username(link.url)
            if username:
                resolved.append((platform, username, fetcher))
        return resolved
    finally:
        db.close()


def store_enrichment(
    db,
    *,
    candidate_id: int,
    platform: str,
    data: dict,
) -> Enrichment:
    """Create or replace one platform result for a candidate.

    Older releases allowed duplicate rows.  Updating the newest row and
    removing older duplicates makes future re-runs idempotent without losing
    the current result used by the scorer.
    """
    records = list(
        db.scalars(
            select(Enrichment)
            .where(Enrichment.candidate_id == candidate_id, Enrichment.platform == platform)
            .order_by(Enrichment.id.desc())
        )
    )
    if records:
        record = records[0]
        record.status = data.get("status", "error")
        record.data = data
        record.fetched_at = _utcnow()
        for duplicate in records[1:]:
            db.delete(duplicate)
        return record

    record = Enrichment(
        candidate_id=candidate_id,
        platform=platform,
        status=data.get("status", "error"),
        data=data,
    )
    db.add(record)
    return record


def _store_enrichments(candidate_id: int, results: list[tuple[str, dict]]) -> None:
    db = _session_or_raise()
    try:
        for platform, data in results:
            store_enrichment(db, candidate_id=candidate_id, platform=platform, data=data)
        db.commit()
    finally:
        db.close()


def _score_and_store(candidate_id: int) -> dict:
    db = _session_or_raise()
    try:
        candidate = db.scalar(
            select(Candidate)
            .options(selectinload(Candidate.enrichments), selectinload(Candidate.assessment))
            .where(Candidate.id == candidate_id)
        )
        if candidate is None:
            raise ValueError("Candidate not found")

        role = db.get(Role, candidate.role_id)
        if role is None:
            raise ValueError("Role not found")

        enrichments = [
            {"platform": item.platform, "status": item.status, "data": item.data}
            for item in candidate.enrichments
        ]
        result = score_candidate(role.title, role.requirements, candidate.raw_text, enrichments)

        assessment = candidate.assessment
        if assessment is None:
            assessment = Assessment(candidate_id=candidate.id)
            db.add(assessment)
        assessment.status = result.get("status", "error")
        assessment.overall_score = result.get("overall_score")
        assessment.summary = result.get("summary")
        assessment.requirement_scores = result.get("requirement_scores")
        assessment.evidence_flags = result.get("evidence_flags")
        assessment.hire_recommendation = result.get("hire_recommendation")
        assessment.hire_reason = result.get("hire_reason")
        assessment.detail = result.get("detail")
        db.commit()
        return result
    finally:
        db.close()


class CandidateProcessingManager:
    """Schedules bounded candidate tasks in the FastAPI process."""

    def __init__(self) -> None:
        self._candidate_semaphore = asyncio.Semaphore(CANDIDATE_PROCESSING_CONCURRENCY)
        self._enrichment_semaphore = asyncio.Semaphore(ENRICHMENT_CONCURRENCY)
        self._scoring_semaphore = asyncio.Semaphore(SCORING_CONCURRENCY)
        self._tasks: dict[int, asyncio.Task[None]] = {}

    async def enqueue(self, candidate_ids: list[int]) -> list[int]:
        scheduled: list[int] = []
        for candidate_id in candidate_ids:
            task = self._tasks.get(candidate_id)
            if task is not None and not task.done():
                continue
            task = asyncio.create_task(self._process(candidate_id), name=f"candidate-{candidate_id}")
            self._tasks[candidate_id] = task
            task.add_done_callback(lambda _task, cid=candidate_id: self._tasks.pop(cid, None))
            scheduled.append(candidate_id)
        return scheduled

    async def resume_incomplete(self) -> list[int]:
        """Resume work interrupted by a web-process restart."""
        def _incomplete_ids() -> list[int]:
            db = _session_or_raise()
            try:
                return list(
                    db.scalars(
                        select(Candidate.id).where(
                            Candidate.processing_status.in_(("queued", "enriching", "scoring"))
                        )
                    )
                )
            finally:
                db.close()

        return await self.enqueue(await asyncio.to_thread(_incomplete_ids))

    async def _fetch_enrichment(
        self, platform: str, username: str, fetcher: EnrichmentFetcher
    ) -> tuple[str, dict]:
        async with self._enrichment_semaphore:
            try:
                # Platform clients are synchronous today.  Run each isolated
                # request in a worker thread so network waits do not block the
                # event loop or other candidate tasks.
                data = await asyncio.to_thread(fetcher, username)
            except Exception as exc:  # defensive: one platform must not stop a candidate
                logger.exception("%s enrichment failed for %s", platform, username)
                data = {"status": "error", "detail": str(exc)[:500]}
            return platform, data

    async def _process(self, candidate_id: int) -> None:
        async with self._candidate_semaphore:
            try:
                await asyncio.to_thread(
                    _update_candidate_state,
                    candidate_id,
                    status="enriching",
                    stage="profiles",
                    started=True,
                )
                targets = await asyncio.to_thread(_candidate_enrichment_targets, candidate_id)
                enrichment_results = await asyncio.gather(
                    *(self._fetch_enrichment(platform, username, fetcher) for platform, username, fetcher in targets)
                )
                await asyncio.to_thread(_store_enrichments, candidate_id, list(enrichment_results))

                await asyncio.to_thread(
                    _update_candidate_state,
                    candidate_id,
                    status="scoring",
                    stage="assessment",
                )
                async with self._scoring_semaphore:
                    result = await asyncio.to_thread(_score_and_store, candidate_id)

                if result.get("status") == "ok":
                    await asyncio.to_thread(
                        _update_candidate_state,
                        candidate_id,
                        status="completed",
                        stage="completed",
                        completed=True,
                    )
                else:
                    await asyncio.to_thread(
                        _update_candidate_state,
                        candidate_id,
                        status="error",
                        stage="assessment",
                        error=str(result.get("detail") or "Scoring failed")[:2000],
                        completed=True,
                    )
            except Exception as exc:
                logger.exception("Candidate %s processing failed", candidate_id)
                await asyncio.to_thread(
                    _update_candidate_state,
                    candidate_id,
                    status="error",
                    stage="failed",
                    error=str(exc)[:2000],
                    completed=True,
                )


candidate_processor = CandidateProcessingManager()
