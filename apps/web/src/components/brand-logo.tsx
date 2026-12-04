import Link from "next/link";

export function BrandLogo({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="inline-flex items-center gap-2.5">
      <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[var(--accent)] text-xs font-bold tracking-tight text-white">
        VD
      </span>
      <span className="text-sm font-semibold tracking-tight text-[var(--ink)]">Vorzon Docs</span>
    </Link>
  );
}
