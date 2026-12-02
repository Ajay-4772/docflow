"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { adminFetch } from "@/lib/api";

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
        const msg = err instanceof Error ? err.message : "Failed to load";
        if (msg.includes("401")) {
          router.push("/login");
          return;
        }
        setError(msg);
      });
  }, [router]);

  async function handleLogout() {
    await adminFetch("/api/v1/admin/logout", { method: "POST" });
    router.push("/login");
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-[var(--ink)]">Platform Overview</h1>
          <p className="text-xs text-[var(--ink-muted)]">
            Cross-organization telemetry, spend, and infrastructure health.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            href="/organizations"
            className="rounded-lg bg-[var(--accent)] px-3.5 py-2 text-xs font-medium text-white hover:bg-[var(--accent-hover)]"
          >
            Manage Organizations
          </Link>
          <button
            type="button"
            onClick={() => void handleLogout()}
            className="rounded-lg border border-[var(--border)] bg-white px-3.5 py-2 text-xs font-medium text-red-600 hover:bg-red-50"
          >
            Log out
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {data && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-[var(--border)] bg-white p-5">
              <p className="text-xs text-[var(--ink-muted)]">Organizations</p>
              <p className="mt-1 font-mono text-2xl font-semibold">{data.total_organizations}</p>
            </div>
            <div className="rounded-xl border border-[var(--border)] bg-white p-5">
              <p className="text-xs text-[var(--ink-muted)]">Users</p>
              <p className="mt-1 font-mono text-2xl font-semibold">{data.total_users}</p>
            </div>
            <div className="rounded-xl border border-[var(--border)] bg-white p-5">
              <p className="text-xs text-[var(--ink-muted)]">Documents</p>
              <p className="mt-1 font-mono text-2xl font-semibold">{data.total_documents}</p>
            </div>
            <div className="rounded-xl border border-[var(--border)] bg-white p-5">
              <p className="text-xs text-[var(--ink-muted)]">
                LLM Spend ({data.billing_month})
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold">
                ${Number(data.llm_cost_this_month_usd).toFixed(4)}
              </p>
              <p className="text-[11px] text-[var(--ink-muted)]">
                {data.pages_used_this_month} pages processed
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {Object.entries(data.checks).map(([name, info]) => (
              <div
                key={name}
                className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-white p-4"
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
        </>
      )}
    </main>
  );
}
