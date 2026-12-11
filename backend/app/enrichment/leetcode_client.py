import httpx

LEETCODE_API = "https://leetcode.com/graphql"

_QUERY = """
query getUserProfile($username: String!) {
  matchedUser(username: $username) {
    username
    submitStats: submitStatsGlobal {
      acSubmissionNum {
        difficulty
        count
      }
    }
    profile {
      ranking
      reputation
    }
  }
}
"""


def fetch_leetcode_enrichment(username: str) -> dict:
    """Best-effort, unofficial LeetCode enrichment.

    LeetCode has no official public API. This hits the same GraphQL
    endpoint leetcode.com's own frontend uses, read-only, no auth
    bypass, low volume. Only called when ENABLE_LEETCODE is set --
    see app/config.py.
    """
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                LEETCODE_API,
                json={"query": _QUERY, "variables": {"username": username}},
                headers={"Content-Type": "application/json", "Referer": "https://leetcode.com"},
            )
    except httpx.HTTPError as exc:
        return {"status": "error", "detail": str(exc)}

    if resp.status_code != 200:
        return {"status": "unavailable", "detail": f"HTTP {resp.status_code}"}

    try:
        data = resp.json()
    except ValueError as exc:
        return {"status": "error", "detail": f"Invalid LeetCode response: {exc}"}
    matched = (data.get("data") or {}).get("matchedUser")
    if not matched:
        return {"status": "not_found"}

    counts = {
        entry.get("difficulty"): entry.get("count")
        for entry in (matched.get("submitStats") or {}).get("acSubmissionNum", [])
    }
    profile = matched.get("profile") or {}

    return {
        "status": "ok",
        "username": matched.get("username"),
        "solved_easy": counts.get("Easy"),
        "solved_medium": counts.get("Medium"),
        "solved_hard": counts.get("Hard"),
        "solved_total": counts.get("All"),
        "ranking": profile.get("ranking"),
    }
