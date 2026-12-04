import { AlertTriangle, Check, ChevronRight, Download, Play, Sparkles, Upload } from "lucide-react";
import Link from "next/link";
import { BrandLogo } from "@/components/brand-logo";
import { ProductDemo } from "@/components/product-demo";

const WORKFLOW_CARDS = [
  {
    num: "01",
    title: "Upload securely",
    body: "Add digital PDFs, scans, or invoice photos. Originals stay private and unchanged.",
    icon: Upload,
  },
  {
    num: "02",
    title: "Extract with evidence",
    body: "Every value stays connected to its page, source text, and location.",
    icon: Sparkles,
  },
  {
    num: "03",
    title: "Validate GST rules",
    body: "GSTIN, state logic, tax splits, totals, and required fields are checked automatically.",
    icon: Check,
  },
  {
    num: "04",
    title: "Approve and export",
    body: "Review exceptions, approve confidently, and export accounting-ready data.",
    icon: Download,
  },
] as const;

const GST_CHECKS = [
  { label: "GSTIN checksum", status: "Passed", ok: true },
  { label: "Place of supply", status: "Passed", ok: true },
  { label: "Invoice totals", status: "Passed", ok: true },
  { label: "SGST calculation", status: "Review", ok: false },
] as const;

export default function HomePage() {
  return (
    <div className="bg-white text-[var(--ink)]">
      {/* Hero */}
      <section className="relative overflow-hidden px-6 pb-24 pt-16 text-center md:pt-24">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -left-32 top-10 h-80 w-80 rounded-full bg-emerald-100/45 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-32 top-16 h-80 w-80 rounded-full bg-amber-100/45 blur-3xl"
        />

        <div className="relative mx-auto max-w-3xl space-y-6">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--bg-soft)] px-3.5 py-1 text-xs font-medium text-[var(--ink-muted)]">
            <Sparkles className="h-3.5 w-3.5 text-[var(--accent)]" aria-hidden="true" />
            <span>Invoice intelligence, built for India</span>
          </div>

          <h1 className="text-5xl font-semibold tracking-tight text-[var(--ink)] sm:text-6xl">
            Invoices in.
            <span className="block text-[var(--accent)]">Answers out.</span>
          </h1>

          <p className="mx-auto max-w-xl text-base leading-relaxed text-[var(--ink-muted)]">
            Turn every invoice into validated, GST-ready data. Vorzon Docs combines intelligent
            extraction with deterministic checks, so your team reviews only what matters.
          </p>

          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <Link
              href="/signup"
              className="inline-flex items-center gap-2 rounded-xl bg-[var(--accent)] px-6 py-3 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[var(--accent-hover)]"
            >
              <span>Start processing free</span>
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <a
              href="#preview"
              className="inline-flex items-center gap-2 rounded-xl border border-[var(--border)] bg-white px-5 py-3 text-sm font-medium text-[var(--ink)] transition-colors hover:bg-[var(--bg-soft)]"
            >
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--accent-soft)] text-[var(--accent)]">
                <Play className="ml-0.5 h-3 w-3 fill-current" aria-hidden="true" />
              </span>
              <span>Watch how it works</span>
            </a>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-6 pt-3 text-xs text-[var(--ink-muted)]">
            <span className="inline-flex items-center gap-1.5">
              <Check className="h-3.5 w-3.5 text-[var(--accent)]" aria-hidden="true" />
              No credit card
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Check className="h-3.5 w-3.5 text-[var(--accent)]" aria-hidden="true" />
              Private by default
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Check className="h-3.5 w-3.5 text-[var(--accent)]" aria-hidden="true" />
              GST-aware validation
            </span>
          </div>
        </div>
      </section>

      {/* See Vorzon Docs in action */}
      <section id="preview" className="bg-[var(--bg-soft)] px-6 py-20">
        <div className="mx-auto max-w-5xl space-y-10">
          <div className="mx-auto max-w-2xl text-center">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--accent)]">
              See Vorzon Docs in action
            </p>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[var(--ink)] sm:text-4xl">
              From invoice to approval, without the busywork.
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-[var(--ink-muted)]">
              See how Vorzon Docs finds uncertain values, links them to source evidence, and keeps a
              human in control.
            </p>
          </div>

          <ProductDemo />
        </div>
      </section>

      {/* A cleaner workflow */}
      <section id="how-it-works" className="bg-white px-6 py-20">
        <div className="mx-auto max-w-6xl space-y-12">
          <div className="mx-auto max-w-xl text-center">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--accent)]">
              A cleaner workflow
            </p>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[var(--ink)] sm:text-4xl">
              AI extracts. Rules validate.
              <span className="block">You decide.</span>
            </h2>
          </div>

          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {WORKFLOW_CARDS.map((card) => {
              const Icon = card.icon;
              return (
                <div key={card.num} className="surface-card flex flex-col justify-between p-6">
                  <div className="flex items-start justify-between">
                    <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent)]">
                      <Icon className="h-4 w-4" aria-hidden="true" />
                    </span>
                    <span className="font-mono text-xs text-zinc-400">{card.num}</span>
                  </div>
                  <div className="mt-8">
                    <h3 className="text-sm font-semibold text-[var(--ink)]">{card.title}</h3>
                    <p className="mt-2 text-xs leading-relaxed text-[var(--ink-muted)]">
                      {card.body}
                    </p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Dark Forest GST section */}
      <section id="security" className="bg-[var(--bg-dark)] px-6 py-20 text-white">
        <div className="mx-auto grid max-w-6xl grid-cols-1 items-center gap-12 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-6">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-emerald-300/80">
              Built for Indian finance teams
            </p>
            <h2 className="text-3xl font-semibold tracking-tight sm:text-4xl">
              Generic OCR reads text.
              <span className="block">Vorzon Docs understands invoices.</span>
            </h2>
            <p className="text-sm leading-relaxed text-emerald-100/70">
              Purpose-built checks catch the details that create downstream reconciliation work.
            </p>
            <div className="grid grid-cols-1 gap-3 pt-2 text-xs text-emerald-100/85 sm:grid-cols-2">
              <span className="inline-flex items-center gap-2">
                <Check className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                GSTIN format and checksum validation
              </span>
              <span className="inline-flex items-center gap-2">
                <Check className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                CGST, SGST, and IGST consistency
              </span>
              <span className="inline-flex items-center gap-2">
                <Check className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                HSN/SAC and state-code capture
              </span>
              <span className="inline-flex items-center gap-2">
                <Check className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                Field-level evidence and correction history
              </span>
            </div>
          </div>

          <div className="lg:col-span-6">
            <div className="rounded-2xl border border-white/10 bg-[#143325] p-6 shadow-xl">
              <div className="flex items-center gap-3 pb-5">
                <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500/20 text-emerald-300">
                  <Check className="h-5 w-5" aria-hidden="true" />
                </span>
                <div>
                  <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-emerald-200/70">
                    Validation complete
                  </p>
                  <p className="text-sm font-semibold text-white">12 of 13 checks passed</p>
                </div>
              </div>

              <div className="divide-y divide-white/10 text-xs">
                {GST_CHECKS.map((item) => (
                  <div key={item.label} className="flex items-center justify-between py-3">
                    <span className="inline-flex items-center gap-2.5 text-emerald-100/85">
                      {item.ok ? (
                        <Check className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                      ) : (
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
                      )}
                      {item.label}
                    </span>
                    <span
                      className={`font-medium ${
                        item.ok ? "text-emerald-400" : "text-amber-300"
                      }`}
                    >
                      {item.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Bottom CTA */}
      <section className="bg-[var(--bg-soft)] px-6 py-20 text-center">
        <div className="mx-auto max-w-xl space-y-5">
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--accent)]">
            Start with your next invoice
          </p>
          <h2 className="text-3xl font-semibold tracking-tight text-[var(--ink)] sm:text-4xl">
            Less data entry.
            <span className="block">More confidence.</span>
          </h2>
          <p className="text-sm text-[var(--ink-muted)]">
            Create your workspace and process your first invoices in minutes.
          </p>
          <div className="pt-2">
            <Link
              href="/signup"
              className="inline-flex items-center gap-2 rounded-xl bg-[var(--accent)] px-6 py-3 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[var(--accent-hover)]"
            >
              <span>Create your workspace</span>
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-[var(--border)] bg-white px-6 py-6">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <BrandLogo href="/" />
            <span className="text-xs text-[var(--ink-muted)]">
              Invoice intelligence for modern finance teams.
            </span>
          </div>
          <div className="flex items-center gap-5 text-xs text-[var(--ink-muted)]">
            <Link href="/privacy" className="hover:text-[var(--ink)] hover:underline">
              Privacy Policy
            </Link>
            <Link href="/terms" className="hover:text-[var(--ink)] hover:underline">
              Terms &amp; Conditions
            </Link>
            <span>&copy; 2026 Vorzon Docs</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
