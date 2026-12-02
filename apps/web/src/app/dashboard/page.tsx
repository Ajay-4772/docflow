"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch, downloadApiFile } from "@/lib/api";

type DocumentStats = {
  total_documents: number;
  by_status: Record<string, number>;
  approved_total_amount: string;
};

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

type DocumentItem = {
  id: string;
  original_filename: string;
  status: string;
  vendor_name: string | null;
  invoice_number: string | null;
  total_amount: string | null;
  currency: string;
  created_at: string;
};

type DocumentListResponse = {
  items: DocumentItem[];
  total: number;
};

const STATUS_ORDER = [
  "APPROVED",
  "NEEDS_REVIEW",
  "PROCESSING",
  "QUEUED",
  "UPLOADED",
  "FAILED",
  "REJECTED",
];

export default function DashboardPage() {
  const [stats, setStats] = useState<DocumentStats | null>(null);
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [recentDocs, setRecentDocs] = useState<DocumentItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);

  async function loadDashboard() {
    setError(null);
    try {
      const [statsRes, usageRes, docsRes] = await Promise.all([
        apiFetch<DocumentStats>("/api/v1/documents/stats/summary"),
        apiFetch<UsageSummary>("/api/v1/usage/summary"),
        apiFetch<DocumentListResponse>("/api/v1/documents?limit=8&offset=0"),
      ]);
      setStats(statsRes);
      setUsage(usageRes);
      setRecentDocs(docsRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    }
  }

  useEffect(() => {
    void loadDashboard();
  }, []);

  async function handleBatchCsv(onlyApproved: boolean) {
    setDownloading(true);
    setError(null);
    try {
      const query = onlyApproved ? "?status=APPROVED" : "";
      const filename = onlyApproved ? "docflow-approved-invoices.csv" : "docflow-all-invoices.csv";
      await downloadApiFile(`/api/v1/exports/batch.csv${query}`, filename);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to export CSV");
    } finally {
      setDownloading(false);
    }
  }

  const approvedCount = stats?.by_status["APPROVED"] ?? 0;
  const needsReviewCount = stats?.by_status["NEEDS_REVIEW"] ?? 0;
  const failedCount = stats?.by_status["FAILED"] ?? 0;

  return (
    <main className="mx-auto max-w-6xl px-6 py-10">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-gray-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Operations Dashboard</h1>
          <p className="text-sm text-gray-600">
            Invoice throughput, review queue, quota health, and batch exports.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <Link href="/documents" className="font-medium text-gray-600 hover:text-gray-900">
            Documents
          </Link>
          <Link href="/settings/usage" className="font-medium text-gray-600 hover:text-gray-900">
            Usage &amp; Quotas
          </Link>
          <Link href="/audit" className="font-medium text-gray-600 hover:text-gray-900">
            Audit Log
          </Link>
          <Link href="/settings/team" className="font-medium text-gray-600 hover:text-gray-900">
            Team
          </Link>
          <Link
            href="/documents/upload"
            className="rounded-md bg-indigo-600 px-3 py-1.5 font-medium text-white hover:bg-indigo-700"
          >
            Upload Invoice
          </Link>
        </div>
      </div>

      {error && (
        <div className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-gray-200 bg-white p-4">
          <p className="text-xs font-medium uppercase text-gray-500">Total Documents</p>
          <p className="mt-2 text-2xl font-semibold text-gray-900">
            {stats ? stats.total_documents : "—"}
          </p>
          <p className="mt-1 text-xs text-gray-500">{approvedCount} approved</p>
        </div>
        <div className="rounded-lg border border-gray-200 bg-white p-4">
          <p className="text-xs font-medium uppercase text-gray-500">Approved Value</p>
          <p className="mt-2 text-2xl font-semibold text-gray-900">
            {stats ? `INR ${Number(stats.approved_total_amount).toLocaleString("en-IN")}` : "—"}
          </p>
          <p className="mt-1 text-xs text-gray-500">Ready for ERP / Tally</p>
        </div>
        <div className="rounded-lg border border-gray-200 bg-white p-4">
          <p className="text-xs font-medium uppercase text-gray-500">Needs Review</p>
          <p className="mt-2 text-2xl font-semibold text-amber-600">
            {stats ? needsReviewCount : "—"}
          </p>
          <p className="mt-1 text-xs text-gray-500">{failedCount} failed</p>
        </div>
        <div className="rounded-lg border border-gray-200 bg-white p-4">
          <p className="text-xs font-medium uppercase text-gray-500">Monthly Quota</p>
          <p className="mt-2 text-2xl font-semibold text-gray-900">
            {usage ? `${usage.pages_used} / ${usage.monthly_page_quota}` : "—"}
          </p>
          <p className="mt-1 text-xs text-gray-500">
            {usage ? `$${Number(usage.llm_cost_usd).toFixed(4)} / $${usage.llm_monthly_spend_cap_usd}` : ""}
          </p>
        </div>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-lg border border-gray-200 bg-white p-5 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-gray-900">Pipeline Status Breakdown</h2>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={downloading}
                onClick={() => void handleBatchCsv(true)}
                className="rounded border border-gray-300 bg-white px-2.5 py-1 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
              >
                Export Approved CSV
              </button>
              <button
                type="button"
                disabled={downloading}
                onClick={() => void handleBatchCsv(false)}
                className="rounded border border-gray-300 bg-white px-2.5 py-1 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
              >
                Export All CSV
              </button>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {STATUS_ORDER.map((st) => (
              <div key={st} className="rounded border border-gray-100 bg-gray-50 p-3">
                <p className="text-[11px] font-medium text-gray-500">{st}</p>
                <p className="mt-1 text-lg font-semibold text-gray-900">
                  {stats?.by_status[st] ?? 0}
                </p>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-lg border border-gray-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-gray-900">Quota &amp; Kill Switch</h2>
            <Link href="/settings/usage" className="text-xs font-medium text-indigo-600 hover:underline">
              Manage
            </Link>
          </div>
          {usage ? (
            <dl className="mt-4 space-y-2.5 text-xs">
              <div className="flex justify-between">
                <dt className="text-gray-500">Billing Month</dt>
                <dd className="font-mono text-gray-900">{usage.billing_month}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Active Jobs</dt>
                <dd className="font-mono text-gray-900">
                  {usage.active_jobs} / {usage.max_concurrent_jobs}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Org LLM Kill Switch</dt>
                <dd
                  className={`font-semibold ${
                    usage.llm_kill_switch ? "text-red-600" : "text-emerald-600"
                  }`}
                >
                  {usage.llm_kill_switch ? "ACTIVE (Paused)" : "Normal"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Global Kill Switch</dt>
                <dd
                  className={`font-semibold ${
                    usage.global_llm_kill_switch ? "text-red-600" : "text-emerald-600"
                  }`}
                >
                  {usage.global_llm_kill_switch ? "ACTIVE" : "Normal"}
                </dd>
              </div>
            </dl>
          ) : (
            <p className="mt-4 text-xs text-gray-500">Loading usage...</p>
          )}
        </div>
      </div>

      <div className="mt-6 overflow-hidden rounded-lg border border-gray-200 bg-white">
        <div className="flex items-center justify-between border-b border-gray-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-gray-900">Recent Invoices</h2>
          <Link href="/documents" className="text-xs font-medium text-indigo-600 hover:underline">
            View all
          </Link>
        </div>
        <table className="min-w-full divide-y divide-gray-200 text-left text-sm">
          <thead className="bg-gray-50 text-xs font-medium uppercase text-gray-500">
            <tr>
              <th className="px-4 py-2.5">File</th>
              <th className="px-4 py-2.5">Vendor</th>
              <th className="px-4 py-2.5">Invoice #</th>
              <th className="px-4 py-2.5">Total</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {recentDocs.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-xs text-gray-500">
                  No documents uploaded yet.
                </td>
              </tr>
            ) : (
              recentDocs.map((doc) => (
                <tr key={doc.id} className="hover:bg-gray-50">
                  <td className="px-4 py-2.5 font-medium text-gray-900">{doc.original_filename}</td>
                  <td className="px-4 py-2.5 text-gray-600">{doc.vendor_name ?? "—"}</td>
                  <td className="px-4 py-2.5 text-gray-600">{doc.invoice_number ?? "—"}</td>
                  <td className="px-4 py-2.5 text-gray-600">
                    {doc.total_amount ? `${doc.currency} ${doc.total_amount}` : "—"}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="rounded bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-800">
                      {doc.status}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-right text-xs">
                    <Link
                      href={`/documents/${doc.id}`}
                      className="font-medium text-indigo-600 hover:underline"
                    >
                      Open
                    </Link>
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
