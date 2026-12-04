"use client";

import { Check, ChevronRight, Download, FileCode2, FileSpreadsheet } from "lucide-react";
import { useEffect, useState } from "react";
import { apiFetch, downloadApiFile } from "@/lib/api";

type ExportFormat = "csv" | "json" | "tally_xml";

type DocumentItem = {
  id: string;
  original_filename: string;
  vendor_name: string | null;
  invoice_number: string | null;
  status: string;
};

type DocumentListResponse = {
  items: DocumentItem[];
};

const FORMAT_OPTIONS: {
  id: ExportFormat;
  label: string;
  subtitle: string;
}[] = [
  { id: "csv", label: "CSV", subtitle: "Spreadsheet-ready" },
  { id: "json", label: "JSON", subtitle: "Structured data" },
  { id: "tally_xml", label: "Tally XML", subtitle: "Tally-compatible vouchers" },
];

export default function ExportsPage() {
  const [selectedFormat, setSelectedFormat] = useState<ExportFormat>("csv");
  const [approvedDocs, setApprovedDocs] = useState<DocumentItem[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<string>("");
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<DocumentListResponse>("/api/v1/documents?status=APPROVED&limit=50&offset=0")
      .then((res) => {
        setApprovedDocs(res.items);
        if (res.items.length > 0) {
          setSelectedDocId(res.items[0].id);
        }
      })
      .catch(() => {
        setApprovedDocs([]);
      });
  }, []);

  async function handleExport() {
    setError(null);
    setDownloading(true);
    try {
      if (selectedFormat === "csv" && !selectedDocId) {
        await downloadApiFile("/api/v1/exports/batch.csv?status=APPROVED", "vorzon-docs-approved.csv");
        return;
      }
      if (selectedFormat === "csv") {
        await downloadApiFile(
          "/api/v1/exports/batch.csv?status=APPROVED",
          "vorzon-docs-approved-invoices.csv",
        );
        return;
      }
      if (!selectedDocId) {
        setError("Select an approved invoice to export.");
        return;
      }
      const ext = selectedFormat === "tally_xml" ? "xml" : "json";
      await downloadApiFile(
        `/api/v1/exports/documents/${selectedDocId}?format=${selectedFormat}`,
        `invoice-${selectedDocId}.${ext}`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setDownloading(false);
    }
  }

  const activeLabel =
    selectedFormat === "csv" ? "CSV" : selectedFormat === "json" ? "JSON" : "Tally XML";

  return (
    <main className="mx-auto max-w-4xl px-6 py-10">
      <div className="pb-6">
        <h1 className="text-2xl font-semibold tracking-tight text-[var(--ink)]">Exports</h1>
        <p className="mt-1 text-sm text-[var(--ink-muted)]">
          Prepare approved invoice data for your accounting workflow.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-6 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700"
        >
          {error}
        </div>
      )}

      <div className="surface-card mx-auto max-w-2xl p-8 text-center">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--accent-soft)] text-[var(--accent)]">
          <Download className="h-5 w-5" aria-hidden="true" />
        </div>
        <h2 className="mt-4 text-base font-semibold text-[var(--ink)]">Create an export</h2>
        <p className="mt-1 text-xs text-[var(--ink-muted)]">
          Choose a format for approved invoices. No source document is modified.
        </p>

        <div className="mt-6 grid grid-cols-1 gap-3 text-left sm:grid-cols-3">
          {FORMAT_OPTIONS.map((opt) => {
            const selected = selectedFormat === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => setSelectedFormat(opt.id)}
                className={`flex items-start gap-2.5 rounded-xl border p-3.5 transition-colors ${
                  selected
                    ? "border-[var(--accent)] bg-[var(--accent-soft)]/50"
                    : "border-[var(--border)] bg-white hover:bg-[var(--bg-soft)]"
                }`}
              >
                <span className="mt-0.5 text-[var(--accent)]">
                  {selected ? (
                    <Check className="h-4 w-4" aria-hidden="true" />
                  ) : opt.id === "tally_xml" ? (
                    <FileCode2 className="h-4 w-4 text-[var(--ink-muted)]" aria-hidden="true" />
                  ) : (
                    <FileSpreadsheet
                      className="h-4 w-4 text-[var(--ink-muted)]"
                      aria-hidden="true"
                    />
                  )}
                </span>
                <span>
                  <span className="block text-xs font-semibold text-[var(--ink)]">{opt.label}</span>
                  <span className="block text-[11px] text-[var(--ink-muted)]">{opt.subtitle}</span>
                </span>
              </button>
            );
          })}
        </div>

        {selectedFormat !== "csv" && (
          <div className="mt-5 text-left">
            <label
              htmlFor="export-doc-select"
              className="block text-xs font-medium text-[var(--ink)]"
            >
              Approved invoice
            </label>
            <select
              id="export-doc-select"
              value={selectedDocId}
              onChange={(e) => setSelectedDocId(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-xs text-[var(--ink)] focus:border-[var(--accent)] focus:outline-none"
            >
              {approvedDocs.length === 0 ? (
                <option value="">No approved invoices available</option>
              ) : (
                approvedDocs.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.vendor_name ?? d.original_filename} â€” {d.invoice_number ?? d.id.slice(0, 8)}
                  </option>
                ))
              )}
            </select>
          </div>
        )}

        <button
          type="button"
          disabled={downloading}
          onClick={() => void handleExport()}
          className="mt-6 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[var(--accent)] px-5 py-3 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)] disabled:opacity-50"
        >
          <span>{downloading ? "Preparing export..." : `Continue with ${activeLabel}`}</span>
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
    </main>
  );
}
