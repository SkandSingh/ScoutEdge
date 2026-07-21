import Link from "next/link";

export default function Header() {
  return (
    <header className="flex items-center justify-between border-b border-border px-6 py-3">
      <Link href="/" className="flex items-center gap-2 text-sm font-medium text-foreground hover:text-accent">
        <svg className="h-4 w-4 text-accent" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 16V4m0 0L7 9m5-5l5 5" />
          <path strokeLinecap="round" strokeLinejoin="round" d="M4 16v3a2 2 0 002 2h12a2 2 0 002-2v-3" />
        </svg>
        Resume Classifier
      </Link>
      <Link
        href="/"
        className="rounded-full border border-border px-3.5 py-1.5 text-sm font-medium text-foreground-muted transition-colors hover:border-accent hover:text-accent"
      >
        New comparison
      </Link>
    </header>
  );
}
