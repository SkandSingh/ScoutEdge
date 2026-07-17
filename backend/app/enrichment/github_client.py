from urllib.parse import urlparse

import httpx

from app.config import GITHUB_TOKEN

GITHUB_API = "https://api.github.com"


def extract_github_username(url: str) -> str | None:
    normalized = url.strip()
    if "://" not in normalized:
        normalized = "http://" + normalized

    path = urlparse(normalized).path.strip("/")
    if not path:
        return None

    username = path.split("/")[0]
    return username or None


def _headers() -> dict:
    headers = {"Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


def fetch_github_enrichment(username: str) -> dict:
    """Pull public profile + repo signal for a GitHub username.

    Never raises -- a missing profile, a rate limit, or a network error
    all come back as a {"status": ...} dict so one bad candidate link
    can't take down enrichment for the rest of the batch.
    """
    try:
        with httpx.Client(headers=_headers(), timeout=15.0) as client:
            profile_resp = client.get(f"{GITHUB_API}/users/{username}")
            if profile_resp.status_code == 404:
                return {"status": "not_found"}
            if profile_resp.status_code == 403:
                return {"status": "rate_limited", "detail": profile_resp.text[:300]}
            profile_resp.raise_for_status()
            profile = profile_resp.json()

            repos_resp = client.get(
                f"{GITHUB_API}/users/{username}/repos",
                params={"sort": "pushed", "per_page": 100, "type": "owner"},
            )
            if repos_resp.status_code == 403:
                return {"status": "rate_limited", "detail": repos_resp.text[:300]}
            repos_resp.raise_for_status()
            repos = repos_resp.json()
    except httpx.HTTPError as exc:
        return {"status": "error", "detail": str(exc)}

    languages: dict[str, int] = {}
    for repo in repos:
        lang = repo.get("language")
        if lang:
            languages[lang] = languages.get(lang, 0) + 1

    top_repos = [
        {
            "name": repo["name"],
            "description": repo.get("description"),
            "language": repo.get("language"),
            "stars": repo.get("stargazers_count", 0),
            "forks": repo.get("forks_count", 0),
            "pushed_at": repo.get("pushed_at"),
            "fork": repo.get("fork", False),
            "url": repo.get("html_url"),
        }
        for repo in sorted(repos, key=lambda r: r.get("stargazers_count", 0), reverse=True)[:10]
    ]

    return {
        "status": "ok",
        "username": profile.get("login"),
        "name": profile.get("name"),
        "bio": profile.get("bio"),
        "public_repos": profile.get("public_repos"),
        "followers": profile.get("followers"),
        "account_created_at": profile.get("created_at"),
        "total_stars": sum(r.get("stargazers_count", 0) for r in repos),
        "non_fork_repo_count": sum(1 for r in repos if not r.get("fork")),
        "languages_used": sorted(languages.keys()),
        "top_repos": top_repos,
    }
