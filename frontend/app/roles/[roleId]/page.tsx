import { fetchRanking } from "@/lib/api";
import CandidateCard from "./CandidateCard";

export default async function RolePage({ params }: { params: Promise<{ roleId: string }> }) {
  const { roleId } = await params;
  const roleIdNum = Number(roleId);

  let ranking;
  try {
    ranking = await fetchRanking(roleIdNum);
  } catch {
    return (
      <div className="flex flex-1 flex-col items-center justify-center px-6 py-16">
        <p className="text-foreground-muted">Could not load this role. It may not exist.</p>
      </div>
    );
  }

  return (
    <div className="flex flex-1 flex-col items-center px-6 py-16">
      <main className="flex w-full max-w-3xl flex-col gap-6">
        <div className="flex flex-col gap-2 rounded-2xl border border-border bg-surface p-6 shadow-sm shadow-black/[0.03]">
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-medium text-accent-strong">
              {ranking.candidates.length} candidate{ranking.candidates.length === 1 ? "" : "s"}
            </span>
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">{ranking.title}</h1>
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-foreground-muted">
            {ranking.requirements}
          </p>
        </div>

        {ranking.candidates.length === 0 ? (
          <p className="text-sm text-foreground-muted">No candidates uploaded for this role yet.</p>
        ) : (
          <div className="flex flex-col gap-3">
            {ranking.candidates.map((candidate, index) => (
              <CandidateCard
                key={candidate.candidate_id}
                roleId={roleIdNum}
                rank={index + 1}
                candidate={candidate}
              />
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
