"use client";

import { ChevronRight, Loader2, Play, Search, Sparkles, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

type DocumentItem = {
  id: string;
  original_filename: string;
  status: string;
  vendor_name: string | null;
  invoice_number: string | null;
  total_amount: string | null;
  currency: string;
  tags: string[];
  created_at: string;
};

type DocumentListResponse = {
  items: DocumentItem[];
  total: number;
  limit: number;
  offset: number;
};

type VendorMemoryItem = {
  id: string;
  vendor_key: string;
  vendor_label: string;
  field_name: string;
  learned_value: string;
  hit_count: number;
  applied_count: number;
};

const FILTER_TABS = [
  { value: "", label: "All" },
  { value: "NEEDS_REVIEW", label: "Needs review" },
  { value: "PROCESSING", label: "Processing" },
  { value: "APPROVED", label: "Approved" },
] as const;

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

export default function DocumentsListPage() {
  const [data, setData] = useState<DocumentListResponse | null>(null);
  const [orgTags, setOrgTags] = useState<string[]>([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [tagFilter, setTagFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkProcessing, setBulkProcessing] = useState(false);
  const [bulkNotice, setBulkNotice] = useState<string | null>(null);
  const [vendorMemories, setVendorMemories] = useState<VendorMemoryItem[]>([]);
  const [showMemories, setShowMemories] = useState(false);
  const limit = 20;

  async function loadDocuments(
    nextOffset = offset,
    nextStatus = statusFilter,
    nextSearch = search,
    nextTag = tagFilter,
    nextFrom = dateFrom,
    nextTo = dateTo,
  ) {
    setError(null);
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(nextOffset),
    });
    if (nextSearch.trim()) params.set("search", nextSearch.trim());
    if (nextStatus) params.set("status", nextStatus);
    if (nextTag) params.set("tag", nextTag);
    if (nextFrom) params.set("date_from", nextFrom);
    if (nextTo) params.set("date_to", nextTo);
    try {
      const res = await apiFetch<DocumentListResponse>(`/api/v1/documents?${params.toString()}`);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load documents");
    }
  }

  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const initialStatus = sp.get("status") ?? "";
    const initialSearch = sp.get("search") ?? "";
    const initialTag = sp.get("tag") ?? "";
    setStatusFilter(initialStatus);
    setSearch(initialSearch);
    setTagFilter(initialTag);
    void loadDocuments(0, initialStatus, initialSearch, initialTag, "", "");
    void apiFetch<{ tags: string[] }>("/api/v1/documents/tags/all")
      .then((res) => setOrgTags(res.tags))
      .catch(() => {});
    void apiFetch<{ items: VendorMemoryItem[] }>("/api/v1/documents/vendor-memory")
      .then((res) => setVendorMemories(res.items))
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    void loadDocuments(offset, statusFilter, search, tagFilter, dateFrom, dateTo);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offset, statusFilter, tagFilter, dateFrom, dateTo]);

  function toggleSelect(id: string) {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  }

  function toggleSelectAll() {
    if (!data) return;
    const allIds = data.items.map((d) => d.id);
    if (allIds.every((id) => selectedIds.includes(id))) {
      setSelectedIds([]);
    } else {
      setSelectedIds(allIds);
    }
  }

  async function handleBulkProcess() {
    if (selectedIds.length === 0) return;
    setBulkProcessing(true);
    setError(null);
    setBulkNotice(null);
    try {
      const res = await apiFetch<{
        queued_ids: string[];
        skipped: { document_id: string; reason: string }[];
      }>("/api/v1/documents/bulk-process", {
        method: "POST",
        body: JSON.stringify({ document_ids: selectedIds }),
      });
      setBulkNotice(
        `Queued ${res.queued_ids.length} invoice(s) for processing` +
          (res.skipped.length > 0 ? ` (${res.skipped.length} skipped)` : "."),
      );
      setSelectedIds([]);
      await loadDocuments(offset, statusFilter, search);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bulk processing failed");
    } finally {
      setBulkProcessing(false);
    }
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--ink)]">Documents</h1>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">
            All invoices uploaded to your workspace. Select multiple invoices to bulk-process.
          </p>
        </div>
        <Link
          href="/documents/upload"
          className="rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)]"
        >
          Bulk Upload Invoices
        </Link>
      </div>

      {bulkNotice && (
        <div className="rounded-lg border border-emerald-200 bg-[var(--accent-soft)] px-3.5 py-2.5 text-xs font-medium text-[#115e59]">
          {bulkNotice}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700"
        >
          {error}
        </div>
      )}

      <div className="surface-card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] px-5 py-4">
          <div className="relative w-full max-w-md">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-muted)]"
              aria-hidden="true"
            />
            <input
              type="text"
              placeholder="Search OCR text, vendor, GSTIN, invoice #, line items, tags..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  setOffset(0);
                  void loadDocuments(0, statusFilter, search, tagFilter, dateFrom, dateTo);
                }
              }}
              className="w-full rounded-lg border border-[var(--border)] bg-white py-1.5 pl-8 pr-3 text-xs text-[var(--ink)] focus:border-[var(--accent)] focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <input
              type="date"
              aria-label="Invoice date from"
              value={dateFrom}
              onChange={(e) => {
                setOffset(0);
                setDateFrom(e.target.value);
              }}
              className="rounded-lg border border-[var(--border)] bg-white px-2.5 py-1 text-xs text-[var(--ink-soft)]"
            />
            <span className="text-xs text-[var(--ink-muted)]">to</span>
            <input
              type="date"
              aria-label="Invoice date to"
              value={dateTo}
              onChange={(e) => {
                setOffset(0);
                setDateTo(e.target.value);
              }}
              className="rounded-lg border border-[var(--border)] bg-white px-2.5 py-1 text-xs text-[var(--ink-soft)]"
            />
          </div>

          <div className="flex items-center rounded-xl border border-[var(--border)] bg-[#fafbfa] p-1 text-xs">
            {FILTER_TABS.map((tab) => (
              <button
                key={tab.label}
                type="button"
                onClick={() => {
                  setOffset(0);
                  setStatusFilter(tab.value);
                }}
                className={`rounded-lg px-3 py-1 font-medium transition-colors ${
                  statusFilter === tab.value
                    ? "bg-white text-[var(--ink)] shadow-sm"
                    : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {orgTags.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 border-b border-[var(--border)] bg-[#fafbfa] px-5 py-2.5 text-xs">
            <span className="mr-1 text-[11px] font-medium text-[var(--ink-muted)]">Tags:</span>
            <button
              type="button"
              onClick={() => {
                setOffset(0);
                setTagFilter("");
              }}
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                tagFilter === ""
                  ? "bg-[var(--accent)] text-white"
                  : "border border-[var(--border)] bg-white text-[var(--ink-soft)] hover:bg-[var(--bg-soft)]"
              }`}
            >
              All
            </button>
            {orgTags.map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => {
                  setOffset(0);
                  setTagFilter(tagFilter === t ? "" : t);
                }}
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                  tagFilter === t
                    ? "bg-[var(--accent)] text-white"
                    : "border border-[var(--border)] bg-white text-[var(--ink-soft)] hover:bg-[var(--bg-soft)]"
                }`}
              >
                #{t}
              </button>
            ))}
          </div>
        )}

        {selectedIds.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] bg-[var(--accent-soft)]/50 px-5 py-2.5 text-xs">
            <span className="font-medium text-[#115e59]">
              {selectedIds.length} invoice{selectedIds.length === 1 ? "" : "s"} selected
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setSelectedIds([])}
                className="rounded-md border border-[var(--border)] bg-white px-2.5 py-1 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--ink)]"
              >
                Clear
              </button>
              <button
                type="button"
                disabled={bulkProcessing}
                onClick={() => void handleBulkProcess()}
                className="inline-flex items-center gap-1.5 rounded-md bg-[var(--accent)] px-3 py-1 text-xs font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
              >
                {bulkProcessing ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : (
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                <span>Process Selected</span>
              </button>
            </div>
          </div>
        )}

        <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-[var(--border)] text-left text-xs">
          <thead className="bg-[#fafbfa] text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            <tr>
              <th className="w-10 px-4 py-3">
                <input
                  type="checkbox"
                  aria-label="Select all documents"
                  checked={
                    Boolean(data?.items.length) &&
                    data!.items.every((doc) => selectedIds.includes(doc.id))
                  }
                  onChange={toggleSelectAll}
                  className="h-3.5 w-3.5 rounded border-[var(--border)] accent-[var(--accent)]"
                />
              </th>
              <th className="px-5 py-3">Vendor</th>
              <th className="px-5 py-3">Invoice</th>
              <th className="px-5 py-3">Date</th>
              <th className="px-5 py-3">Amount</th>
              <th className="px-5 py-3">Status</th>
              <th className="px-5 py-3 text-right" />
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {!data ? (
              <tr>
                <td colSpan={7} className="px-5 py-8 text-center text-xs text-[var(--ink-muted)]">
                  Loading documents...
                </td>
              </tr>
            ) : data.items.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-5 py-8 text-center text-xs text-[var(--ink-muted)]">
                  No documents match your filter.
                </td>
              </tr>
            ) : (
              data.items.map((doc) => (
                <tr key={doc.id} className="transition-colors hover:bg-[var(--bg-soft)]/50">
                  <td className="px-4 py-3.5">
                    <input
                      type="checkbox"
                      aria-label={`Select ${doc.original_filename}`}
                      checked={selectedIds.includes(doc.id)}
                      onChange={() => toggleSelect(doc.id)}
                      className="h-3.5 w-3.5 rounded border-[var(--border)] accent-[var(--accent)]"
                    />
                  </td>
                  <td className="px-5 py-3.5">
                    <div className="flex items-center gap-3">
                      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#f3f5f3] text-[11px] font-semibold text-[var(--ink-muted)]">
                        {initials(doc.vendor_name ?? doc.original_filename)}
                      </span>
                      <div>
                        <span className="font-medium text-[var(--ink)]">
                          {doc.vendor_name ?? doc.original_filename}
                        </span>
                        {doc.tags && doc.tags.length > 0 && (
                          <div className="mt-1 flex flex-wrap gap-1">
                            {doc.tags.map((t) => (
                              <span
                                key={t}
                                className="rounded bg-[var(--bg-soft)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--ink-muted)]"
                              >
                                #{t}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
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

      {data && data.total > limit && (
        <div className="flex items-center justify-between text-xs text-[var(--ink-muted)]">
          <span>
            Showing {offset + 1}–{Math.min(offset + limit, data.total)} of {data.total}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - limit))}
              className="rounded-lg border border-[var(--border)] bg-white px-3 py-1 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={offset + limit >= data.total}
              onClick={() => setOffset(offset + limit)}
              className="rounded-lg border border-[var(--border)] bg-white px-3 py-1 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}

      {vendorMemories.length > 0 && (
        <div className="surface-card overflow-hidden">
          <button
            type="button"
            onClick={() => setShowMemories((prev) => !prev)}
            className="flex w-full items-center justify-between px-5 py-3.5 text-left text-xs font-semibold text-[var(--ink)] hover:bg-[var(--bg-soft)]/50"
          >
            <span className="inline-flex items-center gap-2">
              <Sparkles className="h-3.5 w-3.5 text-[var(--accent)]" aria-hidden="true" />
              Learned Vendor Rules ({vendorMemories.length})
            </span>
            <span className="text-[11px] font-normal text-[var(--ink-muted)]">
              {showMemories ? "Hide" : "Show"}
            </span>
          </button>
          {showMemories && (
            <div className="border-t border-[var(--border)] px-5 py-3">
              <p className="mb-3 text-[11px] text-[var(--ink-muted)]">
                Automatically learned from reviewer corrections and applied to future invoices from the same supplier.
              </p>
              <div className="space-y-2">
                {vendorMemories.map((m) => (
                  <div
                    key={m.id}
                    className="flex items-center justify-between gap-3 rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-semibold text-[var(--ink)]">{m.vendor_label}</span>
                      <span className="mx-1.5 text-[var(--ink-muted)]">•</span>
                      <span className="font-mono text-[11px] text-[var(--ink-soft)]">
                        {m.field_name}
                      </span>
                      <span className="mx-1.5 text-[var(--ink-muted)]">→</span>
                      <span className="font-medium text-emerald-700">{m.learned_value}</span>
                      <span className="ml-2 text-[10px] text-[var(--ink-muted)]">
                        (learned {m.hit_count}×, applied {m.applied_count}×)
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        void apiFetch(`/api/v1/documents/vendor-memory/${m.id}`, {
                          method: "DELETE",
                        }).then(() =>
                          setVendorMemories((prev) => prev.filter((item) => item.id !== m.id)),
                        );
                      }}
                      className="rounded p-1 text-rose-600 hover:bg-rose-50"
                      aria-label={`Delete rule for ${m.field_name}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </main>
  );
}
