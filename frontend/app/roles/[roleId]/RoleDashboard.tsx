"use client";

import { useEffect, useState } from "react";
import { fetchRanking, type RankingResponse } from "@/lib/api";
import CandidateCard from "./CandidateCard";

const ACTIVE_STATUSES = new Set(["queued", "parsing", "enriching", "scoring", "processing", "not_scored"]);

function candidateStatus(candidate: RankingResponse["candidates"][number]) {
  return candidate.processing_status ?? candidate.status;
}

function hasActiveCandidates(ranking: RankingResponse) {
  return ranking.candidates.some((candidate) => ACTIVE_STATUSES.has(candidateStatus(candidate)));
}

function progressLabel(status: string) {
  switch (status) {
    case "queued":
      return "Queued";
    case "parsing":
      return "Extracting resume";
    case "enriching":
      return "Checking public profiles";
    case "scoring":
      return "Scoring fit";
    case "processing":
    case "not_scored":
      return "Processing";
    default:
      return null;
  }
}

function progressStageLabel(stage: string | null | undefined, status: string) {
  if (stage?.startsWith("checking ")) {
    return `Checking ${stage.slice("checking ".length)} profile`;
  }
  switch (stage) {
    case "queued":
      return "Waiting for an available worker";
    case "parsing":
      return "Extracting resume text";
    case "profiles":
      return "Checking public profiles";
    case "assessment":
      return "Generating requirement scores";
    case "completed":
      return "Complete";
    default:
      return progressLabel(status);
  }
}

export default function RoleDashboard({ initialRanking }: { initialRanking: RankingResponse }) {
  const [ranking, setRanking] = useState(initialRanking);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  const active = hasActiveCandidates(ranking);

  useEffect(() => {
    if (!active) return;

    let cancelled = false;
    let inFlight = false;
    const refresh = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const nextRanking = await fetchRanking(initialRanking.role_id);
        if (!cancelled) {
          setRanking(nextRanking);
          setRefreshError(null);
        }
      } catch {
        if (!cancelled) {
          setRefreshError("Live updates paused. Retrying automatically…");
        }
      } finally {
        inFlight = false;
      }
    };

    void refresh();
    const interval = window.setInterval(() => {
      void refresh();
    }, 2_500);

    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, [active, initialRanking.role_id]);

  const activeCount = ranking.candidates.filter((candidate) => ACTIVE_STATUSES.has(candidateStatus(candidate))).length;
  const completedCount = ranking.candidates.length - activeCount;

  return (
    <div className="flex flex-1 flex-col items-center px-6 py-16">
      <main className="flex w-full max-w-3xl flex-col gap-6">
        <div className="flex flex-col gap-2 rounded-2xl border border-border bg-surface p-6 shadow-sm shadow-black/[0.03]">
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-medium text-accent-strong">
              {ranking.candidates.length} candidate{ranking.candidates.length === 1 ? "" : "s"}
            </span>
            {activeCount > 0 && (
              <span className="rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs font-medium text-amber-700 dark:text-amber-400">
                {activeCount} processing
              </span>
            )}
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">{ranking.title}</h1>
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-foreground-muted">{ranking.requirements}</p>
          {activeCount > 0 && (
            <p className="mt-1 text-sm text-foreground-muted">
              {completedCount} of {ranking.candidates.length} candidate{ranking.candidates.length === 1 ? "" : "s"} finished. Results appear independently as each analysis finishes.
            </p>
          )}
          {refreshError && <p className="text-sm text-amber-700 dark:text-amber-400">{refreshError}</p>}
        </div>

        {ranking.candidates.length === 0 ? (
          <p className="text-sm text-foreground-muted">No candidates uploaded for this role yet.</p>
        ) : (
          <div className="flex flex-col gap-3">
            {ranking.candidates.map((candidate, index) => {
              const active = ACTIVE_STATUSES.has(candidateStatus(candidate));
              const label = active ? progressStageLabel(candidate.processing_stage, candidateStatus(candidate)) : null;
              return (
                <div key={candidate.candidate_id} className="flex flex-col gap-1">
                  {label && (
                    <p className="px-2 text-xs font-medium text-foreground-muted">
                      {candidate.filename}: {label}…
                    </p>
                  )}
                  <CandidateCard roleId={ranking.role_id} rank={index + 1} candidate={candidate} />
                </div>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
