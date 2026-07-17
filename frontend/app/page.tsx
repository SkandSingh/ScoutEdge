export default function Home() {
  return (
    <div className="flex flex-col flex-1 items-center justify-center bg-zinc-50 font-sans dark:bg-black">
      <main className="flex flex-col items-center gap-4 text-center px-6">
        <h1 className="text-3xl font-semibold tracking-tight text-black dark:text-zinc-50">
          Resume Classifier
        </h1>
        <p className="max-w-md text-lg text-zinc-600 dark:text-zinc-400">
          Upload resumes for a role, and get candidates ranked using both
          resume content and verified external signal.
        </p>
        <p className="text-sm text-zinc-400 dark:text-zinc-600">
          Phase 1 scaffold — upload flow lands in Phase 2.
        </p>
      </main>
    </div>
  );
}
