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

  return (
    <main className="animate-enter mx-auto max-w-6xl px-6 py-10">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-6">
        <h1 className="text-xl font-semibold tracking-tight text-zinc-950">Dashboard</h1>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={downloading}
            onClick={() => void handleBatchCsv(true)}
            className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-800 transition-all hover:border-zinc-300 hover:bg-zinc-50 disabled:opacity-50"
          >
            Approved CSV
          </button>
          <button
            type="button"
            disabled={downloading}
            onClick={() => void handleBatchCsv(false)}
            className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-800 transition-all hover:border-zinc-300 hover:bg-zinc-50 disabled:opacity-50"
          >
            All CSV
          </button>
          <Link
            href="/documents/upload"
            className="rounded-lg bg-zinc-950 px-3.5 py-1.5 text-xs font-medium text-white transition-all hover:bg-zinc-800 active:scale-[0.98]"
          >
            Upload
          </Link>
        </div>
      </div>

      {error && (
        <div className="mb-6 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card-minimal p-5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">Invoices</p>
          <p className="mt-2 text-2xl font-semibold text-zinc-950">
            {stats ? stats.total_documents : "—"}
          </p>
          <p className="mt-1 text-xs text-zinc-500">{approvedCount} approved</p>
        </div>
        <div className="card-minimal p-5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">Approved</p>
          <p className="mt-2 text-2xl font-semibold text-zinc-950">
            {stats ? `INR ${Number(stats.approved_total_amount).toLocaleString("en-IN")}` : "—"}
          </p>
        </div>
        <div className="card-minimal p-5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">Review</p>
          <p className="mt-2 text-2xl font-semibold text-amber-600">
            {stats ? needsReviewCount : "—"}
          </p>
        </div>
        <div className="card-minimal p-5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">Pages</p>
          <p className="mt-2 text-2xl font-semibold text-zinc-950">
            {usage ? `${usage.pages_used} / ${usage.monthly_page_quota}` : "—"}
          </p>
          <p className="mt-1 text-xs text-zinc-500">
            {usage ? `$${Number(usage.llm_cost_usd).toFixed(4)}` : ""}
          </p>
        </div>
      </div>

      <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
        {STATUS_ORDER.map((st) => (
          <div key={st} className="card-minimal p-3.5">
            <p className="text-[10px] font-medium tracking-wider text-zinc-400">{st}</p>
            <p className="mt-1 text-lg font-semibold text-zinc-900">
              {stats?.by_status[st] ?? 0}
            </p>
          </div>
        ))}
      </div>

      <div className="card-minimal mt-6 overflow-hidden">
        <div className="flex items-center justify-between border-b border-zinc-100 px-5 py-3.5">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">Recent</h2>
          <Link href="/documents" className="text-xs font-medium text-zinc-900 hover:underline">
            View all
          </Link>
        </div>
        <table className="min-w-full divide-y divide-zinc-100 text-left text-sm">
          <thead className="bg-zinc-50/70 text-[11px] font-medium uppercase tracking-wider text-zinc-400">
            <tr>
              <th className="px-5 py-2.5">File</th>
              <th className="px-5 py-2.5">Vendor</th>
              <th className="px-5 py-2.5">Invoice</th>
              <th className="px-5 py-2.5">Total</th>
              <th className="px-5 py-2.5">Status</th>
              <th className="px-5 py-2.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100">
            {recentDocs.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-5 py-8 text-center text-xs text-zinc-400">
                  No documents
                </td>
              </tr>
            ) : (
              recentDocs.map((doc) => (
                <tr key={doc.id} className="transition-colors hover:bg-zinc-50/70">
                  <td className="px-5 py-3 text-xs font-medium text-zinc-900">
                    {doc.original_filename}
                  </td>
                  <td className="px-5 py-3 text-xs text-zinc-600">{doc.vendor_name ?? "—"}</td>
                  <td className="px-5 py-3 text-xs text-zinc-600">{doc.invoice_number ?? "—"}</td>
                  <td className="px-5 py-3 text-xs text-zinc-600">
                    {doc.total_amount ? `${doc.currency} ${doc.total_amount}` : "—"}
                  </td>
                  <td className="px-5 py-3">
                    <span className="rounded-md bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-800">
                      {doc.status}
                    </span>
                  </td>
                  <td className="px-5 py-3 text-right text-xs">
                    <Link
                      href={`/documents/${doc.id}`}
                      className="font-medium text-zinc-900 hover:underline"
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
