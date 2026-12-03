"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AdminApiError, adminFetch } from "@/lib/api";

interface OrgSummary {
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
}

function getOrgInitials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length >= 2) {
    return `${words[0][0]}${words[1][0]}`.toUpperCase();
  }
  return name.slice(0, 2).toUpperCase() || "OR";
}

export default function AdminOrganizationsPage() {
  const router = useRouter();
  const [orgs, setOrgs] = useState<OrgSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  async function loadOrgs() {
    setLoading(true);
    setError(null);
    try {
      const data = await adminFetch<OrgSummary[]>("/api/v1/admin/organizations");
      setOrgs(data);
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to load organizations");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadOrgs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function patchOrg(
    orgId: string,
    payload: {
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
        body: JSON.stringify(payload),
      });
      setOrgs((prev) => prev.map((item) => (item.id === orgId ? updated : item)));
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to update organization");
    } finally {
      setSavingId(null);
    }
  }

  const filtered = orgs.filter((org) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return org.name.toLowerCase().includes(q) || org.slug.toLowerCase().includes(q);
  });

  const currentPeriod = new Date().toLocaleDateString("en-US", {
    month: "long",
    year: "numeric",
  });

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#145334]">
            Tenant Management
          </p>
          <h1 className="mt-1.5 text-2xl sm:text-3xl font-semibold tracking-tight text-[#111827]">
            Organizations
          </h1>
          <p className="mt-1 text-sm text-[#6b7280]">
            Manage quotas, AI access, and organization status.
          </p>
        </div>

        <div className="relative w-full sm:w-72">
          <svg
            width="15"
            height="15"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
            className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[#9ca3af]"
          >
            <circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.4" />
            <path d="M10.5 10.5L13.5 13.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
          </svg>
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search organization"
            className="w-full rounded-xl border border-[#e5e9e4] bg-white py-2.5 pl-9 pr-3.5 text-sm text-[#111827] placeholder-[#9ca3af] outline-none transition focus:border-[#145334] focus:ring-2 focus:ring-[#145334]/15"
          />
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="h-64 animate-pulse rounded-2xl border border-[#e5e9e4] bg-white" />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-[#e5e9e4] bg-white">
          <div className="flex items-center justify-between border-b border-[#ecefe9] px-6 py-3.5 text-xs text-[#6b7280]">
            <span>
              <strong className="font-semibold text-[#111827]">{filtered.length}</strong>{" "}
              {filtered.length === 1 ? "organization" : "organizations"}
            </span>
            <span>
              Quota period: <strong className="font-medium text-[#111827]">{currentPeriod}</strong>
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-[#ecefe9] text-sm">
              <thead className="bg-[#f8faf7] text-left text-[11px] font-semibold uppercase tracking-wider text-[#6b7280]">
                <tr>
                  <th className="px-6 py-3.5">Organization</th>
                  <th className="px-4 py-3.5">Users / Docs</th>
                  <th className="px-4 py-3.5">
                    <div>Pages</div>
                    <div className="text-[10px] font-normal text-[#9ca3af]">Month / Quota</div>
                  </th>
                  <th className="px-4 py-3.5">LLM Spend / Cap</th>
                  <th className="px-4 py-3.5">Status</th>
                  <th className="px-6 py-3.5">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ecefe9] bg-white">
                {filtered.map((org) => {
                  const busy = savingId === org.id;
                  const quota = Math.max(org.monthly_page_quota, 1);
                  const pct = Math.min(100, Math.round((org.pages_used_this_month / quota) * 100));
                  const barColor =
                    pct >= 90 ? "bg-red-500" : pct >= 75 ? "bg-amber-500" : "bg-[#145334]";

                  return (
                    <tr key={org.id} className="hover:bg-[#fafbf9] transition-colors">
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-3">
                          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#eaf4ee] text-xs font-semibold text-[#145334]">
                            {getOrgInitials(org.name)}
                          </span>
                          <div>
                            <p className="font-medium text-[#111827]">{org.name}</p>
                            <p className="font-mono text-xs text-[#9ca3af]">{org.slug}</p>
                          </div>
                        </div>
                      </td>

                      <td className="px-4 py-4 tabular-nums">
                        <p className="text-xs font-medium text-[#111827]">
                          {org.member_count.toLocaleString()} users
                        </p>
                        <p className="mt-0.5 text-xs text-[#9ca3af]">
                          {org.document_count.toLocaleString()} docs
                        </p>
                      </td>

                      <td className="px-4 py-4 tabular-nums">
                        <div className="w-36">
                          <div className="flex items-center gap-1 text-xs">
                            <span className="font-semibold text-[#111827]">
                              {org.pages_used_this_month.toLocaleString()}
                            </span>
                            <span className="text-[#9ca3af]">
                              / {org.monthly_page_quota.toLocaleString()}
                            </span>
                          </div>
                          <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-[#e5e9e4]">
                            <div
                              className={`h-full rounded-full ${barColor}`}
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      </td>

                      <td className="px-4 py-4 tabular-nums">
                        <p className="text-xs font-semibold text-[#111827]">
                          ${Number(org.llm_cost_this_month_usd).toFixed(4)}
                        </p>
                        <p className="mt-0.5 text-xs text-[#9ca3af]">
                          / ${Number(org.llm_monthly_spend_cap_usd).toFixed(2)}
                        </p>
                      </td>

                      <td className="px-4 py-4">
                        {org.llm_kill_switch ? (
                          <span className="inline-flex items-center gap-1.5 rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700">
                            <span className="h-1.5 w-1.5 rounded-full bg-red-600" />
                            Paused
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#eaf4ee] px-2.5 py-1 text-xs font-medium text-[#145334]">
                            <span className="h-1.5 w-1.5 rounded-full bg-[#16a34a]" />
                            Active
                          </span>
                        )}
                      </td>

                      <td className="px-6 py-4">
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              patchOrg(org.id, {
                                monthly_page_quota: org.monthly_page_quota + 500,
                              })
                            }
                            className="rounded-lg border border-[#e5e9e4] bg-white px-2.5 py-1.5 text-xs font-medium text-[#374151] transition hover:bg-[#f5f7f4] disabled:opacity-50"
                          >
                            +500 Pages
                          </button>

                          <button
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              patchOrg(org.id, {
                                llm_kill_switch: !org.llm_kill_switch,
                              })
                            }
                            className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium transition disabled:opacity-50 ${
                              org.llm_kill_switch
                                ? "border-[#bbf7d0] bg-[#eaf4ee] text-[#145334] hover:bg-[#dcfce7]"
                                : "border-red-200 bg-red-50 text-red-700 hover:bg-red-100"
                            }`}
                          >
                            {org.llm_kill_switch ? "Resume" : "Pause AI"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-6 py-10 text-center text-sm text-[#6b7280]">
                      No organizations match your filter.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
