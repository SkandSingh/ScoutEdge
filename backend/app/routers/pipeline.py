from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import ENABLE_LEETCODE
from app.db import get_db
from app.enrichment.codeforces_client import fetch_codeforces_enrichment
from app.enrichment.codewars_client import fetch_codewars_enrichment
from app.enrichment.github_client import extract_github_username, fetch_github_enrichment
from app.enrichment.leetcode_client import fetch_leetcode_enrichment
from app.enrichment.url_utils import extract_last_path_segment
from app.routers.enrichment import _get_role_or_404, _run_enrichment
from app.routers.scoring import score_all_candidates

router = APIRouter(prefix="/roles", tags=["pipeline"])


@router.post("/{role_id}/process")
def process_role(role_id: int, db: Session = Depends(get_db)):
    """Run enrichment across every platform the upload UI cares about,
    followed by LLM scoring, in one call. GitHub, Codeforces, and Codewars
    always run; LeetCode runs too when ENABLE_LEETCODE is set.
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
    if ENABLE_LEETCODE:
        enrichment_results["leetcode"] = _run_enrichment(
            role, "leetcode", extract_last_path_segment, fetch_leetcode_enrichment, db
        )
    db.commit()

    for candidate in role.candidates:
        db.refresh(candidate)

    scoring_results = score_all_candidates(role, db)
    db.commit()

    return {"role_id": role_id, "enrichment": enrichment_results, "scoring": scoring_results}
