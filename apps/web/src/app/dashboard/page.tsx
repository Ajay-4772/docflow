"use client";

import { motion } from "framer-motion";
import { Download, Upload } from "lucide-react";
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
    <motion.main
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
      className="mx-auto max-w-6xl px-6 py-10"
    >
      <div className="flex flex-wrap items-center justify-between gap-4 pb-6">
        <h1 className="text-xl font-semibold tracking-tight text-[var(--ink)]">Dashboard</h1>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={downloading}
            onClick={() => void handleBatchCsv(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium text-[var(--ink)] transition-colors hover:bg-[var(--surface-muted)] disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Approved CSV</span>
          </button>
          <button
            type="button"
            disabled={downloading}
            onClick={() => void handleBatchCsv(false)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium text-[var(--ink)] transition-colors hover:bg-[var(--surface-muted)] disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>All CSV</span>
          </button>
          <Link
            href="/documents/upload"
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3.5 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)]"
          >
            <Upload className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Upload</span>
          </Link>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-6 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700"
        >
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="surface-card p-5">
          <p className="text-xs font-medium text-[var(--ink-muted)]">Invoices</p>
          <p className="mt-2 font-mono text-2xl font-semibold text-[var(--ink)]">
            {stats ? stats.total_documents : "—"}
          </p>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">{approvedCount} approved</p>
        </div>
        <div className="surface-card p-5">
          <p className="text-xs font-medium text-[var(--ink-muted)]">Approved value</p>
          <p className="mt-2 font-mono text-2xl font-semibold text-[var(--ink)]">
            {stats ? `INR ${Number(stats.approved_total_amount).toLocaleString("en-IN")}` : "—"}
          </p>
        </div>
        <div className="surface-card p-5">
          <p className="text-xs font-medium text-[var(--ink-muted)]">Needs review</p>
          <p className="mt-2 font-mono text-2xl font-semibold text-amber-600">
            {stats ? needsReviewCount : "—"}
          </p>
        </div>
        <div className="surface-card p-5">
          <p className="text-xs font-medium text-[var(--ink-muted)]">Monthly pages</p>
          <p className="mt-2 font-mono text-2xl font-semibold text-[var(--ink)]">
            {usage ? `${usage.pages_used} / ${usage.monthly_page_quota}` : "—"}
          </p>
          <p className="mt-1 font-mono text-xs text-[var(--ink-muted)]">
            {usage ? `$${Number(usage.llm_cost_usd).toFixed(4)}` : ""}
          </p>
        </div>
      </div>

      <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
        {STATUS_ORDER.map((st) => (
          <div key={st} className="surface-card p-3.5">
            <p className="text-xs font-medium text-[var(--ink-muted)]">{st}</p>
            <p className="mt-1 font-mono text-lg font-semibold text-[var(--ink)]">
              {stats?.by_status[st] ?? 0}
            </p>
          </div>
        ))}
      </div>

      <div className="surface-card mt-6 overflow-hidden">
        <div className="flex items-center justify-between border-b border-[var(--border)] px-5 py-3.5">
          <h2 className="text-xs font-semibold text-[var(--ink)]">Recent invoices</h2>
          <Link href="/documents" className="text-xs font-medium text-[var(--accent)] hover:underline">
            View all
          </Link>
        </div>
        <table className="min-w-full divide-y divide-[var(--border)] text-left text-sm">
          <thead className="bg-[var(--surface-muted)]/55 text-xs font-medium text-[var(--ink-muted)]">
            <tr>
              <th className="px-5 py-2.5">File</th>
              <th className="px-5 py-2.5">Vendor</th>
              <th className="px-5 py-2.5">Invoice</th>
              <th className="px-5 py-2.5">Total</th>
              <th className="px-5 py-2.5">Status</th>
              <th className="px-5 py-2.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {recentDocs.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-5 py-8 text-center text-xs text-[var(--ink-muted)]">
                  No documents
                </td>
              </tr>
            ) : (
              recentDocs.map((doc) => (
                <tr key={doc.id} className="transition-colors hover:bg-[var(--surface-muted)]/35">
                  <td className="px-5 py-3 text-xs font-medium text-[var(--ink)]">
                    {doc.original_filename}
                  </td>
                  <td className="px-5 py-3 text-xs text-[var(--ink-muted)]">
                    {doc.vendor_name ?? "—"}
                  </td>
                  <td className="px-5 py-3 font-mono text-xs text-[var(--ink-muted)]">
                    {doc.invoice_number ?? "—"}
                  </td>
                  <td className="px-5 py-3 font-mono text-xs text-[var(--ink-muted)]">
                    {doc.total_amount ? `${doc.currency} ${doc.total_amount}` : "—"}
                  </td>
                  <td className="px-5 py-3">
                    <span className="rounded-md bg-[var(--surface-muted)] px-2 py-0.5 text-xs font-medium text-[var(--ink)]">
                      {doc.status}
                    </span>
                  </td>
                  <td className="px-5 py-3 text-right text-xs">
                    <Link
                      href={`/documents/${doc.id}`}
                      className="font-medium text-[var(--accent)] hover:underline"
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
    </motion.main>
  );
}
