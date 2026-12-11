"""GitHub profile enrichment with repository-level project evidence.

The GitHub profile endpoint alone cannot establish what a personal project
does.  This module therefore inspects a small, bounded set of owned public
repositories and returns attributable README/topic/dependency evidence instead
of guessing from a repository name or star count.
"""

from __future__ import annotations

import concurrent.futures
import re
from collections.abc import Iterable

import httpx

from app.config import GITHUB_TOKEN
from app.enrichment.url_utils import extract_first_path_segment

GITHUB_API = "https://api.github.com"
_TIMEOUT_SECONDS = 15.0
# Anonymous GitHub API access is limited to 60 requests per hour. Keep its
# inspection budget intentionally small; an authenticated token can inspect a
# broader (still bounded) project set.
_MAX_REPOSITORY_PAGES = 3 if GITHUB_TOKEN else 1
_EVIDENCE_REPOSITORIES = 12 if GITHUB_TOKEN else 4
_DEPENDENCY_REPOSITORIES = 5 if GITHUB_TOKEN else 1
_README_LIMIT = 12_000
_DEPENDENCY_FILES = ("requirements.txt", "pyproject.toml", "package.json", "Pipfile", "poetry.lock")

# These are concrete implementation terms, not vague project-name guesses.
# A repository is labelled RAG-related only when a term is found in public
# source metadata, README text, or dependency content.
_RAG_PATTERNS: dict[str, re.Pattern[str]] = {
    "retrieval-augmented generation": re.compile(r"retrieval[-\s]augmented generation", re.I),
    "RAG": re.compile(r"\brag\b", re.I),
    "semantic search": re.compile(r"semantic search", re.I),
    "vector search": re.compile(r"vector[-\s]search", re.I),
    "vector database": re.compile(r"vector[-\s]database", re.I),
    "embeddings": re.compile(r"\bembeddings?\b", re.I),
    "LangChain": re.compile(r"\blangchain\b", re.I),
    "LlamaIndex": re.compile(r"\bllama[ _-]?index\b", re.I),
    "Chroma": re.compile(r"\bchromadb?\b|\bchroma\b", re.I),
    "FAISS": re.compile(r"\bfaiss\b", re.I),
    "Pinecone": re.compile(r"\bpinecone\b", re.I),
    "Weaviate": re.compile(r"\bweaviate\b", re.I),
    "Qdrant": re.compile(r"\bqdrant\b", re.I),
    "Milvus": re.compile(r"\bmilvus\b", re.I),
}
_STRONG_RAG_SIGNALS = frozenset(_RAG_PATTERNS) - {"embeddings"}

extract_github_username = extract_first_path_segment


def _headers(*, raw: bool = False) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


def _safe_json(response: httpx.Response) -> dict | list:
    try:
        return response.json()
    except ValueError as exc:
        raise httpx.DecodingError("GitHub returned invalid JSON", request=response.request) from exc


def _get_repositories(client: httpx.Client, username: str) -> list[dict]:
    repositories: list[dict] = []
    for page in range(1, _MAX_REPOSITORY_PAGES + 1):
        response = client.get(
            f"{GITHUB_API}/users/{username}/repos",
            params={"sort": "pushed", "direction": "desc", "per_page": 100, "page": page, "type": "owner"},
        )
        if response.status_code == 403:
            raise PermissionError(response.text[:300])
        response.raise_for_status()
        page_repositories = _safe_json(response)
        if not isinstance(page_repositories, list):
            break
        repositories.extend(item for item in page_repositories if isinstance(item, dict))
        if len(page_repositories) < 100:
            break
    return repositories


def _repository_signal_text(repository: dict) -> str:
    topics = repository.get("topics") or []
    return "\n".join(
        str(value or "")
        for value in (repository.get("name"), repository.get("description"), " ".join(topics))
    )


def _signal_names(text: str) -> list[str]:
    signals: list[str] = []
    for label, pattern in _RAG_PATTERNS.items():
        for match in pattern.finditer(text):
            # Do not turn a README statement such as "not embeddings" or
            # "without LangChain" into positive project evidence.
            context = text[max(0, match.start() - 36) : min(len(text), match.end() + 20)]
            if re.search(r"\b(?:no|not|without|instead of|rather than)\b", context, re.I):
                continue
            signals.append(label)
            break
    return signals


def _normalise_identifier(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _is_rag_project(signals: list[str]) -> bool:
    """Require more than a lone generic word such as 'embeddings'."""
    return bool(set(signals) & _STRONG_RAG_SIGNALS) or len(set(signals)) >= 2


def _resume_project_names(resume_text: str, username: str) -> set[str]:
    """Find explicitly linked or named GitHub projects in a resume.

    A direct GitHub repository URL is high-confidence. An exact repository
    name written in a resume is weaker but still useful for deciding which
    README to inspect; it is never treated as proof of a technical claim.
    """
    if not resume_text:
        return set()
    username_pattern = re.escape(username)
    matches = re.findall(
        rf"github\.com/{username_pattern}/([A-Za-z0-9_.-]+)", resume_text, flags=re.IGNORECASE
    )
    return {_normalise_identifier(match) for match in matches}


def _resume_mentions_repository_name(resume_text: str, repository_name: str) -> bool:
    """Match a distinctive repository name written as a resume project title."""
    if len(_normalise_identifier(repository_name)) < 6:
        return False
    tokens = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z]|$)|\d+", repository_name)
    if not tokens:
        tokens = [repository_name]
    pattern = r"(?<![A-Za-z0-9])" + r"[\s_-]*".join(map(re.escape, tokens)) + r"(?![A-Za-z0-9])"
    return bool(re.search(pattern, resume_text, flags=re.IGNORECASE))


def _candidate_repositories(
    repositories: Iterable[dict],
    mentioned_projects: set[str] | None = None,
    resume_text: str = "",
) -> list[dict]:
    """Prefer explicit technical signal and active owned projects over stars."""
    mentioned_projects = mentioned_projects or set()
    scored: list[tuple[int, int, str, dict]] = []
    for repository in repositories:
        if repository.get("fork") or repository.get("archived"):
            continue
        signal_count = len(_signal_names(_repository_signal_text(repository)))
        description_score = 1 if repository.get("description") else 0
        activity = str(repository.get("pushed_at") or "")
        repository_name = str(repository.get("name") or "")
        name_match = (
            _normalise_identifier(repository_name) in mentioned_projects
            or _resume_mentions_repository_name(resume_text, repository_name)
        )
        # Signal first, then useful metadata and recency. Stars are deliberately
        # not the principal ranking factor for personal portfolio projects.
        score = signal_count * 100 + description_score * 10 + (1_000 if name_match else 0)
        scored.append((score, int(repository.get("stargazers_count") or 0), activity, repository))

    scored.sort(key=lambda item: (item[0], item[2], item[1]), reverse=True)
    return [item[3] for item in scored[:_EVIDENCE_REPOSITORIES]]


def _read_content(client: httpx.Client, url: str) -> str:
    response = client.get(url, headers=_headers(raw=True))
    if response.status_code in (404, 409):
        return ""
    if response.status_code == 403:
        return ""
    response.raise_for_status()
    return response.text[:_README_LIMIT]


def _extract_evidence_snippets(text: str) -> list[str]:
    snippets: list[str] = []
    for line in text.splitlines():
        normalized = " ".join(line.strip().split())
        if len(normalized) < 12 or not _signal_names(normalized):
            continue
        snippets.append(normalized[:280])
        if len(snippets) == 3:
            break
    return snippets


def _inspect_repository(
    repository: dict,
    *,
    include_dependencies: bool = False,
    mentioned_projects: set[str] | None = None,
    resume_text: str = "",
) -> dict:
    owner = (repository.get("owner") or {}).get("login")
    name = repository.get("name")
    if not owner or not name:
        return {}

    base_url = f"{GITHUB_API}/repos/{owner}/{name}"
    try:
        with httpx.Client(headers=_headers(), timeout=_TIMEOUT_SECONDS, follow_redirects=True) as client:
            readme = _read_content(client, f"{base_url}/readme")
            languages_response = client.get(f"{base_url}/languages")
            languages = _safe_json(languages_response) if languages_response.status_code == 200 else {}

            dependency_text = ""
            if include_dependencies:
                # Fetch dependency files only for the most likely repository
                # candidates. This keeps the GitHub request budget bounded.
                for filename in _DEPENDENCY_FILES:
                    content = _read_content(client, f"{base_url}/contents/{filename}")
                    if content:
                        dependency_text += "\n" + content
    except (httpx.HTTPError, ValueError):
        return {}

    metadata_text = _repository_signal_text(repository)
    verified_text = "\n".join((metadata_text, readme, dependency_text))
    rag_signals = _signal_names(verified_text)
    evidence = _extract_evidence_snippets(readme) + _extract_evidence_snippets(dependency_text)
    topics = [str(topic) for topic in (repository.get("topics") or [])]

    name_key = _normalise_identifier(str(name))
    return {
        "name": name,
        "url": repository.get("html_url"),
        "description": repository.get("description"),
        "topics": topics,
        "languages": sorted(languages.keys()) if isinstance(languages, dict) else [],
        "rag_evidence": rag_signals,
        "is_rag_project": _is_rag_project(rag_signals),
        "evidence_snippets": evidence[:4],
        "confidence": "high" if rag_signals and evidence else "medium" if rag_signals else "low",
        "resume_project_match": (
            name_key in (mentioned_projects or set())
            or _resume_mentions_repository_name(resume_text, str(name))
        ),
    }


def fetch_github_enrichment(username: str, resume_text: str = "") -> dict:
    """Return public profile signal plus bounded, attributable project evidence.

    This function stays synchronous for compatibility with older endpoints;
    candidate processing runs it off the FastAPI event loop in a worker thread.
    """
    try:
        with httpx.Client(headers=_headers(), timeout=_TIMEOUT_SECONDS, follow_redirects=True) as client:
            profile_response = client.get(f"{GITHUB_API}/users/{username}")
            if profile_response.status_code == 404:
                return {"status": "not_found"}
            if profile_response.status_code == 403:
                return {"status": "rate_limited", "detail": profile_response.text[:300]}
            profile_response.raise_for_status()
            profile = _safe_json(profile_response)
            if not isinstance(profile, dict):
                return {"status": "error", "detail": "GitHub returned an unexpected profile response"}
            repositories = _get_repositories(client, username)
    except PermissionError as exc:
        return {"status": "rate_limited", "detail": str(exc)}
    except (httpx.HTTPError, ValueError) as exc:
        return {"status": "error", "detail": str(exc)[:500]}

    languages: dict[str, int] = {}
    for repository in repositories:
        language = repository.get("language")
        if language:
            languages[language] = languages.get(language, 0) + 1

    mentioned_projects = _resume_project_names(resume_text, username)
    candidates = _candidate_repositories(repositories, mentioned_projects, resume_text)
    # README and dependency lookups happen concurrently, but the number is
    # deliberately capped to preserve GitHub quota and batch responsiveness.
    evidence_repositories = candidates[:_EVIDENCE_REPOSITORIES]
    relevant_projects: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        futures = [
            executor.submit(
                _inspect_repository,
                repository,
                include_dependencies=index < _DEPENDENCY_REPOSITORIES,
                mentioned_projects=mentioned_projects,
                resume_text=resume_text,
            )
            for index, repository in enumerate(evidence_repositories)
        ]
        for future in futures:
            try:
                evidence = future.result()
            except Exception:
                # One repository must not discard profile evidence from the
                # rest of the candidate's public projects.
                continue
            # Keep a resume-matched repository visible even when its public
            # files contain no RAG terms. That is an "unverified" result, not
            # evidence that the candidate has no such project.
            if evidence and (evidence.get("is_rag_project") or evidence.get("resume_project_match")):
                relevant_projects.append(evidence)

    top_repositories = sorted(
        (repository for repository in repositories if not repository.get("fork")),
        key=lambda repository: int(repository.get("stargazers_count") or 0),
        reverse=True,
    )[:10]
    top_repos = [
        {
            "name": repository.get("name"),
            "description": repository.get("description"),
            "language": repository.get("language"),
            "stars": repository.get("stargazers_count", 0),
            "forks": repository.get("forks_count", 0),
            "pushed_at": repository.get("pushed_at"),
            "fork": repository.get("fork", False),
            "url": repository.get("html_url"),
        }
        for repository in top_repositories
    ]

    return {
        "status": "ok",
        "username": profile.get("login"),
        "name": profile.get("name"),
        "bio": profile.get("bio"),
        "public_repos": profile.get("public_repos"),
        "followers": profile.get("followers"),
        "account_created_at": profile.get("created_at"),
        "total_stars": sum(int(repository.get("stargazers_count") or 0) for repository in repositories),
        "non_fork_repo_count": sum(1 for repository in repositories if not repository.get("fork")),
        "languages_used": sorted(languages.keys()),
        "top_repos": top_repos,
        "relevant_project_evidence": relevant_projects,
        "evidence_checked_repositories": [repository.get("name") for repository in evidence_repositories],
    }
