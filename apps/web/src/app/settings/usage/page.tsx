"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

type UsageSummary = {
  billing_month: string;
  pages_used: number;
  monthly_page_quota: number;
  llm_cost_usd: string;
  llm_monthly_spend_cap_usd: string;
  active_jobs: number;
  max_concurrent_jobs: number;
  llm_kill_switch: boolean;
  global_llm_kill_switch: boolean;
};

export default function UsageSettingsPage() {
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function loadUsage() {
    setError(null);
    try {
      const data = await apiFetch<UsageSummary>("/api/v1/usage/summary");
      setUsage(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load usage summary");
    }
  }

  useEffect(() => {
    void loadUsage();
  }, []);

  async function toggleKillSwitch() {
    if (!usage) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await apiFetch<UsageSummary>("/api/v1/usage/controls", {
        method: "PATCH",
        body: JSON.stringify({ llm_kill_switch: !usage.llm_kill_switch }),
      });
      setUsage(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update kill switch");
    } finally {
      setSaving(false);
    }
  }

  const pagePct =
    usage && usage.monthly_page_quota > 0
      ? Math.min(100, Math.round((usage.pages_used / usage.monthly_page_quota) * 100))
      : 0;
  const spendCap = usage ? Number(usage.llm_monthly_spend_cap_usd) : 0;
  const spendUsed = usage ? Number(usage.llm_cost_usd) : 0;
  const spendPct = spendCap > 0 ? Math.min(100, Math.round((spendUsed / spendCap) * 100)) : 0;

  return (
    <main className="mx-auto max-w-4xl px-6 py-10">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-gray-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Usage &amp; Quotas</h1>
          <p className="text-sm text-gray-600">
            Monthly page allowance, LLM spend cap, and emergency kill switch.
          </p>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <Link href="/dashboard" className="font-medium text-gray-600 hover:text-gray-900">
            Dashboard
          </Link>
          <Link href="/documents" className="font-medium text-gray-600 hover:text-gray-900">
            Documents
          </Link>
          <Link href="/settings/team" className="font-medium text-gray-600 hover:text-gray-900">
            Team
          </Link>
        </div>
      </div>

      {error && (
        <div className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      {usage && (
        <div className="mt-6 space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="rounded-lg border border-gray-200 bg-white p-5">
              <div className="flex items-center justify-between text-xs font-medium text-gray-500">
                <span>MONTHLY PAGES ({usage.billing_month})</span>
                <span>{pagePct}%</span>
              </div>
              <p className="mt-2 text-2xl font-semibold text-gray-900">
                {usage.pages_used} / {usage.monthly_page_quota}
              </p>
              <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-gray-100">
                <div
                  className="h-full bg-indigo-600"
                  style={{ width: `${pagePct}%` }}
                />
              </div>
            </div>

            <div className="rounded-lg border border-gray-200 bg-white p-5">
              <div className="flex items-center justify-between text-xs font-medium text-gray-500">
                <span>LLM SPEND CAP (USD)</span>
                <span>{spendPct}%</span>
              </div>
              <p className="mt-2 text-2xl font-semibold text-gray-900">
                ${spendUsed.toFixed(4)} / ${spendCap.toFixed(2)}
              </p>
              <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-gray-100">
                <div
                  className={`h-full ${spendPct >= 90 ? "bg-red-600" : "bg-emerald-600"}`}
                  style={{ width: `${spendPct}%` }}
                />
              </div>
            </div>
          </div>

          <div className="rounded-lg border border-gray-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-gray-900">Concurrency &amp; Kill Switch</h2>
            <p className="mt-1 text-xs text-gray-600">
              Active background jobs: {usage.active_jobs} / {usage.max_concurrent_jobs}
            </p>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-4 rounded border border-gray-200 bg-gray-50 p-4">
              <div>
                <p className="text-sm font-medium text-gray-900">Organization LLM Kill Switch</p>
                <p className="text-xs text-gray-600">
                  When enabled, new document processing jobs are blocked immediately with 503.
                </p>
                {usage.global_llm_kill_switch && (
                  <p className="mt-1 text-xs font-semibold text-red-600">
                    Global platform LLM kill switch is currently ACTIVE.
                  </p>
                )}
              </div>
              <button
                type="button"
                disabled={saving}
                onClick={() => void toggleKillSwitch()}
                className={`rounded-md px-4 py-2 text-xs font-medium text-white disabled:opacity-50 ${
                  usage.llm_kill_switch
                    ? "bg-emerald-600 hover:bg-emerald-700"
                    : "bg-red-600 hover:bg-red-700"
                }`}
              >
                {saving
                  ? "Updating..."
                  : usage.llm_kill_switch
                    ? "Resume LLM Processing"
                    : "Pause LLM Processing"}
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
