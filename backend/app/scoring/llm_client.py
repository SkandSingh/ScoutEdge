import json
import time

import groq
import pydantic
from google import genai
from google.genai import errors, types

from app.config import (
    GEMINI_API_KEY,
    GEMINI_API_KEY_FALLBACK,
    GEMINI_MODEL,
    GROQ_API_KEY,
    GROQ_MODEL,
)
from app.scoring.schema import CandidateAssessment

# Provider failures must not hold an entire candidate job for minutes. A single
# quick retry is enough for transient capacity errors before trying the next
# provider or returning an actionable error.
_MAX_ATTEMPTS_PER_KEY = 2
_RETRY_DELAY_SECONDS = 2
# The SDK has no timeout by default, so a stalled connection under heavy
# load can hang indefinitely instead of failing fast into our retry logic.
_REQUEST_TIMEOUT_MS = 15_000

_SYSTEM_INSTRUCTION = """You are screening a candidate's resume for a specific role. You are given:
- the role title and requirements (free text, may describe several distinct requirements)
- the candidate's raw resume text
- verified data pulled directly from the candidate's public profiles (GitHub and/or competitive
  programming platforms), where available -- this is ground truth, not something the candidate wrote

Break the requirements into distinct individual requirements and score the candidate 0-100 against
each one, citing concrete evidence for the score.

Cross-check claims made in the resume text against the verified profile data.
Only create an evidence_flag when evidence directly contradicts a claim or
when ownership is demonstrably wrong. The absence of a repository from a
limited GitHub sample, an empty README, or missing profile metadata is not
contradictory evidence and must be described as "not independently verified",
not as a mismatch. Treat structured relevant_project_evidence as stronger
evidence than a repository name alone. If verified data confirms or exceeds a
resume claim, that is a positive signal, not a flag.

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
manager could read standalone: lead with the candidate's single biggest strength for this specific
role, then their single biggest weakness or gap, citing concrete evidence for each rather than generic
praise or criticism. Write each evidence_flag as a full descriptive sentence, not a short label or slug.

Finally, give a hire_recommendation of exactly "Hire", "Maybe", or "Do Not Hire", plus a hire_reason
(1-2 sentences, standalone, citing the specific evidence that drove the call):
- "Do Not Hire" whenever there is a severe integrity flag (fabricated or misattributed ownership of
  achievements), or the candidate's verified fit for the requirements is clearly weak.
- "Hire" only when the candidate's fit is strong AND there is no unresolved integrity concern -- verified
  evidence can be an outright confirmation of the resume's claims, or (when no external profiles were
  provided at all) the resume content itself can be a sufficient basis, since absence of links is not
  penalized.
- "Maybe" for genuinely mixed or borderline cases: partial fit, minor unverified claims that are not
  outright fabrication, or meaningful gaps alongside real strengths.
The hire_recommendation must be consistent with overall_score -- low scores should not pair with "Hire",
and high scores should not pair with "Do Not Hire" absent an integrity flag driving that specific case.
"""

_JSON_SHAPE_INSTRUCTION = """Respond with ONLY valid JSON (no other text) matching exactly this shape:
{
  "overall_score": <int 0-100>,
  "summary": <string>,
  "requirement_scores": [{"requirement": <string>, "score": <int 0-100>, "evidence": <string>}],
  "evidence_flags": [<string>, ...],
  "hire_recommendation": <"Hire" | "Maybe" | "Do Not Hire">,
  "hire_reason": <string>
}
"""


def _gemini_keys() -> list[str]:
    return [key for key in (GEMINI_API_KEY, GEMINI_API_KEY_FALLBACK) if key]


def _build_prompt(role_title: str, requirements: str, resume_text: str, enrichments: list[dict]) -> str:
    enrichment_block = (
        json.dumps(enrichments, indent=2, default=str) if enrichments else "No verified profile data found."
    )
    return f"""Role: {role_title}

Requirements:
{requirements}

Candidate resume text:
{resume_text}

Verified external profile data:
{enrichment_block}
"""


def _try_gemini(prompt: str) -> dict | None:
    """Returns a result dict on success or definitive failure, or None if
    every configured Gemini key should be considered exhausted (caller
    should fall through to the next provider)."""
    keys = _gemini_keys()
    if not keys:
        return None

    config = types.GenerateContentConfig(
        system_instruction=_SYSTEM_INSTRUCTION,
        temperature=0.0,
        response_mime_type="application/json",
        response_schema=CandidateAssessment,
    )

    for key in keys:
        client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=_REQUEST_TIMEOUT_MS))
        response = None

        for attempt in range(_MAX_ATTEMPTS_PER_KEY):
            try:
                response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt, config=config)
                break
            except errors.ServerError:
                # Transient capacity error -- worth a short retry on the same key.
                if attempt < _MAX_ATTEMPTS_PER_KEY - 1:
                    time.sleep(_RETRY_DELAY_SECONDS)
            except errors.APIError:
                # Client-side error (auth, quota, bad request) -- retrying won't help.
                break

        if response is None:
            continue  # exhausted retries on this key -- try the next one, if any

        try:
            assessment = CandidateAssessment.model_validate_json(response.text)
        except (pydantic.ValidationError, ValueError) as exc:
            # Not a per-key problem (malformed response), so don't fall through either.
            return {"status": "error", "detail": str(exc)}

        return {"status": "ok", **assessment.model_dump()}

    # Every key exhausted its retries on a transient/capacity error -- signal
    # the caller to fall through to the next provider.
    return None


def _try_groq(prompt: str) -> dict:
    if not GROQ_API_KEY:
        return {"status": "error", "detail": "No providers configured or all providers failed"}

    try:
        client = groq.Groq(api_key=GROQ_API_KEY, timeout=_REQUEST_TIMEOUT_MS / 1000)
        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": _SYSTEM_INSTRUCTION + "\n" + _JSON_SHAPE_INSTRUCTION},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
    except groq.GroqError as exc:
        return {"status": "error", "detail": f"Groq fallback failed: {exc}"}

    try:
        assessment = CandidateAssessment.model_validate_json(response.choices[0].message.content)
    except (pydantic.ValidationError, ValueError) as exc:
        return {"status": "error", "detail": f"Groq fallback returned invalid response: {exc}"}

    return {"status": "ok", **assessment.model_dump()}


def score_candidate(role_title: str, requirements: str, resume_text: str, enrichments: list[dict]) -> dict:
    if not _gemini_keys() and not GROQ_API_KEY:
        return {"status": "error", "detail": "No LLM API key configured"}

    prompt = _build_prompt(role_title, requirements, resume_text, enrichments)

    gemini_result = _try_gemini(prompt)
    if gemini_result is not None:
        return gemini_result

    # Every Gemini key hit a transient/capacity error -- fall back to Groq (free tier).
    return _try_groq(prompt)
