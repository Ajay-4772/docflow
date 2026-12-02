"use client";

import { motion } from "framer-motion";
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
    <motion.main
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
      className="mx-auto max-w-4xl px-6 py-10"
    >
      <div className="pb-6">
        <h1 className="text-xl font-semibold tracking-tight text-[var(--ink)]">Usage</h1>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-6 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700"
        >
          {error}
        </div>
      )}

      {usage && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="surface-card p-5">
              <div className="flex items-center justify-between text-xs font-medium text-[var(--ink-muted)]">
                <span>Pages ({usage.billing_month})</span>
                <span className="font-mono">{pagePct}%</span>
              </div>
              <p className="mt-2 font-mono text-2xl font-semibold text-[var(--ink)]">
                {usage.pages_used} / {usage.monthly_page_quota}
              </p>
              <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-muted)]">
                <div
                  className="h-full bg-[var(--accent)] transition-[width] duration-500"
                  style={{ width: `${pagePct}%` }}
                />
              </div>
            </div>

            <div className="surface-card p-5">
              <div className="flex items-center justify-between text-xs font-medium text-[var(--ink-muted)]">
                <span>LLM spend</span>
                <span className="font-mono">{spendPct}%</span>
              </div>
              <p className="mt-2 font-mono text-2xl font-semibold text-[var(--ink)]">
                ${spendUsed.toFixed(4)} / ${spendCap.toFixed(2)}
              </p>
              <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-muted)]">
                <div
                  className={`h-full transition-[width] duration-500 ${
                    spendPct >= 90 ? "bg-red-600" : "bg-[var(--accent)]"
                  }`}
                  style={{ width: `${spendPct}%` }}
                />
              </div>
            </div>
          </div>

          <div className="surface-card flex flex-wrap items-center justify-between gap-4 p-5">
            <div>
              <p className="text-sm font-medium text-[var(--ink)]">LLM kill switch</p>
              <p className="mt-0.5 font-mono text-xs text-[var(--ink-muted)]">
                Active jobs: {usage.active_jobs} / {usage.max_concurrent_jobs}
              </p>
            </div>
            <button
              type="button"
              disabled={saving}
              onClick={() => void toggleKillSwitch()}
              className={`rounded-lg px-4 py-2 text-xs font-medium text-white transition-colors disabled:opacity-50 ${
                usage.llm_kill_switch
                  ? "bg-emerald-700 hover:bg-emerald-800"
                  : "bg-red-600 hover:bg-red-700"
              }`}
            >
              {saving ? "Saving..." : usage.llm_kill_switch ? "Resume" : "Pause"}
            </button>
          </div>
        </div>
      )}
    </motion.main>
  );
}
