"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AdminApiError, adminFetch } from "@/lib/api";

interface HealthCheck {
  ok: boolean;
  detail: string;
}

interface OverviewData {
  billing_month: string;
  total_organizations: number;
  total_users: number;
  total_documents: number;
  documents_by_status: Record<string, number>;
  pages_used_this_month: number;
  llm_cost_this_month_usd: string;
  global_llm_kill_switch: boolean;
  checks: Record<string, HealthCheck>;
}

const PIPELINE_STATUSES = [
  {
    key: "approved",
    label: "APPROVED",
    barColor: "bg-[#16a34a]",
    iconBg: "bg-[#eaf4ee] text-[#145334]",
  },
  {
    key: "needs_review",
    label: "NEEDS_REVIEW",
    barColor: "bg-[#d97706]",
    iconBg: "bg-[#fef3c7] text-[#b45309]",
  },
  {
    key: "processing",
    label: "PROCESSING",
    barColor: "bg-[#2563eb]",
    iconBg: "bg-[#dbeafe] text-[#1d4ed8]",
  },
  {
    key: "failed",
    label: "FAILED",
    barColor: "bg-[#dc2626]",
    iconBg: "bg-[#fee2e2] text-[#b91c1c]",
  },
] as const;

function StatusTileIcon({ statusKey }: { statusKey: string }) {
  if (statusKey === "approved") {
    return (
      <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path
          d="M8 1.75L3 3.75v3.75c0 3 2.1 5.75 5 6.5 2.9-.75 5-3.5 5-6.5V3.75L8 1.75Z"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeLinejoin="round"
        />
        <path
          d="M6 8l1.3 1.3L10.3 6.3"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }
  if (statusKey === "failed") {
    return (
      <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path
          d="M5 5l6 6M11 5l-6 6"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
      </svg>
    );
  }
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M4.5 2.5h4.75L12 5.25V13.5H4.5V2.5Z"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
      <path d="M6.5 8.25h3M6.5 10.75h2" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

export default function AdminOverviewPage() {
  const router = useRouter();
  const [data, setData] = useState<OverviewData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    adminFetch<OverviewData>("/api/v1/admin/overview")
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof AdminApiError && err.status === 401) {
          router.replace("/login");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load overview");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [router]);

  const totalDocs = data?.total_documents ?? 0;
  const approvedCount = data?.documents_by_status["approved"] ?? 0;
  const approvedPct = totalDocs > 0 ? ((approvedCount / totalDocs) * 100).toFixed(1) : "0.0";
  const allChecksHealthy = data
    ? Object.values(data.checks).every((check) => check.ok)
    : true;

  const formattedSpend = data
    ? Number(data.llm_cost_this_month_usd || 0).toLocaleString("en-US", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })
    : "0.00";

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#145334]">
            Platform Control
          </p>
          <h1 className="mt-1.5 text-2xl sm:text-3xl font-semibold tracking-tight text-[#111827]">
            System health &amp; tenant telemetry.
          </h1>
          <p className="mt-1 text-sm text-[#6b7280]">
            Live metrics across all customer organizations.
          </p>
        </div>

        <Link
          href="/organizations"
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#145334] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[#0f4229]"
        >
          <span>Manage organizations</span>
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path
              d="M6 3.5L10.5 8 6 12.5"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </Link>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[1, 2, 3, 4].map((item) => (
            <div
              key={item}
              className="h-32 animate-pulse rounded-2xl border border-[#e5e9e4] bg-white p-5"
            />
          ))}
        </div>
      )}

      {data && (
        <>
          {/* KPI Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <div className="rounded-2xl border border-[#e5e9e4] bg-white p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#6b7280]">Organizations</span>
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#f3f6f3] text-[#145334]">
                  <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path
                      d="M2.5 14V3.5C2.5 2.95 2.95 2.5 3.5 2.5H9.5C10.05 2.5 10.5 2.95 10.5 3.5V14M10.5 6.5H12.5C13.05 6.5 13.5 6.95 13.5 7.5V14M1.5 14H14.5M5 5.5H6M7.5 5.5H8.5M5 8H6M7.5 8H8.5"
                      stroke="currentColor"
                      strokeWidth="1.35"
                      strokeLinecap="round"
                    />
                  </svg>
                </span>
              </div>
              <p className="mt-3 text-3xl font-semibold tracking-tight text-[#111827] tabular-nums">
                {data.total_organizations.toLocaleString()}
              </p>
              <p className="mt-2 text-xs text-[#9ca3af]">Active customer workspaces</p>
            </div>

            <div className="rounded-2xl border border-[#e5e9e4] bg-white p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#6b7280]">Users</span>
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#f3f6f3] text-[#145334]">
                  <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <circle cx="6" cy="5.5" r="2.25" stroke="currentColor" strokeWidth="1.35" />
                    <path
                      d="M2 13c0-2 1.8-3.25 4-3.25s4 1.25 4 3.25M11 4.5a2 2 0 0 1 0 3.5M14 13c0-1.5-1.1-2.6-2.5-3"
                      stroke="currentColor"
                      strokeWidth="1.35"
                      strokeLinecap="round"
                    />
                  </svg>
                </span>
              </div>
              <p className="mt-3 text-3xl font-semibold tracking-tight text-[#111827] tabular-nums">
                {data.total_users.toLocaleString()}
              </p>
              <p className="mt-2 text-xs text-[#9ca3af]">Across all organizations</p>
            </div>

            <div className="rounded-2xl border border-[#e5e9e4] bg-white p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#6b7280]">Documents</span>
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#f3f6f3] text-[#145334]">
                  <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path
                      d="M4 2.5h5.25L12.5 5.75V13.5H4V2.5Z"
                      stroke="currentColor"
                      strokeWidth="1.35"
                      strokeLinejoin="round"
                    />
                    <path
                      d="M6 8.5h4M6 11h2.75"
                      stroke="currentColor"
                      strokeWidth="1.35"
                      strokeLinecap="round"
                    />
                  </svg>
                </span>
              </div>
              <p className="mt-3 text-3xl font-semibold tracking-tight text-[#111827] tabular-nums">
                {data.total_documents.toLocaleString()}
              </p>
              <p className="mt-2 text-xs text-[#9ca3af]">Total invoices processed</p>
            </div>

            <div className="rounded-2xl border border-[#e5e9e4] bg-white p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#6b7280]">Monthly Spend</span>
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#f3f6f3] text-[#145334] text-sm font-semibold">
                  $
                </span>
              </div>
              <p className="mt-3 text-3xl font-semibold tracking-tight text-[#111827] tabular-nums">
                ${formattedSpend}
              </p>
              <p className="mt-2 text-xs text-[#9ca3af]">
                {data.pages_used_this_month.toLocaleString()} pages processed ({data.billing_month})
              </p>
            </div>
          </div>

          {/* Pipeline + Infrastructure Grid */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Document Pipeline Breakdown */}
            <div className="rounded-2xl border border-[#e5e9e4] bg-white p-6 flex flex-col justify-between">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="text-base font-semibold text-[#111827]">
                      Document Pipeline Breakdown
                    </h2>
                    <p className="mt-0.5 text-xs text-[#6b7280]">
                      All-time document status distribution
                    </p>
                  </div>
                  <span className="text-[11px] text-[#9ca3af]">Live snapshot</span>
                </div>

                <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {PIPELINE_STATUSES.map((status) => {
                    const count = data.documents_by_status[status.key] ?? 0;
                    return (
                      <div
                        key={status.key}
                        className="flex items-center justify-between rounded-xl border border-[#ecefe9] bg-[#fcfdfc] px-4 py-3.5"
                      >
                        <div className="flex items-center gap-2.5">
                          <span
                            className={`flex h-7 w-7 items-center justify-center rounded-lg ${status.iconBg}`}
                          >
                            <StatusTileIcon statusKey={status.key} />
                          </span>
                          <span className="text-[11px] font-semibold tracking-wide text-[#4b5563]">
                            {status.label}
                          </span>
                        </div>
                        <span className="text-lg font-semibold text-[#111827] tabular-nums">
                          {count.toLocaleString()}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="mt-6">
                <div className="flex h-2 w-full overflow-hidden rounded-full bg-[#eef1ec]">
                  {totalDocs > 0 &&
                    PIPELINE_STATUSES.map((status) => {
                      const count = data.documents_by_status[status.key] ?? 0;
                      const widthPct = (count / totalDocs) * 100;
                      if (widthPct <= 0) return null;
                      return (
                        <div
                          key={status.key}
                          className={`${status.barColor} h-full`}
                          style={{ width: `${widthPct}%` }}
                          title={`${status.label}: ${count}`}
                        />
                      );
                    })}
                </div>
                <div className="mt-2.5 flex items-center justify-between text-xs text-[#6b7280]">
                  <span>{approvedPct}% approved</span>
                  <span>{totalDocs.toLocaleString()} total documents</span>
                </div>
              </div>
            </div>

            {/* Infrastructure Readiness */}
            <div className="rounded-2xl border border-[#e5e9e4] bg-white p-6 flex flex-col justify-between">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="text-base font-semibold text-[#111827]">
                      Infrastructure Readiness
                    </h2>
                    <p className="mt-0.5 text-xs text-[#6b7280]">Core service availability</p>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
                      allChecksHealthy
                        ? "bg-[#eaf4ee] text-[#145334]"
                        : "bg-red-50 text-red-700"
                    }`}
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        allChecksHealthy ? "bg-[#16a34a]" : "bg-red-600"
                      }`}
                    />
                    {allChecksHealthy ? "Operational" : "Degraded"}
                  </span>
                </div>

                <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
                  {Object.entries(data.checks).map(([name, check]) => (
                    <div
                      key={name}
                      className="rounded-xl border border-[#ecefe9] bg-[#fcfdfc] p-4"
                    >
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-[#6b7280]">
                        {name}
                      </p>
                      <div className="mt-2.5">
                        <span
                          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                            check.ok
                              ? "bg-[#eaf4ee] text-[#145334]"
                              : "bg-red-50 text-red-700"
                          }`}
                        >
                          <span
                            className={`h-1.5 w-1.5 rounded-full ${
                              check.ok ? "bg-[#16a34a]" : "bg-red-600"
                            }`}
                          />
                          {check.ok ? "Healthy" : "Down"}
                        </span>
                      </div>
                      <p className="mt-2.5 text-[11px] text-[#9ca3af] truncate" title={check.detail}>
                        {check.detail}
                      </p>
                    </div>
                  ))}
                </div>
              </div>

              {/* Global LLM Kill Switch */}
              <div className="mt-5 flex items-center justify-between gap-4 rounded-xl border border-[#ecefe9] bg-[#f8faf7] px-4 py-3.5">
                <div className="flex items-center gap-3">
                  <span
                    className={`h-2.5 w-2.5 rounded-full ${
                      data.global_llm_kill_switch ? "bg-red-600" : "bg-[#16a34a]"
                    }`}
                  />
                  <div>
                    <p className="text-sm font-medium text-[#111827]">Global LLM Kill Switch</p>
                    <p className="text-xs text-[#6b7280]">
                      {data.global_llm_kill_switch
                        ? "AI extraction is paused platform-wide"
                        : "AI processing is enabled platform-wide"}
                    </p>
                  </div>
                </div>
                <span
                  title="Configured via GLOBAL_LLM_KILL_SWITCH environment setting"
                  className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ${
                    data.global_llm_kill_switch
                      ? "bg-red-100 text-red-800"
                      : "bg-[#145334] text-white"
                  }`}
                >
                  {data.global_llm_kill_switch ? "Paused" : "Active"}
                </span>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
