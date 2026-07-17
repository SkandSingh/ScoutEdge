from urllib.parse import urlparse

PLATFORM_DOMAINS = {
    "github": ["github.com"],
    "codeforces": ["codeforces.com"],
    "codewars": ["codewars.com"],
    "topcoder": ["topcoder.com"],
    "leetcode": ["leetcode.com"],
    "hackerrank": ["hackerrank.com"],
    "linkedin": ["linkedin.com"],
}


def classify_link(url: str) -> str:
    normalized = url.strip().lower()
    if "://" not in normalized:
        normalized = "http://" + normalized

    host = urlparse(normalized).netloc
    if host.startswith("www."):
        host = host[4:]

    for platform, domains in PLATFORM_DOMAINS.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return platform

    return "portfolio_or_other"
