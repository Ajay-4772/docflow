"use client";

import { Download, Plus, Send, Trash2, XCircle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { apiFetch, downloadApiFile } from "@/lib/api";

type InvoiceLine = {
  id: string;
  line_index: number;
  description: string;
  hsn_sac: string | null;
  quantity: string;
  unit_price: string;
  tax_rate: string;
  taxable_value: string;
  tax_amount: string;
  total_amount: string;
};

type IssuedInvoice = {
  id: string;
  invoice_number: string;
  status: "DRAFT" | "ISSUED" | "VOID";
  issue_date: string;
  due_date: string | null;
  seller_name: string;
  seller_gstin: string | null;
  buyer_name: string;
  buyer_gstin: string | null;
  place_of_supply: string | null;
  currency: string;
  subtotal_amount: string;
  cgst_amount: string;
  sgst_amount: string;
  igst_amount: string;
  tax_amount: string;
  total_amount: string;
  created_at: string;
  lines: InvoiceLine[];
};

type DraftLine = {
  description: string;
  hsn_sac: string;
  quantity: string;
  unit_price: string;
  tax_rate: string;
};

export default function InvoicesBuilderPage() {
  const [invoices, setInvoices] = useState<IssuedInvoice[]>([]);
  const [showBuilder, setShowBuilder] = useState(false);
  const [invoiceNumber, setInvoiceNumber] = useState(() => `VZ-${Date.now().toString().slice(-6)}`);
  const [issueDate, setIssueDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [dueDate, setDueDate] = useState("");
  const [buyerName, setBuyerName] = useState("");
  const [buyerGstin, setBuyerGstin] = useState("");
  const [buyerEmail, setBuyerEmail] = useState("");
  const [placeOfSupply, setPlaceOfSupply] = useState("27");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<DraftLine[]>([
    { description: "", hsn_sac: "998314", quantity: "1", unit_price: "1000", tax_rate: "18" },
  ]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadInvoices = useCallback(async () => {
    setError(null);
    try {
      const res = await apiFetch<{ items: IssuedInvoice[] }>("/api/v1/invoices");
      setInvoices(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load invoices");
    }
  }, []);

  useEffect(() => {
    void loadInvoices();
  }, [loadInvoices]);

  const liveSubtotal = lines.reduce((acc, ln) => {
    const q = Number(ln.quantity) || 0;
    const p = Number(ln.unit_price) || 0;
    return acc + q * p;
  }, 0);
  const liveTax = lines.reduce((acc, ln) => {
    const q = Number(ln.quantity) || 0;
    const p = Number(ln.unit_price) || 0;
    const r = Number(ln.tax_rate) || 0;
    return acc + (q * p * r) / 100;
  }, 0);

  async function handleCreate(issueNow: boolean) {
    if (!buyerName.trim() || !invoiceNumber.trim()) {
      setError("Invoice number and buyer name are required.");
      return;
    }
    const validLines = lines.filter((l) => l.description.trim().length > 0);
    if (validLines.length === 0) {
      setError("Add at least one line item with a description.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await apiFetch<IssuedInvoice>("/api/v1/invoices", {
        method: "POST",
        body: JSON.stringify({
          invoice_number: invoiceNumber.trim(),
          issue_date: issueDate,
          due_date: dueDate || null,
          buyer_name: buyerName.trim(),
          buyer_gstin: buyerGstin.trim() || null,
          buyer_email: buyerEmail.trim() || null,
          place_of_supply: placeOfSupply.trim() || null,
          currency: "INR",
          notes: notes.trim() || null,
          issue_now: issueNow,
          lines: validLines.map((l) => ({
            description: l.description.trim(),
            hsn_sac: l.hsn_sac.trim() || null,
            quantity: l.quantity || "1",
            unit_price: l.unit_price || "0",
            tax_rate: l.tax_rate || "18",
          })),
        }),
      });
      setShowBuilder(false);
      setInvoiceNumber(`VZ-${Date.now().toString().slice(-6)}`);
      setBuyerName("");
      setBuyerGstin("");
      setBuyerEmail("");
      setNotes("");
      setLines([
        { description: "", hsn_sac: "998314", quantity: "1", unit_price: "1000", tax_rate: "18" },
      ]);
      await loadInvoices();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create invoice");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--ink)]">
            Issue GST Invoices
          </h1>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">
            Create, issue, and download GST-compliant outgoing tax invoices directly in Vorzon Docs.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowBuilder((prev) => !prev)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)]"
        >
          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{showBuilder ? "Close Builder" : "New Invoice"}</span>
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      )}

      {showBuilder && (
        <section className="surface-card space-y-5 p-6">
          <h2 className="text-sm font-semibold text-[var(--ink)]">Create Tax Invoice</h2>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-[11px] font-medium text-[var(--ink-muted)]">
                Invoice Number *
              </label>
              <input
                type="text"
                value={invoiceNumber}
                onChange={(e) => setInvoiceNumber(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-[var(--ink-muted)]">
                Issue Date *
              </label>
              <input
                type="date"
                value={issueDate}
                onChange={(e) => setIssueDate(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-[var(--ink-muted)]">
                Due Date
              </label>
              <input
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div className="sm:col-span-2">
              <label className="block text-[11px] font-medium text-[var(--ink-muted)]">
                Buyer / Customer Name *
              </label>
              <input
                type="text"
                value={buyerName}
                onChange={(e) => setBuyerName(e.target.value)}
                placeholder="e.g., Acme Retail Pvt Ltd"
                className="mt-1 w-full rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-[var(--ink-muted)]">
                Buyer GSTIN
              </label>
              <input
                type="text"
                value={buyerGstin}
                onChange={(e) => setBuyerGstin(e.target.value.toUpperCase())}
                maxLength={15}
                placeholder="27AABCA1234F1Z5"
                className="mt-1 w-full rounded-lg border border-[var(--border)] px-3 py-1.5 font-mono text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-[var(--ink-muted)]">
                Place of Supply (State Code)
              </label>
              <input
                type="text"
                value={placeOfSupply}
                onChange={(e) => setPlaceOfSupply(e.target.value)}
                maxLength={2}
                placeholder="27"
                className="mt-1 w-full rounded-lg border border-[var(--border)] px-3 py-1.5 font-mono text-xs"
              />
            </div>
          </div>

          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="text-xs font-semibold text-[var(--ink)]">Line Items</span>
              <button
                type="button"
                onClick={() =>
                  setLines([
                    ...lines,
                    {
                      description: "",
                      hsn_sac: "998314",
                      quantity: "1",
                      unit_price: "0",
                      tax_rate: "18",
                    },
                  ])
                }
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
              >
                <Plus className="h-3.5 w-3.5" /> Add Line
              </button>
            </div>
            <div className="space-y-2">
              {lines.map((ln, idx) => (
                <div key={idx} className="grid grid-cols-12 items-center gap-2">
                  <input
                    type="text"
                    placeholder="Description *"
                    value={ln.description}
                    onChange={(e) => {
                      const next = [...lines];
                      next[idx] = { ...ln, description: e.target.value };
                      setLines(next);
                    }}
                    className="col-span-5 rounded-lg border border-[var(--border)] px-2.5 py-1.5 text-xs"
                  />
                  <input
                    type="text"
                    placeholder="HSN/SAC"
                    value={ln.hsn_sac}
                    onChange={(e) => {
                      const next = [...lines];
                      next[idx] = { ...ln, hsn_sac: e.target.value };
                      setLines(next);
                    }}
                    className="col-span-2 rounded-lg border border-[var(--border)] px-2 py-1.5 font-mono text-xs"
                  />
                  <input
                    type="number"
                    min="0.01"
                    step="any"
                    placeholder="Qty"
                    value={ln.quantity}
                    onChange={(e) => {
                      const next = [...lines];
                      next[idx] = { ...ln, quantity: e.target.value };
                      setLines(next);
                    }}
                    className="col-span-1 rounded-lg border border-[var(--border)] px-2 py-1.5 text-xs"
                  />
                  <input
                    type="number"
                    min="0"
                    step="any"
                    placeholder="Rate"
                    value={ln.unit_price}
                    onChange={(e) => {
                      const next = [...lines];
                      next[idx] = { ...ln, unit_price: e.target.value };
                      setLines(next);
                    }}
                    className="col-span-2 rounded-lg border border-[var(--border)] px-2 py-1.5 text-xs"
                  />
                  <input
                    type="number"
                    min="0"
                    max="100"
                    step="any"
                    placeholder="GST %"
                    value={ln.tax_rate}
                    onChange={(e) => {
                      const next = [...lines];
                      next[idx] = { ...ln, tax_rate: e.target.value };
                      setLines(next);
                    }}
                    className="col-span-1 rounded-lg border border-[var(--border)] px-2 py-1.5 text-xs"
                  />
                  <div className="col-span-1 text-right">
                    {lines.length > 1 && (
                      <button
                        type="button"
                        onClick={() => setLines(lines.filter((_, i) => i !== idx))}
                        className="rounded p-1 text-rose-600 hover:bg-rose-50"
                        aria-label="Remove line"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[var(--border)] pt-4">
            <div className="space-y-0.5 text-xs text-[var(--ink-soft)]">
              <div>
                Subtotal: <strong>₹{liveSubtotal.toFixed(2)}</strong> • Tax:{" "}
                <strong>₹{liveTax.toFixed(2)}</strong>
              </div>
              <div className="text-sm font-semibold text-[var(--ink)]">
                Total: ₹{(liveSubtotal + liveTax).toFixed(2)}
              </div>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleCreate(false)}
                className="rounded-lg border border-[var(--border)] bg-white px-3.5 py-2 text-xs font-medium text-[var(--ink)] hover:bg-[var(--bg-soft)] disabled:opacity-50"
              >
                Save Draft
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleCreate(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" /> Create &amp; Issue
              </button>
            </div>
          </div>
        </section>
      )}

      <div className="surface-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-[var(--border)] text-left text-xs">
            <thead className="bg-[#fafbfa] text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              <tr>
                <th className="px-5 py-3">Invoice #</th>
                <th className="px-5 py-3">Buyer</th>
                <th className="px-5 py-3">Issue Date</th>
                <th className="px-5 py-3">Total</th>
                <th className="px-5 py-3">Status</th>
                <th className="px-5 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {invoices.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-xs text-[var(--ink-muted)]">
                    No outgoing invoices yet. Click &ldquo;New Invoice&rdquo; to create one.
                  </td>
                </tr>
              ) : (
                invoices.map((inv) => (
                  <tr key={inv.id} className="hover:bg-[var(--bg-soft)]/50">
                    <td className="px-5 py-3.5 font-mono font-medium text-[var(--ink)]">
                      {inv.invoice_number}
                    </td>
                    <td className="px-5 py-3.5 text-[var(--ink)]">{inv.buyer_name}</td>
                    <td className="px-5 py-3.5 text-[var(--ink-muted)]">{inv.issue_date}</td>
                    <td className="px-5 py-3.5 font-medium text-[var(--ink)]">
                      {inv.currency} {Number(inv.total_amount).toFixed(2)}
                    </td>
                    <td className="px-5 py-3.5">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                          inv.status === "ISSUED"
                            ? "bg-emerald-100 text-emerald-800"
                            : inv.status === "VOID"
                            ? "bg-rose-100 text-rose-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {inv.status}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() =>
                            void downloadApiFile(
                              `/api/v1/invoices/${inv.id}/pdf`,
                              `${inv.invoice_number}.pdf`,
                            )
                          }
                          className="inline-flex items-center gap-1 rounded border border-[var(--border)] bg-white px-2.5 py-1 text-[11px] font-medium text-[var(--ink)] hover:bg-[var(--bg-soft)]"
                        >
                          <Download className="h-3 w-3" /> PDF
                        </button>
                        {inv.status === "DRAFT" && (
                          <button
                            type="button"
                            onClick={() =>
                              void apiFetch(`/api/v1/invoices/${inv.id}/issue`, {
                                method: "POST",
                              }).then(() => loadInvoices())
                            }
                            className="rounded bg-emerald-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-700"
                          >
                            Issue
                          </button>
                        )}
                        {inv.status !== "VOID" && (
                          <button
                            type="button"
                            onClick={() =>
                              void apiFetch(`/api/v1/invoices/${inv.id}/void`, {
                                method: "POST",
                              }).then(() => loadInvoices())
                            }
                            className="inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium text-rose-600 hover:bg-rose-50"
                          >
                            <XCircle className="h-3 w-3" /> Void
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </main>
  );
}
