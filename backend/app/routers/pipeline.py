from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models import Candidate, Role
from app.processing import candidate_processor
from app.routers.ranking import _processing_progress

router = APIRouter(prefix="/roles", tags=["pipeline"])


def _get_role_or_404(role_id: int, db: Session) -> Role:
    role = db.scalar(
        select(Role)
        .options(selectinload(Role.candidates).selectinload(Candidate.assessment))
        .where(Role.id == role_id)
    )
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    return role


@router.post("/{role_id}/process", status_code=status.HTTP_202_ACCEPTED)
async def process_role(
    role_id: int, rerun: bool = False, db: Session = Depends(get_db)
):
    """Queue valid candidates for independent enrichment and scoring.

    The endpoint intentionally returns immediately. Clients poll the ranking
    or progress endpoint while background candidate jobs complete.
    """
    role = _get_role_or_404(role_id, db)
    candidate_ids = []
    for candidate in role.candidates:
        # A parsing failure has no usable resume text and needs a replacement
        # upload rather than an automatic retry.
        if not candidate.raw_text:
            continue
        # Never reset work already owned by an active worker. This matters
        # when browsers retry POST /process or the API is horizontally scaled.
        if candidate.processing_status in {"enriching", "scoring"}:
            continue
        if candidate.processing_status == "completed" and not rerun:
            continue
        if candidate.processing_status == "error" and not rerun:
            continue
        candidate.processing_status = "queued"
        candidate.processing_stage = "queued"
        candidate.processing_error = None
        candidate.processing_claim_token = None
        candidate.processing_heartbeat_at = None
        candidate.processing_started_at = None
        candidate.processing_completed_at = None
        candidate_ids.append(candidate.id)
    db.commit()

    scheduled = await candidate_processor.enqueue(candidate_ids)
    return {
        "role_id": role_id,
        "status": "queued",
        "rerun": rerun,
        "candidate_ids": candidate_ids,
        "scheduled_candidate_ids": scheduled,
    }


@router.get("/{role_id}/progress")
def get_processing_progress(role_id: int, db: Session = Depends(get_db)):
    """Return durable per-candidate processing progress for polling clients."""
    role = _get_role_or_404(role_id, db)
    return {
        "role_id": role.id,
        "candidates": [
            {
                "candidate_id": candidate.id,
                "filename": candidate.filename,
                "processing_status": candidate.processing_status,
                "processing_stage": candidate.processing_stage,
                "processing_error": candidate.processing_error,
                "processing_progress": _processing_progress(candidate),
                "overall_score": candidate.assessment.overall_score
                if candidate.assessment is not None
                else None,
                "assessment_status": candidate.assessment.status
                if candidate.assessment is not None
                else None,
            }
            for candidate in role.candidates
        ],
    }
