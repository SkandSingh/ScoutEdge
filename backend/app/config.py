import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

# LeetCode and HackerRank have no official public API for arbitrary
# user lookups -- these clients use unofficial/internal endpoints and
# are off by default. Set to "true" in .env to opt in.
ENABLE_LEETCODE = os.environ.get("ENABLE_LEETCODE", "false").lower() == "true"
ENABLE_HACKERRANK = os.environ.get("ENABLE_HACKERRANK", "false").lower() == "true"
