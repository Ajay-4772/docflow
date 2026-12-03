"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Check, CheckCircle2, Download, FileText, Pause, Play, ShieldCheck, Sparkles, UploadCloud } from "lucide-react";
import { useEffect, useState } from "react";

const STAGES = [
  { id: 0, label: "1. Bulk Upload", durationMs: 6500 },
  { id: 1, label: "2. Extract & View PDF", durationMs: 7500 },
  { id: 2, label: "3. GST Validation", durationMs: 7000 },
  { id: 3, label: "4. Export to Tally", durationMs: 7000 },
] as const;

export function ProductDemo() {
  const [stage, setStage] = useState(0);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => {
      setStage((prev) => (prev + 1) % STAGES.length);
    }, STAGES[stage].durationMs);
    return () => clearTimeout(timer);
  }, [playing, stage]);

  return (
    <div className="mx-auto max-w-4xl overflow-hidden rounded-2xl border border-[var(--border)] bg-white shadow-[0_24px_60px_-20px_rgba(13,38,27,0.14)]">
      {/* Browser chrome */}
      <div className="flex items-center justify-between border-b border-[var(--border)] bg-[#fafbfa] px-4 py-2.5">
        <div className="flex items-center gap-1.5" aria-hidden="true">
          <span className="h-2.5 w-2.5 rounded-full bg-[#e2e6e3]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#e2e6e3]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#e2e6e3]" />
        </div>
        <span className="rounded-md border border-[var(--border)] bg-white px-6 py-0.5 text-[11px] font-medium text-[var(--ink-muted)]">
          docflow-v1.vercel.app
        </span>
        <button
          type="button"
          onClick={() => setPlaying((p) => !p)}
          className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] bg-white px-2.5 py-1 text-[11px] font-medium text-[var(--ink)] hover:bg-[var(--bg-soft)]"
        >
          {playing ? (
            <>
              <Pause className="h-3 w-3" aria-hidden="true" />
              <span>Pause</span>
            </>
          ) : (
            <>
              <Play className="h-3 w-3" aria-hidden="true" />
              <span>Play</span>
            </>
          )}
        </button>
      </div>

      {/* Stage selector bar */}
      <div className="grid grid-cols-2 sm:grid-cols-4 border-b border-[var(--border)] bg-[#f7f9f7] text-[11px]">
        {STAGES.map((item) => {
          const active = stage === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setStage(item.id);
                setPlaying(true);
              }}
              className={`px-3 py-2 text-left font-medium transition-colors border-b-2 ${
                active
                  ? "border-[var(--accent)] bg-white text-[var(--accent)]"
                  : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
              }`}
            >
              {item.label}
            </button>
          );
        })}
      </div>

      {/* Simulated live Docflow App viewport */}
      <div className="relative min-h-[390px] bg-[#f6f8f6] p-4 sm:p-6">
        {/* Mini App Header */}
        <div className="mb-4 flex items-center justify-between rounded-xl border border-[var(--border)] bg-white px-4 py-2.5">
          <div className="flex items-center gap-2">
            <span className="flex h-6 w-6 items-center justify-center rounded-md bg-[var(--accent)] text-[10px] font-bold text-white">
              Df
            </span>
            <span className="text-xs font-semibold text-[var(--ink)]">Docflow</span>
            <span className="hidden sm:inline-block text-[11px] text-[var(--ink-muted)]">
              · Acme Retail Workspace
            </span>
          </div>
          <div className="hidden sm:flex items-center gap-4 text-[11px] text-[var(--ink-muted)]">
            <span className="font-medium text-[var(--accent)]">Documents</span>
            <span>Exports</span>
            <span>Audit</span>
            <span>Settings</span>
          </div>
        </div>

        <AnimatePresence mode="wait">
          {stage === 0 && (
            <motion.div
              key="stage-0"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.25 }}
              className="grid grid-cols-1 gap-4 md:grid-cols-2"
            >
              <div className="rounded-xl border border-dashed border-[var(--accent)] bg-white p-5 text-center flex flex-col items-center justify-center">
                <UploadCloud className="h-8 w-8 text-[var(--accent)]" aria-hidden="true" />
                <p className="mt-2.5 text-xs font-semibold text-[var(--ink)]">
                  Bulk Upload &amp; Process Invoices
                </p>
                <p className="mt-1 text-[11px] text-[var(--ink-muted)]">
                  Auto-process all uploaded invoices immediately
                </p>
                <span className="mt-3 rounded-lg bg-[var(--accent)] px-3 py-1.5 text-[11px] font-medium text-white">
                  3 invoices queued
                </span>
              </div>

              <div className="rounded-xl border border-[var(--border)] bg-white divide-y divide-[var(--border)] text-xs">
                {[
                  { name: "acme_gst_inv_0402.pdf", meta: "SHA-256 verified · 2 pages", state: "QUEUED" },
                  { name: "bharat_freight_881.jpg", meta: "SHA-256 verified · 1 page", state: "QUEUED" },
                  { name: "cedar_labs_019.pdf", meta: "SHA-256 verified · 3 pages", state: "QUEUED" },
                ].map((f) => (
                  <div key={f.name} className="flex items-center justify-between px-4 py-3">
                    <div>
                      <p className="font-medium text-[var(--ink)]">{f.name}</p>
                      <p className="text-[10px] text-[var(--ink-muted)]">{f.meta}</p>
                    </div>
                    <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-700">
                      {f.state}
                    </span>
                  </div>
                ))}
              </div>
            </motion.div>
          )}

          {stage === 1 && (
            <motion.div
              key="stage-1"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.25 }}
              className="grid grid-cols-1 gap-4 md:grid-cols-12"
            >
              <div className="md:col-span-6 rounded-xl border border-[var(--border)] bg-white p-4 text-xs space-y-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold uppercase tracking-wider text-[10px] text-[var(--ink-muted)]">
                    Invoice Summary
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-full bg-[var(--accent-soft)] px-2 py-0.5 text-[10px] font-medium text-[#115e59]">
                    <Sparkles className="h-3 w-3" aria-hidden="true" />
                    98.4% confidence
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <p className="text-[10px] text-[var(--ink-muted)]">Vendor</p>
                    <p className="font-semibold text-[var(--ink)]">Acme Retail Pvt Ltd</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-[var(--ink-muted)]">Vendor GSTIN</p>
                    <p className="font-mono text-[var(--ink)]">29AABCU9603R1ZM</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-[var(--ink-muted)]">Invoice #</p>
                    <p className="font-mono text-[var(--ink)]">INV-2026-0402</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-[var(--ink-muted)]">Total Amount</p>
                    <p className="font-mono font-semibold text-[var(--accent)]">₹49,560.00</p>
                  </div>
                </div>
              </div>

              <div className="md:col-span-6 rounded-xl border border-[var(--border)] bg-white p-4 text-xs">
                <div className="mb-2 flex items-center justify-between text-[10px] text-[var(--ink-muted)]">
                  <span className="inline-flex items-center gap-1 font-semibold uppercase tracking-wider">
                    <FileText className="h-3 w-3 text-[var(--accent)]" aria-hidden="true" />
                    Original PDF Preview
                  </span>
                  <span>Page 1 / 1</span>
                </div>
                <div className="rounded-lg border border-[var(--border)] bg-[#fafbfa] p-3 font-mono text-[10px] space-y-1.5 text-[#374151]">
                  <p className="font-semibold text-[#111827]">TAX INVOICE · ACME RETAIL PVT LTD</p>
                  <p className="rounded bg-emerald-100/70 px-1.5 py-0.5 text-[#145334]">
                    GSTIN: 29AABCU9603R1ZM · INV-2026-0402
                  </p>
                  <p>Subtotal: ₹42,000.00 | IGST (18%): ₹7,560.00</p>
                  <p className="rounded bg-emerald-100/70 px-1.5 py-0.5 font-semibold text-[#145334]">
                    Grand Total: ₹49,560.00
                  </p>
                </div>
              </div>
            </motion.div>
          )}

          {stage === 2 && (
            <motion.div
              key="stage-2"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.25 }}
              className="rounded-xl border border-[var(--border)] bg-white p-4 text-xs space-y-3"
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[var(--ink)]">
                  Deterministic GST Validation Checks
                </span>
                <span className="rounded-lg bg-[var(--accent)] px-3 py-1 text-[11px] font-medium text-white">
                  Approve &amp; Lock
                </span>
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {[
                  { rule: "GSTIN_CHECKSUM", msg: "Mod-36 check digit verified", ok: true },
                  { rule: "TAX_MATH_MATCH", msg: "42,000 + 7,560 = 49,560 exact", ok: true },
                  { rule: "PLACE_OF_SUPPLY", msg: "Inter-state IGST matches state 29", ok: true },
                  { rule: "DUPLICATE_GUARD", msg: "Unique SHA-256 & invoice number", ok: true },
                ].map((r) => (
                  <div
                    key={r.rule}
                    className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50/60 px-3 py-2 text-emerald-900"
                  >
                    <div>
                      <p className="font-mono text-[10px] font-semibold">{r.rule}</p>
                      <p className="text-[11px]">{r.msg}</p>
                    </div>
                    <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" aria-hidden="true" />
                  </div>
                ))}
              </div>
            </motion.div>
          )}

          {stage === 3 && (
            <motion.div
              key="stage-3"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.25 }}
              className="rounded-xl border border-[var(--border)] bg-white p-5 text-xs space-y-4"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-[var(--accent)]" aria-hidden="true" />
                  <span className="font-semibold text-[var(--ink)]">
                    Approved &amp; Ready for Accounting Export
                  </span>
                </div>
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-700">
                  <Check className="h-3 w-3" aria-hidden="true" />
                  APPROVED
                </span>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                {[
                  { title: "Tally Prime XML", sub: "Purchase voucher ready" },
                  { title: "GST CSV Export", sub: "Line-item & HSN breakdown" },
                  { title: "Canonical JSON", sub: "ERP webhook & API payload" },
                ].map((exp) => (
                  <div
                    key={exp.title}
                    className="flex items-center justify-between rounded-lg border border-[var(--border)] bg-[#fafbfa] px-3.5 py-3"
                  >
                    <div>
                      <p className="font-semibold text-[var(--ink)]">{exp.title}</p>
                      <p className="text-[10px] text-[var(--ink-muted)]">{exp.sub}</p>
                    </div>
                    <Download className="h-4 w-4 text-[var(--accent)]" aria-hidden="true" />
                  </div>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {!playing && (
          <div className="absolute inset-0 flex items-center justify-center bg-[#0d261b]/15 backdrop-blur-[1px]">
            <button
              type="button"
              onClick={() => setPlaying(true)}
              className="inline-flex items-center gap-3 rounded-xl bg-[#163427] px-5 py-3 text-left text-white shadow-xl transition-transform hover:scale-[1.02]"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white text-[var(--accent)]">
                <Play className="ml-0.5 h-4 w-4 fill-current" aria-hidden="true" />
              </span>
              <span>
                <span className="block text-xs font-semibold">Watch interactive product preview</span>
                <span className="block text-[11px] text-emerald-100/75">
                  4-step live Docflow walkthrough (28s)
                </span>
              </span>
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
