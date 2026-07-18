from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.enrichment.codeforces_client import fetch_codeforces_enrichment
from app.enrichment.codewars_client import fetch_codewars_enrichment
from app.enrichment.github_client import extract_github_username, fetch_github_enrichment
from app.enrichment.url_utils import extract_last_path_segment
from app.routers.enrichment import _get_role_or_404, _run_enrichment
from app.routers.scoring import score_all_candidates

router = APIRouter(prefix="/roles", tags=["pipeline"])


@router.post("/{role_id}/process")
def process_role(role_id: int, db: Session = Depends(get_db)):
    """Run the always-on enrichment platforms (GitHub, Codeforces, Codewars)
    followed by LLM scoring, in one call -- what the upload UI triggers
    after a batch of resumes lands. LeetCode is opt-in only (see
    ENABLE_LEETCODE) and isn't part of this default chain.
    """
    role = _get_role_or_404(role_id, db)

    enrichment_results = {
        "github": _run_enrichment(role, "github", extract_github_username, fetch_github_enrichment, db),
        "codeforces": _run_enrichment(
            role, "codeforces", extract_last_path_segment, fetch_codeforces_enrichment, db
        ),
        "codewars": _run_enrichment(
            role, "codewars", extract_last_path_segment, fetch_codewars_enrichment, db
        ),
    }
    db.commit()

    for candidate in role.candidates:
        db.refresh(candidate)

    scoring_results = score_all_candidates(role, db)
    db.commit()

    return {"role_id": role_id, "enrichment": enrichment_results, "scoring": scoring_results}
