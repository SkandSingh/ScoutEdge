import json
import time

import pydantic
from google import genai
from google.genai import errors, types

from app.config import GEMINI_API_KEY, GEMINI_API_KEY_FALLBACK, GEMINI_MODEL
from app.scoring.schema import CandidateAssessment

# Gemini's free-tier flash models return 503 "high demand" as live, real-time
# capacity throttling rather than a discrete outage -- observed flapping
# between failing and succeeding within seconds. A few short retries on a
# 5xx (ServerError) meaningfully improve the odds before giving up on a key.
_MAX_ATTEMPTS_PER_KEY = 3
_RETRY_DELAY_SECONDS = 4
# The SDK has no timeout by default, so a stalled connection under heavy
# load can hang indefinitely instead of failing fast into our retry logic.
_REQUEST_TIMEOUT_MS = 20_000

_SYSTEM_INSTRUCTION = """You are screening a candidate's resume for a specific role. You are given:
- the role title and requirements (free text, may describe several distinct requirements)
- the candidate's raw resume text
- verified data pulled directly from the candidate's public profiles (GitHub and/or competitive
  programming platforms), where available -- this is ground truth, not something the candidate wrote

Break the requirements into distinct individual requirements and score the candidate 0-100 against
each one, citing concrete evidence for the score.

Cross-check claims made in the resume text against the verified profile data. If the resume claims a
skill or level of expertise that the verified data does not support (e.g. resume claims "Python expert"
but no Python repos appear in the GitHub data), add a clear evidence_flag describing the mismatch. If
verified data confirms or exceeds a resume claim, that is a positive signal, not a flag -- flags are
only for claim/evidence mismatches or unverifiable/suspicious claims.

Weigh evidence_flags by severity when computing overall_score, and do not let strong raw stats offset a
severe flag:
- A severity-mismatch flag (candidate overstates their level, e.g. "expert" for someone with light
  practice) should reduce overall_score proportionally to the gap, not eliminate it.
- A severe integrity flag -- profiles that verifiably belong to a different, identifiable person, or
  other signs of fabricated ownership -- means the underlying achievements cannot be credited to this
  candidate at all. In that case overall_score must land low (single digits), regardless of how
  impressive the misattributed data looks, because the data no longer counts as evidence about this
  candidate. Per-requirement scores may still cite what the (unverified) data would suggest, but the
  evidence text for those requirements must state plainly that the ownership is unverified.

If no verified profile data was found for this candidate at all (no links, or links pointing to
nonexistent profiles), do not penalize the candidate for that alone -- score based on resume content
and note the absence factually in the summary.

Give an overall_score 0-100 reflecting overall fit for the role. Give a 3-5 sentence summary a hiring
manager could read standalone.
"""


def _api_keys() -> list[str]:
    return [key for key in (GEMINI_API_KEY, GEMINI_API_KEY_FALLBACK) if key]


def score_candidate(role_title: str, requirements: str, resume_text: str, enrichments: list[dict]) -> dict:
    keys = _api_keys()
    if not keys:
        return {"status": "error", "detail": "GEMINI_API_KEY not configured"}

    enrichment_block = (
        json.dumps(enrichments, indent=2, default=str) if enrichments else "No verified profile data found."
    )

    prompt = f"""Role: {role_title}

Requirements:
{requirements}

Candidate resume text:
{resume_text}

Verified external profile data:
{enrichment_block}
"""

    config = types.GenerateContentConfig(
        system_instruction=_SYSTEM_INSTRUCTION,
        temperature=0.0,
        response_mime_type="application/json",
        response_schema=CandidateAssessment,
    )

    last_error: Exception | None = None
    for key in keys:
        client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=_REQUEST_TIMEOUT_MS))
        response = None

        for attempt in range(_MAX_ATTEMPTS_PER_KEY):
            try:
                response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt, config=config)
                break
            except errors.ServerError as exc:
                # Transient capacity error -- worth a short retry on the same key.
                last_error = exc
                if attempt < _MAX_ATTEMPTS_PER_KEY - 1:
                    time.sleep(_RETRY_DELAY_SECONDS)
            except errors.APIError as exc:
                # Client-side error (auth, quota, bad request) -- retrying won't help.
                last_error = exc
                break

        if response is None:
            continue  # exhausted retries on this key -- try the next one, if any

        try:
            assessment = CandidateAssessment.model_validate_json(response.text)
        except (pydantic.ValidationError, ValueError) as exc:
            # Not a per-key problem (malformed response), so don't retry with another key.
            return {"status": "error", "detail": str(exc)}

        return {"status": "ok", **assessment.model_dump()}

    return {"status": "error", "detail": f"All configured API keys failed. Last error: {last_error}"}
