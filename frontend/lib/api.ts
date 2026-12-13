export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8001";

export type LinkOut = {
  url: string;
  platform: string;
};

export type HireRecommendation = "Hire" | "Maybe" | "Do Not Hire";

export type RankingCandidate = {
  candidate_id: number;
  filename: string;
  status: string;
  overall_score: number | null;
  summary: string | null;
  hire_recommendation: HireRecommendation | null;
  hire_reason: string | null;
  links: LinkOut[];
  processing_status?: string;
  processing_stage?: string | null;
  processing_progress?: number | null;
  processing_error?: string | null;
  requirement_scores?: RequirementScore[] | null;
  evidence_flags?: string[] | null;
};

export type RankingResponse = {
  role_id: number;
  title: string;
  requirements: string;
  candidates: RankingCandidate[];
};

export type RoleProcessResponse = {
  role_id: number;
  status: string;
  candidate_ids?: number[];
};

export type RequirementScore = {
  requirement: string;
  score: number;
  evidence: string;
};

export type Assessment = {
  status: string;
  overall_score: number | null;
  summary: string | null;
  requirement_scores: RequirementScore[] | null;
  evidence_flags: string[] | null;
  hire_recommendation: HireRecommendation | null;
  hire_reason: string | null;
  detail: string | null;
};

export type Enrichment = {
  platform: string;
  status: string;
  data: Record<string, unknown>;
};

export type CandidateDetail = {
  candidate_id: number;
  filename: string;
  links: LinkOut[];
  enrichments: Enrichment[];
  assessment: Assessment | null;
};

export async function fetchRanking(roleId: number): Promise<RankingResponse> {
  const res = await fetch(`${API_BASE}/roles/${roleId}/ranking`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to load ranking (${res.status})`);
  }
  return res.json();
}

export async function fetchCandidateDetail(roleId: number, candidateId: number): Promise<CandidateDetail> {
  const res = await fetch(`${API_BASE}/roles/${roleId}/candidates/${candidateId}/detail`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to load candidate detail (${res.status})`);
  }
  return res.json();
}

export async function startRoleProcessing(roleId: number): Promise<RoleProcessResponse> {
  const res = await fetch(`${API_BASE}/roles/${roleId}/process`, { method: "POST" });
  if (!res.ok) {
    throw new Error(`Failed to start candidate processing (${res.status})`);
  }
  return res.json();
}
