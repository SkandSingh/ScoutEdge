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
      <div className="flex flex-col flex-1 items-center justify-center px-6 py-16">
        <p className="text-zinc-600 dark:text-zinc-400">Could not load this role. It may not exist.</p>
      </div>
    );
  }

  return (
    <div className="flex flex-col flex-1 items-center bg-zinc-50 font-sans dark:bg-black px-6 py-16">
      <main className="flex flex-col gap-6 w-full max-w-3xl">
        <div>
          <h1 className="text-2xl font-semibold text-black dark:text-zinc-50">{ranking.title}</h1>
          <p className="mt-1 whitespace-pre-wrap text-sm text-zinc-600 dark:text-zinc-400">
            {ranking.requirements}
          </p>
        </div>

        {ranking.candidates.length === 0 ? (
          <p className="text-sm text-zinc-500">No candidates uploaded for this role yet.</p>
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
