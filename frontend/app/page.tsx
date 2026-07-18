"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { API_BASE } from "@/lib/api";

export default function Home() {
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [requirements, setRequirements] = useState("");
  const [files, setFiles] = useState<FileList | null>(null);
  const [stage, setStage] = useState<"idle" | "uploading" | "processing" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!files || files.length === 0) {
      setError("Select at least one PDF resume.");
      return;
    }

    setError(null);
    setStage("uploading");

    try {
      const form = new FormData();
      form.append("title", title);
      form.append("requirements", requirements);
      Array.from(files).forEach((file) => form.append("files", file));

      const uploadRes = await fetch(`${API_BASE}/roles/upload`, { method: "POST", body: form });
      if (!uploadRes.ok) {
        throw new Error(`Upload failed (${uploadRes.status})`);
      }
      const uploadData = await uploadRes.json();
      const roleId = uploadData.role_id as number;

      setStage("processing");
      const processRes = await fetch(`${API_BASE}/roles/${roleId}/process`, { method: "POST" });
      if (!processRes.ok) {
        throw new Error(`Processing failed (${processRes.status})`);
      }

      router.push(`/roles/${roleId}`);
    } catch (err) {
      setStage("error");
      setError(err instanceof Error ? err.message : "Something went wrong.");
    }
  }

  const busy = stage === "uploading" || stage === "processing";

  return (
    <div className="flex flex-col flex-1 items-center bg-zinc-50 font-sans dark:bg-black px-6 py-16">
      <main className="flex flex-col gap-8 w-full max-w-xl">
        <div className="text-center">
          <h1 className="text-3xl font-semibold tracking-tight text-black dark:text-zinc-50">
            Resume Classifier
          </h1>
          <p className="mt-2 text-zinc-600 dark:text-zinc-400">
            Upload resumes for a role and get candidates ranked using resume content plus verified
            external signal.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <label className="text-sm font-medium text-zinc-700 dark:text-zinc-300">Role title</label>
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Backend Engineer"
              className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
            />
          </div>

          <div className="flex flex-col gap-1">
            <label className="text-sm font-medium text-zinc-700 dark:text-zinc-300">Requirements</label>
            <textarea
              required
              value={requirements}
              onChange={(e) => setRequirements(e.target.value)}
              placeholder="e.g. Strong Python, distributed systems experience, competitive programming a plus"
              rows={4}
              className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
            />
          </div>

          <div className="flex flex-col gap-1">
            <label className="text-sm font-medium text-zinc-700 dark:text-zinc-300">
              Resumes (PDF, multiple allowed)
            </label>
            <input
              required
              type="file"
              accept="application/pdf"
              multiple
              onChange={(e) => setFiles(e.target.files)}
              className="text-sm text-zinc-700 dark:text-zinc-300"
            />
          </div>

          <button
            type="submit"
            disabled={busy}
            className="mt-2 rounded-full bg-foreground px-5 py-2.5 text-sm font-medium text-background transition-colors hover:bg-[#383838] disabled:opacity-50 dark:hover:bg-[#ccc]"
          >
            {stage === "uploading"
              ? "Uploading resumes..."
              : stage === "processing"
                ? "Enriching profiles and scoring..."
                : "Rank candidates"}
          </button>

          {error && <p className="text-sm text-red-600 dark:text-red-400">{error}</p>}
        </form>
      </main>
    </div>
  );
}
