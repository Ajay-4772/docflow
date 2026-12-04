import Link from "next/link";

export default function PrivacyPolicyPage() {
  return (
    <main className="mx-auto max-w-3xl space-y-6 px-6 py-12 text-sm leading-relaxed text-[var(--ink-muted)]">
      <div className="border-b border-[var(--border)] pb-5">
        <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--accent)]">
          Legal &amp; Compliance
        </p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-[var(--ink)]">
          Privacy Policy
        </h1>
        <p className="mt-1 text-xs text-[var(--ink-muted)]">Effective date: December 2026</p>
      </div>

      <section className="space-y-2">
        <h2 className="text-base font-semibold text-[var(--ink)]">1. Information We Collect</h2>
        <p>
          Vorzon Docs collects account details (full name, work email, organization name), uploaded
          invoice documents (PDF, JPG, PNG), extracted invoice metadata, and security audit logs
          necessary to operate your workspace.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-semibold text-[var(--ink)]">
          2. Multi-Tenant Isolation &amp; Security
        </h2>
        <p>
          Customer workspaces are isolated at the database layer using PostgreSQL Row-Level
          Security (RLS). Uploaded files are stored in private object storage and accessed only
          through short-lived signed URLs. Passwords are hashed using Argon2id, and sensitive
          actions are recorded in an append-only audit log.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-semibold text-[var(--ink)]">3. AI Processing &amp; Retention</h2>
        <p>
          Invoices submitted for extraction are processed solely to extract structured fields and
          line items for your organization. Documents are retained according to your workspace
          retention settings and may be purged upon request or workspace deletion.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-semibold text-[var(--ink)]">4. Your Rights</h2>
        <p>
          You may request password resets, account deactivation, or deletion of your user profile
          and workspace documents through your organization administrator or platform support.
        </p>
      </section>

      <div className="pt-4 border-t border-[var(--border)] flex gap-4 text-xs">
        <Link href="/terms" className="font-medium text-[var(--accent)] hover:underline">
          View Terms &amp; Conditions
        </Link>
        <Link href="/" className="text-[var(--ink-muted)] hover:text-[var(--ink)]">
          Back to Home
        </Link>
      </div>
    </main>
  );
}
