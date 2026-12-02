"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { adminFetch } from "@/lib/api";

type OrgSummary = {
  id: string;
  name: string;
  slug: string;
  member_count: number;
  document_count: number;
  pages_used_this_month: number;
  monthly_page_quota: number;
  llm_cost_this_month_usd: string;
  llm_monthly_spend_cap_usd: string;
  llm_kill_switch: boolean;
  created_at: string;
};

export default function AdminOrganizationsPage() {
  const router = useRouter();
  const [orgs, setOrgs] = useState<OrgSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [savingId, setSavingId] = useState<string | null>(null);

  async function loadOrgs() {
    setError(null);
    try {
      const list = await adminFetch<OrgSummary[]>("/api/v1/admin/organizations");
      setOrgs(list);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load organizations";
      if (msg.includes("401")) {
        router.push("/login");
        return;
      }
      setError(msg);
    }
  }

  useEffect(() => {
    void loadOrgs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function updateOrg(
    orgId: string,
    patch: {
      monthly_page_quota?: number;
      llm_monthly_spend_cap_usd?: string;
      llm_kill_switch?: boolean;
    },
  ) {
    setSavingId(orgId);
    setError(null);
    try {
      const updated = await adminFetch<OrgSummary>(`/api/v1/admin/organizations/${orgId}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      });
      setOrgs((prev) => prev.map((o) => (o.id === orgId ? updated : o)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    } finally {
      setSavingId(null);
    }
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
      <div>
        <h1 className="text-2xl font-semibold text-[var(--ink)]">Organizations</h1>
        <p className="text-xs text-[var(--ink-muted)]">
          Manage tenant quotas, spend caps, and emergency AI kill switches.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-[var(--border)] bg-white">
        <table className="min-w-full divide-y divide-[var(--border)] text-left text-xs">
          <thead className="bg-[#fafbfa] text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            <tr>
              <th className="px-4 py-3">Organization</th>
              <th className="px-4 py-3">Users / Docs</th>
              <th className="px-4 py-3">Pages (Month / Quota)</th>
              <th className="px-4 py-3">LLM Spend / Cap</th>
              <th className="px-4 py-3">Kill Switch</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {orgs.map((org) => (
              <tr key={org.id}>
                <td className="px-4 py-3">
                  <p className="font-semibold text-[var(--ink)]">{org.name}</p>
                  <p className="font-mono text-[11px] text-[var(--ink-muted)]">{org.slug}</p>
                </td>
                <td className="px-4 py-3 font-mono">
                  {org.member_count} / {org.document_count}
                </td>
                <td className="px-4 py-3 font-mono">
                  {org.pages_used_this_month} / {org.monthly_page_quota}
                </td>
                <td className="px-4 py-3 font-mono">
                  ${Number(org.llm_cost_this_month_usd).toFixed(4)} / $
                  {org.llm_monthly_spend_cap_usd}
                </td>
                <td className="px-4 py-3">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                      org.llm_kill_switch
                        ? "bg-red-50 text-red-700"
                        : "bg-emerald-50 text-emerald-700"
                    }`}
                  >
                    {org.llm_kill_switch ? "Paused" : "Active"}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  <div className="inline-flex gap-2">
                    <button
                      type="button"
                      disabled={savingId === org.id}
                      onClick={() =>
                        void updateOrg(org.id, {
                          monthly_page_quota: org.monthly_page_quota + 500,
                        })
                      }
                      className="rounded-lg border border-[var(--border)] px-2.5 py-1 hover:bg-[var(--bg)] disabled:opacity-50"
                    >
                      +500 Pages
                    </button>
                    <button
                      type="button"
                      disabled={savingId === org.id}
                      onClick={() =>
                        void updateOrg(org.id, { llm_kill_switch: !org.llm_kill_switch })
                      }
                      className={`rounded-lg px-2.5 py-1 text-white disabled:opacity-50 ${
                        org.llm_kill_switch
                          ? "bg-emerald-600 hover:bg-emerald-700"
                          : "bg-red-600 hover:bg-red-700"
                      }`}
                    >
                      {org.llm_kill_switch ? "Resume" : "Pause AI"}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  );
}
