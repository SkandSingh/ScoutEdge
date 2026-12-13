"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchCandidateDetail, type CandidateDetail, type HireRecommendation, type RankingCandidate } from "@/lib/api";

const HIRE_STYLES: Record<HireRecommendation, string> = {
  Hire: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400",
  Maybe: "bg-amber-500/15 text-amber-700 dark:text-amber-400",
  "Do Not Hire": "bg-rose-500/15 text-rose-700 dark:text-rose-400",
};

function HireBadge({ recommendation }: { recommendation: HireRecommendation }) {
  return (
    <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold ${HIRE_STYLES[recommendation]}`}>
      {recommendation}
    </span>
  );
}

const PLATFORM_STYLES: Record<string, { label: string; className: string }> = {
  github: { label: "GitHub", className: "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900" },
  codeforces: { label: "Codeforces", className: "bg-blue-600 text-white" },
  codewars: { label: "Codewars", className: "bg-red-600 text-white" },
  topcoder: { label: "TopCoder", className: "bg-purple-600 text-white" },
  leetcode: { label: "LeetCode", className: "bg-amber-500 text-white" },
  hackerrank: { label: "HackerRank", className: "bg-emerald-600 text-white" },
  linkedin: { label: "LinkedIn", className: "bg-sky-600 text-white" },
  portfolio_or_other: { label: "Other", className: "bg-zinc-400 text-white dark:bg-zinc-600" },
};

function platformStyle(platform: string) {
  return PLATFORM_STYLES[platform] ?? { label: platform, className: "bg-zinc-400 text-white dark:bg-zinc-600" };
}

function scoreTone(score: number | null): { ring: string; text: string } {
  if (score === null) return { ring: "#9ca3af", text: "text-foreground-muted" };
  if (score >= 75) return { ring: "#10b981", text: "text-emerald-600 dark:text-emerald-400" };
  if (score >= 50) return { ring: "#f59e0b", text: "text-amber-600 dark:text-amber-400" };
  return { ring: "#f43f5e", text: "text-rose-600 dark:text-rose-400" };
}

function ScoreRing({ score, status }: { score: number | null; status: string }) {
  const radius = 20;
  const circumference = 2 * Math.PI * radius;
  const pct = score ?? 0;
  const offset = circumference * (1 - pct / 100);
  const tone = scoreTone(score);

  return (
    <div className="relative flex h-12 w-12 shrink-0 items-center justify-center">
      <svg className="h-12 w-12 -rotate-90" viewBox="0 0 48 48">
        <circle cx="24" cy="24" r={radius} fill="none" stroke="currentColor" strokeWidth="4" className="text-surface-muted" />
        {score !== null && (
          <circle
            cx="24"
            cy="24"
            r={radius}
            fill="none"
            stroke={tone.ring}
            strokeWidth="4"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
          />
        )}
      </svg>
      <span className={`absolute text-[13px] font-semibold ${tone.text}`}>
        {score !== null ? score : status === "error" ? "!" : "-"}
      </span>
    </div>
  );
}

function SummaryText({ summary }: { summary: string }) {
  const [expanded, setExpanded] = useState(false);
  const isLong = summary.length > 200;

  return (
    <div className="mt-1">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-foreground-muted">Summary</p>
      <p
        className={`mt-0.5 text-sm leading-relaxed text-foreground-muted ${expanded ? "" : "line-clamp-3"}`}
      >
        {summary}
      </p>
      {isLong && (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            setExpanded((prev) => !prev);
          }}
          className="mt-0.5 text-xs font-medium text-accent hover:underline"
        >
          {expanded ? "Read less" : "Read more"}
        </button>
      )}
    </div>
  );
}

function RequirementScoreSkeleton() {
  return (
    <div className="mb-4">
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-foreground-muted">
        Requirement scores
      </h3>
      <div className="flex flex-col gap-2.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className="animate-pulse">
            <div className="mb-1 flex items-center justify-between gap-2">
              <div className="h-3.5 w-32 rounded bg-surface-muted" />
              <div className="h-3.5 w-6 rounded bg-surface-muted" />
            </div>
            <div className="h-1.5 w-full rounded-full bg-surface-muted" />
          </div>
        ))}
      </div>
    </div>
  );
}

function processingStageLabel(stage: string | null | undefined) {
  if (stage?.startsWith("checking ")) {
    return `Checking ${stage.slice("checking ".length)} profile`;
  }

  switch (stage) {
    case "queued":
      return "Waiting for an available worker";
    case "parsing":
      return "Extracting resume text";
    case "profiles":
    case "enriching":
      return "Checking public profiles";
    case "assessment":
    case "scoring":
      return "Creating requirement-by-requirement scores";
    default:
      return "Analysing this resume";
  }
}

function ProcessingPanel({
  stage,
  progress,
}: {
  stage: string | null | undefined;
  progress: number | null | undefined;
}) {
  const progressValue = typeof progress === "number" ? Math.max(0, Math.min(100, progress)) : null;
  const label = processingStageLabel(stage);

  return (
    <div className="mb-4 rounded-xl border border-accent/20 bg-accent-soft/40 p-3.5">
      <div className="flex items-center gap-2">
        <span className="h-2 w-2 animate-pulse rounded-full bg-accent" />
        <p className="text-sm font-medium text-foreground">{label}</p>
        {progressValue !== null && <span className="ml-auto text-xs font-semibold text-accent">{progressValue}%</span>}
      </div>
      {progressValue !== null && (
        <div
          className="mt-2 h-1.5 overflow-hidden rounded-full bg-accent/15"
          role="progressbar"
          aria-label="Candidate processing progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progressValue}
        >
          <div className="h-full rounded-full bg-accent transition-[width] duration-500" style={{ width: `${progressValue}%` }} />
        </div>
      )}
      <p className="mt-1 text-sm leading-relaxed text-foreground-muted">
        This candidate is processing independently. Their scorecard will appear here as soon as it is ready; other candidates do not need to wait.
      </p>
    </div>
  );
}

function Chevron({ open }: { open: boolean }) {
  return (
    <svg
      className={`h-4 w-4 shrink-0 text-foreground-muted transition-transform duration-200 ${open ? "rotate-180" : ""}`}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
    >
      <path strokeLinecap="round" strokeLinejoin="round" d="M6 9l6 6 6-6" />
    </svg>
  );
}

export default function CandidateCard({
  roleId,
  rank,
  candidate,
}: {
  roleId: number;
  rank: number;
  candidate: RankingCandidate;
}) {
  const [expanded, setExpanded] = useState(false);
  const [detail, setDetail] = useState<CandidateDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [loadedAssessmentVersion, setLoadedAssessmentVersion] = useState<string | null>(null);
  const assessmentVersion = `${candidate.processing_status ?? ""}:${candidate.status}:${candidate.overall_score ?? "pending"}`;
  const processing = ["queued", "parsing", "enriching", "scoring", "processing", "not_scored"].includes(
    candidate.processing_status ?? candidate.status,
  );
  const rankingScores = candidate.requirement_scores ?? null;
  const detailIsCurrent = loadedAssessmentVersion === assessmentVersion;
  const requirementScores = rankingScores ?? (detailIsCurrent ? detail?.assessment?.requirement_scores ?? null : null);
  const evidenceFlags = candidate.evidence_flags ?? (detailIsCurrent ? detail?.assessment?.evidence_flags ?? null : null);

  const loadDetail = useCallback(async () => {
    if (loading) return;
    setLoading(true);
    setDetailError(null);
    try {
      setDetail(await fetchCandidateDetail(roleId, candidate.candidate_id));
      setLoadedAssessmentVersion(assessmentVersion);
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "Could not load candidate details.");
    } finally {
      setLoading(false);
    }
  }, [assessmentVersion, candidate.candidate_id, loading, roleId]);

  useEffect(() => {
    if (!expanded || processing || rankingScores !== null || detailIsCurrent || loading || detailError) return;

    const timeout = window.setTimeout(() => {
      void loadDetail();
    }, 0);
    return () => window.clearTimeout(timeout);
  }, [detailError, detailIsCurrent, expanded, loadDetail, loading, processing, rankingScores]);

  function toggle() {
    const opening = !expanded;
    setExpanded(opening);
    if (opening && !processing && (!detailIsCurrent || detail === null) && rankingScores === null) {
      void loadDetail();
    }
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-border bg-surface shadow-sm shadow-black/[0.03] transition-shadow hover:shadow-md hover:shadow-black/[0.05]">
      <div
        role="button"
        tabIndex={0}
        onClick={toggle}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            toggle();
          }
        }}
        className="flex w-full cursor-pointer items-center gap-4 px-5 py-4 text-left"
      >
        <span className="w-5 shrink-0 text-sm font-medium text-foreground-muted">#{rank}</span>
        <ScoreRing score={candidate.overall_score} status={candidate.status} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <p className="truncate font-medium text-foreground">{candidate.filename}</p>
            {candidate.hire_recommendation && <HireBadge recommendation={candidate.hire_recommendation} />}
          </div>
          {candidate.summary && <SummaryText summary={candidate.summary} />}
          {!candidate.summary && candidate.status === "error" && (
            <p className="mt-0.5 text-sm text-rose-500">Scoring failed -- expand for details</p>
          )}
          {candidate.processing_error && (
            <p className="mt-0.5 text-sm text-rose-500">Processing failed: {candidate.processing_error}</p>
          )}
          {processing && !candidate.processing_error && (
            <p className="mt-0.5 text-sm text-foreground-muted">Analysis in progress — scores will appear automatically.</p>
          )}
        </div>
        <Chevron open={expanded} />
      </div>

      {expanded && (
        <div className="border-t border-border px-5 py-4">
          {processing && <ProcessingPanel stage={candidate.processing_stage} progress={candidate.processing_progress} />}

          {candidate.hire_recommendation && (
            <div className="mb-4 rounded-lg border border-border bg-surface-muted p-3">
              <div className="mb-1 flex items-center gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-foreground-muted">
                  Recommendation
                </h3>
                <HireBadge recommendation={candidate.hire_recommendation} />
              </div>
              {candidate.hire_reason && (
                <p className="text-sm leading-relaxed text-foreground">{candidate.hire_reason}</p>
              )}
            </div>
          )}

          {!processing && loading && !requirementScores && <RequirementScoreSkeleton />}

          {detailError && !requirementScores && (
            <div className="mb-4 rounded-lg border border-rose-500/20 bg-rose-500/10 px-3 py-2 text-sm text-rose-600 dark:text-rose-400">
              <p>Could not load candidate details.</p>
              <button type="button" onClick={() => void loadDetail()} className="mt-1 font-medium underline">
                Try again
              </button>
            </div>
          )}

          {requirementScores && (
            <div className="mb-4">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-foreground-muted">
                Requirement scores
              </h3>
              <div className="flex flex-col gap-2.5">
                {requirementScores.map((r, i) => {
                  const tone = scoreTone(r.score);
                  return (
                    <div key={i}>
                      <div className="mb-1 flex items-center justify-between gap-2 text-sm">
                        <span className="font-medium text-foreground">{r.requirement}</span>
                        <span className={`shrink-0 font-semibold ${tone.text}`}>{r.score}</span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-muted">
                        <div
                          className="h-full rounded-full"
                          style={{ width: `${r.score}%`, backgroundColor: tone.ring }}
                        />
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-foreground-muted">{r.evidence}</p>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {evidenceFlags && evidenceFlags.length > 0 && (
            <div className="mb-4">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-foreground-muted">
                Evidence flags
              </h3>
              <ul className="flex flex-col gap-1.5">
                {evidenceFlags.map((f, i) => (
                  <li
                    key={i}
                    className="rounded-lg border border-amber-500/20 bg-amber-500/10 px-3 py-2 text-sm text-amber-700 dark:text-amber-400"
                  >
                    {f}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {detail?.assessment?.status === "error" && (
            <p className="mb-4 rounded-lg border border-rose-500/20 bg-rose-500/10 px-3 py-2 text-sm text-rose-600 dark:text-rose-400">
              Scoring failed: {detail.assessment.detail}
            </p>
          )}

          {!processing && !loading && !requirementScores && !detailError && candidate.status !== "error" && (
            <button
              type="button"
              onClick={() => void loadDetail()}
              className="mb-4 rounded-lg border border-border px-3 py-2 text-sm font-medium text-accent transition-colors hover:bg-accent-soft"
            >
              Load complete scorecard
            </button>
          )}

          <div>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-foreground-muted">Links</h3>
            {candidate.links.length === 0 ? (
              <p className="text-sm text-foreground-muted">No links found in this resume.</p>
            ) : (
              <div className="flex flex-col gap-2">
                {candidate.links.map((link, i) => {
                  const style = platformStyle(link.platform);
                  return (
                    <div key={i} className="flex items-center gap-2 text-sm">
                      <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium ${style.className}`}>
                        {style.label}
                      </span>
                      <a
                        href={link.url.startsWith("http") ? link.url : `https://${link.url}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="truncate text-accent hover:underline"
                      >
                        {link.url}
                      </a>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
