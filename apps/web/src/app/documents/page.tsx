"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

type DocumentItem = {
  id: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  status: string;
  duplicate_of_document_id: string | null;
  vendor_name: string | null;
  invoice_number: string | null;
  total_amount: string | null;
  currency: string;
  created_at: string;
};

type DocumentListResponse = {
  items: DocumentItem[];
  total: number;
  limit: number;
  offset: number;
};

export default function DocumentsListPage() {
  const [data, setData] = useState<DocumentListResponse | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const limit = 20;

  async function loadDocuments(nextOffset = offset) {
    setError(null);
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(nextOffset),
    });
    if (search.trim()) params.set("search", search.trim());
    if (statusFilter) params.set("status", statusFilter);
    try {
      const res = await apiFetch<DocumentListResponse>(`/api/v1/documents?${params.toString()}`);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load documents");
    }
  }

  useEffect(() => {
    void loadDocuments(offset);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offset, statusFilter]);

  return (
    <main className="mx-auto max-w-5xl px-6 py-10">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-gray-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Documents</h1>
          <p className="text-sm text-gray-600">Uploaded invoices for your organization.</p>
        </div>
        <div className="flex items-center gap-3">
          <Link
            href="/dashboard"
            className="text-sm font-medium text-gray-600 hover:text-gray-900"
          >
            Dashboard
          </Link>
          <Link
            href="/settings/usage"
            className="text-sm font-medium text-gray-600 hover:text-gray-900"
          >
            Usage
          </Link>
          <Link
            href="/settings/team"
            className="text-sm font-medium text-gray-600 hover:text-gray-900"
          >
            Team
          </Link>
          <Link
            href="/documents/upload"
            className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Upload Invoice
          </Link>
        </div>
      </div>

      <div className="mt-6 flex flex-wrap gap-3">
        <input
          type="text"
          placeholder="Search filename, vendor, invoice #..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              setOffset(0);
              void loadDocuments(0);
            }
          }}
          className="flex-1 rounded-md border border-gray-300 px-3 py-1.5 text-sm focus:border-indigo-600 focus:outline-none"
        />
        <select
          value={statusFilter}
          onChange={(e) => {
            setOffset(0);
            setStatusFilter(e.target.value);
          }}
          className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-700 focus:border-indigo-600 focus:outline-none"
        >
          <option value="">All Statuses</option>
          <option value="UPLOADED">UPLOADED</option>
          <option value="QUEUED">QUEUED</option>
          <option value="PROCESSING">PROCESSING</option>
          <option value="NEEDS_REVIEW">NEEDS_REVIEW</option>
          <option value="APPROVED">APPROVED</option>
          <option value="REJECTED">REJECTED</option>
          <option value="FAILED">FAILED</option>
        </select>
        <button
          type="button"
          onClick={() => {
            setOffset(0);
            void loadDocuments(0);
          }}
          className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50"
        >
          Search
        </button>
      </div>

      {error && (
        <div className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="mt-4 overflow-hidden rounded-lg border border-gray-200">
        <table className="w-full text-left text-sm">
          <thead className="bg-gray-50 text-xs uppercase text-gray-500">
            <tr>
              <th className="px-4 py-2.5">File</th>
              <th className="px-4 py-2.5">Vendor / Invoice #</th>
              <th className="px-4 py-2.5">Total</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Uploaded (UTC)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {data?.items.map((doc) => (
              <tr key={doc.id} className="hover:bg-gray-50">
                <td className="px-4 py-2.5 font-medium text-indigo-600">
                  <Link href={`/documents/${doc.id}`} className="hover:underline">
                    {doc.original_filename}
                  </Link>
                  {doc.duplicate_of_document_id && (
                    <span className="ml-2 rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-800">
                      Duplicate
                    </span>
                  )}
                </td>
                <td className="px-4 py-2.5 text-gray-600">
                  {doc.vendor_name ?? "—"} {doc.invoice_number ? `(${doc.invoice_number})` : ""}
                </td>
                <td className="px-4 py-2.5 font-mono text-xs text-gray-800">
                  {doc.total_amount ? `${doc.currency} ${doc.total_amount}` : "—"}
                </td>
                <td className="px-4 py-2.5">
                  <span className="rounded border border-gray-200 bg-gray-50 px-2 py-0.5 text-xs font-medium text-gray-700">
                    {doc.status}
                  </span>
                </td>
                <td className="px-4 py-2.5 font-mono text-xs text-gray-500">{doc.created_at}</td>
              </tr>
            ))}
            {data && data.items.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-xs text-gray-500">
                  No documents found. Upload your first invoice to get started.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {data && data.total > limit && (
        <div className="mt-4 flex items-center justify-between text-xs text-gray-600">
          <span>
            Showing {offset + 1}–{Math.min(offset + limit, data.total)} of {data.total}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - limit))}
              className="rounded border border-gray-300 px-3 py-1 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={offset + limit >= data.total}
              onClick={() => setOffset(offset + limit)}
              className="rounded border border-gray-300 px-3 py-1 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </main>
  );
}
