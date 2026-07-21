from typing import Literal

from pydantic import BaseModel, Field


class RequirementScore(BaseModel):
    requirement: str
    score: int = Field(ge=0, le=100)
    evidence: str


class CandidateAssessment(BaseModel):
    overall_score: int = Field(ge=0, le=100)
    summary: str
    requirement_scores: list[RequirementScore]
    evidence_flags: list[str]
    hire_recommendation: Literal["Hire", "Maybe", "Do Not Hire"]
    hire_reason: str
