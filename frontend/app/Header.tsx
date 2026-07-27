import Link from "next/link";
import Logo from "./Logo";

export default function Header() {
  return (
    <header className="flex items-center justify-between border-b border-border px-6 py-3">
      <Link href="/" className="flex items-center gap-2 text-sm font-medium text-foreground hover:text-accent">
        <Logo className="h-4 w-4 text-accent" strokeWidth={1.8} />
        ScoutEdge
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
