"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { DocumentCollaborationPanel } from "@/components/document-collaboration";

type BBox = { x1: number; y1: number; x2: number; y2: number };

type OcrPage = {
  page_number: number;
  width_px: number;
  height_px: number;
  render_url: string;
};

type OcrOut = {
  pages: OcrPage[];
};

type ExtractedField = {
  id: string;
  field_name: string;
  field_value: string | null;
  evidence_text: string | null;
  page_number: number | null;
  bbox: BBox | null;
  method: string;
  ocr_confidence: string | null;
  model_confidence: string | null;
  validation_status: string;
  human_status: string;
};

type ExtractionOut = {
  document_id: string;
  status: string;
  fields: ExtractedField[];
};

type ValidationRule = {
  id: string;
  rule_id: string;
  field_name: string | null;
  severity: string;
  passed: boolean;
  message: string;
};

type ValidationOut = {
  status: string;
  passed_count: number;
  failed_count: number;
  results: ValidationRule[];
};

type CorrectionItem = {
  id: string;
  field_name: string;
  original_value: string | null;
  corrected_value: string | null;
  reason: string | null;
  created_at: string;
};

type HistoryOut = {
  status: string;
  corrections: CorrectionItem[];
};

export default function DocumentReviewPage() {
  const params = useParams<{ id: string }>();
  const docId = params?.id;

  const [pages, setPages] = useState<OcrPage[]>([]);
  const [activePage, setActivePage] = useState(1);
  const [fields, setFields] = useState<ExtractedField[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [reason, setReason] = useState("");
  const [notes, setNotes] = useState("");
  const [selectedField, setSelectedField] = useState<string | null>(null);
  const [validation, setValidation] = useState<ValidationOut | null>(null);
  const [corrections, setCorrections] = useState<CorrectionItem[]>([]);
  const [docStatus, setDocStatus] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadAll = useCallback(async () => {
    if (!docId) return;
    setError(null);
    try {
      const [ocrRes, extRes, valRes, histRes] = await Promise.all([
        apiFetch<OcrOut>(`/api/v1/documents/${docId}/ocr`),
        apiFetch<ExtractionOut>(`/api/v1/documents/${docId}/extraction`),
        apiFetch<ValidationOut>(`/api/v1/documents/${docId}/validation`),
        apiFetch<HistoryOut>(`/api/v1/documents/${docId}/review/history`),
      ]);
      setPages(ocrRes.pages);
      setFields(extRes.fields);
      setDocStatus(extRes.status);
      setValidation(valRes);
      setCorrections(histRes.corrections);

      const nextDrafts: Record<string, string> = {};
      for (const f of extRes.fields) {
        nextDrafts[f.field_name] = f.field_value ?? "";
      }
      setDrafts(nextDrafts);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load review data");
    }
  }, [docId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleSaveCorrections() {
    if (!docId) return;
    setBusy(true);
    setError(null);
    try {
      const changed = fields
        .filter((f) => (f.field_value ?? "") !== (drafts[f.field_name] ?? ""))
        .map((f) => ({
          field_name: f.field_name,
          corrected_value: drafts[f.field_name] || null,
          reason: reason.trim() || null,
        }));
      if (changed.length === 0) {
        setBusy(false);
        return;
      }
      await apiFetch(`/api/v1/documents/${docId}/review/correct`, {
        method: "POST",
        body: JSON.stringify({ corrections: changed, notes: notes.trim() || null }),
      });
      setReason("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save corrections");
    } finally {
      setBusy(false);
    }
  }

  async function handleDecision(decision: "APPROVED" | "REJECTED") {
    if (!docId) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/documents/${docId}/review/decision`, {
        method: "POST",
        body: JSON.stringify({ decision, notes: notes.trim() || null }),
      });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to ${decision.toLowerCase()}`);
    } finally {
      setBusy(false);
    }
  }

  const currentPage = pages.find((p) => p.page_number === activePage) ?? pages[0];
  const pageFields = fields.filter((f) => f.bbox && (f.page_number ?? 1) === activePage);
  const failedRules = validation?.results.filter((r) => !r.passed) ?? [];
  const isFinal = docStatus === "APPROVED" || docStatus === "REJECTED";

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-gray-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Invoice Review</h1>
          <p className="font-mono text-xs text-gray-500">
            {docId} · Status: <span className="font-semibold text-gray-800">{docStatus}</span>
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Link href={`/documents/${docId}`} className="text-sm text-gray-600 hover:underline">
            Detail View
          </Link>
          <Link href="/documents" className="text-sm text-indigo-600 hover:underline">
            All Documents
          </Link>
        </div>
      </div>

      {error && (
        <div className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Left: Rendered Page Image with Evidence Overlays */}
        <section className="rounded-lg border border-gray-200 bg-gray-50 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase text-gray-600">
              Document Evidence Overlay
            </h2>
            {pages.length > 1 && (
              <div className="flex gap-1">
                {pages.map((p) => (
                  <button
                    key={p.page_number}
                    type="button"
                    onClick={() => setActivePage(p.page_number)}
                    className={`rounded border px-2 py-0.5 text-xs ${
                      activePage === p.page_number
                        ? "border-indigo-600 bg-indigo-600 text-white"
                        : "border-gray-300 bg-white text-gray-700"
                    }`}
                  >
                    P{p.page_number}
                  </button>
                ))}
              </div>
            )}
          </div>

          {currentPage ? (
            <div className="relative inline-block w-full overflow-hidden rounded border border-gray-200 bg-white">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={currentPage.render_url}
                alt={`Page ${currentPage.page_number}`}
                className="block w-full h-auto"
              />
              {pageFields.map((f) => {
                if (!f.bbox) return null;
                const isSelected = selectedField === f.field_name;
                const isProblem = f.validation_status === "FAIL" || f.validation_status === "WARN";
                return (
                  <div
                    key={f.id}
                    onClick={() => setSelectedField(f.field_name)}
                    title={`${f.field_name}: ${f.field_value ?? ""}`}
                    style={{
                      left: `${f.bbox.x1 * 100}%`,
                      top: `${f.bbox.y1 * 100}%`,
                      width: `${Math.max(0.01, f.bbox.x2 - f.bbox.x1) * 100}%`,
                      height: `${Math.max(0.01, f.bbox.y2 - f.bbox.y1) * 100}%`,
                    }}
                    className={`absolute cursor-pointer border-2 transition-colors ${
                      isSelected
                        ? "border-indigo-600 bg-indigo-500/20"
                        : isProblem
                          ? "border-red-500 bg-red-500/15"
                          : "border-emerald-500/70 bg-emerald-500/10"
                    }`}
                  />
                );
              })}
            </div>
          ) : (
            <p className="py-12 text-center text-xs text-gray-500">
              No rendered pages yet. Process the document first.
            </p>
          )}
        </section>

        {/* Right: Validation Summary, Editable Fields, Approval & History */}
        <section className="space-y-6">
          {failedRules.length > 0 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-4">
              <h3 className="text-xs font-semibold uppercase text-amber-900">
                Validation Alerts ({failedRules.length})
              </h3>
              <ul className="mt-2 space-y-1 text-xs text-amber-800">
                {failedRules.map((r) => (
                  <li key={r.id}>
                    <span className="font-semibold">[{r.severity}]</span> {r.message}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="rounded-lg border border-gray-200 bg-white p-4">
            <h2 className="text-xs font-semibold uppercase text-gray-500">
              Extracted Fields (Click to Highlight Evidence)
            </h2>
            <div className="mt-3 max-h-[420px] space-y-3 overflow-y-auto pr-1">
              {fields.map((f) => {
                const isFail = f.validation_status === "FAIL";
                const isWarn = f.validation_status === "WARN";
                return (
                  <div
                    key={f.id}
                    onClick={() => {
                      setSelectedField(f.field_name);
                      if (f.page_number) setActivePage(f.page_number);
                    }}
                    className={`rounded border p-2.5 ${
                      selectedField === f.field_name
                        ? "border-indigo-600 bg-indigo-50/40"
                        : isFail
                          ? "border-red-300 bg-red-50/30"
                          : isWarn
                            ? "border-amber-300 bg-amber-50/30"
                            : "border-gray-200"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label className="text-xs font-semibold text-gray-800">
                        {f.field_name}
                      </label>
                      <div className="flex flex-wrap gap-1 text-[10px]">
                        <span className="rounded border border-gray-200 bg-gray-50 px-1.5 py-0.5 text-gray-600">
                          OCR: {f.ocr_confidence ?? "—"}
                        </span>
                        <span className="rounded border border-gray-200 bg-gray-50 px-1.5 py-0.5 text-gray-600">
                          AI: {f.model_confidence ?? "—"}
                        </span>
                        <span
                          className={`rounded px-1.5 py-0.5 font-medium ${
                            isFail
                              ? "bg-red-100 text-red-800"
                              : isWarn
                                ? "bg-amber-100 text-amber-800"
                                : "bg-emerald-100 text-emerald-800"
                          }`}
                        >
                          {f.validation_status}
                        </span>
                        <span className="rounded border border-indigo-200 bg-indigo-50 px-1.5 py-0.5 text-indigo-700">
                          {f.human_status}
                        </span>
                      </div>
                    </div>
                    <input
                      type="text"
                      disabled={isFinal}
                      value={drafts[f.field_name] ?? ""}
                      onChange={(e) =>
                        setDrafts((prev) => ({ ...prev, [f.field_name]: e.target.value }))
                      }
                      className="mt-1.5 w-full rounded border border-gray-300 px-2.5 py-1 text-sm text-gray-900 focus:border-indigo-600 focus:outline-none disabled:bg-gray-100"
                    />
                  </div>
                );
              })}
            </div>

            {!isFinal && (
              <div className="mt-4 space-y-3 border-t border-gray-200 pt-4">
                <input
                  type="text"
                  placeholder="Correction reason (optional)"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="w-full rounded border border-gray-300 px-3 py-1.5 text-xs focus:border-indigo-600 focus:outline-none"
                />
                <input
                  type="text"
                  placeholder="Review notes (optional)"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="w-full rounded border border-gray-300 px-3 py-1.5 text-xs focus:border-indigo-600 focus:outline-none"
                />
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleSaveCorrections()}
                    className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-800 hover:bg-gray-50 disabled:opacity-50"
                  >
                    Save Corrections &amp; Re-validate
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleDecision("APPROVED")}
                    className="rounded-md bg-indigo-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    Approve Invoice
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleDecision("REJECTED")}
                    className="rounded-md border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
                  >
                    Reject
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Correction History */}
          <div className="rounded-lg border border-gray-200 bg-white p-4">
            <h2 className="text-xs font-semibold uppercase text-gray-500">
              Correction History ({corrections.length})
            </h2>
            <div className="mt-2 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-gray-200 text-gray-500">
                  <tr>
                    <th className="py-1.5 pr-3">Field</th>
                    <th className="py-1.5 pr-3">Original</th>
                    <th className="py-1.5 pr-3">Corrected</th>
                    <th className="py-1.5">Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {corrections.map((c) => (
                    <tr key={c.id}>
                      <td className="py-1.5 pr-3 font-medium text-gray-800">{c.field_name}</td>
                      <td className="py-1.5 pr-3 text-gray-500">{c.original_value ?? "—"}</td>
                      <td className="py-1.5 pr-3 font-medium text-indigo-700">
                        {c.corrected_value ?? "—"}
                      </td>
                      <td className="py-1.5 text-gray-600">{c.reason ?? "—"}</td>
                    </tr>
                  ))}
                  {corrections.length === 0 && (
                    <tr>
                      <td colSpan={4} className="py-3 text-center text-gray-400">
                        No manual corrections recorded.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      </div>

      {docId && (
        <DocumentCollaborationPanel
          documentId={docId}
          onStatusChange={() => void loadAll()}
        />
      )}
    </main>
  );
}
