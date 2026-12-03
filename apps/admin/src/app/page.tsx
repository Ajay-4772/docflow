"use client";

import { Building2, ChevronRight, DollarSign, FileText, Users } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AdminApiError, adminFetch } from "@/lib/api";

type OverviewData = {
  billing_month: string;
  total_organizations: number;
  total_users: number;
  total_documents: number;
  documents_by_status: Record<string, number>;
  pages_used_this_month: number;
  llm_cost_this_month_usd: string;
  global_llm_kill_switch: boolean;
  checks: Record<string, { ok: boolean; detail: string }>;
};

export default function AdminOverviewPage() {
  const router = useRouter();
  const [data, setData] = useState<OverviewData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    adminFetch<OverviewData>("/api/v1/admin/overview")
      .then(setData)
      .catch((err) => {
        if (err instanceof AdminApiError && err.status === 401) {
          router.replace("/login");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load");
      });
  }, [router]);

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--accent)]">
            Platform control
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--ink)]">
            System health &amp; tenant telemetry.
          </h1>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">
            Live metrics across all customer organizations.
          </p>
        </div>
        <Link
          href="/organizations"
          className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--accent)] px-4 py-2.5 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)]"
        >
          <span>Manage organizations</span>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {data && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="flex items-center gap-4 rounded-xl border border-[var(--border)] bg-white p-5">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent)]">
                <Building2 className="h-5 w-5" aria-hidden="true" />
              </span>
              <div>
                <p className="text-xs text-[var(--ink-muted)]">Organizations</p>
                <p className="mt-0.5 font-mono text-2xl font-semibold">{data.total_organizations}</p>
              </div>
            </div>

            <div className="flex items-center gap-4 rounded-xl border border-[var(--border)] bg-white p-5">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#f1f3f1] text-[var(--ink-muted)]">
                <Users className="h-5 w-5" aria-hidden="true" />
              </span>
              <div>
                <p className="text-xs text-[var(--ink-muted)]">Users</p>
                <p className="mt-0.5 font-mono text-2xl font-semibold">{data.total_users}</p>
              </div>
            </div>

            <div className="flex items-center gap-4 rounded-xl border border-[var(--border)] bg-white p-5">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#f1f3f1] text-[var(--ink-muted)]">
                <FileText className="h-5 w-5" aria-hidden="true" />
              </span>
              <div>
                <p className="text-xs text-[var(--ink-muted)]">Documents</p>
                <p className="mt-0.5 font-mono text-2xl font-semibold">{data.total_documents}</p>
              </div>
            </div>

            <div className="flex items-center gap-4 rounded-xl border border-[var(--border)] bg-white p-5">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#fef6e7] text-amber-700">
                <DollarSign className="h-5 w-5" aria-hidden="true" />
              </span>
              <div>
                <p className="text-xs text-[var(--ink-muted)]">
                  Spend ({data.billing_month})
                </p>
                <p className="mt-0.5 font-mono text-2xl font-semibold">
                  ${Number(data.llm_cost_this_month_usd).toFixed(4)}
                </p>
                <p className="text-[11px] text-[var(--ink-muted)]">
                  {data.pages_used_this_month} pages
                </p>
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-[var(--border)] bg-white p-5">
            <h2 className="text-sm font-semibold text-[var(--ink)]">Infrastructure Readiness</h2>
            <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
              {Object.entries(data.checks).map(([name, info]) => (
                <div
                  key={name}
                  className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-[#fafbfa] px-4 py-3"
                >
                  <span className="text-xs font-semibold uppercase text-[var(--ink)]">{name}</span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                      info.ok ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"
                    }`}
                  >
                    {info.ok ? "Healthy" : info.detail}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </main>
  );
}
