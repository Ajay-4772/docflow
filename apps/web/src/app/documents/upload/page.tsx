"use client";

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
  fileName: string;
  status: "hashing" | "uploading" | "confirming" | "done" | "error";
  message?: string;
  documentId?: string;
  duplicateOf?: string | null;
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

  async function processFiles(files: FileList | null) {
    if (!files || files.length === 0) return;
    const list = Array.from(files);

    for (const file of list) {
      setItems((prev) => [...prev, { fileName: file.name, status: "hashing" }]);
      const updateItem = (patch: Partial<UploadItem>) =>
        setItems((prev) =>
          prev.map((it) => (it.fileName === file.name ? { ...it, ...patch } : it)),
        );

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
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    void processFiles(e.dataTransfer.files);
  }

  return (
    <main className="mx-auto max-w-3xl px-6 py-10">
      <div className="flex items-center justify-between border-b border-gray-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Upload Invoices</h1>
          <p className="text-sm text-gray-600">
            PDF, JPG, or PNG up to 20 MB. Files upload directly to private object storage.
          </p>
        </div>
        <Link href="/documents" className="text-sm text-indigo-600 hover:underline">
          Back to Documents
        </Link>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`mt-6 rounded-lg border-2 border-dashed p-10 text-center ${
          dragging ? "border-indigo-600 bg-indigo-50" : "border-gray-300 bg-gray-50"
        }`}
      >
        <p className="text-sm font-medium text-gray-900">Drag and drop invoice files here</p>
        <p className="mt-1 text-xs text-gray-500">or select files from your computer</p>
        <label className="mt-4 inline-block cursor-pointer rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700">
          Choose Files
          <input
            type="file"
            multiple
            accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
            onChange={(e) => void processFiles(e.target.files)}
            className="hidden"
          />
        </label>
      </div>

      {items.length > 0 && (
        <ul className="mt-6 space-y-2">
          {items.map((item, idx) => (
            <li
              key={`${item.fileName}-${idx}`}
              className="flex items-center justify-between rounded-md border border-gray-200 px-4 py-3 text-sm"
            >
              <div>
                <p className="font-medium text-gray-900">{item.fileName}</p>
                {item.message && (
                  <p
                    className={`text-xs ${
                      item.status === "error" ? "text-red-600" : "text-gray-600"
                    }`}
                  >
                    {item.message}
                    {item.duplicateOf ? ` (duplicate of ${item.duplicateOf})` : ""}
                  </p>
                )}
              </div>
              <div className="flex items-center gap-3">
                <span className="rounded border border-gray-200 bg-gray-50 px-2 py-0.5 text-xs uppercase text-gray-700">
                  {item.status}
                </span>
                {item.documentId && (
                  <Link
                    href={`/documents/${item.documentId}`}
                    className="text-xs font-medium text-indigo-600 hover:underline"
                  >
                    View
                  </Link>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
