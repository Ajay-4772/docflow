"use client";

import { CheckCircle2, Loader2, Play, UploadCloud } from "lucide-react";
import Link from "next/link";
import { DragEvent, useState } from "react";
import { apiFetch } from "@/lib/api";

type PresignResponse = {
  document_id: string;
  storage_key: string;
  upload_url: string;
  expires_in: number;
  sanitized_filename: string;
  duplicate_of_document_id: string | null;
};

type UploadItem = {
  id: string;
  fileName: string;
  status: "hashing" | "uploading" | "confirming" | "done" | "queued" | "error";
  message?: string;
  documentId?: string;
  duplicateOf?: string | null;
};

type BulkProcessResponse = {
  queued_ids: string[];
  skipped: { document_id: string; reason: string }[];
};

async function computeSha256Hex(file: File): Promise<string> {
  const buf = await file.arrayBuffer();
  const hashBuffer = await crypto.subtle.digest("SHA-256", buf);
  return Array.from(new Uint8Array(hashBuffer))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

export default function UploadPage() {
  const [items, setItems] = useState<UploadItem[]>([]);
  const [dragging, setDragging] = useState(false);
  const [autoProcess, setAutoProcess] = useState(true);
  const [bulkProcessing, setBulkProcessing] = useState(false);
  const [bulkMessage, setBulkMessage] = useState<string | null>(null);

  async function queueBulk(docIds: string[]) {
    if (docIds.length === 0) return;
    setBulkProcessing(true);
    setBulkMessage(null);
    try {
      const res = await apiFetch<BulkProcessResponse>("/api/v1/documents/bulk-process", {
        method: "POST",
        body: JSON.stringify({ document_ids: docIds }),
      });
      const queuedSet = new Set(res.queued_ids);
      setItems((prev) =>
        prev.map((it) =>
          it.documentId && queuedSet.has(it.documentId)
            ? { ...it, status: "queued", message: "Queued for AI extraction" }
            : it,
        ),
      );
      setBulkMessage(
        `${res.queued_ids.length} invoice(s) queued for background OCR & extraction` +
          (res.skipped.length > 0 ? ` (${res.skipped.length} skipped)` : "."),
      );
    } catch (err) {
      setBulkMessage(err instanceof Error ? err.message : "Bulk processing failed");
    } finally {
      setBulkProcessing(false);
    }
  }

  async function processFiles(files: FileList | null) {
    if (!files || files.length === 0) return;
    setBulkMessage(null);
    const list = Array.from(files);
    const uploadedIds: string[] = [];

    for (const file of list) {
      const itemId = `${file.name}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setItems((prev) => [...prev, { id: itemId, fileName: file.name, status: "hashing" }]);
      const updateItem = (patch: Partial<UploadItem>) =>
        setItems((prev) => prev.map((it) => (it.id === itemId ? { ...it, ...patch } : it)));

      try {
        const sha256 = await computeSha256Hex(file);
        updateItem({ status: "uploading" });

        const presign = await apiFetch<PresignResponse>("/api/v1/documents/presign", {
          method: "POST",
          body: JSON.stringify({
            filename: file.name,
            mime_type: file.type || "application/octet-stream",
            file_size_bytes: file.size,
            file_sha256: sha256,
          }),
        });

        const putRes = await fetch(presign.upload_url, {
          method: "PUT",
          headers: { "Content-Type": file.type || "application/octet-stream" },
          body: file,
        });
        if (!putRes.ok) {
          throw new Error(`Object storage upload failed (${putRes.status})`);
        }

        updateItem({ status: "confirming" });
        await apiFetch(`/api/v1/documents/${presign.document_id}/confirm`, {
          method: "POST",
          body: JSON.stringify({
            storage_key: presign.storage_key,
            original_filename: presign.sanitized_filename,
            mime_type: file.type || "application/octet-stream",
            file_sha256: sha256,
          }),
        });

        uploadedIds.push(presign.document_id);
        updateItem({
          status: "done",
          documentId: presign.document_id,
          duplicateOf: presign.duplicate_of_document_id,
          message: "Uploaded & verified",
        });
      } catch (err) {
        updateItem({
          status: "error",
          message: err instanceof Error ? err.message : "Upload failed",
        });
      }
    }

    if (autoProcess && uploadedIds.length > 0) {
      await queueBulk(uploadedIds);
    }
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    void processFiles(e.dataTransfer.files);
  }

  const pendingProcessIds = items
    .filter((it) => it.status === "done" && it.documentId)
    .map((it) => it.documentId as string);

  return (
    <main className="mx-auto max-w-4xl space-y-6 px-6 py-8">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--border)] pb-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--ink)]">
            Bulk Upload &amp; Process Invoices
          </h1>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">
            Select or drop multiple PDF, JPG, or PNG invoices (up to 20 MB each) for batch extraction.
          </p>
        </div>
        <Link
          href="/documents"
          className="rounded-lg border border-[var(--border)] bg-white px-3.5 py-2 text-xs font-medium text-[var(--ink)] hover:bg-[var(--bg-soft)]"
        >
          Back to Documents
        </Link>
      </div>

      <div className="surface-card p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[var(--ink)]">
            <input
              type="checkbox"
              checked={autoProcess}
              onChange={(e) => setAutoProcess(e.target.checked)}
              className="h-4 w-4 rounded border-[var(--border)] accent-[var(--accent)]"
            />
            <span>Auto-process all uploaded invoices immediately</span>
          </label>

          {pendingProcessIds.length > 0 && (
            <button
              type="button"
              disabled={bulkProcessing}
              onClick={() => void queueBulk(pendingProcessIds)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3.5 py-2 text-xs font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
            >
              {bulkProcessing ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>Process All Uploaded ({pendingProcessIds.length})</span>
            </button>
          )}
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={`rounded-xl border-2 border-dashed p-10 text-center transition-colors ${
            dragging
              ? "border-[var(--accent)] bg-[var(--accent-soft)]/50"
              : "border-[var(--border)] bg-[#fafbfa]"
          }`}
        >
          <UploadCloud
            className="mx-auto h-8 w-8 text-[var(--accent)]"
            aria-hidden="true"
          />
          <p className="mt-3 text-sm font-medium text-[var(--ink)]">
            Drag and drop one or many invoice files here
          </p>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">
            Supports batch PDF, JPG, and PNG uploads directly to encrypted storage
          </p>
          <label className="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)]">
            <span>Choose Files</span>
            <input
              type="file"
              multiple
              accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
              onChange={(e) => void processFiles(e.target.files)}
              className="hidden"
            />
          </label>
        </div>
      </div>

      {bulkMessage && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-[var(--accent-soft)] px-4 py-3 text-xs font-medium text-[#115e59]">
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{bulkMessage}</span>
        </div>
      )}

      {items.length > 0 && (
        <div className="surface-card overflow-hidden">
          <div className="border-b border-[var(--border)] px-5 py-3 text-xs font-medium text-[var(--ink-muted)]">
            Batch Queue ({items.length} file{items.length === 1 ? "" : "s"})
          </div>
          <ul className="divide-y divide-[var(--border)]">
            {items.map((item) => (
              <li
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 text-sm"
              >
                <div>
                  <p className="font-medium text-[var(--ink)]">{item.fileName}</p>
                  {item.message && (
                    <p
                      className={`mt-0.5 text-xs ${
                        item.status === "error" ? "text-red-600" : "text-[var(--ink-muted)]"
                      }`}
                    >
                      {item.message}
                      {item.duplicateOf ? ` (duplicate of ${item.duplicateOf})` : ""}
                    </p>
                  )}
                </div>
                <div className="flex items-center gap-3">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium uppercase ${
                      item.status === "queued"
                        ? "bg-emerald-50 text-emerald-700"
                        : item.status === "error"
                          ? "bg-red-50 text-red-700"
                          : item.status === "done"
                            ? "bg-blue-50 text-blue-700"
                            : "bg-zinc-100 text-zinc-700"
                    }`}
                  >
                    {item.status}
                  </span>
                  {item.documentId && (
                    <Link
                      href={`/documents/${item.documentId}`}
                      className="text-xs font-medium text-[var(--accent)] hover:underline"
                    >
                      Open
                    </Link>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </main>
  );
}
