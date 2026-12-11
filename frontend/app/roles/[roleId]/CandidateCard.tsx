"use client";

import { useState } from "react";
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

  async function loadDetail() {
    if (loading) return;
    setLoading(true);
    setDetailError(null);
    try {
      setDetail(await fetchCandidateDetail(roleId, candidate.candidate_id));
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "Could not load candidate details.");
    } finally {
      setLoading(false);
    }
  }

  function toggle() {
    const opening = !expanded;
    setExpanded(opening);
    if (opening && detail === null) {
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
        </div>
        <Chevron open={expanded} />
      </div>

      {expanded && (
        <div className="border-t border-border px-5 py-4">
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

          {loading && !detail && <RequirementScoreSkeleton />}

          {detailError && (
            <div className="mb-4 rounded-lg border border-rose-500/20 bg-rose-500/10 px-3 py-2 text-sm text-rose-600 dark:text-rose-400">
              <p>Could not load candidate details.</p>
              <button type="button" onClick={() => void loadDetail()} className="mt-1 font-medium underline">
                Try again
              </button>
            </div>
          )}

          {detail?.assessment?.requirement_scores && (
            <div className="mb-4">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-foreground-muted">
                Requirement scores
              </h3>
              <div className="flex flex-col gap-2.5">
                {detail.assessment.requirement_scores.map((r, i) => {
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

          {detail?.assessment?.evidence_flags && detail.assessment.evidence_flags.length > 0 && (
            <div className="mb-4">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-foreground-muted">
                Evidence flags
              </h3>
              <ul className="flex flex-col gap-1.5">
                {detail.assessment.evidence_flags.map((f, i) => (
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
