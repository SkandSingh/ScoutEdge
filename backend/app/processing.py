"""Bounded, restart-safe in-process processing for uploaded candidates.

The database remains the source of truth for progress.  Work is scheduled as
individual candidate tasks so one slow profile or LLM request cannot hold up an
entire role. Queued or expired candidate jobs are recovered at startup and on
a short interval; enrichment writes are idempotent.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from typing import Callable
from uuid import uuid4

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import selectinload

from app.config import (
    CANDIDATE_PROCESSING_CONCURRENCY,
    ENABLE_LEETCODE,
    ENRICHMENT_CONCURRENCY,
    PROCESSING_LEASE_SECONDS,
    PROCESSING_RECOVERY_INTERVAL_SECONDS,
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
_ACTIVE_PROCESSING_STATUSES = ("enriching", "scoring")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _session_or_raise():
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL must be configured before processing candidates")
    return SessionLocal()


def _update_candidate_state(
    candidate_id: int,
    claim_token: str,
    *,
    status: str,
    stage: str | None,
    error: str | None = None,
    completed: bool = False,
) -> bool:
    """Update state only while this worker still owns the candidate claim."""
    db = _session_or_raise()
    try:
        values: dict[str, object] = {
            "processing_status": status,
            "processing_stage": stage,
            "processing_error": error,
            "processing_heartbeat_at": _utcnow(),
        }
        if completed:
            values["processing_completed_at"] = _utcnow()
            values["processing_claim_token"] = None
        result = db.execute(
            update(Candidate)
            .where(
                Candidate.id == candidate_id,
                Candidate.processing_claim_token == claim_token,
            )
            .values(**values)
        )
        db.commit()
        return bool(result.rowcount)
    finally:
        db.close()


def _claim_candidate(candidate_id: int) -> str | None:
    """Atomically claim a queued or stale candidate for this worker.

    The claim token is required for every later write. A new worker can only
    take over work whose heartbeat has expired, so a rolling deploy cannot
    duplicate an active enrichment or scoring job.
    """
    db = _session_or_raise()
    try:
        now = _utcnow()
        stale_before = now - timedelta(seconds=PROCESSING_LEASE_SECONDS)
        claim_token = uuid4().hex
        result = db.execute(
            update(Candidate)
            .where(
                Candidate.id == candidate_id,
                or_(
                    Candidate.processing_status == "queued",
                    and_(
                        Candidate.processing_status.in_(_ACTIVE_PROCESSING_STATUSES),
                        or_(
                            Candidate.processing_heartbeat_at.is_(None),
                            Candidate.processing_heartbeat_at < stale_before,
                        ),
                    ),
                ),
            )
            .values(
                processing_status="enriching",
                processing_stage="profiles",
                processing_error=None,
                processing_started_at=now,
                processing_claim_token=claim_token,
                processing_heartbeat_at=now,
                processing_completed_at=None,
            )
        )
        db.commit()
        return claim_token if result.rowcount else None
    finally:
        db.close()


def _heartbeat_claim(candidate_id: int, claim_token: str) -> bool:
    """Refresh a job lease without changing its visible processing stage."""
    db = _session_or_raise()
    try:
        result = db.execute(
            update(Candidate)
            .where(
                Candidate.id == candidate_id,
                Candidate.processing_claim_token == claim_token,
                Candidate.processing_status.in_(_ACTIVE_PROCESSING_STATUSES),
            )
            .values(processing_heartbeat_at=_utcnow())
        )
        db.commit()
        return bool(result.rowcount)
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


def _store_enrichments(
    candidate_id: int, claim_token: str, results: list[tuple[str, dict]]
) -> bool:
    """Persist enrichment only if the worker still owns this candidate."""
    db = _session_or_raise()
    try:
        lease = db.execute(
            update(Candidate)
            .where(
                Candidate.id == candidate_id,
                Candidate.processing_claim_token == claim_token,
            )
            .values(processing_heartbeat_at=_utcnow())
        )
        if not lease.rowcount:
            db.rollback()
            return False
        for platform, data in results:
            store_enrichment(db, candidate_id=candidate_id, platform=platform, data=data)
        db.commit()
        return True
    finally:
        db.close()


def _score_and_store(candidate_id: int, claim_token: str) -> dict | None:
    """Score from a snapshot, then write only while the lease is still held."""
    db = _session_or_raise()
    try:
        candidate = db.scalar(
            select(Candidate)
            .options(selectinload(Candidate.enrichments), selectinload(Candidate.assessment))
            .where(
                Candidate.id == candidate_id,
                Candidate.processing_claim_token == claim_token,
            )
        )
        if candidate is None:
            return None

        role = db.get(Role, candidate.role_id)
        if role is None:
            raise ValueError("Role not found")

        enrichments = [
            {"platform": item.platform, "status": item.status, "data": item.data}
            for item in candidate.enrichments
        ]
        role_title = role.title
        role_requirements = role.requirements
        resume_text = candidate.raw_text
    finally:
        db.close()

    result = score_candidate(role_title, role_requirements, resume_text, enrichments)

    # Do not keep a database transaction open while waiting on an LLM. The
    # conditional update acquires a brief row lock before the assessment write
    # so an expired lease cannot overwrite a newer worker's result.
    db = _session_or_raise()
    try:
        lease = db.execute(
            update(Candidate)
            .where(
                Candidate.id == candidate_id,
                Candidate.processing_claim_token == claim_token,
            )
            .values(processing_heartbeat_at=_utcnow())
        )
        if not lease.rowcount:
            db.rollback()
            return None

        candidate = db.scalar(
            select(Candidate)
            .options(selectinload(Candidate.assessment))
            .where(Candidate.id == candidate_id)
        )
        if candidate is None:  # Defensive; the conditional update already found it.
            db.rollback()
            return None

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
        self._recovery_task: asyncio.Task[None] | None = None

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
        """Queue unclaimed or expired jobs without disturbing live workers."""
        def _incomplete_ids() -> list[int]:
            db = _session_or_raise()
            try:
                stale_before = _utcnow() - timedelta(seconds=PROCESSING_LEASE_SECONDS)
                return list(
                    db.scalars(
                        select(Candidate.id).where(
                            or_(
                                Candidate.processing_status == "queued",
                                and_(
                                    Candidate.processing_status.in_(_ACTIVE_PROCESSING_STATUSES),
                                    or_(
                                        Candidate.processing_heartbeat_at.is_(None),
                                        Candidate.processing_heartbeat_at < stale_before,
                                    ),
                                ),
                            )
                        )
                    )
                )
            finally:
                db.close()

        return await self.enqueue(await asyncio.to_thread(_incomplete_ids))

    async def start_recovery_loop(self) -> None:
        """Periodically recover jobs abandoned by a stopped web worker."""
        if self._recovery_task is not None and not self._recovery_task.done():
            return
        self._recovery_task = asyncio.create_task(
            self._recovery_loop(), name="candidate-processing-recovery"
        )

    async def shutdown(self) -> None:
        """Stop the recovery loop during FastAPI shutdown.

        Candidate tasks are intentionally left to the server's graceful
        shutdown. If the process exits before they finish, their leases expire
        and another worker safely retries them.
        """
        if self._recovery_task is None:
            return
        self._recovery_task.cancel()
        with suppress(asyncio.CancelledError):
            await self._recovery_task
        self._recovery_task = None

    async def _recovery_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(PROCESSING_RECOVERY_INTERVAL_SECONDS)
                await self.resume_incomplete()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Candidate job recovery pass failed")

    async def _keep_claim_alive(self, candidate_id: int, claim_token: str) -> None:
        # Refresh frequently enough that a live job cannot be mistaken for a
        # stale one, while avoiding a write on every provider request.
        heartbeat_interval = max(1, min(30, PROCESSING_LEASE_SECONDS // 3))
        while True:
            await asyncio.sleep(heartbeat_interval)
            owns_claim = await asyncio.to_thread(_heartbeat_claim, candidate_id, claim_token)
            if not owns_claim:
                return

    async def _fetch_enrichment(
        self,
        candidate_id: int,
        claim_token: str,
        platform: str,
        username: str,
        fetcher: EnrichmentFetcher,
    ) -> tuple[str, dict]:
        async with self._enrichment_semaphore:
            try:
                owns_claim = await asyncio.to_thread(
                    _update_candidate_state,
                    candidate_id,
                    claim_token,
                    status="enriching",
                    stage=f"checking {platform}",
                )
                if not owns_claim:
                    return platform, {"status": "abandoned"}
                # Platform clients are synchronous today.  Run each isolated
                # request in a worker thread so network waits do not block the
                # event loop or other candidate tasks.
                data = await asyncio.to_thread(fetcher, username)
            except Exception as exc:  # defensive: one platform must not stop a candidate
                logger.exception("%s enrichment failed for %s", platform, username)
                data = {"status": "error", "detail": str(exc)[:500]}
            # Persist each platform as it completes. The role UI can therefore
            # expose concrete progress and a restart keeps completed work.
            await asyncio.to_thread(_store_enrichments, candidate_id, claim_token, [(platform, data)])
            return platform, data

    async def _process(self, candidate_id: int) -> None:
        async with self._candidate_semaphore:
            claim_token = await asyncio.to_thread(_claim_candidate, candidate_id)
            if claim_token is None:
                return
            heartbeat_task = asyncio.create_task(
                self._keep_claim_alive(candidate_id, claim_token),
                name=f"candidate-heartbeat-{candidate_id}",
            )
            try:
                targets = await asyncio.to_thread(_candidate_enrichment_targets, candidate_id)
                await asyncio.gather(
                    *(
                        self._fetch_enrichment(candidate_id, claim_token, platform, username, fetcher)
                        for platform, username, fetcher in targets
                    )
                )

                owns_claim = await asyncio.to_thread(
                    _update_candidate_state,
                    candidate_id,
                    claim_token,
                    status="scoring",
                    stage="assessment",
                )
                if not owns_claim:
                    return
                async with self._scoring_semaphore:
                    result = await asyncio.to_thread(_score_and_store, candidate_id, claim_token)

                if result is None:
                    return

                if result.get("status") == "ok":
                    await asyncio.to_thread(
                        _update_candidate_state,
                        candidate_id,
                        claim_token,
                        status="completed",
                        stage="completed",
                        completed=True,
                    )
                else:
                    await asyncio.to_thread(
                        _update_candidate_state,
                        candidate_id,
                        claim_token,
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
                    claim_token,
                    status="error",
                    stage="failed",
                    error=str(exc)[:2000],
                    completed=True,
                )
            finally:
                heartbeat_task.cancel()
                with suppress(asyncio.CancelledError):
                    await heartbeat_task


candidate_processor = CandidateProcessingManager()
