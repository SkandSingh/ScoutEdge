"use client";

import { useState } from "react";
import { fetchCandidateDetail, type CandidateDetail, type RankingCandidate } from "@/lib/api";

const PLATFORM_LABELS: Record<string, string> = {
  github: "GitHub",
  codeforces: "Codeforces",
  codewars: "Codewars",
  topcoder: "TopCoder",
  leetcode: "LeetCode",
  hackerrank: "HackerRank",
  linkedin: "LinkedIn",
  portfolio_or_other: "Other",
};

function scoreColor(score: number | null): string {
  if (score === null) return "text-zinc-400";
  if (score >= 75) return "text-green-600 dark:text-green-400";
  if (score >= 50) return "text-yellow-600 dark:text-yellow-400";
  return "text-red-600 dark:text-red-400";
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

  async function toggle() {
    if (!expanded && !detail) {
      setLoading(true);
      try {
        const d = await fetchCandidateDetail(roleId, candidate.candidate_id);
        setDetail(d);
      } finally {
        setLoading(false);
      }
    }
    setExpanded((v) => !v);
  }

  return (
    <div className="rounded-lg border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
      <button onClick={toggle} className="flex w-full items-center justify-between gap-4 px-4 py-3 text-left">
        <div className="flex items-center gap-3">
          <span className="text-sm font-medium text-zinc-400">#{rank}</span>
          <span className="font-medium text-black dark:text-zinc-50">{candidate.filename}</span>
        </div>
        <span className={`text-lg font-semibold ${scoreColor(candidate.overall_score)}`}>
          {candidate.overall_score !== null ? candidate.overall_score : candidate.status}
        </span>
      </button>

      {candidate.summary && (
        <p className="px-4 pb-2 text-sm text-zinc-600 dark:text-zinc-400">{candidate.summary}</p>
      )}

      {expanded && (
        <div className="border-t border-zinc-200 px-4 py-3 dark:border-zinc-800">
          {loading && <p className="text-sm text-zinc-400">Loading...</p>}

          {detail?.assessment?.requirement_scores && (
            <div className="mb-3">
              <h3 className="mb-1 text-sm font-semibold text-zinc-700 dark:text-zinc-300">
                Requirement scores
              </h3>
              <ul className="flex flex-col gap-1">
                {detail.assessment.requirement_scores.map((r, i) => (
                  <li key={i} className="text-sm text-zinc-600 dark:text-zinc-400">
                    <span className="font-medium">{r.requirement}:</span> {r.score}/100 -- {r.evidence}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {detail?.assessment?.evidence_flags && detail.assessment.evidence_flags.length > 0 && (
            <div className="mb-3">
              <h3 className="mb-1 text-sm font-semibold text-zinc-700 dark:text-zinc-300">
                Evidence flags
              </h3>
              <ul className="flex flex-col gap-1">
                {detail.assessment.evidence_flags.map((f, i) => (
                  <li key={i} className="text-sm text-amber-700 dark:text-amber-400">
                    Flag: {f}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {detail?.assessment?.status === "error" && (
            <p className="mb-3 text-sm text-red-600 dark:text-red-400">
              Scoring failed: {detail.assessment.detail}
            </p>
          )}

          <div>
            <h3 className="mb-1 text-sm font-semibold text-zinc-700 dark:text-zinc-300">Links</h3>
            {candidate.links.length === 0 ? (
              <p className="text-sm text-zinc-400">No links found in this resume.</p>
            ) : (
              <ul className="flex flex-col gap-1">
                {candidate.links.map((link, i) => (
                  <li key={i} className="text-sm">
                    <span className="text-zinc-500 dark:text-zinc-400">
                      {PLATFORM_LABELS[link.platform] ?? link.platform}:
                    </span>{" "}
                    <a
                      href={link.url.startsWith("http") ? link.url : `https://${link.url}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-blue-600 underline dark:text-blue-400"
                    >
                      {link.url}
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
