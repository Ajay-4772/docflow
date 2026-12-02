"use client";

import { motion } from "framer-motion";
import { Check, FileCode2, FileText } from "lucide-react";
import { useState } from "react";

type Mode = "structured" | "tally";

export function InvoiceSpecimen() {
  const [mode, setMode] = useState<Mode>("structured");

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
      className="surface-card overflow-hidden shadow-sm"
    >
      <div className="flex items-center justify-between border-b border-[var(--border)] bg-[var(--surface-muted)]/60 px-4 py-2.5">
        <span className="font-mono text-xs font-medium text-[var(--ink-muted)]">
          INV-2026-0418.pdf
        </span>
        <div className="flex rounded-lg border border-[var(--border)] bg-[var(--surface)] p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setMode("structured")}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors ${
              mode === "structured"
                ? "bg-[var(--accent)] text-white"
                : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
            }`}
          >
            <FileText className="h-3 w-3" aria-hidden="true" />
            Fields
          </button>
          <button
            type="button"
            onClick={() => setMode("tally")}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors ${
              mode === "tally"
                ? "bg-[var(--accent)] text-white"
                : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
            }`}
          >
            <FileCode2 className="h-3 w-3" aria-hidden="true" />
            Tally XML
          </button>
        </div>
      </div>

      {mode === "structured" ? (
        <div className="space-y-4 p-5 text-xs">
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-lg bg-[var(--surface-muted)]/55 p-3">
              <p className="text-[var(--ink-muted)]">Vendor GSTIN</p>
              <p className="mt-1 font-mono font-medium text-[var(--ink)]">27AABCU9603R1ZM</p>
            </div>
            <div className="rounded-lg bg-[var(--surface-muted)]/55 p-3">
              <p className="text-[var(--ink-muted)]">Invoice total</p>
              <p className="mt-1 font-mono font-semibold text-[var(--ink)]">INR 11,800.00</p>
            </div>
          </div>

          <div className="divide-y divide-[var(--border)] rounded-lg border border-[var(--border)]">
            <div className="flex items-center justify-between px-3.5 py-2.5">
              <span className="text-[var(--ink-muted)]">Taxable value</span>
              <span className="font-mono text-[var(--ink)]">10,000.00</span>
            </div>
            <div className="flex items-center justify-between px-3.5 py-2.5">
              <span className="text-[var(--ink-muted)]">CGST 9% + SGST 9%</span>
              <span className="font-mono text-[var(--ink)]">1,800.00</span>
            </div>
            <div className="flex items-center justify-between bg-[var(--accent-soft)] px-3.5 py-2.5">
              <span className="font-medium text-[#115e59]">GST checksum &amp; math</span>
              <span className="inline-flex items-center gap-1 font-medium text-[#115e59]">
                <Check className="h-3.5 w-3.5" aria-hidden="true" />
                Verified
              </span>
            </div>
          </div>
        </div>
      ) : (
        <pre className="overflow-x-auto bg-[#0f172a] p-5 font-mono text-[11px] leading-relaxed text-slate-200">
          {`<VOUCHER VCHTYPE="Purchase" ACTION="Create">
  <DATE>20260418</DATE>
  <VOUCHERNUMBER>INV-2026-0418</VOUCHERNUMBER>
  <PARTYGSTIN>27AABCU9603R1ZM</PARTYGSTIN>
  <ALLLEDGERENTRIES.LIST>
    <LEDGERNAME>Purchase Account</LEDGERNAME>
    <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
    <AMOUNT>-10000.00</AMOUNT>
  </ALLLEDGERENTRIES.LIST>
</VOUCHER>`}
        </pre>
      )}
    </motion.div>
  );
}
