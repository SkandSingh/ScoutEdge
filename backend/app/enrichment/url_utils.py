from urllib.parse import urlparse


def _path_segments(url: str) -> list[str]:
    normalized = url.strip()
    if "://" not in normalized:
        normalized = "http://" + normalized

    path = urlparse(normalized).path.strip("/")
    return path.split("/") if path else []


def extract_first_path_segment(url: str) -> str | None:
    """Pull the username out of a URL where it's always the first
    segment, e.g. github.com/<user> or github.com/<user>/<repo> -- a
    resume might link a specific repo rather than the profile root.
    """
    segments = _path_segments(url)
    return segments[0] if segments else None


def extract_last_path_segment(url: str) -> str | None:
    """Pull the username/handle out of a profile URL.

    Works for codeforces.com/profile/<handle>, codewars.com/users/<user>,
    topcoder.com/members/<handle>, leetcode.com/<user>, and
    hackerrank.com/<user> alike, since they all end with the identifier
    as the final path segment.
    """
    segments = _path_segments(url)
    return segments[-1] if segments else None
