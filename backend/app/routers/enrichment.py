from typing import Callable

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import ENABLE_HACKERRANK, ENABLE_LEETCODE
from app.db import get_db
from app.enrichment.codeforces_client import fetch_codeforces_enrichment
from app.enrichment.codewars_client import fetch_codewars_enrichment
from app.enrichment.github_client import extract_github_username, fetch_github_enrichment
from app.enrichment.hackerrank_client import fetch_hackerrank_enrichment
from app.enrichment.leetcode_client import fetch_leetcode_enrichment
from app.enrichment.topcoder_client import fetch_topcoder_enrichment
from app.enrichment.url_utils import extract_last_path_segment
from app.models import Candidate, Enrichment, Role

router = APIRouter(prefix="/roles", tags=["enrichment"])


def _get_role_or_404(role_id: int, db: Session) -> Role:
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    return role


def _run_enrichment(
    role: Role,
    platform: str,
    extract_username: Callable[[str], str | None],
    fetch_enrichment: Callable[[str], dict],
    db: Session,
) -> list[dict]:
    results = []
    for candidate in role.candidates:
        link = next((l for l in candidate.links if l.platform == platform), None)
        if link is None:
            results.append({"candidate_id": candidate.id, "status": f"no_{platform}_link"})
            continue

        username = extract_username(link.url)
        if not username:
            results.append({"candidate_id": candidate.id, "status": "unparseable_username"})
            continue

        data = fetch_enrichment(username)
        db.add(
            Enrichment(
                candidate_id=candidate.id,
                platform=platform,
                status=data.get("status", "error"),
                data=data,
            )
        )
        results.append({"candidate_id": candidate.id, "username": username, "status": data.get("status")})

    return results


@router.post("/{role_id}/enrich/github")
def enrich_github(role_id: int, db: Session = Depends(get_db)):
    role = _get_role_or_404(role_id, db)
    results = _run_enrichment(role, "github", extract_github_username, fetch_github_enrichment, db)
    db.commit()
    return {"role_id": role_id, "results": results}


@router.post("/{role_id}/enrich/codeforces")
def enrich_codeforces(role_id: int, db: Session = Depends(get_db)):
    role = _get_role_or_404(role_id, db)
    results = _run_enrichment(
        role, "codeforces", extract_last_path_segment, fetch_codeforces_enrichment, db
    )
    db.commit()
    return {"role_id": role_id, "results": results}


@router.post("/{role_id}/enrich/codewars")
def enrich_codewars(role_id: int, db: Session = Depends(get_db)):
    role = _get_role_or_404(role_id, db)
    results = _run_enrichment(
        role, "codewars", extract_last_path_segment, fetch_codewars_enrichment, db
    )
    db.commit()
    return {"role_id": role_id, "results": results}


@router.post("/{role_id}/enrich/topcoder")
def enrich_topcoder(role_id: int, db: Session = Depends(get_db)):
    role = _get_role_or_404(role_id, db)
    results = _run_enrichment(
        role, "topcoder", extract_last_path_segment, fetch_topcoder_enrichment, db
    )
    db.commit()
    return {"role_id": role_id, "results": results}


@router.post("/{role_id}/enrich/leetcode")
def enrich_leetcode(role_id: int, db: Session = Depends(get_db)):
    if not ENABLE_LEETCODE:
        raise HTTPException(status_code=403, detail="LeetCode enrichment is disabled (set ENABLE_LEETCODE=true)")
    role = _get_role_or_404(role_id, db)
    results = _run_enrichment(
        role, "leetcode", extract_last_path_segment, fetch_leetcode_enrichment, db
    )
    db.commit()
    return {"role_id": role_id, "results": results}


@router.post("/{role_id}/enrich/hackerrank")
def enrich_hackerrank(role_id: int, db: Session = Depends(get_db)):
    if not ENABLE_HACKERRANK:
        raise HTTPException(
            status_code=403, detail="HackerRank enrichment is disabled (set ENABLE_HACKERRANK=true)"
        )
    role = _get_role_or_404(role_id, db)
    results = _run_enrichment(
        role, "hackerrank", extract_last_path_segment, fetch_hackerrank_enrichment, db
    )
    db.commit()
    return {"role_id": role_id, "results": results}


@router.get("/{role_id}/candidates/{candidate_id}/enrichment")
def get_enrichment(role_id: int, candidate_id: int, db: Session = Depends(get_db)):
    candidate = db.get(Candidate, candidate_id)
    if candidate is None or candidate.role_id != role_id:
        raise HTTPException(status_code=404, detail="Candidate not found")

    return {
        "candidate_id": candidate.id,
        "enrichments": [
            {
                "platform": e.platform,
                "status": e.status,
                "data": e.data,
                "fetched_at": e.fetched_at.isoformat(),
            }
            for e in candidate.enrichments
        ],
    }
