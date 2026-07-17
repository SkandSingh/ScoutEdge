import httpx

HACKERRANK_BASE = "https://www.hackerrank.com/rest"


def fetch_hackerrank_enrichment(username: str) -> dict:
    """Best-effort HackerRank enrichment via the same internal REST
    endpoints HackerRank's own public profile page calls (no official
    public API exists for arbitrary user lookups). Read-only, no auth
    bypass. Only called when ENABLE_HACKERRANK is set -- see
    app/config.py.
    """
    try:
        with httpx.Client(timeout=15.0) as client:
            profile_resp = client.get(f"{HACKERRANK_BASE}/contests/master/hackers/{username}/profile")
            if profile_resp.status_code == 404:
                return {"status": "not_found"}
            if profile_resp.status_code != 200:
                return {"status": "unavailable", "detail": f"HTTP {profile_resp.status_code}"}
            profile = (profile_resp.json() or {}).get("model") or {}

            badges_resp = client.get(f"{HACKERRANK_BASE}/hackers/{username}/badges")
            badges = (badges_resp.json() or {}).get("models", []) if badges_resp.status_code == 200 else []
    except (httpx.HTTPError, ValueError) as exc:
        return {"status": "error", "detail": str(exc)}

    return {
        "status": "ok",
        "username": profile.get("username"),
        "level": profile.get("level"),
        "country": profile.get("country"),
        "badge_count": len(badges),
        "badges": [
            {"name": b.get("badge_name"), "stars": b.get("stars")}
            for b in badges
        ],
    }
