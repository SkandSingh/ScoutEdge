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
