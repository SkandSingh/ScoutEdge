import httpx

CODEFORCES_API = "https://codeforces.com/api"

_DIFFICULTY_BUCKETS = [
    ("<1200", 1200),
    ("1200-1599", 1600),
    ("1600-1999", 2000),
    ("2000-2399", 2400),
]


def _bucket_for_rating(rating: int | None) -> str:
    if rating is None:
        return "unrated"
    for label, ceiling in _DIFFICULTY_BUCKETS:
        if rating < ceiling:
            return label
    return "2400+"


def fetch_codeforces_enrichment(handle: str) -> dict:
    try:
        with httpx.Client(timeout=15.0) as client:
            info_resp = client.get(f"{CODEFORCES_API}/user.info", params={"handles": handle})
            info_resp.raise_for_status()
            info_json = info_resp.json()
            if info_json.get("status") != "OK":
                return {"status": "not_found"}
            profile = info_json["result"][0]

            status_resp = client.get(
                f"{CODEFORCES_API}/user.status",
                params={"handle": handle, "from": 1, "count": 10000},
            )
            status_resp.raise_for_status()
            status_json = status_resp.json()
            submissions = status_json.get("result", []) if status_json.get("status") == "OK" else []
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        return {"status": "error", "detail": str(exc)}

    solved_ratings: dict[str, int | None] = {}
    for sub in submissions:
        if sub.get("verdict") != "OK":
            continue
        problem = sub.get("problem", {})
        key = f"{problem.get('contestId')}{problem.get('index')}"
        if key not in solved_ratings:
            solved_ratings[key] = problem.get("rating")

    buckets = {label: 0 for label, _ in _DIFFICULTY_BUCKETS}
    buckets.update({"unrated": 0, "2400+": 0})
    for rating in solved_ratings.values():
        buckets[_bucket_for_rating(rating)] += 1

    return {
        "status": "ok",
        "handle": profile.get("handle"),
        "rating": profile.get("rating"),
        "max_rating": profile.get("maxRating"),
        "rank": profile.get("rank"),
        "max_rank": profile.get("maxRank"),
        "contribution": profile.get("contribution"),
        "problems_solved": len(solved_ratings),
        "solved_by_difficulty": buckets,
    }
