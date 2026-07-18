import json

import pydantic
from google import genai
from google.genai import errors, types

from app.config import GEMINI_API_KEY, GEMINI_MODEL
from app.scoring.schema import CandidateAssessment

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

If no verified profile data was found for this candidate at all (no links, or links pointing to
nonexistent profiles), do not penalize the candidate for that alone -- score based on resume content
and note the absence factually in the summary.

Give an overall_score 0-100 reflecting overall fit for the role. Give a 3-5 sentence summary a hiring
manager could read standalone.
"""


def score_candidate(role_title: str, requirements: str, resume_text: str, enrichments: list[dict]) -> dict:
    if not GEMINI_API_KEY:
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

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=_SYSTEM_INSTRUCTION,
                temperature=0.1,
                response_mime_type="application/json",
                response_schema=CandidateAssessment,
            ),
        )
        assessment = CandidateAssessment.model_validate_json(response.text)
    except (errors.APIError, pydantic.ValidationError, ValueError) as exc:
        return {"status": "error", "detail": str(exc)}

    return {"status": "ok", **assessment.model_dump()}
