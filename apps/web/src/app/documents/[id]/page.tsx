"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { apiFetch, downloadApiFile } from "@/lib/api";

type DocumentDetail = {
  id: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  file_sha256: string;
  status: string;
  duplicate_of_document_id: string | null;
  preview_url: string;
  created_at: string;
};

export default function DocumentDetailPage() {
  const params = useParams<{ id: string }>();
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [processing, setProcessing] = useState(false);

  async function loadDoc() {
    if (!params?.id) return;
    try {
      const data = await apiFetch<DocumentDetail>(`/api/v1/documents/${params.id}`);
      setDoc(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load document");
    }
  }

  useEffect(() => {
    void loadDoc();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params?.id]);

  async function handleProcess() {
    if (!params?.id) return;
    setProcessing(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/documents/${params.id}/process`, { method: "POST" });
      await loadDoc();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to queue processing");
    } finally {
      setProcessing(false);
    }
  }

  async function handleExport(fmt: "json" | "csv" | "tally_xml") {
    if (!params?.id) return;
    setError(null);
    const ext = fmt === "tally_xml" ? "xml" : fmt;
    try {
      await downloadApiFile(
        `/api/v1/exports/documents/${params.id}?format=${fmt}`,
        `invoice-${params.id}.${ext}`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    }
  }

  const isExportable =
    doc &&
    ["EXTRACTION_COMPLETED", "VALIDATING", "NEEDS_REVIEW", "APPROVED"].includes(doc.status);

  return (
    <main className="mx-auto max-w-5xl px-6 py-10">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-gray-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">
            {doc?.original_filename ?? "Document Detail"}
          </h1>
          <p className="font-mono text-xs text-gray-500">{params?.id}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {doc && (doc.status === "UPLOADED" || doc.status === "FAILED") && (
            <button
              type="button"
              disabled={processing}
              onClick={() => void handleProcess()}
              className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-800 hover:bg-gray-50 disabled:opacity-50"
            >
              {processing ? "Queueing..." : "Process Invoice"}
            </button>
          )}
          {isExportable && (
            <>
              <button
                type="button"
                onClick={() => void handleExport("json")}
                className="rounded-md border border-gray-300 bg-white px-2.5 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50"
              >
                JSON
              </button>
              <button
                type="button"
                onClick={() => void handleExport("csv")}
                className="rounded-md border border-gray-300 bg-white px-2.5 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50"
              >
                CSV
              </button>
              <button
                type="button"
                onClick={() => void handleExport("tally_xml")}
                className="rounded-md border border-gray-300 bg-white px-2.5 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50"
              >
                Tally XML
              </button>
            </>
          )}
          {doc && (
            <Link
              href={`/documents/${doc.id}/review`}
              className="rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
            >
              Open Review UI
            </Link>
          )}
          <Link href="/documents" className="text-sm text-indigo-600 hover:underline">
            Back to Documents
          </Link>
        </div>
      </div>

      {error && (
        <div className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      {doc && (
        <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="rounded-lg border border-gray-200 p-4 text-sm">
            <h2 className="text-xs font-semibold uppercase text-gray-500">Metadata</h2>
            <dl className="mt-3 space-y-2">
              <div>
                <dt className="text-xs text-gray-500">Status</dt>
                <dd className="font-medium text-gray-900">{doc.status}</dd>
              </div>
              <div>
                <dt className="text-xs text-gray-500">MIME Type</dt>
                <dd className="font-mono text-xs text-gray-800">{doc.mime_type}</dd>
              </div>
              <div>
                <dt className="text-xs text-gray-500">Size</dt>
                <dd className="text-gray-800">{doc.file_size_bytes.toLocaleString()} bytes</dd>
              </div>
              <div>
                <dt className="text-xs text-gray-500">SHA-256</dt>
                <dd className="break-all font-mono text-[11px] text-gray-600">{doc.file_sha256}</dd>
              </div>
              {doc.duplicate_of_document_id && (
                <div>
                  <dt className="text-xs text-amber-700">Duplicate Of</dt>
                  <dd className="font-mono text-xs text-amber-800">
                    {doc.duplicate_of_document_id}
                  </dd>
                </div>
              )}
            </dl>
          </div>

          <div className="lg:col-span-2 rounded-lg border border-gray-200 p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase text-gray-500">
                Original Preview (Signed URL)
              </h2>
              <a
                href={doc.preview_url}
                target="_blank"
                rel="noreferrer"
                className="text-xs font-medium text-indigo-600 hover:underline"
              >
                Open in new tab
              </a>
            </div>
            {doc.mime_type === "application/pdf" ? (
              <iframe
                src={doc.preview_url}
                title={doc.original_filename}
                className="h-[600px] w-full rounded border border-gray-200"
              />
            ) : (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={doc.preview_url}
                alt={doc.original_filename}
                className="max-h-[600px] w-full rounded border border-gray-200 object-contain"
              />
            )}
          </div>
        </div>
      )}
    </main>
  );
}
