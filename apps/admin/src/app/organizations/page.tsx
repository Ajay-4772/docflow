"use client";

import { Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AdminApiError, adminFetch } from "@/lib/api";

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
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [savingId, setSavingId] = useState<string | null>(null);

  async function loadOrgs() {
    setError(null);
    try {
      const list = await adminFetch<OrgSummary[]>("/api/v1/admin/organizations");
      setOrgs(list);
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to load organizations");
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

  const filtered = orgs.filter(
    (o) =>
      o.name.toLowerCase().includes(search.toLowerCase()) ||
      o.slug.toLowerCase().includes(search.toLowerCase()),
  );

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--ink)]">Organizations</h1>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">
            Manage tenant quotas, spend caps, and emergency AI kill switches.
          </p>
        </div>
        <div className="relative w-full max-w-xs">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-muted)]"
            aria-hidden="true"
          />
          <input
            type="text"
            placeholder="Search organization"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-lg border border-[var(--border)] bg-white py-1.5 pl-8 pr-3 text-xs focus:border-[var(--accent)] focus:outline-none"
          />
        </div>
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
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-xs text-[var(--ink-muted)]">
                  No organizations found.
                </td>
              </tr>
            ) : (
              filtered.map((org) => (
                <tr key={org.id} className="hover:bg-[#fafbfa]">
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
                        className="rounded-lg border border-[var(--border)] bg-white px-2.5 py-1 hover:bg-[var(--bg)] disabled:opacity-50"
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
                            ? "bg-emerald-700 hover:bg-emerald-800"
                            : "bg-red-600 hover:bg-red-700"
                        }`}
                      >
                        {org.llm_kill_switch ? "Resume" : "Pause AI"}
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </main>
  );
}
