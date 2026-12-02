import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { ProductDemo } from "@/components/product-demo";

export default function HomePage() {
  return (
    <main className="mx-auto max-w-6xl space-y-12 px-6 py-14 md:py-20">
      <section className="max-w-2xl space-y-5">
        <h1 className="text-4xl font-semibold tracking-tight text-[var(--ink)] sm:text-5xl">
          Audit-ready GST invoice extraction for accounting teams.
        </h1>
        <p className="text-base leading-relaxed text-[var(--ink-muted)]">
          Upload PDFs or mobile photos, verify GSTIN checksums and tax math with deterministic
          rules, review uncertain fields with bounding-box evidence, and export directly to Tally
          Prime XML, CSV, or JSON.
        </p>
        <div className="flex flex-wrap items-center gap-3 pt-1">
          <Link
            href="/signup"
            className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-[var(--accent-hover)]"
          >
            <span>Get started</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
          <Link
            href="/login"
            className="inline-flex items-center rounded-lg border border-[var(--border)] bg-[var(--surface)] px-5 py-2.5 text-sm font-medium text-[var(--ink)] transition-colors hover:bg-[var(--surface-muted)]"
          >
            Log in
          </Link>
        </div>
      </section>

      <ProductDemo />
    </main>
  );
}
