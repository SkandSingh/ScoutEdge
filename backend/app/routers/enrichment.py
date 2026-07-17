from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.enrichment.github_client import extract_github_username, fetch_github_enrichment
from app.models import Candidate, Enrichment, Role

router = APIRouter(prefix="/roles", tags=["enrichment"])


@router.post("/{role_id}/enrich/github")
def enrich_github(role_id: int, db: Session = Depends(get_db)):
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")

    results = []
    for candidate in role.candidates:
        github_link = next((link for link in candidate.links if link.platform == "github"), None)
        if github_link is None:
            results.append({"candidate_id": candidate.id, "status": "no_github_link"})
            continue

        username = extract_github_username(github_link.url)
        if not username:
            results.append({"candidate_id": candidate.id, "status": "unparseable_username"})
            continue

        data = fetch_github_enrichment(username)
        db.add(
            Enrichment(
                candidate_id=candidate.id,
                platform="github",
                status=data.get("status", "error"),
                data=data,
            )
        )
        results.append({"candidate_id": candidate.id, "username": username, "status": data.get("status")})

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
