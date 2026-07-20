import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
# Optional second key (e.g. from another Google account) tried if the
# primary key hits a rate limit or capacity error.
GEMINI_API_KEY_FALLBACK = os.environ.get("GEMINI_API_KEY_FALLBACK", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")

# LeetCode has no official public API for arbitrary user lookups --
# this client uses an unofficial endpoint and is off by default.
# Set to "true" in .env to opt in.
ENABLE_LEETCODE = os.environ.get("ENABLE_LEETCODE", "false").lower() == "true"
