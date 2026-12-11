import { fetchRanking } from "@/lib/api";
import Link from "next/link";
import RoleDashboard from "./RoleDashboard";

export default async function RolePage({ params }: { params: Promise<{ roleId: string }> }) {
  const { roleId } = await params;
  const roleIdNum = Number(roleId);

  let ranking;
  try {
    ranking = await fetchRanking(roleIdNum);
  } catch {
    return (
      <div className="flex flex-1 flex-col items-center justify-center px-6 py-16">
        <div className="flex max-w-md flex-col items-center gap-3 text-center">
          <p className="font-medium text-foreground">Could not load this role.</p>
          <p className="text-sm text-foreground-muted">
            The role may not exist, or the API may still be starting. Please retry in a moment.
          </p>
          <Link href="/" className="text-sm font-medium text-accent hover:underline">
            Return to uploads
          </Link>
        </div>
      </div>
    );
  }

  return <RoleDashboard initialRanking={ranking} />;
}
