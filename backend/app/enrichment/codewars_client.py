import httpx

CODEWARS_API = "https://www.codewars.com/api/v1/users"


def fetch_codewars_enrichment(username: str) -> dict:
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"{CODEWARS_API}/{username}")
    except httpx.HTTPError as exc:
        return {"status": "error", "detail": str(exc)}

    if resp.status_code == 404:
        return {"status": "not_found"}
    if resp.status_code != 200:
        return {"status": "unavailable", "detail": f"HTTP {resp.status_code}"}

    try:
        data = resp.json()
    except ValueError as exc:
        return {"status": "error", "detail": f"Invalid Codewars response: {exc}"}
    ranks = data.get("ranks") or {}
    overall = ranks.get("overall") or {}
    languages = ranks.get("languages") or {}
    challenges = data.get("codeChallenges") or {}

    return {
        "status": "ok",
        "username": data.get("username"),
        "honor": data.get("honor"),
        "overall_rank": overall.get("name"),
        "overall_score": overall.get("score"),
        "languages_ranked": sorted(languages.keys()),
        "kata_completed": challenges.get("totalCompleted"),
        "kata_authored": challenges.get("totalAuthored"),
    }
