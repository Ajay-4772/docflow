"use client";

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
      setError(err instanceof Error ? err.message : "Failed to load usage");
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
      setError(err instanceof Error ? err.message : "Failed to update");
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
    <main className="animate-enter mx-auto max-w-4xl px-6 py-10">
      <div className="pb-6">
        <h1 className="text-xl font-semibold tracking-tight text-zinc-950">Usage</h1>
      </div>

      {error && (
        <div className="mb-6 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
          {error}
        </div>
      )}

      {usage && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="card-minimal p-5">
              <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                <span>Pages ({usage.billing_month})</span>
                <span>{pagePct}%</span>
              </div>
              <p className="mt-2 text-2xl font-semibold text-zinc-950">
                {usage.pages_used} / {usage.monthly_page_quota}
              </p>
              <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-zinc-100">
                <div
                  className="h-full bg-zinc-950 transition-all duration-500"
                  style={{ width: `${pagePct}%` }}
                />
              </div>
            </div>

            <div className="card-minimal p-5">
              <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                <span>LLM Spend</span>
                <span>{spendPct}%</span>
              </div>
              <p className="mt-2 text-2xl font-semibold text-zinc-950">
                ${spendUsed.toFixed(4)} / ${spendCap.toFixed(2)}
              </p>
              <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-zinc-100">
                <div
                  className={`h-full transition-all duration-500 ${
                    spendPct >= 90 ? "bg-red-600" : "bg-zinc-950"
                  }`}
                  style={{ width: `${spendPct}%` }}
                />
              </div>
            </div>
          </div>

          <div className="card-minimal flex flex-wrap items-center justify-between gap-4 p-5">
            <div>
              <p className="text-sm font-medium text-zinc-950">LLM Kill Switch</p>
              <p className="mt-0.5 text-xs text-zinc-500">
                Jobs: {usage.active_jobs} / {usage.max_concurrent_jobs}
              </p>
            </div>
            <button
              type="button"
              disabled={saving}
              onClick={() => void toggleKillSwitch()}
              className={`rounded-lg px-4 py-2 text-xs font-medium text-white transition-all active:scale-[0.98] disabled:opacity-50 ${
                usage.llm_kill_switch
                  ? "bg-emerald-600 hover:bg-emerald-700"
                  : "bg-red-600 hover:bg-red-700"
              }`}
            >
              {saving ? "Saving..." : usage.llm_kill_switch ? "Resume" : "Pause"}
            </button>
          </div>
        </div>
      )}
    </main>
  );
}
