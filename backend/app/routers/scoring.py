from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Assessment, Candidate, Role
from app.scoring.llm_client import score_candidate

router = APIRouter(prefix="/roles", tags=["scoring"])


def _get_role_or_404(role_id: int, db: Session) -> Role:
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    return role


def _score_and_store(role: Role, candidate: Candidate, db: Session) -> dict:
    enrichments = [
        {"platform": e.platform, "status": e.status, "data": e.data} for e in candidate.enrichments
    ]
    result = score_candidate(role.title, role.requirements, candidate.raw_text, enrichments)

    if candidate.assessment is not None:
        db.delete(candidate.assessment)
        db.flush()

    assessment = Assessment(
        candidate_id=candidate.id,
        status=result.get("status", "error"),
        overall_score=result.get("overall_score"),
        summary=result.get("summary"),
        requirement_scores=result.get("requirement_scores"),
        evidence_flags=result.get("evidence_flags"),
        hire_recommendation=result.get("hire_recommendation"),
        hire_reason=result.get("hire_reason"),
        detail=result.get("detail"),
    )
    db.add(assessment)
    return {"candidate_id": candidate.id, "status": result.get("status")}


def score_all_candidates(role: Role, db: Session) -> list[dict]:
    return [_score_and_store(role, candidate, db) for candidate in role.candidates]


@router.post("/{role_id}/score")
def score_role(role_id: int, db: Session = Depends(get_db)):
    role = _get_role_or_404(role_id, db)
    results = score_all_candidates(role, db)
    db.commit()
    return {"role_id": role_id, "results": results}


@router.post("/{role_id}/candidates/{candidate_id}/score")
def score_one_candidate(role_id: int, candidate_id: int, db: Session = Depends(get_db)):
    role = _get_role_or_404(role_id, db)
    candidate = db.get(Candidate, candidate_id)
    if candidate is None or candidate.role_id != role_id:
        raise HTTPException(status_code=404, detail="Candidate not found")

    result = _score_and_store(role, candidate, db)
    db.commit()
    return result


@router.get("/{role_id}/candidates/{candidate_id}/assessment")
def get_assessment(role_id: int, candidate_id: int, db: Session = Depends(get_db)):
    candidate = db.get(Candidate, candidate_id)
    if candidate is None or candidate.role_id != role_id:
        raise HTTPException(status_code=404, detail="Candidate not found")

    if candidate.assessment is None:
        raise HTTPException(status_code=404, detail="Candidate has not been scored yet")

    a = candidate.assessment
    return {
        "candidate_id": candidate.id,
        "status": a.status,
        "overall_score": a.overall_score,
        "summary": a.summary,
        "requirement_scores": a.requirement_scores,
        "evidence_flags": a.evidence_flags,
        "hire_recommendation": a.hire_recommendation,
        "hire_reason": a.hire_reason,
        "detail": a.detail,
        "created_at": a.created_at.isoformat(),
    }
