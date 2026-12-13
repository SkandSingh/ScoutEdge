from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models import Candidate, Role

router = APIRouter(prefix="/roles", tags=["ranking"])


def _links_out(candidate: Candidate) -> list[dict]:
    return [{"url": link.url, "platform": link.platform} for link in candidate.links]


def _processing_progress(candidate: Candidate) -> int:
    """Provide a stable, useful progress estimate before an LLM score exists."""
    if candidate.processing_status in {"completed", "error"}:
        return 100
    if candidate.processing_status == "scoring":
        return 80
    if candidate.processing_status == "enriching":
        return 45
    if candidate.processing_stage == "parsing":
        return 15
    return 5


@router.get("/{role_id}/ranking")
def get_ranking(role_id: int, db: Session = Depends(get_db)):
    role = db.scalar(
        select(Role)
        .options(
            selectinload(Role.candidates).selectinload(Candidate.assessment),
            selectinload(Role.candidates).selectinload(Candidate.links),
        )
        .where(Role.id == role_id)
    )
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")

    def sort_key(candidate: Candidate) -> int:
        if candidate.assessment is None or candidate.assessment.overall_score is None:
            return -1
        return candidate.assessment.overall_score

    ranked = sorted(role.candidates, key=sort_key, reverse=True)

    return {
        "role_id": role.id,
        "title": role.title,
        "requirements": role.requirements,
        "candidates": [
            {
                "candidate_id": c.id,
                "filename": c.filename,
                "status": c.assessment.status if c.assessment else "not_scored",
                "processing_status": c.processing_status,
                "processing_stage": c.processing_stage,
                "processing_error": c.processing_error,
                "processing_progress": _processing_progress(c),
                "overall_score": c.assessment.overall_score if c.assessment else None,
                "summary": c.assessment.summary if c.assessment else None,
                # Keep compact assessment data in the polling response. This
                # avoids a stale /detail request being cached while a job is
                # still scoring and lets every completed card render scores.
                "requirement_scores": c.assessment.requirement_scores if c.assessment else None,
                "evidence_flags": c.assessment.evidence_flags if c.assessment else None,
                "hire_recommendation": c.assessment.hire_recommendation if c.assessment else None,
                "hire_reason": c.assessment.hire_reason if c.assessment else None,
                "links": _links_out(c),
            }
            for c in ranked
        ],
    }


@router.get("/{role_id}/candidates/{candidate_id}/detail")
def get_candidate_detail(role_id: int, candidate_id: int, db: Session = Depends(get_db)):
    candidate = db.scalar(
        select(Candidate)
        .options(
            selectinload(Candidate.assessment),
            selectinload(Candidate.links),
            selectinload(Candidate.enrichments),
        )
        .where(Candidate.id == candidate_id)
    )
    if candidate is None or candidate.role_id != role_id:
        raise HTTPException(status_code=404, detail="Candidate not found")

    a = candidate.assessment
    return {
        "candidate_id": candidate.id,
        "filename": candidate.filename,
        "processing_status": candidate.processing_status,
        "processing_stage": candidate.processing_stage,
        "processing_error": candidate.processing_error,
        "links": _links_out(candidate),
        "enrichments": [
            {"platform": e.platform, "status": e.status, "data": e.data} for e in candidate.enrichments
        ],
        "assessment": None
        if a is None
        else {
            "status": a.status,
            "overall_score": a.overall_score,
            "summary": a.summary,
            "requirement_scores": a.requirement_scores,
            "evidence_flags": a.evidence_flags,
            "hire_recommendation": a.hire_recommendation,
            "hire_reason": a.hire_reason,
            "detail": a.detail,
        },
    }
