"use client";

import { ExternalLink, FileText, Loader2, Play } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { apiFetch, downloadApiFile } from "@/lib/api";
import { DocumentCollaborationPanel } from "@/components/document-collaboration";

type DocumentDetail = {
  id: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  file_sha256: string;
  status: string;
  duplicate_of_document_id: string | null;
  preview_url: string;
  vendor_name: string | null;
  vendor_gstin: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  currency: string;
  subtotal_amount: string | null;
  tax_amount: string | null;
  total_amount: string | null;
  tags: string[];
  created_at: string;
};

type ExtractedField = {
  id: string;
  field_name: string;
  field_value: string | null;
  method: string;
  model_confidence: string | null;
  validation_status: string;
};

type LineItem = {
  id: string;
  line_number: number;
  description: string | null;
  hsn_sac: string | null;
  quantity: string | null;
  unit_price: string | null;
  tax_rate: string | null;
  line_total: string | null;
};

type ExtractionOut = {
  fields: ExtractedField[];
  line_items: LineItem[];
};

type ValidationOut = {
  passed_count: number;
  failed_count: number;
  results: {
    id: string;
    rule_id: string;
    severity: string;
    passed: boolean;
    message: string;
  }[];
};

function formatMoney(val: string | null, currency: string): string {
  if (val === null || val === undefined || val === "") return "—";
  const num = Number(val);
  if (Number.isNaN(num)) return val;
  const symbol = currency === "INR" ? "₹" : `${currency} `;
  return `${symbol}${num.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export default function DocumentDetailPage() {
  const params = useParams<{ id: string }>();
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [extraction, setExtraction] = useState<ExtractionOut | null>(null);
  const [validation, setValidation] = useState<ValidationOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [processing, setProcessing] = useState(false);
  const [newTag, setNewTag] = useState("");
  const [tagBusy, setTagBusy] = useState(false);

  async function loadDoc() {
    if (!params?.id) return;
    try {
      const data = await apiFetch<DocumentDetail>(`/api/v1/documents/${params.id}`);
      setDoc(data);

      const [extRes, valRes] = await Promise.allSettled([
        apiFetch<ExtractionOut>(`/api/v1/documents/${params.id}/extraction`),
        apiFetch<ValidationOut>(`/api/v1/documents/${params.id}/validation`),
      ]);
      if (extRes.status === "fulfilled") setExtraction(extRes.value);
      if (valRes.status === "fulfilled") setValidation(valRes.value);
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

  async function handleAddTag(e: React.FormEvent) {
    e.preventDefault();
    if (!doc || !newTag.trim()) return;
    setTagBusy(true);
    try {
      const res = await apiFetch<{ tags: string[] }>(`/api/v1/documents/${doc.id}/tags`, {
        method: "POST",
        body: JSON.stringify({ tag: newTag.trim() }),
      });
      setDoc({ ...doc, tags: res.tags });
      setNewTag("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add tag");
    } finally {
      setTagBusy(false);
    }
  }

  async function handleRemoveTag(tag: string) {
    if (!doc) return;
    setTagBusy(true);
    try {
      const res = await apiFetch<{ tags: string[] }>(
        `/api/v1/documents/${doc.id}/tags/${encodeURIComponent(tag)}`,
        { method: "DELETE" },
      );
      setDoc({ ...doc, tags: res.tags });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove tag");
    } finally {
      setTagBusy(false);
    }
  }

  const isExportable =
    doc &&
    ["EXTRACTION_COMPLETED", "VALIDATING", "NEEDS_REVIEW", "APPROVED"].includes(doc.status);

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] pb-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[var(--ink)]">
            {doc?.original_filename ?? "Invoice Detail"}
          </h1>
          <p className="mt-0.5 font-mono text-xs text-[var(--ink-muted)]">{params?.id}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {doc && (doc.status === "UPLOADED" || doc.status === "FAILED") && (
            <button
              type="button"
              disabled={processing}
              onClick={() => void handleProcess()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--ink)] hover:bg-[var(--bg-soft)] disabled:opacity-50"
            >
              {processing ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>{processing ? "Queueing..." : "Process Invoice"}</span>
            </button>
          )}
          {isExportable && (
            <>
              <button
                type="button"
                onClick={() => void handleExport("json")}
                className="rounded-lg border border-[var(--border)] bg-white px-2.5 py-1.5 text-xs font-medium text-[var(--ink)] hover:bg-[var(--bg-soft)]"
              >
                JSON
              </button>
              <button
                type="button"
                onClick={() => void handleExport("csv")}
                className="rounded-lg border border-[var(--border)] bg-white px-2.5 py-1.5 text-xs font-medium text-[var(--ink)] hover:bg-[var(--bg-soft)]"
              >
                CSV
              </button>
              <button
                type="button"
                onClick={() => void handleExport("tally_xml")}
                className="rounded-lg border border-[var(--border)] bg-white px-2.5 py-1.5 text-xs font-medium text-[var(--ink)] hover:bg-[var(--bg-soft)]"
              >
                Tally XML
              </button>
            </>
          )}
          {doc && (
            <Link
              href={`/documents/${doc.id}/review`}
              className="rounded-lg bg-[var(--accent)] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[var(--accent-hover)]"
            >
              Open Review UI
            </Link>
          )}
          <Link
            href="/documents"
            className="rounded-lg border border-[var(--border)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--ink)]"
          >
            Back to Documents
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
          {error}
        </div>
      )}

      {doc && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left column: Extracted Invoice Details + Line Items + File Metadata */}
          <div className="space-y-5 lg:col-span-5">
            <div className="surface-card p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                  Invoice Summary
                </h2>
                <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 text-[11px] font-medium text-[#115e59]">
                  {doc.status}
                </span>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-1.5">
                {(doc.tags ?? []).map((t) => (
                  <span
                    key={t}
                    className="inline-flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--bg-soft)] px-2 py-0.5 text-[11px] font-medium text-[var(--ink-soft)]"
                  >
                    #{t}
                    <button
                      type="button"
                      disabled={tagBusy}
                      onClick={() => void handleRemoveTag(t)}
                      className="text-[var(--ink-muted)] hover:text-rose-600"
                      aria-label={`Remove tag ${t}`}
                    >
                      ×
                    </button>
                  </span>
                ))}
                <form onSubmit={(e) => void handleAddTag(e)} className="inline-flex items-center gap-1">
                  <input
                    type="text"
                    value={newTag}
                    onChange={(e) => setNewTag(e.target.value)}
                    placeholder="+ Add tag"
                    maxLength={40}
                    className="w-24 rounded-full border border-[var(--border)] bg-white px-2.5 py-0.5 text-[11px] text-[var(--ink)] focus:border-[var(--accent)] focus:outline-none"
                  />
                </form>
              </div>

              <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 text-xs">
                <div className="col-span-2">
                  <dt className="text-[var(--ink-muted)]">Vendor</dt>
                  <dd className="mt-0.5 text-sm font-semibold text-[var(--ink)]">
                    {doc.vendor_name ?? "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[var(--ink-muted)]">Vendor GSTIN</dt>
                  <dd className="mt-0.5 font-mono text-[var(--ink)]">{doc.vendor_gstin ?? "—"}</dd>
                </div>
                <div>
                  <dt className="text-[var(--ink-muted)]">Invoice Number</dt>
                  <dd className="mt-0.5 font-mono text-[var(--ink)]">
                    {doc.invoice_number ?? "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[var(--ink-muted)]">Invoice Date</dt>
                  <dd className="mt-0.5 text-[var(--ink)]">{doc.invoice_date ?? "—"}</dd>
                </div>
                <div>
                  <dt className="text-[var(--ink-muted)]">Due Date</dt>
                  <dd className="mt-0.5 text-[var(--ink)]">{doc.due_date ?? "—"}</dd>
                </div>
                <div>
                  <dt className="text-[var(--ink-muted)]">Subtotal</dt>
                  <dd className="mt-0.5 font-mono text-[var(--ink)]">
                    {formatMoney(doc.subtotal_amount, doc.currency)}
                  </dd>
                </div>
                <div>
                  <dt className="text-[var(--ink-muted)]">Tax</dt>
                  <dd className="mt-0.5 font-mono text-[var(--ink)]">
                    {formatMoney(doc.tax_amount, doc.currency)}
                  </dd>
                </div>
                <div className="col-span-2 border-t border-[var(--border)] pt-2.5 flex items-center justify-between">
                  <dt className="font-semibold text-[var(--ink)]">Total Amount</dt>
                  <dd className="font-mono text-base font-semibold text-[var(--accent)]">
                    {formatMoney(doc.total_amount, doc.currency)}
                  </dd>
                </div>
              </dl>
            </div>

            {extraction && extraction.line_items.length > 0 && (
              <div className="surface-card overflow-hidden">
                <div className="border-b border-[var(--border)] px-5 py-3">
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                    Line Items ({extraction.line_items.length})
                  </h2>
                </div>
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-[var(--border)] text-left text-xs">
                    <thead className="bg-[#fafbfa] text-[10px] uppercase text-[var(--ink-muted)]">
                      <tr>
                        <th className="px-4 py-2">#</th>
                        <th className="px-4 py-2">Description</th>
                        <th className="px-4 py-2">Qty</th>
                        <th className="px-4 py-2 text-right">Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)]">
                      {extraction.line_items.map((item) => (
                        <tr key={item.id}>
                          <td className="px-4 py-2 font-mono text-[var(--ink-muted)]">
                            {item.line_number}
                          </td>
                          <td className="px-4 py-2 text-[var(--ink)]">
                            {item.description ?? "—"}
                            {item.hsn_sac && (
                              <span className="ml-1.5 font-mono text-[10px] text-[var(--ink-muted)]">
                                ({item.hsn_sac})
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-2 font-mono text-[var(--ink-muted)]">
                            {item.quantity ?? "—"}
                          </td>
                          <td className="px-4 py-2 text-right font-mono text-[var(--ink)]">
                            {formatMoney(item.line_total, doc.currency)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {validation && (
              <div className="surface-card p-5">
                <div className="flex items-center justify-between">
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                    Validation Rules
                  </h2>
                  <span className="text-xs text-[var(--ink-muted)]">
                    {validation.passed_count} passed · {validation.failed_count} failed
                  </span>
                </div>
                {validation.results.length > 0 && (
                  <ul className="mt-3 space-y-2 text-xs">
                    {validation.results.slice(0, 6).map((rule) => (
                      <li
                        key={rule.id}
                        className={`rounded-lg border px-3 py-2 ${
                          rule.passed
                            ? "border-emerald-200 bg-emerald-50/50 text-emerald-800"
                            : "border-amber-200 bg-amber-50/70 text-amber-900"
                        }`}
                      >
                        <span className="font-mono font-semibold">{rule.rule_id}:</span>{" "}
                        {rule.message}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            <div className="surface-card p-5 text-xs">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                File Metadata
              </h2>
              <dl className="mt-3 space-y-2">
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ink-muted)]">MIME Type</dt>
                  <dd className="font-mono text-[var(--ink)]">{doc.mime_type}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[var(--ink-muted)]">Size</dt>
                  <dd className="text-[var(--ink)]">{doc.file_size_bytes.toLocaleString()} bytes</dd>
                </div>
                <div>
                  <dt className="text-[var(--ink-muted)]">SHA-256</dt>
                  <dd className="mt-0.5 break-all font-mono text-[11px] text-[var(--ink-muted)]">
                    {doc.file_sha256}
                  </dd>
                </div>
                {doc.duplicate_of_document_id && (
                  <div>
                    <dt className="text-amber-700">Duplicate Of</dt>
                    <dd className="font-mono text-amber-800">{doc.duplicate_of_document_id}</dd>
                  </div>
                )}
              </dl>
            </div>
          </div>

          {/* Right column: Embedded PDF or Image Viewer */}
          <div className="surface-card p-5 lg:col-span-7 flex flex-col">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-[var(--accent)]" aria-hidden="true" />
                <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                  Original Document ({doc.mime_type === "application/pdf" ? "PDF" : "Image"})
                </h2>
              </div>
              <a
                href={doc.preview_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
              >
                <span>Open in new tab</span>
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              </a>
            </div>
            {doc.mime_type === "application/pdf" ? (
              <iframe
                src={doc.preview_url}
                title={doc.original_filename}
                className="min-h-[720px] w-full flex-1 rounded-xl border border-[var(--border)] bg-[#fafbfa]"
              />
            ) : (
              <div className="flex flex-1 items-center justify-center rounded-xl border border-[var(--border)] bg-[#fafbfa] p-4">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={doc.preview_url}
                  alt={doc.original_filename}
                  className="max-h-[720px] w-full rounded-lg object-contain"
                />
              </div>
            )}
          </div>
        </div>
      )}
      {doc && (
        <DocumentCollaborationPanel
          documentId={doc.id}
          onStatusChange={() => void loadDoc()}
        />
      )}
    </main>
  );
}
