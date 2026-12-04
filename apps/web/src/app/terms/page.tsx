import Link from "next/link";

export default function TermsPage() {
  return (
    <main className="mx-auto max-w-3xl space-y-6 px-6 py-12 text-sm leading-relaxed text-[var(--ink-muted)]">
      <div className="border-b border-[var(--border)] pb-5">
        <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--accent)]">
          Legal &amp; Compliance
        </p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-[var(--ink)]">
          Terms &amp; Conditions
        </h1>
        <p className="mt-1 text-xs text-[var(--ink-muted)]">Effective date: December 2026</p>
      </div>

      <section className="space-y-2">
        <h2 className="text-base font-semibold text-[var(--ink)]">1. Acceptance of Terms</h2>
        <p>
          By creating a workspace or using Vorzon Docs, you agree to these Terms &amp; Conditions and
          our Privacy Policy on behalf of yourself and your organization.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-semibold text-[var(--ink)]">2. Workspace Responsibilities</h2>
        <p>
          You are responsible for maintaining the confidentiality of your credentials and API keys,
          assigning appropriate team roles (Owner, Admin, Reviewer, Viewer), and verifying
          extracted GST/tax values prior to filing or accounting export.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-semibold text-[var(--ink)]">
          3. Quotas, Fair Use &amp; Service Availability
        </h2>
        <p>
          Workspaces are subject to monthly page quotas and AI spend caps configured for your
          organization. Automated abuse, malware uploads, or attempts to bypass tenant isolation
          will result in immediate account suspension.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-semibold text-[var(--ink)]">4. Limitation of Liability</h2>
        <p>
          Vorzon Docs provides automated OCR, AI extraction, and deterministic validation checks as an
          operational aid. Final accounting and tax compliance decisions remain the responsibility
          of your authorized reviewers.
        </p>
      </section>

      <div className="pt-4 border-t border-[var(--border)] flex gap-4 text-xs">
        <Link href="/privacy" className="font-medium text-[var(--accent)] hover:underline">
          View Privacy Policy
        </Link>
        <Link href="/" className="text-[var(--ink-muted)] hover:text-[var(--ink)]">
          Back to Home
        </Link>
      </div>
    </main>
  );
}
