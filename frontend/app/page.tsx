"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { API_BASE } from "@/lib/api";
import Logo from "./Logo";

function Spinner({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg className={`${className} animate-spin`} viewBox="0 0 24 24" fill="none">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-90" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg className="h-3.5 w-3.5 shrink-0 text-emerald-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
      <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
    </svg>
  );
}

type LogEntry = { text: string; done: boolean };

const ENRICHMENT_STEPS = [
  { key: "github", label: "GitHub" },
  { key: "codeforces", label: "Codeforces" },
  { key: "codewars", label: "Codewars" },
  { key: "leetcode", label: "LeetCode" },
];

export default function Home() {
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [requirements, setRequirements] = useState("");
  const [files, setFiles] = useState<FileList | null>(null);
  const [stage, setStage] = useState<"idle" | "working" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const [logs, setLogs] = useState<LogEntry[]>([]);

  function pushLog(text: string) {
    setLogs((prev) => [...prev, { text, done: false }]);
  }

  function completeLog() {
    setLogs((prev) => {
      if (prev.length === 0) return prev;
      const copy = [...prev];
      copy[copy.length - 1] = { ...copy[copy.length - 1], done: true };
      return copy;
    });
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!files || files.length === 0) {
      setError("Select at least one PDF resume.");
      return;
    }

    setError(null);
    setStage("working");
    setLogs([]);

    try {
      pushLog(`Uploading ${files.length} resume${files.length > 1 ? "s" : ""}...`);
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
      const candidates = uploadData.candidates as { candidate_id: number; filename: string }[];
      completeLog();

      for (const step of ENRICHMENT_STEPS) {
        pushLog(`Checking ${step.label} profiles...`);
        const res = await fetch(`${API_BASE}/roles/${roleId}/enrich/${step.key}`, { method: "POST" });
        if (!res.ok && res.status !== 403) {
          throw new Error(`${step.label} enrichment failed (${res.status})`);
        }
        completeLog();
      }

      for (let i = 0; i < candidates.length; i++) {
        const candidate = candidates[i];
        pushLog(`Scoring candidate ${i + 1} of ${candidates.length}: ${candidate.filename}`);
        const res = await fetch(`${API_BASE}/roles/${roleId}/candidates/${candidate.candidate_id}/score`, {
          method: "POST",
        });
        if (!res.ok) {
          throw new Error(`Scoring failed for ${candidate.filename} (${res.status})`);
        }
        completeLog();
      }

      pushLog("Finalizing ranking...");
      completeLog();
      router.push(`/roles/${roleId}`);
    } catch (err) {
      setStage("error");
      setError(err instanceof Error ? err.message : "Something went wrong.");
    }
  }

  const busy = stage === "working";
  const fileNames = files ? Array.from(files).map((f) => f.name) : [];

  return (
    <div className="flex flex-1 flex-col items-center px-6 py-20">
      <main className="flex w-full max-w-xl flex-col gap-8">
        <div className="flex flex-col items-center gap-3 text-center">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-accent-soft">
            <Logo className="h-6 w-6 text-accent" />
          </div>
          <h1 className="text-3xl font-semibold tracking-tight text-foreground">ScoutEdge</h1>
          <p className="max-w-md text-[15px] leading-relaxed text-foreground-muted">
            Upload resumes for a role and get candidates ranked using resume content plus verified
            external signal from GitHub, Codeforces, Codewars, and more.
          </p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="flex flex-col gap-5 rounded-2xl border border-border bg-surface p-6 shadow-sm shadow-black/[0.03]"
        >
          <div className="flex flex-col gap-1.5">
            <label className="text-sm font-medium text-foreground">Role title</label>
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Backend Engineer"
              className="rounded-lg border border-border bg-surface-muted px-3.5 py-2.5 text-sm text-foreground outline-none transition-colors placeholder:text-foreground-muted/70 focus:border-accent focus:ring-2 focus:ring-accent-soft"
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label className="text-sm font-medium text-foreground">Requirements</label>
            <textarea
              required
              value={requirements}
              onChange={(e) => setRequirements(e.target.value)}
              placeholder="e.g. Strong Python, distributed systems experience, competitive programming a plus"
              rows={4}
              className="resize-none rounded-lg border border-border bg-surface-muted px-3.5 py-2.5 text-sm text-foreground outline-none transition-colors placeholder:text-foreground-muted/70 focus:border-accent focus:ring-2 focus:ring-accent-soft"
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label className="text-sm font-medium text-foreground">Resumes (PDF, multiple allowed)</label>
            <label
              htmlFor="resume-files"
              className="flex cursor-pointer flex-col items-center gap-1.5 rounded-lg border border-dashed border-border bg-surface-muted px-4 py-6 text-center transition-colors hover:border-accent hover:bg-accent-soft/40"
            >
              <span className="text-sm font-medium text-foreground">
                {fileNames.length > 0 ? `${fileNames.length} file${fileNames.length > 1 ? "s" : ""} selected` : "Click to choose PDF files"}
              </span>
              {fileNames.length > 0 ? (
                <span className="max-w-full truncate text-xs text-foreground-muted">{fileNames.join(", ")}</span>
              ) : (
                <span className="text-xs text-foreground-muted">or drag and drop</span>
              )}
            </label>
            <input
              id="resume-files"
              required
              type="file"
              accept="application/pdf"
              multiple
              onChange={(e) => setFiles(e.target.files)}
              className="hidden"
            />
          </div>

          <button
            type="submit"
            disabled={busy}
            className="mt-1 flex items-center justify-center gap-2 rounded-full bg-accent px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-accent-strong disabled:cursor-not-allowed disabled:opacity-60"
          >
            {busy && <Spinner />}
            {busy ? "Working..." : "Rank candidates"}
          </button>

          {logs.length > 0 && (
            <div className="flex flex-col gap-2 rounded-lg border border-border bg-surface-muted px-3.5 py-3">
              {logs.map((log, i) => (
                <div key={i} className="flex items-center gap-2 text-sm">
                  {log.done ? <CheckIcon /> : <Spinner className="h-3.5 w-3.5 text-accent" />}
                  <span className={log.done ? "text-foreground-muted" : "text-foreground"}>{log.text}</span>
                </div>
              ))}
            </div>
          )}

          {error && (
            <p className="rounded-lg border border-rose-500/20 bg-rose-500/10 px-3.5 py-2.5 text-sm text-rose-600 dark:text-rose-400">
              {error}
            </p>
          )}
        </form>
      </main>
    </div>
  );
}
