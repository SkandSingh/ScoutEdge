import httpx

TOPCODER_API = "https://api.topcoder.com/v5/members"


def fetch_topcoder_enrichment(handle: str) -> dict:
    """Best-effort TopCoder enrichment.

    NOTE: as of writing this, api.topcoder.com returned 503 for every
    endpoint tried (v3 and v5 alike), consistent with other reports of
    TopCoder platform instability -- this client could not be verified
    against a live response. Every field access goes through .get() so
    an outage or schema drift degrades to a clean status dict instead
    of crashing the rest of the enrichment pipeline; revisit once the
    API is confirmed reachable again.
    """
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"{TOPCODER_API}/{handle}")
    except httpx.HTTPError as exc:
        return {"status": "error", "detail": str(exc)}

    if resp.status_code == 404:
        return {"status": "not_found"}
    if resp.status_code != 200:
        return {"status": "unavailable", "detail": f"HTTP {resp.status_code}"}

    try:
        data = resp.json()
    except ValueError:
        return {"status": "unavailable", "detail": "non-JSON response"}

    member = data.get("result", data) if isinstance(data, dict) else {}
    max_rating = member.get("maxRating") or {}

    return {
        "status": "ok",
        "handle": member.get("handle"),
        "max_rating": max_rating.get("rating"),
        "max_rating_track": max_rating.get("track"),
        "wins": member.get("wins"),
        "country": member.get("competitionCountryCode"),
    }
