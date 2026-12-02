"use client";

import { motion } from "framer-motion";
import { AlertTriangle, Check, ChevronRight, FileText, Upload } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

type DocumentStats = {
  total_documents: number;
  by_status: Record<string, number>;
  approved_total_amount: string;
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

function initials(text: string): string {
  const words = text.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return "IN";
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return `${words[0][0]}${words[1][0]}`.toUpperCase();
}

function statusPill(status: string) {
  if (status === "APPROVED") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
        Approved
      </span>
    );
  }
  if (status === "NEEDS_REVIEW") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-800">
        <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
        Needs review
      </span>
    );
  }
  if (status === "PROCESSING" || status === "QUEUED") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-2.5 py-0.5 text-[11px] font-medium text-blue-700">
        <span className="h-1.5 w-1.5 rounded-full bg-blue-500" />
        Processing
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-zinc-100 px-2.5 py-0.5 text-[11px] font-medium text-zinc-700">
      <span className="h-1.5 w-1.5 rounded-full bg-zinc-400" />
      {status}
    </span>
  );
}

export default function DashboardPage() {
  const [stats, setStats] = useState<DocumentStats | null>(null);
  const [recentDocs, setRecentDocs] = useState<DocumentItem[]>([]);
  const [reviewDocs, setReviewDocs] = useState<DocumentItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<DocumentStats>("/api/v1/documents/stats/summary"),
      apiFetch<DocumentListResponse>("/api/v1/documents?limit=8&offset=0"),
      apiFetch<DocumentListResponse>("/api/v1/documents?status=NEEDS_REVIEW&limit=4&offset=0"),
    ])
      .then(([statsRes, docsRes, reviewRes]) => {
        setStats(statsRes);
        setRecentDocs(docsRes.items);
        setReviewDocs(reviewRes.items);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load workspace");
      });
  }, []);

  const approvedCount = stats?.by_status["APPROVED"] ?? 0;
  const needsReviewCount = stats?.by_status["NEEDS_REVIEW"] ?? 0;

  return (
    <motion.main
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
      className="mx-auto max-w-6xl space-y-6 px-6 py-8"
    >
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--accent)]">
            Invoice workspace
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--ink)]">
            Everything that needs your attention.
          </h1>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">
            Review exceptions, track processing, and export approved invoices.
          </p>
        </div>

        <Link
          href="/documents/upload"
          className="inline-flex items-center gap-2 rounded-xl bg-[var(--accent)] px-4 py-2.5 text-xs font-medium text-white shadow-sm transition-colors hover:bg-[var(--accent-hover)]"
        >
          <Upload className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Upload invoices</span>
        </Link>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700"
        >
          {error}
        </div>
      )}

      {/* 3 KPI Cards matching Figma */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="surface-card flex items-center gap-4 p-5">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#f1f3f1] text-[var(--ink-muted)]">
            <FileText className="h-5 w-5" aria-hidden="true" />
          </span>
          <div>
            <p className="text-xs text-[var(--ink-muted)]">Total documents</p>
            <p className="mt-0.5 font-mono text-2xl font-semibold text-[var(--ink)]">
              {stats ? stats.total_documents : "—"}
            </p>
            <p className="text-[11px] text-[var(--ink-muted)]">This workspace</p>
          </div>
        </div>

        <Link
          href="/documents?status=NEEDS_REVIEW"
          className="surface-card flex items-center justify-between p-5"
        >
          <div className="flex items-center gap-4">
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#fef6e7] text-amber-600">
              <AlertTriangle className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <p className="text-xs text-[var(--ink-muted)]">Needs review</p>
              <p className="mt-0.5 font-mono text-2xl font-semibold text-[var(--ink)]">
                {stats ? needsReviewCount : "—"}
              </p>
              <p className="text-[11px] text-[var(--ink-muted)]">Requires your attention</p>
            </div>
          </div>
          <ChevronRight className="h-4 w-4 text-[var(--ink-muted)]" aria-hidden="true" />
        </Link>

        <Link href="/exports" className="surface-card flex items-center justify-between p-5">
          <div className="flex items-center gap-4">
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent)]">
              <Check className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <p className="text-xs text-[var(--ink-muted)]">Ready to export</p>
              <p className="mt-0.5 font-mono text-2xl font-semibold text-[var(--ink)]">
                {stats ? approvedCount : "—"}
              </p>
              <p className="text-[11px] text-[var(--ink-muted)]">Validated and approved</p>
            </div>
          </div>
          <ChevronRight className="h-4 w-4 text-[var(--ink-muted)]" aria-hidden="true" />
        </Link>
      </div>

      {/* Needs attention */}
      <div className="surface-card overflow-hidden">
        <div className="flex items-center justify-between border-b border-[var(--border)] px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-[var(--ink)]">Needs attention</h2>
            <p className="text-xs text-[var(--ink-muted)]">
              Invoices with validation issues or uncertain fields.
            </p>
          </div>
          <Link
            href="/documents?status=NEEDS_REVIEW"
            className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
          >
            <span>View queue</span>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        {reviewDocs.length === 0 ? (
          <div className="px-5 py-6 text-xs text-[var(--ink-muted)]">
            No invoices waiting for review.
          </div>
        ) : (
          <div className="grid grid-cols-1 divide-y divide-[var(--border)] md:grid-cols-2 md:divide-x md:divide-y-0">
            {reviewDocs.slice(0, 2).map((doc) => (
              <Link
                key={doc.id}
                href={`/documents/${doc.id}/review`}
                className="flex items-center justify-between px-5 py-4 transition-colors hover:bg-[var(--bg-soft)]/60"
              >
                <div className="flex items-center gap-3">
                  <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#f3f5f3] text-[var(--ink-muted)]">
                    <FileText className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <div>
                    <p className="text-xs font-semibold text-[var(--ink)]">
                      {doc.vendor_name ?? doc.original_filename}
                    </p>
                    <p className="text-[11px] text-[var(--ink-muted)]">
                      {doc.invoice_number ?? "Pending number"} &middot;{" "}
                      {new Date(doc.created_at).toLocaleDateString("en-IN", {
                        day: "2-digit",
                        month: "short",
                        year: "numeric",
                      })}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-700">
                    <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                    Review
                  </span>
                  <span className="font-mono text-xs font-semibold text-[var(--ink)]">
                    {doc.total_amount ? `₹${Number(doc.total_amount).toLocaleString("en-IN")}` : "—"}
                  </span>
                  <ChevronRight className="h-4 w-4 text-[var(--ink-muted)]" aria-hidden="true" />
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>

      {/* Recent documents */}
      <div className="surface-card overflow-hidden">
        <div className="flex items-center justify-between border-b border-[var(--border)] px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-[var(--ink)]">Recent documents</h2>
            <p className="text-xs text-[var(--ink-muted)]">Latest invoices in your workspace.</p>
          </div>
          <Link
            href="/documents"
            className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
          >
            <span>View all</span>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-[var(--border)] text-left text-xs">
          <thead className="bg-[#fafbfa] text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            <tr>
              <th className="px-5 py-3">Vendor</th>
              <th className="px-5 py-3">Invoice</th>
              <th className="px-5 py-3">Date</th>
              <th className="px-5 py-3">Amount</th>
              <th className="px-5 py-3">Status</th>
              <th className="px-5 py-3 text-right" />
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {recentDocs.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-5 py-8 text-center text-xs text-[var(--ink-muted)]">
                  No documents uploaded yet.
                </td>
              </tr>
            ) : (
              recentDocs.map((doc) => (
                <tr key={doc.id} className="transition-colors hover:bg-[var(--bg-soft)]/50">
                  <td className="px-5 py-3.5">
                    <div className="flex items-center gap-3">
                      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#f3f5f3] text-[11px] font-semibold text-[var(--ink-muted)]">
                        {initials(doc.vendor_name ?? doc.original_filename)}
                      </span>
                      <span className="font-medium text-[var(--ink)]">
                        {doc.vendor_name ?? doc.original_filename}
                      </span>
                    </div>
                  </td>
                  <td className="px-5 py-3.5 font-mono text-[var(--ink-muted)]">
                    {doc.invoice_number ?? "—"}
                  </td>
                  <td className="px-5 py-3.5 text-[var(--ink-muted)]">
                    {new Date(doc.created_at).toLocaleDateString("en-IN", {
                      day: "2-digit",
                      month: "short",
                      year: "numeric",
                    })}
                  </td>
                  <td className="px-5 py-3.5 font-mono font-medium text-[var(--ink)]">
                    {doc.total_amount ? `₹${Number(doc.total_amount).toLocaleString("en-IN")}` : "—"}
                  </td>
                  <td className="px-5 py-3.5">{statusPill(doc.status)}</td>
                  <td className="px-5 py-3.5 text-right">
                    <Link
                      href={`/documents/${doc.id}`}
                      aria-label={`Open ${doc.original_filename}`}
                      className="inline-flex text-[var(--ink-muted)] hover:text-[var(--ink)]"
                    >
                      <ChevronRight className="h-4 w-4" aria-hidden="true" />
                    </Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
        </div>
      </div>
    </motion.main>
  );
}
