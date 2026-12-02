import { ArrowRight, Upload } from "lucide-react";
import Link from "next/link";
import { InvoiceSpecimen } from "@/components/invoice-specimen";

export default function HomePage() {
  return (
    <main className="mx-auto max-w-6xl px-6 py-16 md:py-24">
      <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-6">
          <h1 className="text-4xl font-semibold tracking-tight text-[var(--ink)] sm:text-5xl">
            Invoice data you can audit and post to Tally.
          </h1>
          <p className="max-w-lg text-base leading-relaxed text-[var(--ink-muted)]">
            DocuFlow extracts GST invoice fields, verifies tax math deterministically, and
            exports review-approved vouchers.
          </p>
          <div className="flex flex-wrap items-center gap-3 pt-2">
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-[var(--accent-hover)]"
            >
              <span>Open Dashboard</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <Link
              href="/documents/upload"
              className="inline-flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-5 py-2.5 text-sm font-medium text-[var(--ink)] transition-colors hover:bg-[var(--surface-muted)]"
            >
              <Upload className="h-4 w-4" aria-hidden="true" />
              <span>Upload Invoice</span>
            </Link>
          </div>
        </div>

        <div className="lg:col-span-6">
          <InvoiceSpecimen />
        </div>
      </div>
    </main>
  );
}
