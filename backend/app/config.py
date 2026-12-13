import os

from dotenv import load_dotenv

load_dotenv()


def _positive_int(name: str, default: int) -> int:
    """Read a positive integer setting without making a bad deployment env fatal."""
    try:
        return max(1, int(os.environ.get(name, default)))
    except ValueError:
        return default

DATABASE_URL = os.environ.get("DATABASE_URL", "")
# Comma-separated browser origins allowed to call the public API. Keep the
# localhost origin for development; set the deployed frontend URL in Render.
ALLOWED_ORIGINS = tuple(
    origin.strip().rstrip("/")
    for origin in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
) or ("http://localhost:3000",)
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
# Optional second key (e.g. from another Google account) tried if the
# primary key hits a rate limit or capacity error.
GEMINI_API_KEY_FALLBACK = os.environ.get("GEMINI_API_KEY_FALLBACK", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")

# Free-tier fallback used only if every configured Gemini key fails.
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")

# LeetCode has no official public API for arbitrary user lookups --
# this client uses an unofficial endpoint and is off by default.
# Set to "true" in .env to opt in.
ENABLE_LEETCODE = os.environ.get("ENABLE_LEETCODE", "false").lower() == "true"

# Bounded concurrency keeps batch processing fast without exhausting GitHub,
# coding-platform, LLM, or database quotas. They can be tuned per deployment.
CANDIDATE_PROCESSING_CONCURRENCY = _positive_int("CANDIDATE_PROCESSING_CONCURRENCY", 3)
PDF_PARSING_CONCURRENCY = _positive_int("PDF_PARSING_CONCURRENCY", 4)
ENRICHMENT_CONCURRENCY = _positive_int("ENRICHMENT_CONCURRENCY", 6)
SCORING_CONCURRENCY = _positive_int("SCORING_CONCURRENCY", 2)

# A database-backed lease prevents two web workers from processing the same
# candidate during a rolling deploy. Active jobs refresh this heartbeat while
# they run; another worker only retries a job after the lease becomes stale.
PROCESSING_LEASE_SECONDS = _positive_int("PROCESSING_LEASE_SECONDS", 120)
PROCESSING_RECOVERY_INTERVAL_SECONDS = _positive_int(
    "PROCESSING_RECOVERY_INTERVAL_SECONDS", 20
)

# Public-service safeguards. Tune these in the deployment environment when
# traffic or provider quotas require stricter limits.
MAX_UPLOAD_BYTES = _positive_int("MAX_UPLOAD_BYTES", 10 * 1024 * 1024)
READ_REQUESTS_PER_MINUTE = _positive_int("READ_REQUESTS_PER_MINUTE", 120)
WRITE_REQUESTS_PER_MINUTE = _positive_int("WRITE_REQUESTS_PER_MINUTE", 20)
